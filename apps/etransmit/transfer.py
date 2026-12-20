"""Single-model Revit 2024 eTransmit. No Revit API in the GUI process."""
import ctypes as ct
from ctypes import wintypes as wt
import getpass
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.parse import quote
import uuid

from lowlife.i18n import tr
from lowlife.settings_core import JsonStore

STORE = JsonStore('LowLifeETransmit_settings.json', share=False)
DATA = Path(os.environ['PROGRAMDATA']) / 'Autodesk'
LOCAL = Path(os.environ['LOCALAPPDATA'])
REVIT = Path(os.environ['ProgramFiles']) / 'Autodesk/Revit 2024/Revit.exe'
MANIFEST = DATA / 'Revit/Addins/2024/Autodesk.eTransmitApplication.addin'


def defaults():
    values = STORE.read()
    ini = LOCAL / 'Autodesk/eTransmit/eTransmit.ini'
    try:
        lines = ini.read_text('utf-8-sig').splitlines()
    except (OSError, UnicodeError):
        lines = []
    first = dict(line.split(': ', 1) for line in lines if ': ' in line)
    return (values.get('model') or first.get('Main Model Name', ''),
            values.get('folder') or first.get('Output Directory', str(Path.home() / 'Documents')))


def servers():
    try:
        raw = (DATA / 'Revit Server 2024/Config/RSN.ini').read_bytes()
    except OSError:
        return []
    return [s.strip() for s in raw.decode('utf-16' if raw.startswith(b'\xff\xfe') else 'utf-8-sig').splitlines()
            if re.fullmatch(r'[\w.-]+', s.strip())]


def parse_model(model):
    parts = model[6:].split('/')
    if (model[:6].upper() != 'RSN://' or len(parts) < 2 or
            not re.fullmatch(r'[\w.-]+', parts[0]) or not model.lower().endswith('.rvt')
            or any(not p or p in ('.', '..') or re.search(r'[\\:*?"<>|\x00-\x1f]', p)
                   for p in parts)):
        raise ValueError(tr('Выберите одну модель RSN://…/*.rvt', 'Select one RSN://…/*.rvt model'))
    return parts


