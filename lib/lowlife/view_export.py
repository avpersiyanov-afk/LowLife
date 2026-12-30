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

from lowlife import text_search, view_export_check, view_export_settings as settings
from lowlife.file_names import open_path
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.settings_core import _replace_file


class _SheetOverwriteError(Exception):
    """A checked sheet could not replace an existing file at the destination."""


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


def _create_export_folder(folder, formats, overwrite=False):
    """Reserve names across formats, counting only this batch for sheets."""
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
        if not overwrite:
            used.update(os.path.splitext(name)[0].lower() for name in os.listdir(target)
                        if name.lower().endswith("." + fmt.lower()))
    return targets, used


def _reserve_stem(name, invalid_chars, used):
    stem = _file_stem(name, invalid_chars)
    base = stem
    suffix = 2
    while stem.lower() in used:
        stem = u"{} ({})".format(base, suffix)
        suffix += 1
    used.add(stem.lower())
    return stem


def _export_view(doc, view, folder, stem, format_name, options, inspector=None, overwrite=False):
    from pyrevit import DB
    from System.Collections.Generic import List

    ids = List[DB.ElementId]()
    ids.Add(view.Id)
    # Validate the complete output before publishing any file.
    work = tempfile.mkdtemp(prefix=u".ll-", dir=folder)
    try:
        if format_name == "PDF":
            options.FileName = stem
            success = doc.Export(work, ids, options)
        else:
            # Only change the in-memory export options, never the saved setup.
            options.MergedViews = True
            success = doc.Export(work, stem, ids, options)
        if not success:
            raise IOError(tr(u"Revit не создал файл.", u"Revit did not create an output file."))
        checked = view_export_check.check_staged(work, stem, format_name, inspector)
        name = checked.filename
        destination = os.path.join(folder, name)
        exists = os.path.lexists(destination)
        if exists and (
                not overwrite or os.path.islink(destination) or not os.path.isfile(destination)):
            raise IOError(tr(u"Имя уже занято: {}", u"Output already exists: {}").format(name))
        source = os.path.join(work, name)
        if exists:
            try:
                _replace_file(source, destination)
            except Exception as exc:
                raise _SheetOverwriteError(destination, unicode(exc))
        else:
            os.rename(source, destination)
        return checked
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _report_exports(day, batches, output):
    """Report each requested artifact and pair, independently of older exports."""
    rows = []
    completed = verified = warnings = unchecked = errors = incomplete_pairs = 0
    for option_name, stem, targets, results in batches:
        present = set()
        for fmt, checked, error in results:
            relative = os.path.relpath(os.path.join(targets[fmt], stem + u"." + fmt.lower()), day)
            if checked is not None:
                try:
                    relative = os.path.relpath(checked.final_path(targets[fmt]), day)
                except (IOError, OSError) as exc:
                    error = unicode(exc)
            if error is not None:
                errors += 1
                status = tr(u"Ошибка", u"Error")
                detail = error
            else:
                present.add(fmt)
                completed += 1
                if checked.unchecked:
                    unchecked += 1
                elif checked.warnings:
                    warnings += 1
                else:
                    verified += 1
                status = (tr(u"Не полностью проверен", u"Partially checked") if checked.unchecked
                          else tr(u"Предупреждение", u"Warning") if checked.warnings
                          else tr(u"Проверен", u"Checked"))
                detail = u" ".join([checked.details] + checked.warnings)
            rows.append([option_name, fmt, relative, status, detail])
        if set(targets) == {"DWG", "PDF"}:
            missing = sorted(set(targets) - present)
            if missing:
                incomplete_pairs += 1
            status = (tr(u"Неполная пара", u"Incomplete pair") if missing
                      else tr(u"Пара комплектна", u"Pair complete"))
            detail = (tr(u"Не подтверждены файлы текущего экспорта: {}.",
                         u"Current export files not confirmed: {}.").format(u", ".join(missing))
                      if missing else tr(u"Оба файла текущего экспорта присутствуют; см. статусы проверки.",
                                         u"Both current export files exist; see verification statuses."))
            rows.append([option_name, "PDF/DWG", stem, status, detail])
    output.print_table(
        table_data=rows, title=tr(u"Постпроверка экспорта", u"Export verification"),
        columns=[tr(u"Вид или лист", u"View or sheet"), tr(u"Формат", u"Format"),
                 tr(u"Файл", u"File"), tr(u"Статус проверки", u"Verification status"),
                 tr(u"Результат", u"Result")])
    output.print_md(tr(
        u"Файлов опубликовано и подтверждено наличие: {} из {}. Без замечаний: {}; "
        u"предупреждения: {}; неполная проверка: {}; ошибки: {}; неполные пары: {}.",
        u"Files published and confirmed present: {} of {}. Checked: {}; "
        u"warnings: {}; partially checked: {}; errors: {}; incomplete pairs: {}.")
        .format(completed, sum(len(results) for _, _, _, results in batches),
                verified, warnings, unchecked, errors, incomplete_pairs))
    return completed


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
        sheets = isinstance(active.value, DB.ViewSheet)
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
        batches = []
        failed_overwrites = []
        inspector = view_export_check.DwgInspector() if "DWG" in formats else None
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
                groups[key] = _create_export_folder(folder, formats, overwrite=sheets)
            planned.append((option, key))
        for option, key in planned:
            targets, used = groups[key]
            stem = _reserve_stem(option.file_name, invalid_chars, used)
            results = []
            for format_name, export_options in options:
                try:
                    checked = _export_view(doc, option.value, targets[format_name], stem,
                                           format_name, export_options, inspector=inspector,
                                           overwrite=sheets)
                    results.append((format_name, checked, None))
                except _SheetOverwriteError as exc:
                    path, reason = exc.args
                    failed_overwrites.append(os.path.relpath(path, day))
                    results.append((format_name, None, reason))
                except Exception as exc:
                    results.append((format_name, None, unicode(exc)))
            batches.append((option.name, stem, targets, results))

        completed = _report_exports(day, batches, script.get_output())
    except Exception as exc:
        forms.alert(tr(u"Не удалось выполнить экспорт. Проверьте настройки через Shift+клик.\n{}",
                       u"Export failed. Shift+click to check the settings.\n{}").format(exc), title=title)
        return
    finally:
        for _, export_options in options:
            export_options.Dispose()

    if failed_overwrites:
        forms.alert(
            tr(u"Файлы листов не перезаписаны", u"Sheet files were not overwritten"),
            title=title, sub_msg=u"\n".join(failed_overwrites),
            footer=tr(u"Файлы заблокированы или недоступны для записи. "
                      u"Закройте их, проверьте права на запись и повторите экспорт.",
                      u"The files are locked or cannot be written to. "
                      u"Close them, check write permissions and export again."))

    if completed and config["open_folder"]:
        if len(groups) > 1:
            folder = day
        try:
            open_path(folder)
        except Exception as exc:
            forms.alert(tr(u"Не удалось открыть папку экспорта «{}».\n{}",
                           u"Could not open export folder “{}”.\n{}").format(folder, exc), title=title)


def export_task_dwgs(doc, plans, package):
    """Stage a complete set. Never replace an earlier DWG or publish a partial set."""
    from System.IO import Path
    from pyrevit import DB
    invalid=set(unicode(c) for c in Path.GetInvalidFileNameChars())
    work=tempfile.mkdtemp(prefix=u'.ll-dwg-',dir=os.path.dirname(package))
    try:
        targets,used=_create_export_folder(work,['DWG'])
        options=settings.export_options(doc,DB,'DWG',None)
        try:
            inspector=view_export_check.DwgInspector()
            for plan in plans:
                stem=_reserve_stem(plan.Name,invalid,used)
                _export_view(doc,plan,targets['DWG'],stem,'DWG',options,inspector)
        finally:
            options.Dispose()
        os.rename(targets['DWG'],package)
    finally:
        shutil.rmtree(work,ignore_errors=True)
