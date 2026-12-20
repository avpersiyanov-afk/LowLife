# -*- coding: utf-8 -*-
"""Build a local cable-tray bypass around communication in linked models."""

from lowlife.element_ids import id_value
try:
    unicode
except NameError:
    unicode = str

import re

from Autodesk.Revit import DB
from Autodesk.Revit.DB.Electrical import CableTray, CableTrayType
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List
from lowlife import select_list
from lowlife.dialogs import Forms
from pyrevit import script
forms = Forms()

from lowlife import fire_boxes, slab_marks, tray_boxes, tray_connection_core
from lowlife import opening_tasks_mep, tray_boxes_core
from lowlife import tray_bypass_core as core
from lowlife.i18n import tr

FT_TO_MM = 304.8
CLEARANCE_MM = 50.0
_EXCLUDED_LINK_TOKENS = (u"\u0410\u0420", u"\u041a\u0420", u"AR", u"KR")
_COMMUNICATION_CATEGORIES = (
    "OST_DuctCurves", "OST_DuctFitting", "OST_DuctAccessory", "OST_FlexDuctCurves",
    "OST_PipeCurves", "OST_PipeFitting", "OST_PipeAccessory", "OST_FlexPipeCurves",
    "OST_CableTray", "OST_CableTrayFitting", "OST_Conduit", "OST_ConduitFitting",
    "OST_MechanicalEquipment", "OST_PlumbingFixtures", "OST_ElectricalEquipment",
    "OST_Walls", "OST_Columns", "OST_StructuralColumns", "OST_StructuralFraming",
)


def _title(document):
    try:
        return unicode(document.Title or u"")
    except Exception:
        return u""


_id_int = id_value


def is_architecture_or_structure_model(title):
    tokens = set(re.findall(u"[A-Z\u0410-\u042f\u04010-9]+", (title or u"").upper()))
    return bool(tokens.intersection(_EXCLUDED_LINK_TOKENS))


def linked_sources(doc):
    result = []
    for key, (source_doc, transform) in sorted(slab_marks.model_sources(doc).items()):
        if key != -1 and not is_architecture_or_structure_model(_title(source_doc)):
            result.append((key, source_doc, transform))
    return result


def _communication_filter():
    categories = [getattr(DB.BuiltInCategory, name, None)
                  for name in _COMMUNICATION_CATEGORIES]
    categories = [category for category in categories if category is not None]
    return DB.ElementMulticategoryFilter(List[DB.BuiltInCategory](categories))


def _candidates(source_doc, transform, bbox):
    inverse = transform.Inverse
    points = [inverse.OfPoint(point) for point in tray_boxes._box_points(bbox)]
    outline = tray_boxes._outline(points)
    return list(DB.FilteredElementCollector(source_doc)
                .WherePasses(_communication_filter())
                .WhereElementIsNotElementType()
                .WherePasses(DB.BoundingBoxIntersectsFilter(outline)))


def _projection(point, origin, direction):
    return point.Subtract(origin).DotProduct(direction)


def _side_vector(tray):
    direction = tray.Location.Curve.Direction
    side = DB.XYZ(-direction.Y, direction.X, 0.0)
    return side.Normalize() if side.GetLength() > 1e-9 else DB.XYZ.BasisX


def _crossing(tray, element, transform, options, curve_options):
    curve = tray.Location.Curve
    origin = curve.GetEndPoint(0)
    direction = curve.Direction
    side = _side_vector(tray)
    other = getattr(element.Location, "Curve", None)
    if isinstance(other, DB.Line) and opening_tasks_mep.supported(element):
        route = opening_tasks_mep.Route(element)
        tangent = fire_boxes.coords(transform.OfVector(other.Direction))
        section = fire_boxes.coords(transform.OfVector(DB.XYZ(*route.section_x)))
        axes = (direction, side, DB.XYZ.BasisZ)
        spans = tray_boxes_core._oblique_spans(
            tangent, section, tangent, [fire_boxes.coords(v) for v in axes],
            0.0, route.Width, route.Height, route.round_section)
        ends = [transform.OfPoint(other.GetEndPoint(i)) for i in (0, 1)]
        a, b = [tuple(_projection(p, origin, v) for v in axes) for p in ends]
        return core.route_crossing(a, b, spans, curve.Length, tray.Width,
                                   tray.Height, origin.Z)
    local_curve = curve.CreateTransformed(transform.Inverse)
    spans = []
    for solid in tray_boxes._solids(element, options):
        try:
            hit = solid.IntersectWithCurve(local_curve, curve_options)
        except Exception:
            continue
        try:
            for index in range(hit.SegmentCount):
                segment = hit.GetCurveSegment(index)
                try:
                    first = transform.OfPoint(segment.GetEndPoint(0))
                    second = transform.OfPoint(segment.GetEndPoint(1))
                    spans.append((_projection(first, origin, direction),
                                  _projection(second, origin, direction)))
                finally:
                    segment.Dispose()
        finally:
            hit.Dispose()
    if not spans:
        return None
    bbox = element.get_BoundingBox(None)
    if bbox is None:
        return None
    world_points = [transform.OfPoint(point)
                    for point in tray_boxes._box_points(bbox)]
    side_values = [_projection(point, origin, side) for point in world_points]
    vertical_values = [point.Z for point in world_points]
    return {
        "start": min(min(span) for span in spans),
        "end": max(max(span) for span in spans),
        "mode": ("side" if max(vertical_values) - min(vertical_values) >
                 max(side_values) - min(side_values) else "vertical"),
        "perp_min": min(side_values),
        "perp_max": max(side_values),
        "vertical_min": min(vertical_values),
        "vertical_max": max(vertical_values),
    }