def contents(host, folders):
    if host not in servers():
        raise ValueError(tr('Проверьте RSN.ini', 'Check RSN.ini'))
    path = quote('|'.join(folders) or '|', safe='')
    headers = {'User-Name': getpass.getuser(), 'User-Machine-Name': socket.gethostname(),
               'Operation-GUID': str(uuid.uuid4())}
    conn = http.client.HTTPConnection(host, timeout=60)
    try:
        conn.request('GET', '/RevitServerAdminRESTService2024/AdminRESTService.svc/'
                     + path + '/contents', headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            raise OSError('{} HTTP {} {}'.format(host, response.status, response.reason))
        data = json.load(response)
        return [(kind, name) for kind in ('Folders', 'Models')
                for name in sorted((x['Name'] for x in data[kind]), key=str.casefold)]
    finally:
        conn.close()


def journal(model, folder):
    host = parse_model(model)[0]
    if not folder.is_absolute() or re.search(r'["\x00-\x1f]', str(folder)):
        raise ValueError(tr('Укажите полный путь к папке', 'Enter an absolute folder path'))
    # Revit compares the returned map with the input, including the three result keys.
    fields = dict.fromkeys(('UserCanceled RevitLinksIncluded CADLinksIncluded DWFMarkupsIncluded '
                            'KeynotesIncluded DecalsIncluded SystemsReportsIncluded MultipleOutputFolders '
                            'OpenAndUpgrade RemoveWorksets DeleteSheets SaveSettings FailedWritePermission '
                            'FailedAvailableDiskSpace').split(), 'no')
    fields.update(MainModelName=model, CentralServerName=host, OutputDirectory=str(folder),
                  GenerateReport='yes', IncludeDatetime='yes', TransmissionSucceeded='yes',
                  PurgeUnused='yes', IncludeSheetsOptions='Include all views',
                  RemoveSheetsOptions='Include all views')
    lines = ["' Revit Journal", 'Dim Jrn', 'Set Jrn = CrsJournalScript',
             'Jrn.RibbonEvent "Execute external command:CustomCtrl_%CustomCtrl_%Add-Ins%eTransmit%eTransmit:eTransmitForRevit.eTransmitCommand"',
             'Jrn.Data "APIStringStringMapJournalData", {}'.format(len(fields)) +
             ''.join(', "{}", "{}"'.format(k, v) for k, v in sorted(fields.items())),
             'Jrn.Command "SystemMenu", "Quit the application; prompts to save projects , ID_APP_EXIT"']
    return ('\r\n'.join(lines) + '\r\n').encode('mbcs')


class Startup(ct.Structure):
    _fields_ = [('cb', wt.DWORD), ('reserved', wt.LPWSTR), ('desktop', wt.LPWSTR),
                ('title', wt.LPWSTR), ('numbers', wt.DWORD * 8), ('show', wt.WORD),
                ('padding', wt.WORD), ('data', wt.LPVOID), ('handles', wt.HANDLE * 3)]


class Process(ct.Structure):
    _fields_ = [('process', wt.HANDLE), ('thread', wt.HANDLE), ('pid', wt.DWORD), ('tid', wt.DWORD)]


def playback(script, cancel, status):
    user = ct.WinDLL('user32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    user.CreateDesktopW.restype = wt.HANDLE
    info = Startup()
    info.cb = ct.sizeof(info)
    info.desktop = 'LowLife_' + uuid.uuid4().hex
    info.numbers[7] = 1  # STARTF_USESHOWWINDOW, SW_HIDE
    desktop = user.CreateDesktopW(info.desktop, None, None, 0, 0x1ff, None)
    if not desktop:
        raise ct.WinError(ct.get_last_error())
    proc = Process()
    try:
        args = ct.create_unicode_buffer(subprocess.list2cmdline([str(REVIT), str(script)]))
        if not kernel.CreateProcessW(str(REVIT), args, None, None, False, 0, None,
                                     str(script.parent), ct.byref(info), ct.byref(proc)):
            raise ct.WinError(ct.get_last_error())
        handle = wt.HANDLE(proc.process)
        log = script.with_name('journal.0001.txt')
        started = time.monotonic()
        while True:
            result = kernel.WaitForSingleObject(handle, 1000)
            if result == 0:
                break
            if result != 258:
                raise ct.WinError(ct.get_last_error())
            elapsed = int(time.monotonic() - started)
            if cancel.is_set():
                raise InterruptedError(tr('Передача отменена', 'Transfer cancelled'))
            if elapsed > 1800:
                raise TimeoutError(tr('Время ожидания истекло', 'Transfer timed out'))
            data = log.read_bytes() if log.exists() else b''
            if (b'ADialog::doModal start' in data[-300:] and b'JOURNAL_MARKER_TAIL_END' in data
                    or any(script.parent.glob('*.dmp'))):
                raise RuntimeError(tr('Ошибка воспроизведения Journal', 'Journal playback failed'))
            status(elapsed, b'%eTransmit%eTransmit:' in data)
        code = wt.DWORD()
        if not kernel.GetExitCodeProcess(handle, ct.byref(code)):
            raise ct.WinError(ct.get_last_error())
        data = log.read_bytes()
        if code.value or b'ID_APP_EXIT' not in data or not re.search(
                rb'"TransmissionSucceeded"[\s_,]+"yes"', data):
            raise RuntimeError(tr('Revit не подтвердил передачу. Код {}', 'Revit did not confirm transfer. Code {}').format(code.value))
    finally:
        if proc.process:
            handle = wt.HANDLE(proc.process)
            if kernel.WaitForSingleObject(handle, 0) == 258:
                kernel.TerminateProcess(handle, 1)
                kernel.WaitForSingleObject(handle, 10000)
            kernel.CloseHandle(handle)
            kernel.CloseHandle(wt.HANDLE(proc.thread))
        user.CloseDesktop(wt.HANDLE(desktop))


def transfer(model, folder, cancel, status):
    name = parse_model(model)[-1]
    if not REVIT.is_file() or not MANIFEST.is_file():
        raise FileNotFoundError(tr('Нужны Revit 2024 и eTransmit', 'Revit 2024 and eTransmit required'))
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError(tr('Выберите существующую папку', 'Choose an existing folder'))
    logs = LOCAL / 'LowLife/eTransmit'
    logs.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='run-', dir=logs))
    stage = Path(tempfile.mkdtemp(prefix='LL-', dir=folder))
    try:
        script = run / 'journal.txt'
        script.write_bytes(journal(model, stage))
        shutil.copyfile(MANIFEST, run / MANIFEST.name)
        playback(script, cancel, status)
        models = list(stage.rglob('*.rvt'))
        if len(models) != 1 or models[0].name.casefold() != name.casefold():
            raise RuntimeError(tr('Не найдена выбранная модель', 'Selected model not found'))
        package = models[0].parent
        with models[0].open('rb') as stream:
            if stream.read(8) != bytes.fromhex('D0CF11E0A1B11AE1'):
                raise RuntimeError(tr('Ошибка формата RVT', 'Invalid RVT format'))
        if package.parent != stage or not (package / '_TransmittalReport.txt').stat().st_size:
            raise RuntimeError(tr('Проверьте комплект eTransmit', 'Check the eTransmit package'))
        # Windows rename never replaces an existing package.
        return package.rename(folder / package.name)
    except Exception as error:
        raise RuntimeError('{}\nJournal: {}\n{}: {}'.format(
            error, run, tr('Рабочая папка', 'Staging folder'), stage)) from error
    finally:
        try:
            stage.rmdir()
        except OSError:
            pass  # Keep partial results for diagnosis.
