# -*- coding: utf-8 -*-
"""Проверка документации и выгрузка реестра листов."""

from lowlife.dialogs import Forms
from pyrevit import EXEC_PARAMS, revit, script
forms = Forms()

from lowlife import documentation_check as audit, documentation_check_core as core
from lowlife import documentation_registry_core as registry
from lowlife.documentation_check_results import show_results
from lowlife.documentation_check_settings import project_settings, SHEET_SCOPE_FIELDS, custom_rules, edit_rules
from lowlife.fop_catalog import split_names
from lowlife.xlsx_dialogs import XLSX_FILTER, save_xlsx_path
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.select_list import CommandSwitchWindow, SelectFromList
from lowlife.xlsx_io import read_xlsx, write_xlsx


__title__ = u"Проверка\nдокументации"
__author__ = "Pipers"
__persistentengine__ = True
TITLE = tr(u"Проверка документации", u"Documentation check")


def _export(rows):
    name = tr(u"Реестр листов", u"Sheet register")
    path = save_xlsx_path(name)
    if not path:
        return
    headers = [tr(u"Комплект", u"Sheet set"), tr(u"Имя листа", u"Sheet name")]
    write_xlsx(path, [headers] + [[row.kit, row.name] for row in rows],
               sheet_name=name, col_widths=[44, 105], literal_text=True)
    forms.alert(tr(u"Выгружено листов: {}\n{}", u"Sheets exported: {}\n{}").format(
        len(rows), path), title=TITLE)


def _report(findings, count, nodes, selected, matches, status):
    output = script.get_output()
    output.set_title(TITLE)
    output.print_md(tr(u"Проверено листов: **{}**. Замечаний: **{}**.",
                       u"Sheets checked: **{}**. Findings: **{}**.").format(count, len(findings)))
    output.print_md(tr(u"Запущенные проверки — {}", u"Selected checks — {}").format(
        u", ".join(option.title for option in selected)))
    for option in selected:
        if option.key in status:
            output.print_md(u"**{}** · {}".format(option.title, status[option.key]))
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
    path = forms.pick_file(files_filter=XLSX_FILTER)
    if not path:
        return None
    values = read_xlsx(path)
    if not any(any(row[:2]) for row in values):
        forms.alert(tr(u"В первых двух столбцах Excel нет данных.",
                       u"The first two Excel columns are empty."), title=TITLE)
        return None
    try:
        return core.read_register(
            values, split_names(settings["skip_sheet_names"]), settings["kit_filter"].strip(),
            settings.get("release_kit_prefixes"))
    except ValueError as exc:
        forms.alert(tr(u"Заполните комплект и имя листа в строке Excel {}.",
                       u"Fill in the set and sheet name in Excel row {}.").format(exc), title=TITLE)
        return None


def _choose_checks(settings, rules, profile, allowed=None):
    items = [
        forms.TemplateListItem(option, name_attr="title",
                               checked=(option.key not in registry.REGISTRY_IDS
                                        and option.key not in core.OPT_IN_CHECKS
                                        and not option.key.startswith(u"custom:")
                                        and (option.key != "schematic"
                                             or not profile.missing(settings, option.required))))
        for option in audit.check_options(rules)
        if allowed is None or option.key not in registry.REGISTRY_IDS or option.key in allowed
    ]
    for item in items:
        if item.key in registry.PENDING:
            item.description = registry.clarification(item.key)
        elif item.key in registry.MODEL_CHECKS or item.key in core.CAB_IDS:
            item.description = tr(u"Проверяется вся модель и нужные загруженные связи. Фильтр листов не применяется.",
                                  u"Checks the model and relevant loaded links. Sheet filters do not apply.")
        else:
            item.description = registry.group_name(item.key)
    chosen = SelectFromList.show(
        registry.grouped(items), multiselect=True, return_all=True, sort_groups="unsorted",
        width=920, height=740, info_panel=True,
        group_selector_title=tr(u"Список проверок", u"Check list"),
        title=tr(u"Выберите проверки", u"Choose checks"), button_name=tr(u"Запустить", u"Run"))
    return [item.item for item in items if item.state] if chosen else []


