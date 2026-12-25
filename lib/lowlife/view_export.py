# -*- coding: utf-8 -*-
"""Export views and sheets using the built-in DWG profile and optional PDF setup."""
try:
    unicode
except NameError:
    unicode = str

import errno
import os
import shutil
import tempfile
from datetime import datetime

from lowlife import text_search, view_export_settings as settings
from lowlife.file_names import open_path
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key


class _Option(object):
    def __init__(self, name, value, file_name=None):
        self.name = name
        self.value = value
        self.file_name = file_name or name

    def kit(self, parameter):
        from lowlife.params import get_string_param
        value = get_string_param(self.value, parameter) if parameter else None
        return (value or u"").strip() or tr(u"Без комплекта", u"No set")


def _view_option(view, db):
    if view is None or view.IsTemplate or not view.CanBePrinted:
        return None
    name = view.Name
    if isinstance(view, db.ViewSheet):
        number = view.SheetNumber
        return _Option(u"{} - {}".format(number, name), view,
                       u"{}_{}".format(number.strip(), name.strip()))
    return _Option(name, view)


def _view_options(doc, db, sheets):
    views = (_view_option(view, db)
             for view in db.FilteredElementCollector(doc).OfClass(db.View)
             if isinstance(view, db.ViewSheet) == sheets)
    return sorted(filter(None, views), key=lambda option: natural_key(option.name))


def _file_stem(name, invalid_chars, fallback=u"View"):
    stem = u"".join(u"_" if char in invalid_chars else char for char in name)
    stem = stem[:150].strip().rstrip(u". ")
    # Windows treats device names as reserved even with an extension.
    device = stem.split(u".", 1)[0].rstrip().upper()
    if device in (u"CON", u"PRN", u"AUX", u"NUL") or (
            device[:3] in (u"COM", u"LPT") and device[3:] in tuple(u"123456789¹²³")):
        stem = u"_" + stem
    return stem or fallback


def _create_export_folder(folder, formats):
    """Prepare a set's format folders and reserve existing names across formats."""
    targets = {}
    used = set()
    for fmt in formats:
        target = os.path.join(folder, fmt)
        try:
            os.makedirs(target)
        except OSError as exc:
            if exc.errno != errno.EEXIST or not os.path.isdir(target):
                raise
        targets[fmt] = target
        used.update(os.path.splitext(name)[0].lower() for name in os.listdir(target)
                    if name.lower().endswith("." + fmt.lower()))
    return targets, used


def _export_view(doc, view, folder, stem, format_name, options):
    from pyrevit import DB
    from System.Collections.Generic import List

    ids = List[DB.ElementId]()
    ids.Add(view.Id)
    # Validate the complete output before publishing any file.
    work = tempfile.mkdtemp(prefix=u".ll-", dir=folder)
    published = []
    try:
        if format_name == "PDF":
            options.FileName = stem
            success = doc.Export(work, ids, options)
        else:
            # Only change the in-memory export options, never the saved setup.
            options.MergedViews = True
            success = doc.Export(work, stem, ids, options)
        entries = os.listdir(work)
        extension = u"." + format_name.lower()
        if format_name == "DWG" and success:
            expected = (stem + extension).lower()
            # Revit may emit a plot configuration. It is not a drawing dependency.
            entries = [name for name in entries if not (
                name.lower() == (stem + u".pcp").lower() and
                os.path.isfile(os.path.join(work, name)))]
            extra = [name for name in entries if name.lower() != expected]
            if extra:
                raise IOError(tr(
                    u"Не удалось получить единый DWG. Revit создал дополнительные файлы: {}",
                    u"Cannot export a standalone DWG. Revit produced extra files: {}"
                ).format(u", ".join(sorted(extra))))
            success = (len(entries) == 1 and os.path.isfile(os.path.join(work, entries[0]))
                       and os.path.getsize(os.path.join(work, entries[0])) > 0)
        elif success:
            success = any(name.lower().endswith(extension) and
                          os.path.isfile(os.path.join(work, name)) for name in entries)
        if not success:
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