def find_linked_crossings(doc, tray):
    bbox = tray.get_BoundingBox(None)
    if bbox is None:
        return []
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    curve_options = DB.SolidCurveIntersectionOptions()
    result = []
    try:
        for _key, source_doc, transform in linked_sources(doc):
            for element in _candidates(source_doc, transform, bbox):
                item = _crossing(tray, element, transform, options, curve_options)
                if item is not None:
                    result.append(item)
    finally:
        curve_options.Dispose()
    return result


def _pick_tray(uidoc):
    selected = [uidoc.Document.GetElement(element_id)
                for element_id in uidoc.Selection.GetElementIds()]
    selected = [element for element in selected if isinstance(element, CableTray)]
    if len(selected) == 1:
        return selected[0]
    try:
        reference = uidoc.Selection.PickObject(
            ObjectType.Element, fire_boxes.RouteFilter(cable_trays_only=True),
            tr(u"\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u043b\u043e\u0442\u043e\u043a \u0434\u043b\u044f \u043e\u0431\u0445\u043e\u0434\u0430",
               u"Select the cable tray to bypass"))
    except OperationCanceledException:
        return None
    return uidoc.Document.GetElement(reference)


def _ask_bypass_sides(crossings):
    vertical_side = None
    horizontal_side = None
    if any(item.get("mode") == "vertical" for item in crossings):
        above = forms.alert(
            tr(u"\u041e\u0431\u043e\u0439\u0442\u0438 \u0433\u043e\u0440\u0438\u0437\u043e\u043d\u0442\u0430\u043b\u044c\u043d\u044b\u0435 \u0441\u0435\u0442\u0438 \u0441\u0432\u0435\u0440\u0445\u0443?\n\n\u0414\u0430 \u2014 \u0441\u0432\u0435\u0440\u0445\u0443, \u041d\u0435\u0442 \u2014 \u0441\u043d\u0438\u0437\u0443.",
               u"Bypass horizontal services above?\n\nYes for above, No for below."),
            yes=True, no=True)
        vertical_side = 1 if above else -1
    if any(item.get("mode") != "vertical" for item in crossings):
        left = forms.alert(
            tr(u"\u041e\u0431\u0445\u043e\u0434\u0438\u0442\u044c \u0441\u043b\u0435\u0432\u0430 \u0438\u043b\u0438 \u0441\u043f\u0440\u0430\u0432\u0430 \u043e\u0442 \u043f\u0435\u0440\u0435\u0441\u0435\u0447\u0435\u043d\u0438\u044f?\n\n"
               u"\u0414\u0430 \u2014 \u0441\u043b\u0435\u0432\u0430, \u041d\u0435\u0442 \u2014 \u0441\u043f\u0440\u0430\u0432\u0430, \u0435\u0441\u043b\u0438 \u0441\u043c\u043e\u0442\u0440\u0435\u0442\u044c \u043e\u0442 \u043d\u0430\u0447\u0430\u043b\u0430 \u043b\u043e\u0442\u043a\u0430 \u043a \u0435\u0433\u043e \u043a\u043e\u043d\u0446\u0443.",
               u"Should the tray bypass go to the left of the crossing?\n\n"
               u"Yes means left, No means right, looking from the tray start to its end."),
            yes=True, no=True)
        horizontal_side = 1 if left else -1
    return vertical_side, horizontal_side