def main():
    if revit.doc is None or revit.doc.IsFamilyDocument:
        forms.alert(tr(u"Откройте проект Revit.", u"Open a Revit project."), title=TITLE)
        return
    try:
        profile = project_settings(revit.doc.Title)
    except Exception as exc:
        forms.alert(tr(u"Ошибка профиля · {}", u"Profile error · {}").format(exc), title=TITLE)
        return
    mapping = tr(u"Сопоставления", u"Family mappings")
    manage = tr(u"Пользовательские проверки", u"Custom checks")
    def open_mapping():
        from lowlife.documentation_mapping_ui import show
        show(revit.doc, profile)

    if EXEC_PARAMS.config_mode:
        general = tr(u"Основные настройки", u"General settings")
        selection = CommandSwitchWindow.show([general, mapping, manage], message=TITLE)
        if selection == general:
            profile.get_settings_interactive()
        elif selection == mapping:
            open_mapping()
        elif selection == manage:
            edit_rules(profile)
        return
    check = tr(u"Выбрать проверки", u"Choose checks")
    diagnose = tr(u"Готовность модели", u"Model readiness")
    export = tr(u"Выгрузить реестр в Excel", u"Export register to Excel")
    selection = CommandSwitchWindow.show(
        [check, diagnose, mapping, export, manage], message=profile.store.path())
    if not selection:
        return
    if selection == mapping:
        open_mapping()
        return
    if selection == manage:
        edit_rules(profile)
        return

    settings = profile.get_settings_silent()
    if selection == diagnose:
        forms.alert(audit.readiness(revit.doc, settings, audit.check_options(custom_rules(profile))), title=TITLE)
        return
    from lowlife import engineering_revit as adapter
    rules, ctx, available = adapter.check_options(revit.doc, custom_rules(profile))
    allowed = available if ctx and ctx.mode == 'approved' else None
    selected = _choose_checks(settings, rules, profile, allowed) if selection == check else []
    if selection == check and not selected:
        return
    checks = {option.key for option in selected}
    mapping_rows = None
    if checks.intersection(set(registry.SCHEMES) | {"schematic", "SCH-101", "SCH-103"}):
        from lowlife.documentation_mapping import load_rows
        mapping_rows = load_rows(revit.doc.Title)
    need_sheets = selection == export or registry.needs_sheets(checks)
    required = (SHEET_SCOPE_FIELDS if need_sheets else ()) + tuple(
        key for option in selected for key in option.required)
    if profile.missing(settings, required):
        settings = profile.get_settings_interactive()
        if settings is None:
            return
        profile.require(settings, required)

    if mapping_rows is not None:
        settings["mapping_rows"] = mapping_rows
    rows = audit.collect_sheets(revit.doc, settings) if need_sheets else []
    if need_sheets and not rows and "register" not in checks:
        forms.alert(tr(u"По фильтру комплекта листов не найдено.",
                       u"No sheets match the set filter."), title=TITLE)
        return
    register = None
    if "register" in checks:
        register = _read_register(settings)
        if register is None:
            return

    kits = sorted({row.kit for row in rows} | {kit for kit, name in (register or [])})
    if len(kits) > 1:
        items = [forms.TemplateListItem(kit, checked=True) for kit in kits]
        selected_kits = SelectFromList.show(
            items, multiselect=True, return_all=True, width=720,
            title=tr(u"Выпускаемые комплекты листов", u"Issued sheet sets"),
            button_name=tr(u"Продолжить", u"Continue"))
        included = {item.item for item in (selected_kits or []) if item.state}
        if not included:
            return
        rows = [row for row in rows if row.kit in included]
        if register is not None:
            register = [(kit, name) for kit, name in register if kit in included]
    if selection == export:
        _export(rows)
        return

    inventory = {}
    matches = []
    findings_by_check = {}
    status = {}
    from datetime import datetime
    started = datetime.now().isoformat()
    with forms.ProgressBar(title=TITLE + u" · {value}/{max_value}") as progress:
        findings, active, nodes = audit.run(
            revit.doc, rows, settings, progress.update_progress, checks, rules,
            schematic_matches=matches, findings_by_check=findings_by_check, status_by_check=status, inventory=inventory)
    if register is not None:
        findings_by_check["register"] = audit.register_findings(active, register)
        findings.extend(findings_by_check["register"])
    registered = checks.intersection(available)
    if registered and ctx.mode != 'compare' and ctx.facts.get('model') and forms.alert(
            tr(u"Сохранить результаты зарегистрированных проверок в локальный JSON для просмотра перед импортом?",
               u"Save registered results to local JSON for review before import?"), yes=True, no=True):
        from lowlife.engineering_ui import export_json
        export_json(adapter.findings_payload(ctx, registered, findings_by_check, started), 'engineering-run.json')

    def open_report():
        _report(findings, len(active), nodes, selected, matches, status)

    show_results(revit.doc, settings, selected, findings_by_check, len(active), nodes, matches, status,
                 open_report, active, inventory, register, rules)


if __name__ == "__main__":
    main()
