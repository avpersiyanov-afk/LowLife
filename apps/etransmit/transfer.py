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
import sys
import tempfile
import time
from urllib.parse import quote
import uuid
from xml.sax.saxutils import escape

from lowlife.i18n import tr
from lowlife.settings_core import JsonStore

STORE = JsonStore('LowLifeETransmit_settings.json', share=False)
DATA = Path(os.environ['PROGRAMDATA']) / 'Autodesk'
LOCAL = Path(os.environ['LOCALAPPDATA'])
REVIT = Path(os.environ['ProgramFiles']) / 'Autodesk/Revit 2024/Revit.exe'
MANIFEST = DATA / 'Revit/Addins/2024/Autodesk.eTransmitApplication.addin'
FAST_DLL = (Path(sys._MEIPASS) if getattr(sys, 'frozen', False)
            else Path(__file__).resolve().parents[2] / 'build') / 'LowLifeFast.dll'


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
    return journal_commands(
             'Jrn.RibbonEvent "Execute external command:CustomCtrl_%CustomCtrl_%Add-Ins%eTransmit%eTransmit:eTransmitForRevit.eTransmitCommand"',
             'Jrn.Data "APIStringStringMapJournalData", {}'.format(len(fields)) +
             ''.join(', "{}", "{}"'.format(k, v) for k, v in sorted(fields.items())))


def journal_commands(*commands):
    lines = ["' Revit Journal", 'Dim Jrn', 'Set Jrn = CrsJournalScript', *commands,
             'Jrn.Command "SystemMenu", "Quit the application; prompts to save projects , ID_APP_EXIT"']
    return ('\r\n'.join(lines) + '\r\n').encode('mbcs')


def fast_job(run, stage, model):
    target = Path(parse_model(model)[-1])
    package = stage / (target.stem + time.strftime('_%Y-%m-%d_%H.%M.%S'))
    package.mkdir()
    dll = run / FAST_DLL.name
    shutil.copyfile(FAST_DLL, dll)
    (run / 'LowLifeFast.addin').write_text(
        '<RevitAddIns><AddIn Type="Application"><Name>LowLife Fast</Name>'
        '<Assembly>{}</Assembly><AddInId>46BBA4EE-0DC8-4E65-9F2C-789941D599CD</AddInId>'
        '<FullClassName>LowLife.FastTransfer</FullClassName><VendorId>LLAB</VendorId>'
        '</AddIn></RevitAddIns>'.format(escape(str(dll))), encoding='utf-8')
    (run / 'job.txt').write_text(model + '\n' + str(package / target), encoding='utf-8')
    (run / 'journal.txt').write_bytes(journal_commands())


def fast_report(run, package, name):
    result = run / 'verified.txt'
    if not result.is_file():
        raise RuntimeError(tr('Нет подтверждения проверки RVT', 'RVT verification not confirmed'))
    rvt, cad = map(int, result.read_text(encoding='utf-8-sig').split())
    report = tr(
        'LowLife eTransmit — быстрый режим (Revit API)\nМодель — {}\n'
        'Совместная работа сохранена. Модель помечена как переданная.\n'
        'Отключена загрузка связей RVT — {}, CAD — {}. Файлы связей не копировались.',
        'LowLife eTransmit — fast mode (Revit API)\nModel — {}\n'
        'Worksharing retained. Model marked as transmitted.\n'
        'Disabled links: {} RVT, {} CAD. Linked files were not copied.'
    ).format(name, rvt, cad)
    (package / '_TransmittalReport.txt').write_text(report, encoding='utf-8-sig')


class Startup(ct.Structure):
    _fields_ = [('cb', wt.DWORD), ('reserved', wt.LPWSTR), ('desktop', wt.LPWSTR),
                ('title', wt.LPWSTR), ('numbers', wt.DWORD * 8), ('show', wt.WORD),
                ('padding', wt.WORD), ('data', wt.LPVOID), ('handles', wt.HANDLE * 3)]


class Process(ct.Structure):
    _fields_ = [('process', wt.HANDLE), ('thread', wt.HANDLE), ('pid', wt.DWORD), ('tid', wt.DWORD)]


WARN_AFTER = 120
TIMEOUT = 1800


