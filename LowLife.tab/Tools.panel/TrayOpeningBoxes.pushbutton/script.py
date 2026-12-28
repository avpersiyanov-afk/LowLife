# -*- coding: utf-8 -*-
__title__ = u"Создать боксы\nна пересечениях"
__doc__ = (
    u"Боксы для ручной передачи координационных видов. Прямые лотки, трубы, "
    u"воздуховоды и кабельные трубы. Стены, перекрытия и кровли, в том числе "
    u"наклонные. Обновляет позиции, поэтажные планы, марки и подсветку пересечений.\n\n"
    u"Shift+клик — настройки."
)
__author__ = "Pipers"

import traceback
from lowlife.i18n import tr

from Autodesk.Revit.Exceptions import OperationCanceledException
from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()

from lowlife import opening_tasks_ui, tray_boxes, tray_boxes_settings

doc = revit.doc
TITLE = tr(u"Создать боксы на пересечениях", u"Create intersection boxes")


try:
    config_mode = bool(EXEC_PARAMS.config_mode)
except Exception:
    config_mode = False

if config_mode:
    edited = tray_boxes_settings.get_settings_interactive(doc)
    forms.alert(tr(u"Отменено, настройки не изменены.") if edited is None
                else tr(u"Настройки сохранены."), exitscript=True)

from lowlife.engineering_revit import profile_settings
settings = profile_settings(doc,'TrayOpeningBoxes',tray_boxes_settings.get_settings_silent())
settings = dict(settings, _coordination=True)
try:
    if not opening_tasks_ui.manual_action(settings):
        script.exit()
except OperationCanceledException:
    script.exit()
except Exception as exc:
    forms.alert(u"{}".format(exc), title=TITLE, exitscript=True)
tray_boxes_settings.require(settings, ["box_host_filter_param"])


if not tray_boxes.sources(doc, settings):
    forms.alert(tr(u"Выбранная связь не загружена. Проверьте настройки (Shift+клик).",
                   u"The selected link is unloaded. Check settings (Shift+click)."),
                title=TITLE, exitscript=True)

try:
    routes = opening_tasks_ui.prepare_routes(settings)
    if not routes:
        script.exit()
    placement = opening_tasks_ui.choose_placement(doc, settings)
    if not placement:
        script.exit()
    symbol, workset = placement
except OperationCanceledException:
    script.exit()
except ValueError as ex:
    forms.alert(u"{}".format(ex), title=TITLE, exitscript=True)

try:
    with forms.ProgressBar(title=TITLE + tr(u": {value} из {max_value}"), cancellable=False,
                           step=max(1, len(routes) // 100)) as bar:
        with revit.Transaction(TITLE):
            result = tray_boxes.run(doc, routes, symbol, settings,
                                    lambda i, n: bar.update_progress(i + 1, n), workset)
except Exception:
    forms.alert(tr(u"Сбой (транзакция отменена, изменения не сохранены):\n\n{}").format(
        traceback.format_exc()), title=TITLE, exitscript=True)


output = script.get_output()
output.print_md(u"## " + TITLE)
output.print_md(tr(u"Коммуникаций — {}", u"Routes — {}").format(len(routes)))
lines = [
    tr(u"Создано боксов — {}", u"Boxes created — {}").format(len(result.created)),
    tr(u"Обновлено боксов — {}", u"Boxes updated — {}").format(len(result.updated)),
]
for line in lines:
    output.print_md(u"- " + line)
if workset is not None:
    output.print_md(tr(u"- рабочий набор новых боксов: «{}»").format(workset.Name))
if result.new_types:
    output.print_md(tr(u"- созданы типоразмеры: ") + u", ".join(result.new_types))

opening_tasks_ui.report_boxes(output, result)
if result.existing:
    lines.append(tr(u"Уже есть боксы без привязки к этому проходу — {}. Оставлены без изменений.",
                    u"Boxes not linked to this passage — {}. Left unchanged.").format(len(result.existing)))
if result.failed:
    lines.append(tr(u"Ошибок: {}").format(len(result.failed)))
    output.print_md(tr(u"### Ошибки"))
    for route, crossing, error in result.failed:
        where = crossing.host_label() if crossing is not None else u""
        output.print_md(u"- {} {}: {}".format(output.linkify(route.Id), where, error))
if result.filter_errors:
    lines.append(tr(u"Не заполнен фильтр по конструкции у боксов: {}. Подробности — в окне вывода.",
                    u"Host filter was not filled for {} boxes. See the output window.").format(len(result.filter_errors)))
    output.print_md(tr(u"### Не заполнен фильтр по конструкции", u"### Host filter was not filled"))
    for inst, error in result.filter_errors:
        output.print_md(u"- {}: {}".format(output.linkify(inst.Id), error))
if result.touched or result.failed:
    lines.append(opening_tasks_ui.report_coordination(output, result))
if not (result.entries or result.existing or result.failed):
    lines.append(tr(u"В выбранной области пересечений не найдено.", u"No crossings in the selected scope."))
forms.alert(u"\n".join(lines) + tr(u"\n\nПодробности — в окне вывода."), title=TITLE,
            warn_icon=bool(result.failed or result.existing or result.filter_errors or result.warnings or result.conflicts or result.guidance))
