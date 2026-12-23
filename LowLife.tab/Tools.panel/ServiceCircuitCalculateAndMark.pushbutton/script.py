# -*- coding: utf-8 -*-
__title__ = u"Рассчитать и\nмаркировать цепи"

from lowlife.dialogs import Forms
from pyrevit import DB, revit, script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr
from lowlife.select_list import CommandSwitchWindow
from lowlife.service_circuit_settings import SETTINGS, PARAMS
from lowlife.service_circuit_calculator import calculate_document, report_table
from lowlife.service_circuit_marks import update_notes, write_parameters
from lowlife.service_circuit_runtime import panel_circuit_ids
from lowlife.service_circuit_review import print_checks, print_problems, show_preview

if EXEC_PARAMS.config_mode:
    SETTINGS.get_settings_interactive()
    script.exit()

doc = revit.doc
try:
    options = SETTINGS.get_settings_silent()
    selected = panel_circuit_ids(doc, revit.uidoc.Selection.GetElementIds())
    if not selected:
        forms.alert(tr(u"Выделите одну или несколько панелей с исходящими цепями и запустите расчёт снова.",
                       u"Select one or more panels with outgoing circuits and run the calculation again."))
        script.exit()
    review = {}
    results = calculate_document(doc, options, selected, review=review)
    if not results:
        forms.alert(tr(u"Для выбранных панелей нет цепей.", u"No circuits on the selected panels."))
        script.exit()
    output = script.get_output()
    output.print_md(tr(u"Только исходящие цепи выбранных панелей · ID {}",
                       u"Outgoing circuits of selected panels only · IDs {}").format(
                           u", ".join(str(i) for i in sorted(set(r["circuit"].source_id for r in results)))))
    print_checks(output, review["checks"])
    columns, rows, summary = report_table(results)
    allowance = sum(1 for row in results if row.get("clearance"))
    if allowance:
        summary += tr(u" · проверить переходы у шахт {} (допуск {} м)",
                      u" · review {} shaft transitions (allowance {} m)").format(
                          allowance, options["shaft_clearance"])
    output.print_md(u"### " + summary)
    print_problems(output, results)
    output.print_md(tr(u"Длины в метрах. Подводы учтены в трубе. Пределы в плане и по высоте — {} и {} м. "
                       u"Недостающие маршруты не записываются. Shift+клик открывает настройки.",
                       u"Lengths in metres. Leads count as pipe. Horizontal and vertical limits are {} and {} m. "
                       u"Unresolved routes are skipped on write. Shift+click opens settings.").format(
                           options["horizontal"], options["vertical"]))
    if any("stock_percent" in row for row in results):
        output.print_md(tr(u"Общий процент применяется один раз к полной длине с подъёмами и спусками. "
                           u"Shift+клик меняет запас и режим общих участков. Для СКС проверьте режим запаса.",
                           u"The common percentage applies once to all geometry including vertical drops. "
                           u"Shift+click to adjust the percentage and shared runs. Check the SCS allowance mode."))
    if any("factors" in row for row in results):
        output.print_md(tr(u"**СКС**. Итог, разбивка, марки и запись учитывают запас. "
                           u"Колонка «Граф» показывает длину до умножения. Запас отключается через Shift+клик.",
                           u"**SCS**. Totals, breakdowns, notes and writes include extra length. "
                           u"Graph shows the original length. Shift+click to turn extra length off."))
    if any(row.get("junction") for row in results):
        output.print_md(tr(u"**J перед парой ID** обозначает оценочный стык. Проверьте координаты перед записью. "
                           u"Чтобы исключить такие стыки, задайте допуск 0 через Shift+клик.",
                           u"**J before two IDs** marks an estimated junction. Check its coordinates before writing. "
                           u"Set the junction tolerance to 0 via Shift+click to exclude these estimates."))
    if any(row.get("shared_drop") for row in results):
        output.print_md(tr(u"**D перед ID** обозначает расчётное ребро подвода к оборудованию. "
                           u"Оценки включены в запись. Перед записью проверьте их или отключите через Shift+клик.",
                           u"**D before an ID** denotes an estimated equipment drop edge. "
                           u"Estimates are included in writes. Check them first or disable them with Shift+click."))
    output.print_table(table_data=rows, columns=columns)
    preview = tr(u"Оставить только отчёт", u"Report only")
    mark = tr(u"Обновить марки на плане", u"Update plan notes")
    write = tr(u"Записать параметры", u"Write parameters")
    both = tr(u"Записать и маркировать", u"Write and annotate")
    fields = [options[k] for k in PARAMS.values() if options.get(k)]
    message = summary + u"\n" + tr(u"Поля записи ({}) — {}", u"Output fields ({}) — {}").format(
        options["units"], u", ".join(fields) or tr(u"не заданы", u"not set"))
    route = tr(u"Маршрут на плане", u"Show route on plan")
    gap = tr(u"К разрыву", u"Go to gap")
    detour = tr(u"Проверить обход", u"Inspect detour")
    modes = {route: "route", gap: "gap", detour: "detour"}
    choice = CommandSwitchWindow.show([preview, route, gap, detour, mark, write, both], message=message)
    if choice in modes:
        show_preview(revit.uidoc, forms, results, review["points"], modes[choice])
    if choice in (mark, write, both):
        tx = DB.Transaction(doc, tr(u"Служебный расчёт цепей", u"Service circuit calculation"))
        tx.Start()
        try:
            written = write_parameters(doc, results, options) if choice in (write, both) else 0
            notes = update_notes(doc, doc.ActiveView, results) if choice in (mark, both) else 0
            if tx.Commit() != DB.TransactionStatus.Committed:
                raise RuntimeError(tr(u"Revit отменил изменения.", u"Revit rolled back the changes."))
        except Exception:
            if tx.GetStatus() == DB.TransactionStatus.Started:
                tx.RollBack()
            raise
        forms.alert(tr(u"Записано параметров {} · марок на плане {}", u"Parameters written {} · plan notes {}").format(
            written, notes))
except Exception as error:
    forms.alert(tr(u"Ошибка служебного расчёта цепей\n{}", u"Circuit calculation failed\n{}").format(error),
                exitscript=True)
