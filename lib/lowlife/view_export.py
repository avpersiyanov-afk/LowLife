# -*- coding: utf-8 -*-
"""Export existing Revit views and sheets with their document export setups."""
try:
    unicode
except NameError:
    unicode = str

import os
import shutil
import tempfile

from lowlife.file_names import open_path
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key


class _Option(object):
    def __init__(self, name, value):
        self.name = name
        self.value = value


def _view_options(doc, db, sheets):
    views = []
    for view in db.FilteredElementCollector(doc).OfClass(db.View):
        if isinstance(view, db.ViewSheet) != sheets:
            continue
        if view.IsTemplate or not view.CanBePrinted:
            continue
        name = view.Name
        if sheets:
            name = u"{} - {}".format(view.SheetNumber, name)
        views.append(_Option(name, view))
    return sorted(views, key=lambda option: natural_key(option.name))


def _choose_setup(doc, db, format_name, picker):
    default = _Option(tr(u"Стандартные настройки Revit", u"Revit defaults"), None)
    if format_name == "DWG":
        setups = [_Option(name, name) for name in db.BaseExportOptions.GetPredefinedSetupNames(doc)]
        default_factory = db.DWGExportOptions
        load = lambda name: db.DWGExportOptions.GetPredefinedOptions(doc, name)
    else:
        setups = [_Option(setting.Name, setting) for setting in
                  db.FilteredElementCollector(doc).OfClass(db.ExportPDFSettings)]
        default_factory = db.PDFExportOptions
        load = lambda setting: setting.GetOptions()
    chosen = picker.show(
        [default] + sorted(setups, key=lambda option: natural_key(option.name)),
        title=tr(u"Настройка экспорта {}", u"{} export setup").format(format_name),
        name_attr="name",
    )
    if chosen is None:
        return None
    return default_factory() if chosen.value is None else load(chosen.value)


def _file_stem(name, invalid_chars):
    stem = u"".join(u"_" if char in invalid_chars else char for char in name)
    stem = stem[:150].strip().rstrip(u". ")
    # Windows treats device names as reserved even with an extension.
    device = stem.split(u".", 1)[0].rstrip().upper()
    if device in (u"CON", u"PRN", u"AUX", u"NUL") or (
            device[:3] in (u"COM", u"LPT") and device[3:] in tuple(u"123456789¹²³")):
        stem = u"_" + stem
    return stem or u"View"


def _export_view(doc, view, folder, stem, format_name, options):
    from pyrevit import DB
    from System.Collections.Generic import List

    ids = List[DB.ElementId]()
    ids.Add(view.Id)
    # Revit can create DWG references beside the main drawing. Stage the whole
    # export so an existing destination can be detected before publishing any file.
    work = tempfile.mkdtemp(prefix=u".ll-", dir=folder)
    published = []
    try:
        if format_name == "PDF":
            options.FileName = stem
            success = doc.Export(work, ids, options)
        else:
            success = doc.Export(work, stem, ids, options)
        entries = os.listdir(work)
        extension = u"." + format_name.lower()
        if not success or not any(name.lower().endswith(extension) and
                                  os.path.isfile(os.path.join(work, name)) for name in entries):
            raise IOError(tr(u"Revit не создал файл.", u"Revit did not create an output file."))
        for name in entries:
            if os.path.lexists(os.path.join(folder, name)):
                raise IOError(tr(u"Имя уже занято: {}", u"Output already exists: {}").format(name))
        try:
            for name in entries:
                # On Windows rename fails if the destination appeared after the check.
                os.rename(os.path.join(work, name), os.path.join(folder, name))
                published.append(name)
        except OSError:
            for name in reversed(published):
                os.rename(os.path.join(folder, name), os.path.join(work, name))
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def run(doc):
    from System.IO import Path
    from lowlife.dialogs import Forms
    from pyrevit import DB, script
    forms = Forms()
    from lowlife.select_list import CommandSwitchWindow, SelectFromList

    title = tr(u"Экспорт видов и листов", u"Export views and sheets")
    if doc is None:
        forms.alert(tr(u"Откройте модель Revit.", u"Open a Revit model."), title=title)
        return
    sheet_mode = tr(u"Листы")
    modes = [tr(u"Виды"), sheet_mode]
    mode = CommandSwitchWindow.show(
        modes, message=tr(u"Что экспортировать?", u"What would you like to export?"))
    if mode not in modes:
        return
    sheets = mode == sheet_mode
    views = _view_options(doc, DB, sheets)
    if not views:
        message = (tr(u"Нет доступных для экспорта листов.", u"No exportable sheets.")
                   if sheets else tr(u"Нет доступных для экспорта видов.", u"No exportable views."))
        forms.alert(message, title=title)
        return
    picker_title = (tr(u"Листы для экспорта", u"Sheets to export")
                    if sheets else tr(u"Виды для экспорта", u"Views to export"))
    selected = SelectFromList.show(
        views, title=picker_title,
        button_name=tr(u"Выбрать", u"Select"), name_attr="name",
        multiselect=True, checked_only=True,
    )
    if not selected:
        return

    formats = ["DWG"]
    if hasattr(DB, "PDFExportOptions"):
        formats.append("PDF")
    selected_formats = SelectFromList.show(
        formats, title=tr(u"Форматы экспорта", u"Export formats"),
        button_name=tr(u"Выбрать", u"Select"), multiselect=True, checked_only=True,
    )
    if not selected_formats:
        return

    options = []
    try:
        for format_name in selected_formats:
            export_options = _choose_setup(doc, DB, format_name, SelectFromList)
            if export_options is None:
                return
            options.append((format_name, export_options))
            if format_name == "PDF":
                # One view per call gives one PDF per view with an explicit name.
                export_options.Combine = True
                set_background = getattr(export_options, "SetExportInBackground", None)
                if set_background:
                    set_background(False)
        folder = forms.pick_folder(title=tr(u"Папка экспорта", u"Export folder"))
        if not folder:
            return

        invalid_chars = set(unicode(char) for char in Path.GetInvalidFileNameChars())
        failures = []
        completed = 0
        used = set()
        for option in selected:
            stem = _file_stem(option.name, invalid_chars)
            base = stem
            suffix = 2
            while stem.lower() in used:
                stem = u"{} ({})".format(base, suffix)
                suffix += 1
            used.add(stem.lower())
            for format_name, export_options in options:
                try:
                    _export_view(doc, option.value, folder, stem, format_name, export_options)
                    completed += 1
                except Exception as exc:
                    failures.append([option.name, format_name, unicode(exc)])

        if failures:
            script.get_output().print_table(
                table_data=failures, title=tr(u"Ошибки экспорта", u"Export errors"),
                columns=[tr(u"Вид или лист", u"View or sheet"), tr(u"Формат", u"Format"),
                         tr(u"Причина", u"Reason")],
            )
        forms.alert(tr(u"Успешно: {}. Ошибок: {}.\n\n{}",
                       u"Succeeded: {}. Failed: {}.\n\n{}").format(
                           completed, len(failures), folder), title=title)
    finally:
        for _, export_options in options:
            export_options.Dispose()

    if completed:
        try:
            open_path(folder)
        except Exception as exc:
            forms.alert(tr(u"Не удалось открыть папку экспорта «{}».\n{}",
                           u"Could not open export folder “{}”.\n{}").format(folder, exc), title=title)
