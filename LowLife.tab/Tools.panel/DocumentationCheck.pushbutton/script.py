# -*- coding: utf-8 -*-
"""Проверка документации и выгрузка реестра листов."""

from pyrevit import EXEC_PARAMS, forms, revit, script

from lowlife import documentation_check as audit, documentation_check_core as core
from lowlife.documentation_check_settings import SETTINGS, SHEET_SCOPE_FIELDS, custom_rules, edit_rules
from lowlife.fop_catalog import split_names
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.select_list import CommandSwitchWindow, SelectFromList
from lowlife.xlsx_io import read_xlsx, write_xlsx


__title__ = u"Проверка\nдокументации"
__author__ = "Pipers"
TITLE = tr(u"Проверка документации", u"Documentation check")


def _export(rows):
    name = tr(u"Реестр листов", u"Sheet register")
    path = forms.save_file(file_ext="xlsx", default_name=name)
    if not path:
        return
    headers = [tr(u"Комплект", u"Sheet set"), tr(u"Имя листа", u"Sheet name")]
    write_xlsx(path, [headers] + [[row.kit, row.name] for row in rows],
               sheet_name=name, col_widths=[44, 105], literal_text=True)
    forms.alert(tr(u"Выгружено листов: {}\n{}", u"Sheets exported: {}\n{}").format(
        len(rows), path), title=TITLE)


def _export_findings(findings):
    name = tr(u"Замечания", u"Findings")
    path = forms.save_file(file_ext="xlsx", default_name=name)
    if not path:
        return
    headers = [tr(u"ID проверки", u"Check ID"), tr(u"Комплект", u"Sheet set"),
               tr(u"Номер", u"Number"), tr(u"Проверка", u"Check"),
               tr(u"ID листа", u"Sheet ID"), tr(u"ID элемента", u"Element ID"),
               tr(u"Описание", u"Details")]
    write_xlsx(path, [headers] + [core.finding_export_row(f) for f in findings],
               sheet_name=name, col_widths=[30, 30, 10, 52, 22, 22, 105], literal_text=True)


def _report(findings, count, nodes, selected, matches):
    output = script.get_output()
    output.set_title(TITLE)
    output.print_md(tr(u"Проверено листов: **{}**. Замечаний: **{}**.",
                       u"Sheets checked: **{}**. Findings: **{}**.").format(count, len(findings)))
    output.print_md(tr(u"Запущенные проверки — {}", u"Selected checks — {}").format(
        u", ".join(option.title for option in selected)))
    if any(option.key == "schematic" for option in selected):
        output.print_md(tr(u"Проверено узлов схемы: **{}**. Совпадение найдено для **{}**.",
                           u"Schematic nodes checked: **{}**. Matches found for **{}**.").format(
                               nodes, len(matches)))
        if not nodes:
            output.print_md(tr(u"На проверенных листах нет подходящих узлов схемы.",
                               u"No matching schematic nodes were found on the checked sheets."))
    if findings:
        output.print_table([
            [f.kit.replace(u"|", u"/"), f.number, f.rule.replace(u"|", u"/"),
             output.linkify(f.sheet.Id, safe_name(f.sheet).replace(u"|", u"/")) if f.sheet else u"",
             output.linkify(f.target.Id) if f.target else u"", f.detail.replace(u"|", u"/")]
            for f in findings
        ], columns=[tr(u"Комплект", u"Sheet set"), tr(u"Номер", u"Number"),
                    tr(u"Проверка", u"Check"), tr(u"Лист", u"Sheet"),
                    tr(u"Элемент", u"Element"), tr(u"Описание", u"Details")])
    if matches:
        output.print_md(tr(u"## Совпадения устройств по комплекту и параметру",
                           u"## Device matches by set and parameter"))
        output.print_table([
            [match.kit.replace(u"|", u"/"), match.value.replace(u"|", u"/"),
             output.linkify(match.sheet.Id, safe_name(match.sheet).replace(u"|", u"/")),
             safe_name(match.view).replace(u"|", u"/"), output.linkify(match.node.Id),
             u", ".join(output.linkify(device.Id) for device in match.devices)]
            for match in matches
        ], columns=[tr(u"Комплект", u"Sheet set"), tr(u"Значение параметра", u"Parameter value"),
                    tr(u"Лист", u"Sheet"), tr(u"Вид схемы", u"Schematic view"),
                    tr(u"Узел схемы", u"Schematic node"), tr(u"Устройства модели", u"Model devices")])