def _ask_connection_angle():
    raw = select_list.show_dropdown(None,
        default="45",
        prompt=tr(
            u"\u0423\u0433\u043e\u043b \u043e\u0442\u0432\u043e\u0434\u043e\u0432 \u043a \u043e\u0441\u0438 \u043b\u043e\u0442\u043a\u0430, \u0433\u0440\u0430\u0434\u0443\u0441\u044b (2\u201388)",
            u"Bend angle relative to the tray axis, degrees (2\u201388)"
        ),
        title=tr(u"\u0421\u043e\u0435\u0434\u0438\u043d\u0435\u043d\u0438\u0435 \u043b\u043e\u0442\u043a\u043e\u0432",
                  u"Connect trays")
    )
    if raw is None:
        return None
    try:
        return tray_connection_core.parse_angle(raw)
    except ValueError as exc:
        forms.alert(tr(u"\u041d\u0435\u0432\u0435\u0440\u043d\u044b\u0439 \u0443\u0433\u043e\u043b: {}",
                       u"Invalid angle: {}").format(exc), exitscript=True)


def _create_segments(doc, tray, points):
    tray_type = doc.GetElement(tray.GetTypeId())
    if not isinstance(tray_type, CableTrayType):
        raise ValueError(tr(u"\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0441\u0432\u043e\u0439\u0441\u0442\u0432\u043e \u043a\u0430\u0431\u0435\u043b\u044c\u043d\u043e\u0433\u043e \u043b\u043e\u0442\u043a\u0430.",
                            u"Select a cable tray."))
    width, height = fire_boxes.dimensions(tray)
    result = []
    for first, second in zip(points[:-1], points[1:]):
        segment = fire_boxes.create_curve(
            doc, tray_type, None, fire_boxes.reference_level_id(tray),
            DB.XYZ(*first), DB.XYZ(*second),
            width, height)
        fire_boxes.assign_workset(segment, getattr(tray, "WorksetId", None))
        result.append(segment)
    doc.Regenerate()
    return result


def _replace_route(doc, tray, points):
    """Keep the original start and reconnect the far end in one transaction."""
    end = DB.XYZ(*points[-1])
    port = fire_boxes.nearest_connector(tray, end)
    start_port = fire_boxes.nearest_connector(tray, DB.XYZ(*points[0]))
    start_refs, refs = [
        [ref for ref in connector.AllRefs if ref.Owner.Id != tray.Id
         and ref.ConnectorType == DB.ConnectorType.End and connector.IsConnectedTo(ref)]
        for connector in (start_port, port)]
    for ref in refs:
        port.DisconnectFrom(ref)
    tray.Location.Curve = DB.Line.CreateBound(DB.XYZ(*points[0]), DB.XYZ(*points[1]))
    created = [tray] + _create_segments(doc, tray, points[1:])
    fittings = []
    for first, second, point in zip(created, created[1:], points[1:-1]):
        fitting = fire_boxes.join(doc, [first, second], DB.XYZ(*point))
        doc.Regenerate()
        connected = fire_boxes.connected_curves(fitting) if fitting is not None else {}
        if not all(_id_int(el.Id) in connected for el in (first, second)):
            raise ValueError(tr(u"\u041d\u0435 \u0432\u0441\u0435 \u043e\u0442\u0432\u043e\u0434\u044b \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u044b.", u"Some bends are disconnected."))
        fittings.append(fitting)
    last = fire_boxes.nearest_connector(created[-1], end)
    for ref in refs:
        last.ConnectTo(ref)
    doc.Regenerate()
    first = fire_boxes.nearest_connector(tray, DB.XYZ(*points[0]))
    if (any(not first.IsConnectedTo(ref) for ref in start_refs) or
            any(not last.IsConnectedTo(ref) for ref in refs)):
        raise ValueError(tr(u"\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u043a\u043e\u043d\u0435\u0446 \u043b\u043e\u0442\u043a\u0430.", u"Could not reconnect the tray end."))

    from lowlife.documentation_registry import _clashes
    links = [(doc.GetElement(DB.ElementId(key)), source, transform.Inverse)
             for key, source, transform in linked_sources(doc)]
    cache, notes = {}, set()
    categories = _communication_filter()
    for element in created + fittings:
        clash = next(_clashes(element, links, cache, notes, category_filter=categories), None)
        if clash:
            raise ValueError(tr(u"\u041e\u0431\u0445\u043e\u0434 \u043f\u0435\u0440\u0435\u0441\u0435\u043a\u0430\u0435\u0442 {}. \u0418\u0437\u043c\u0435\u043d\u0438\u0442\u0435 \u0441\u0442\u043e\u0440\u043e\u043d\u0443 \u0438\u043b\u0438 \u0443\u0433\u043e\u043b.",
                                u"Bypass intersects {}. Change the side or angle.").format(clash))
        if notes:
            raise ValueError(next(iter(notes)))
    return created