def run(doc, config_mode=False):
    from System.IO import Path
    from lowlife.dialogs import Forms
    from pyrevit import DB, script
    forms = Forms()
    from lowlife.select_list import CommandSwitchWindow, SelectFromList

    title = tr(u"Экспорт видов и листов", u"Export views and sheets")
    if doc is None:
        forms.alert(tr(u"Откройте модель Revit.", u"Open a Revit model."), title=title)
        return
    if config_mode:
        settings.configure(doc, DB, forms, title)
        return
    sheet_mode = tr(u"Листы")
    current = tr(u"Экспорт текущего", u"Export current")
    modes = [tr(u"Виды"), sheet_mode, current]
    mode = CommandSwitchWindow.show(
        modes, show_filter=False,
        message=tr(u"Что экспортировать?", u"What would you like to export?"))
    if mode not in modes:
        return
    config = settings.load(DB)
    selected_formats = None
    if mode == current:
        active = _view_option(doc.ActiveView, DB)
        if not active:
            forms.alert(tr(u"Текущий вид или лист недоступен для экспорта.",
                           u"The active view or sheet cannot be exported."), title=title)
            return
        selected = [active]
    else:
        sheets = mode == sheet_mode
        views = _view_options(doc, DB, sheets)
        if not views:
            message = (tr(u"Нет доступных для экспорта листов.", u"No exportable sheets.")
                       if sheets else tr(u"Нет доступных для экспорта видов.", u"No exportable views."))
            forms.alert(message, title=title)
            return
        picker_title = (tr(u"Листы для экспорта", u"Sheets to export")
                        if sheets else tr(u"Виды для экспорта", u"Views to export"))
        formats = settings.FormatChoice(DB, config["formats"] if config else None)
        picker_options = {}
        if sheets:
            kit_param = settings.kit_parameter(config or {})
            if kit_param:
                no_kit = tr(u"Без комплекта", u"No set")
                views = text_search.grouped(
                    [forms.TemplateListItem(view, name_attr="name") for view in views],
                    tr(u"Все листы", u"All sheets"),
                    lambda row: row.item.kit(kit_param),
                    sort_key=lambda label: (label == no_kit, natural_key(label)))
                picker_options = dict(group_selector_title=tr(u"Комплект"), sort_groups="unsorted")
        selected = SelectFromList.show(
            views, title=picker_title,
            button_name=tr(u"Экспортировать", u"Export"), name_attr="name",
            multiselect=True, checked_only=True, footer_control=formats.control,
            **picker_options
        )
        if not selected:
            return
        selected_formats = formats.selected()

    if not config:
        config = settings.configure(doc, DB, forms, title, first_run=True,
                                    selected_formats=selected_formats)
    if not config:
        return

    options = []
    try:
        formats = selected_formats or config["formats"]
        for format_name in formats:
            name = config["setups"].get(format_name)
            export_options = settings.export_options(doc, DB, format_name, name)
            options.append((format_name, export_options))
            if format_name == "PDF":
                # One view per call gives one PDF per view with an explicit name.
                export_options.Combine = True
                set_background = getattr(export_options, "SetExportInBackground", None)
                if set_background:
                    set_background(False)
        invalid_chars = set(unicode(char) for char in Path.GetInvalidFileNameChars())
        failures = []
        completed = 0
        kit_param = settings.kit_parameter(config)
        no_kit = tr(u"Без комплекта", u"No set")
        day = os.path.join(config["folder"], datetime.now().strftime("%y%m%d"))
        groups = {}
        planned = []
        for option in selected:
            kit_name = _file_stem(option.kit(kit_param), invalid_chars, no_kit)
            folder = os.path.join(day, kit_name)
            key = os.path.normcase(folder)
            if key not in groups:
                groups[key] = _create_export_folder(folder, formats)
            planned.append((option, key))
        for option, key in planned:
            targets, used = groups[key]
            stem = _file_stem(option.file_name, invalid_chars)
            base = stem
            suffix = 2
            while stem.lower() in used:
                stem = u"{} ({})".format(base, suffix)
                suffix += 1
            used.add(stem.lower())
            for format_name, export_options in options:
                try:
                    _export_view(doc, option.value, targets[format_name], stem,
                                 format_name, export_options)
                    completed += 1
                except Exception as exc:
                    failures.append([option.name, format_name, unicode(exc)])

        if failures:
            script.get_output().print_table(
                table_data=failures, title=tr(u"Ошибки экспорта", u"Export errors"),
                columns=[tr(u"Вид или лист", u"View or sheet"), tr(u"Формат", u"Format"),
                         tr(u"Причина", u"Reason")],
            )
    except Exception as exc:
        forms.alert(tr(u"Не удалось выполнить экспорт. Проверьте настройки через Shift+клик.\n{}",
                       u"Export failed. Shift+click to check the settings.\n{}").format(exc), title=title)
        return
    finally:
        for _, export_options in options:
            export_options.Dispose()

    if completed and config["open_folder"]:
        if len(groups) > 1:
            folder = day
        try:
            open_path(folder)
        except Exception as exc:
            forms.alert(tr(u"Не удалось открыть папку экспорта «{}».\n{}",
                           u"Could not open export folder “{}”.\n{}").format(folder, exc), title=title)