class TransferProgress:
    """Track observable changes. Revit can buffer the journal while still working."""

    def __init__(self, stage, fast_run=None):
        self.stage = stage
        self.fast_run = fast_run
        self.signature = None
        self.changed = 0
        self.last_path = ''
        self.offset = 0

    def sample(self, elapsed, data):
        if self.offset != len(data):
            paths = re.findall(rb'ModelPath Created:[^\r\n]*?Path = "([^"]+\.rvt)"',
                               data[self.offset:], re.I)
            if paths:
                self.last_path = Path(paths[-1].decode('mbcs', 'replace')).name
            # Keep any partial line for the next poll.
            self.offset = data.rfind(b'\n') + 1
        try:
            files = sorted((p.name, p.stat().st_size) for p in self.stage.glob('*/*'))
            created = bool(files) or any(self.stage.iterdir())
        except OSError:
            # A transient sharing violation must not abort a running transmission.
            files, created = [], False
        marker = None
        if self.fast_run:
            marker = next((key for key in ('verified.txt', 'copied', 'copying')
                           if (self.fast_run / key).exists()), None)
        signature = (len(data), created, files, marker)
        if signature != self.signature:
            self.changed = elapsed
            self.signature = signature
        if marker == 'verified.txt' or b'ID_APP_EXIT' in data or b'"TransmissionSucceeded"' in data:
            label = tr('Закрытие Revit', 'Closing Revit')
        elif self.fast_run:
            if marker == 'copied':
                label = tr('Отключение и проверка связей', 'Disabling and checking links')
            elif marker == 'copying':
                label = tr('Копирование с сервера', 'Copying from server')
            else:
                label = tr('Запуск Revit', 'Starting Revit')
        elif files:
            label = tr('Запись комплекта', 'Writing package')
        elif created or b'Calling: ReadData' in data:
            label = tr('Подготовка комплекта', 'Preparing package')
        elif b'%eTransmit%eTransmit:' not in data:
            label = tr('Запуск Revit', 'Starting Revit')
        elif b'Returned from: DownloadFile' in data and b'ModelPath Created:' in data.split(
                b'Returned from: DownloadFile', 1)[1]:
            label = tr('Проверка связей', 'Checking references')
        else:
            label = tr('Чтение модели с сервера', 'Reading server model')
        return label, self.last_path, elapsed - self.changed


def playback(script, cancel, status, stage, fast=False):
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
        progress = TransferProgress(stage, script.parent if fast else None)
        while True:
            result = kernel.WaitForSingleObject(handle, 1000)
            if result == 0:
                break
            if result != 258:
                raise ct.WinError(ct.get_last_error())
            elapsed = int(time.monotonic() - started)
            if cancel.is_set():
                raise InterruptedError(tr('Передача отменена', 'Transfer cancelled'))
            if elapsed >= TIMEOUT:
                raise TimeoutError(tr('Время ожидания истекло', 'Transfer timed out'))
            data = log.read_bytes() if log.exists() else b''
            if (b'ADialog::doModal start' in data[-300:] and b'JOURNAL_MARKER_TAIL_END' in data
                    or any(script.parent.glob('*.dmp'))):
                raise RuntimeError(tr('Ошибка воспроизведения Journal', 'Journal playback failed'))
            status(elapsed, *progress.sample(elapsed, data))
        code = wt.DWORD()
        if not kernel.GetExitCodeProcess(handle, ct.byref(code)):
            raise ct.WinError(ct.get_last_error())
        data = log.read_bytes()
        error = script.with_name('error.txt')
        if fast and error.exists():
            raise RuntimeError(error.read_text(encoding='utf-8-sig').splitlines()[0])
        success = (script.with_name('verified.txt').is_file() if fast else
                   re.search(rb'"TransmissionSucceeded"[\s_,]+"yes"', data))
        if code.value or b'ID_APP_EXIT' not in data or not success:
            raise RuntimeError(tr('Revit не подтвердил передачу. Код {}', 'Revit did not confirm transfer. Code {}').format(code.value))
        status(int(time.monotonic() - started), tr('Проверка RVT и отчёта', 'Checking RVT and report'), '', 0)
    finally:
        if proc.process:
            handle = wt.HANDLE(proc.process)
            if kernel.WaitForSingleObject(handle, 0) == 258:
                kernel.TerminateProcess(handle, 1)
                kernel.WaitForSingleObject(handle, 10000)
            kernel.CloseHandle(handle)
            kernel.CloseHandle(wt.HANDLE(proc.thread))
        user.CloseDesktop(wt.HANDLE(desktop))


def transfer(model, folder, cancel, status, fast=True):
    name = parse_model(model)[-1]
    if not REVIT.is_file() or (not fast and not MANIFEST.is_file()):
        raise FileNotFoundError(tr('Нужны Revit 2024 и eTransmit', 'Revit 2024 and eTransmit required'))
    if not folder.is_absolute() or not folder.is_dir():
        raise ValueError(tr('Выберите существующую папку', 'Choose an existing folder'))
    logs = LOCAL / 'LowLife/eTransmit'
    logs.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='run-', dir=logs))
    stage = Path(tempfile.mkdtemp(prefix='LL-', dir=folder))
    try:
        script = run / 'journal.txt'
        if fast:
            fast_job(run, stage, model)
        else:
            script.write_bytes(journal(model, stage))
            shutil.copyfile(MANIFEST, run / MANIFEST.name)
        playback(script, cancel, status, stage, fast)
        models = list(stage.rglob('*.rvt'))
        if len(models) != 1 or models[0].name.casefold() != name.casefold():
            raise RuntimeError(tr('Не найдена выбранная модель', 'Selected model not found'))
        package = models[0].parent
        with models[0].open('rb') as stream:
            if stream.read(8) != bytes.fromhex('D0CF11E0A1B11AE1'):
                raise RuntimeError(tr('Ошибка формата RVT', 'Invalid RVT format'))
        if fast and package.parent == stage:
            fast_report(run, package, name)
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