def _read_register(settings):
    path = forms.pick_file(file_ext="xlsx")
    if not path:
        return None
    values = read_xlsx(path)
    if not any(any(row[:2]) for row in values):
        forms.alert(tr(u"В первых двух столбцах Excel нет данных.",
                       u"The first two Excel columns are empty."), title=TITLE)
        return None
    try:
        return core.read_register(
            values, split_names(settings["skip_sheet_names"]), settings["kit_filter"].strip())
    except ValueError as exc:
        forms.alert(tr(u"Заполните комплект и имя листа в строке Excel {}.",
                       u"Fill in the set and sheet name in Excel row {}.").format(exc), title=TITLE)
        return None


def _choose_checks(settings, rules):
    items = [
        forms.TemplateListItem(option, name_attr="title",
                               checked=(option.key != "register" and not option.key.startswith(u"custom:")
                                        and (option.key != "schematic"
                                             or not SETTINGS.missing(settings, option.required))))
        for option in audit.check_options(rules)
    ]
    return SelectFromList.show(items, multiselect=True,
                               title=tr(u"Выберите проверки", u"Choose checks"),
                               button_name=tr(u"Запустить", u"Run"))


def main():
    if revit.doc is None or revit.doc.IsFamilyDocument:
        forms.alert(tr(u"Откройте проект Revit.", u"Open a Revit project."), title=TITLE)
        return
    manage = tr(u"Пользовательские проверки", u"Custom checks")
    ar_settings = tr(u"Папка и категории снимков АР", u"AR snapshot folder and categories")
    if EXEC_PARAMS.config_mode:
        general = tr(u"Основные настройки", u"General settings")
        selection = CommandSwitchWindow.show([general, manage, ar_settings], message=TITLE)
        if selection == ar_settings:
            from lowlife import ar_levels
            ar_levels.configure()
        elif selection == general:
            SETTINGS.get_settings_interactive()
        elif selection == manage:
            edit_rules()
        return
    check = tr(u"Выбрать проверки", u"Choose checks")
    export = tr(u"Выгрузить реестр в Excel", u"Export register to Excel")
    capture = tr(u"Снимок уровней АР", u"AR level snapshot")
    compare = tr(u"Проверить изменения АР", u"Check AR changes")
    selection = CommandSwitchWindow.show(
        [check, capture, compare, export, manage], message=tr(u"Выберите действие", u"Choose an action"))
    if not selection:
        return
    if selection in (capture, compare):
        from lowlife import ar_levels
        try:
            ar_levels.run(revit.doc, revit.uidoc, selection == compare)
        except Exception as exc:
            script.get_logger().error("AR snapshot failed", exc_info=True)
            forms.alert(tr(u"Не удалось обработать снимок АР.\n{}", u"Unable to process AR snapshot.\n{}").format(exc), title=TITLE)
        return
    if selection == manage:
        edit_rules()
        return

    settings = SETTINGS.get_settings_silent()
    rules = custom_rules() if selection == check else []
    selected = _choose_checks(settings, rules) if selection == check else []
    if selection == check and not selected:
        return
    required = SHEET_SCOPE_FIELDS + tuple(key for option in selected for key in option.required)
    if SETTINGS.missing(settings, required):
        settings = SETTINGS.get_settings_interactive()
        if settings is None:
            return
        SETTINGS.require(settings, required)

    checks = {option.key for option in selected}
    rows = audit.collect_sheets(revit.doc, settings)
    if not rows and "register" not in checks:
        forms.alert(tr(u"По фильтру комплекта листов не найдено.",
                       u"No sheets match the set filter."), title=TITLE)
        return
    if selection == export:
        _export(rows)
        return

    register = None
    if "register" in checks:
        register = _read_register(settings)
        if register is None:
            return

    matches = []
    with forms.ProgressBar(title=TITLE + u" · {value}/{max_value}") as progress:
        findings, active, nodes = audit.run(
            revit.doc, rows, settings, progress.update_progress, checks, rules,
            schematic_matches=matches)
    if register is not None:
        findings.extend(audit.register_findings(active, register))
    _report(findings, len(active), nodes, selected, matches)
    if findings and forms.alert(tr(u"Выгрузить замечания в Excel?", u"Export findings to Excel?"),
                                yes=True, no=True, title=TITLE):
        try:
            _export_findings(findings)
        except Exception as exc:
            forms.alert(tr(u"Не удалось выгрузить замечания.\n{}",
                           u"Could not export findings.\n{}").format(exc), title=TITLE)


if __name__ == "__main__":
    main()
