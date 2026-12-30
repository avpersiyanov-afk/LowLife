# -*- coding: utf-8 -*-

__title__ = u"Соединить\nпод углом"
__doc__ = (
    u"Выберите участки кабельных лотков или воздуховодов с концами на разных "
    u"отметках. Введите угол наклонного участка к горизонту от 2 до 88 градусов. "
    u"Кнопка создаст соединительные участки и штатные фасонные детали."
)

from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ObjectType
from lowlife import select_list
from lowlife.dialogs import Forms
from pyrevit import DB, revit, script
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
    if len(segments) >= 2:
        return segments
    try:
        refs = uidoc.Selection.PickObjects(
            ObjectType.Element,
            selection_filter,
            tr(u"Выберите участки кабельных лотков или воздуховодов и завершите выбор.",
               u"Select cable trays or ducts, then Finish.")
        )
    except OperationCanceledException:
        forms.alert(tr(u"Выбор отменён.", u"Selection cancelled."), title=TITLE,
                    exitscript=True)
    segments = tray_tags.resolve_tagged_selection(
        doc, [doc.GetElement(ref) for ref in refs], selection_filter.AllowElement
    )
    if len(segments) < 2:
        forms.alert(tr(u"Нужно выбрать минимум два разных участка.",
                       u"Select at least two different segments."),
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
    selected = _selected_segments()
    angle = _angle()
    pairs = tray_connection.connection_pairs(doc, selected, angle)
    if not pairs:
        raise ValueError(tr(u"Нет однозначных пар свободных концов для этого угла.",
                            u"No unambiguous pairs of free ends for this angle."))
    used = set()
    segments = []
    transaction = DB.Transaction(doc, TITLE)
    transaction.Start()
    try:
        for first, second, ports in pairs:
            segments.extend(tray_connection.create_connection(doc, first, second, angle, ports))
            used.update((first.Id, second.Id))
        status = transaction.Commit()
    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise
    if status != DB.TransactionStatus.Committed:
        raise ValueError(tr(u"Операция не завершена.", u"Operation incomplete."))
except Exception as exc:
    script.get_logger().exception("Fixed-angle connection failed")
    forms.alert(
        tr(u"Не удалось создать соединение:\n\n{}",
           u"Could not create the connection:\n\n{}").format(exc),
        title=TITLE,
        exitscript=True,
    )

forms.alert(
    tr(u"Соединений: {0}. Новых участков: {1}. Без пары: {2}.",
       u"Connections: {0}. New segments: {1}. Unmatched: {2}.").format(
           len(pairs), len(segments), len(selected) - len(used)),
    title=TITLE,
)