def run_tray_bypass(doc, uidoc):
    tray = _pick_tray(uidoc)
    if tray is None:
        return
    if not isinstance(getattr(tray.Location, "Curve", None), DB.Line):
        forms.alert(tr(u"\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u043f\u0440\u044f\u043c\u043e\u0439 \u043a\u0430\u0431\u0435\u043b\u044c\u043d\u044b\u0439 \u043b\u043e\u0442\u043e\u043a.",
                       u"Only a straight cable tray can be bypassed"), exitscript=True)
        return
    if abs(tray.Location.Curve.Direction.Z) > 1e-6:
        forms.alert(tr(u"\u0412\u044b\u0431\u0435\u0440\u0438\u0442\u0435 \u0433\u043e\u0440\u0438\u0437\u043e\u043d\u0442\u0430\u043b\u044c\u043d\u044b\u0439 \u043b\u043e\u0442\u043e\u043a.",
                       u"Select a horizontal cable tray."))
        return
    crossings = find_linked_crossings(doc, tray)
    if not crossings:
        forms.alert(tr(u"\u0412 \u0441\u0432\u044f\u0437\u0430\u043d\u043d\u044b\u0445 \u043c\u043e\u0434\u0435\u043b\u044f\u0445 \u0438\u043d\u0436\u0435\u043d\u0435\u0440\u043d\u044b\u0435 \u043a\u043e\u043c\u043c\u0443\u043d\u0438\u043a\u0430\u0446\u0438\u0438 \u043d\u0435 \u043f\u0435\u0440\u0435\u0441\u0435\u043a\u0430\u044e\u0442 \u043b\u043e\u0442\u043e\u043a.",
                       u"No linked engineering communication crosses the tray."),
                    exitscript=True)
        return
    vertical_side, horizontal_side = _ask_bypass_sides(crossings)
    curve = tray.Location.Curve
    start, end = curve.GetEndPoint(0), curve.GetEndPoint(1)
    side = _side_vector(tray)
    angle = _ask_connection_angle()
    if angle is None:
        return
    route = core.plan_bypass(
        fire_boxes.coords(start), fire_boxes.coords(end),
        fire_boxes.coords(side), crossings, tray.Width / 2.0,
        CLEARANCE_MM / FT_TO_MM, tray_half_height=tray.Height / 2.0,
        vertical_side=vertical_side,
        horizontal_side=horizontal_side, angle_deg=angle,
        tolerance=doc.Application.ShortCurveTolerance)
    transaction = DB.Transaction(doc, tr(u"\u041e\u0431\u0445\u043e\u0434 \u043a\u043e\u043c\u043c\u0443\u043d\u0438\u043a\u0430\u0446\u0438\u0438 \u043b\u043e\u0442\u043a\u043e\u043c",
                                         u"Bypass cable tray communication"))
    transaction.Start()
    try:
        created = _replace_route(doc, tray, route)
        if transaction.Commit() != DB.TransactionStatus.Committed:
            raise ValueError(tr(u"Revit \u043d\u0435 \u043f\u0440\u0438\u043c\u0435\u043d\u0438\u043b \u043e\u0431\u0445\u043e\u0434.",
                                u"Revit rolled back the bypass."))
    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise
    uidoc.Selection.SetElementIds(List[DB.ElementId]([element.Id for element in created]))
    forms.alert(tr(u"\u041e\u0431\u0445\u043e\u0434 \u043f\u043e\u0441\u0442\u0440\u043e\u0435\u043d. \u0421\u0435\u0433\u043c\u0435\u043d\u0442\u043e\u0432 \u043b\u043e\u0442\u043a\u0430: {}.",
                   u"Bypass created. Tray segments: {}.").format(len(created)))


def run(doc, uidoc):
    try:
        run_tray_bypass(doc, uidoc)
    except OperationCanceledException:
        return
    except Exception as exc:
        script.get_logger().exception("Tray bypass failed")
        forms.alert(tr(u"\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043f\u043e\u0441\u0442\u0440\u043e\u0438\u0442\u044c \u043e\u0431\u0445\u043e\u0434 \u043b\u043e\u0442\u043a\u0430:\n{}",
                       u"Could not create the tray bypass:\n{}").format(exc))

