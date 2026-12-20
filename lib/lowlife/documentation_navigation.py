# -*- coding: utf-8 -*-
"""Navigation from an audit snapshot. Resolve all unique IDs at click time."""

from Autodesk.Revit.DB import View, Viewport, ViewSheet, ScheduleSheetInstance
from Autodesk.Revit.UI import IExternalEventHandler

from lowlife import linked_elements
from lowlife.equipment_tags import ViewFrame
from lowlife.i18n import tr
from lowlife.opening_tasks_core import guid
from lowlife.room_finder import zoom_to_bbox
from lowlife.tray_boxes import _box_points
from lowlife.view_rotate import standard_3d_view


def resolve(doc, uid):
    if not uid:
        return None
    element = doc.GetElement(uid)
    if element is None:
        raise ValueError(tr(u"Объект больше не существует. Повторите проверку.",
                            u"Object no longer exists. Run the check again."))
    return element


def resolve_item(doc, location):
    target = resolve(doc, location.target)
    if location.linked:
        source = target.GetLinkDocument()
        if source is None:
            raise ValueError(tr(u"Связь выгружена.", u"Link is unloaded."))
        return linked_elements.Item(resolve(source, location.linked), source, target)
    if target is not None:
        return linked_elements.Item(target, doc)


def navigate(uidoc, action, location):
    doc = uidoc.Document
    if action == "view":
        uidoc.ActiveView = resolve(doc, location.view)
        return
    if action == "sheet":
        uidoc.ActiveView = resolve(doc, location.sheet)
        return
    item = resolve_item(doc, location)
    if item is None:
        uidoc.ActiveView = resolve(doc, location.sheet or location.view)
        return
    el = item.element
    if isinstance(el, View):
        uidoc.ActiveView = el
        return
    if action == "3d":
        view = standard_3d_view(doc, uidoc.ActiveView)
        if view is None:
            raise ValueError(tr(u"Нет доступного ортографического 3D-вида.",
                                u"No orthographic 3D view is available."))
    elif isinstance(el, (Viewport, ScheduleSheetInstance)):
        view = resolve(doc, location.sheet)
    elif location.view:
        view = resolve(doc, location.view)
    elif el.ViewSpecific:
        view = doc.GetElement(el.OwnerViewId)
    elif item.is_linked:
        view = uidoc.ActiveView
        if isinstance(view, ViewSheet) or not linked_elements.Visibility(doc, view, [item]).is_visible(item):
            view = standard_3d_view(doc, view)
    else:
        uidoc.ShowElements(el.Id)
        linked_elements.select_items(uidoc, [item])
        return
    if view is None:
        raise ValueError(tr(u"Не найден вид для перехода.", u"No suitable view found."))
    if uidoc.ActiveView.Id != view.Id:
        uidoc.ActiveView = view
    linked_elements.select_items(uidoc, [item])
    bbox = el.get_BoundingBox(None if item.is_linked else view)
    if bbox is None:
        bbox = el.get_BoundingBox(None)
    if bbox is not None:
        points = [item.to_host(p) for p in _box_points(bbox)]
    else:
        point = linked_elements.target_point(item, view)
        points = [point] if point is not None else []
    if not points or not zoom_to_bbox(uidoc, view, points, frame=ViewFrame(view),
                                      min_pad_ft=0.1 if isinstance(view, ViewSheet) else 3.0):
        raise ValueError(tr(u"Не удалось приблизить объект на этом виде.",
                            u"Unable to zoom to the object in this view."))
    if item.is_linked and not linked_elements.Visibility(doc, view, [item]).is_visible(item):
        raise ValueError(tr(u"Место показано. Объект связи скрыт на этом виде.",
                            u"Location shown. The linked object is hidden in this view."))


class NavigationHandler(IExternalEventHandler):
    __namespace__ = "LowLife.Documentation.Nav_" + guid().replace("-", "")

    def __init__(self, window):
        self.window = window

    def GetName(self):
        return "LowLife documentation results"

    def Execute(self, uiapp):
        window = self.window
        request = window.pending
        window.pending = None
        if not request or window.closed:
            return
        try:
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None or uidoc.Document != window.document:
                raise ValueError(tr(u"Вернитесь в модель, для которой открыто окно.",
                                    u"Return to the model this window belongs to."))
            action, location = request
            if action == "html":
                window.save_html()
                return
            if action == "report":
                window.report()
            else:
                navigate(uidoc, action, location)
            window.feedback.Text = u""
        except Exception as exc:
            window.feedback.Text = u"{}".format(exc)
