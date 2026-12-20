# -*- coding: utf-8 -*-

__title__ = u"Соединить\nпод углом"
__doc__ = (
    u"Выберите два кабельных лотка или два воздуховода с концами на разных "
    u"отметках. Введите угол наклонного участка к горизонту от 2 до 88 градусов. "
    u"Кнопка создаст соединительные участки и штатные фасонные детали."
)

from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ObjectType
from lowlife import select_list
from lowlife.dialogs import Forms
from pyrevit import revit, script
forms = Forms()

from lowlife import fire_boxes, tray_connection, tray_connection_core, tray_tags
from lowlife.i18n import tr


TITLE = tr(u"Соединить под углом", u"Connect at an angle")
doc = revit.doc
uidoc = revit.uidoc


def _selected_segments():
    selection_filter = fire_boxes.RouteFilter(curves_only=True)
    selected = [doc.GetElement(item) for item in uidoc.Selection.GetElementIds()]
    segments = tray_tags.resolve_tagged_selection(doc, selected, selection_filter.AllowElement)
    if len(segments) == 2:
        return segments
    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element,
            selection_filter,
            tr(u"Выберите два кабельных лотка или два воздуховода и завершите выбор.",
               u"Select two cable trays or two ducts, then Finish.")
        )
    except OperationCanceledException:
        forms.alert(tr(u"Выбор отменён.", u"Selection cancelled."), title=TITLE,
                    exitscript=True)
    segments = tray_tags.resolve_tagged_selection(
        doc, [doc.GetElement(ref) for ref in refs], selection_filter.AllowElement
    )
    if len(segments) != 2:
        forms.alert(tr(u"Нужно выбрать ровно два разных участка.",
                       u"Select exactly two different segments."),
                    title=TITLE, exitscript=True)
    return segments


def _angle():
    raw = select_list.show_dropdown(None,
        default="45",
        prompt=tr(
            u"Угол наклонного участка к горизонту, градусы (2–88):",
            u"Angle of the sloped segment to horizontal, degrees (2–88):"
        ),
        title=TITLE,
    )
    try:
        return tray_connection_core.parse_angle(raw)
    except ValueError as exc:
        forms.alert(tr(u"Некорректный угол: {}", u"Invalid angle: {}").format(exc),
                    title=TITLE, exitscript=True)


try:
    first, second = _selected_segments()
    angle = _angle()
    with revit.Transaction(TITLE):
        segments = tray_connection.create_connection(doc, first, second, angle)
except Exception as exc:
    script.get_logger().exception("Fixed-angle connection failed")
    forms.alert(
        tr(u"Не удалось создать соединение:\n\n{}",
           u"Could not create the connection:\n\n{}").format(exc),
        title=TITLE,
        exitscript=True,
    )

forms.alert(
    tr(u"Соединение создано. Новых участков: {}.",
       u"Connection created. New segments: {}.").format(len(segments)),
    title=TITLE,
)
