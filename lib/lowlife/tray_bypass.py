# -*- coding: utf-8 -*-
"""Build a local cable-tray bypass around communication in linked models."""

import logging
import math

from lowlife.element_ids import id_value
try:
    unicode
except NameError:
    unicode = str

from Autodesk.Revit import DB
from Autodesk.Revit.DB.Electrical import CableTray, CableTrayType
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import (
    CorruptModelException, InternalException, ModificationForbiddenException,
    ModificationOutsideTransactionException, OperationCanceledException, RegenerationFailedException,
)
from System.Collections.Generic import List
from lowlife.dialogs import Forms
forms = Forms()

from lowlife import fire_boxes, slab_marks, tray_boxes
from lowlife import opening_tasks_mep, tray_boxes_core
from lowlife.tray_boxes_core import is_architecture_or_structure_model, MEP_LAYERS_AND_FABRICATION
from lowlife import tray_bypass_core as core
from lowlife.i18n import tr
from lowlife.opening_tasks_core import guid

# MCP has no pyRevit command scope. Logging a rejected probe must allow retry.
_LOGGER = logging.getLogger(__name__)
_FATAL_ERRORS = (OperationCanceledException, RegenerationFailedException, CorruptModelException,
                 InternalException, ModificationForbiddenException, ModificationOutsideTransactionException)
FT_TO_MM = 304.8
CLEARANCE_MM = 50.0
_CONTACT_MM = 1.0
_COMMUNICATION_CATEGORIES = (
    "OST_DuctCurves", "OST_DuctFitting", "OST_DuctAccessory", "OST_FlexDuctCurves",
    "OST_PipeCurves", "OST_PipeFitting", "OST_PipeAccessory", "OST_FlexPipeCurves",
    "OST_CableTray", "OST_CableTrayFitting", "OST_Conduit", "OST_ConduitFitting",
    "OST_MechanicalEquipment", "OST_PlumbingFixtures", "OST_ElectricalEquipment",
    "OST_Walls", "OST_Columns", "OST_StructuralColumns", "OST_StructuralFraming",
)
_VALIDATION_CATEGORIES = _COMMUNICATION_CATEGORIES + MEP_LAYERS_AND_FABRICATION + (
    "OST_Floors", "OST_Roofs", "OST_Ceilings", "OST_StructuralFoundation", "OST_StructuralStiffener",
    "OST_Stairs", "OST_StairsRuns", "OST_StairsLandings", "OST_Ramps",
    "OST_CurtainWallPanels", "OST_CurtainWallMullions", "OST_Doors", "OST_Windows",
    "OST_DuctTerminal", "OST_Sprinklers", "OST_SpecialityEquipment",
    "OST_FabricationHangers", "OST_PlumbingEquipment", "OST_MechanicalControlDevices",
    "OST_MedicalEquipment", "OST_FoodServiceEquipment",
    "OST_ElectricalFixtures", "OST_LightingFixtures", "OST_LightingDevices",
    "OST_FireAlarmDevices", "OST_SecurityDevices", "OST_CommunicationDevices",
    "OST_DataDevices", "OST_NurseCallDevices", "OST_TelephoneDevices",
)


def _title(document):
    try:
        return unicode(document.Title or u"")
    except Exception:
        return u""


_id_int = id_value


def linked_sources(doc):
    result = []
    for key, (source_doc, transform) in sorted(slab_marks.model_sources(doc).items()):
        if key != -1 and not is_architecture_or_structure_model(_title(source_doc)):
            result.append((key, source_doc, transform))
    return result


def _validation_sources(doc):
    """Include all loaded placements and propagate API failures before editing."""
    result = []
    sources = slab_marks.model_sources(doc, strict=True, skip_unloaded=True)
    for key, (source, transform) in sorted(sources.items()):
        link = None if key == -1 else doc.GetElement(DB.ElementId(key))
        if key != -1 and link is None:
            raise ValueError(tr(u"Недоступен экземпляр связи #{}",
                                u"Link instance #{} is unavailable").format(key))
        result.append((link, source, transform.Inverse))
    return result


def _communication_filter(final=False):
    categories = List[DB.BuiltInCategory]()
    for name in (_VALIDATION_CATEGORIES if final else _COMMUNICATION_CATEGORIES):
        category = getattr(DB.BuiltInCategory, name, None)
        if category is None:
            if final:
                raise ValueError(tr(u"Категория недоступна · {}",
                                    u"Category unavailable · {}").format(name))
            continue
        categories.Add(category)
    return DB.ElementMulticategoryFilter(categories)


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


def _crossing(tray, element, transform, options, curve_options, margin=0.0):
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
                                   tray.Height + 2 * margin, origin.Z)
    if margin:
        return None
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


def find_linked_crossings(doc, tray, margin=0.0):
    bbox = tray.get_BoundingBox(None)
    if bbox is None:
        return []
    if margin:
        delta = DB.XYZ.BasisZ.Multiply(margin)
        bbox.Min = bbox.Min.Subtract(delta)
        bbox.Max = bbox.Max.Add(delta)
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    curve_options = DB.SolidCurveIntersectionOptions()
    result = []
    try:
        for _key, source_doc, transform in linked_sources(doc):
            for element in _candidates(source_doc, transform, bbox):
                item = _crossing(tray, element, transform, options, curve_options, margin)
                if item is not None:
                    result.append(item)
    finally:
        curve_options.Dispose()
    return result


def _blocking_columns(tray, sources):
    """Only physical clashes with the original tray qualify for a lateral shift."""
    from lowlife.documentation_registry import _clashes
    curve = tray.Location.Curve
    origin, side = curve.GetEndPoint(0), _side_vector(tray)
    categories = List[DB.BuiltInCategory]()
    categories.Add(DB.BuiltInCategory.OST_Columns)
    categories.Add(DB.BuiltInCategory.OST_StructuralColumns)
    rule = DB.ElementMulticategoryFilter(categories)
    options = DB.Options()
    result = []
    try:
        options.DetailLevel = DB.ViewDetailLevel.Fine
        for column, inverse in _clashes(tray, sources, {}, set(), category_filter=rule,
                                        strict_options=options, return_elements=True):
            transform = inverse.Inverse
            points = [transform.OfPoint(p) for p in tray_boxes._box_points(column.get_BoundingBox(None))]
            along = [_projection(p, origin, curve.Direction) for p in points]
            across = [_projection(p, origin, side) for p in points]
            result.append(dict(mode="side", start=min(along), end=max(along),
                               perp_min=min(across), perp_max=max(across)))
    finally:
        options.Dispose()
        rule.Dispose()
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
        if doc.IsWorkshared:
            fire_boxes.assign_workset(segment, tray.WorksetId)
        result.append(segment)
    doc.Regenerate()
    return result


def _measure_bends(doc, tray_id, modes, angle):
    """Each signed probe owns its stock and transaction. Only numbers survive."""
    tray = doc.GetElement(tray_id)
    if not doc.GetElement(tray.GetTypeId()).IsWithFitting:
        return {}
    trims = {}
    for mode in modes:
        for sign in (1, -1):
            trims[mode, sign] = _probe_bends(doc, tray_id, mode, sign, angle)
    return trims


def _probe_bends(doc, tray_id, mode, sign, angle):
    # Reacquire the original after every rollback.
    tray = doc.GetElement(tray_id)
    length = max(8 * max(tray.Width, tray.Height), 1500.0 / FT_TO_MM)
    curve = tray.Location.Curve
    axis = curve.Direction
    origin = curve.Evaluate(0.5, True).Add(DB.XYZ.BasisZ.Multiply(2 * length))
    straight = axis.Multiply(length)
    run = straight.Multiply(math.cos(math.radians(angle)))
    rise = length * math.sin(math.radians(angle))
    normal = DB.XYZ.BasisZ if mode == "vertical" else _side_vector(tray)
    delta = normal.Multiply(sign * rise)
    points = [origin]
    for step in (straight, run.Add(delta), straight, run.Subtract(delta), straight):
        points.append(points[-1].Add(step))

    tx = DB.Transaction(doc, tr(u"Проверка размеров отводов", u"Measure tray bends"))
    try:
        if tx.Start() != DB.TransactionStatus.Started:
            raise RuntimeError(tr(u"Не удалось начать транзакцию.", u"Cannot start transaction."))
        try:
            segments = _create_segments(doc, tray, [fire_boxes.coords(p) for p in points])
            for i, point in enumerate(points[1:-1]):
                fire_boxes.join(doc, segments[i:i+2], point)
                doc.Regenerate()
            legs = [segment.Location.Curve for segment in segments]
            if any(not (0 < legs[i].Length <= length + core.EPS) for i in (1, 3)):
                raise ValueError("Invalid probe ramp length")
            # In travel order: outside stock, ramp, both ends of the bridge,
            # return ramp and remaining stock. The two bends need not match.
            return core.BendTrims(
                legs[0].GetEndPoint(1).DistanceTo(points[1]),
                max(0.0, length - legs[1].Length),
                legs[2].GetEndPoint(0).DistanceTo(points[2]),
                legs[2].GetEndPoint(1).DistanceTo(points[3]),
                max(0.0, length - legs[3].Length),
                legs[4].GetEndPoint(0).DistanceTo(points[4]))
        except _FATAL_ERRORS:
            raise
        except Exception as exc:
            _LOGGER.debug("Cannot measure %s deg, %s sign %s: %s",
                          angle, mode, sign, exc)
            return None
        finally:
            status = tx.GetStatus()
            if status == DB.TransactionStatus.Started:
                status = tx.RollBack()
            if (status != DB.TransactionStatus.RolledBack or
                    tx.GetStatus() != DB.TransactionStatus.RolledBack):
                raise RuntimeError(tr(u"Revit не завершил транзакцию.",
                                      u"Revit has not finished the transaction."))
    finally:
        tx.Dispose()


def _connected_ends(port):
    return [ref for ref in port.AllRefs if ref.Owner.Id != port.Owner.Id
            and ref.ConnectorType == DB.ConnectorType.End and port.IsConnectedTo(ref)]


def _inside_port(hit, port, tolerance, mate=None):
    """Bound the entire intersection in port coordinates, including rotated bends."""
    if port.Shape != DB.ConnectorProfileType.Rectangular:
        return False
    width, height = fire_boxes.connector_dimensions(port)
    depth = tolerance
    if mate is not None and isinstance(port.Owner, CableTray) and isinstance(mate.Owner, CableTray):
        # A fitting-free bend has two square ends. Only their projected overlap
        # at the common connector is valid, never a remote crossing.
        axis = port.CoordinateSystem.BasisZ
        frame = mate.CoordinateSystem
        if axis.DotProduct(frame.BasisZ) <= 1e-8 and fire_boxes.matching_sections(port, mate):
            depth += (abs(axis.DotProduct(frame.BasisX)) * mate.Width +
                      abs(axis.DotProduct(frame.BasisY)) * mate.Height) / 2.0
    local = DB.SolidUtils.CreateTransformed(hit, port.CoordinateSystem.Inverse)
    try:
        return all(abs(p.Z) <= depth and abs(p.X) <= width / 2.0 + tolerance
                   and abs(p.Y) <= height / 2.0 + tolerance
                   for p in tray_boxes._box_points(local.GetBoundingBox()))
    finally:
        local.Dispose()


def _local_contact(element, other, hit):
    tolerance = tray_boxes.ft(_CONTACT_MM)
    for port in fire_boxes.connectors(element):
        if not port.IsConnected:
            continue
        for ref in _connected_ends(port):
            if (ref.Owner.Id == other.Id and ref.Owner.Document.Equals(other.Document)
                    and ref.IsConnected and ref.IsConnectedTo(port)
                    and port.Origin.DistanceTo(ref.Origin) <= tolerance
                    and _inside_port(hit, port, tolerance, ref) and _inside_port(hit, ref, tolerance, port)):
                return True
    return False


def _check_route(elements, sources):
    from lowlife.documentation_registry import _clashes
    cache, notes = {}, set()
    categories = _communication_filter(final=True)
    options = DB.Options()
    try:
        options.DetailLevel = DB.ViewDetailLevel.Fine
        for element in elements:
            clashes = _clashes(element, sources, cache, notes, category_filter=categories,
                               strict_options=options, allow_contact=_local_contact)
            try:
                clash = next(clashes, None)
            finally:
                clashes.close()
            if clash is not None:
                raise ValueError(tr(u"Обход пересекает {}.",
                                    u"Bypass intersects {}.").format(clash))
            if notes:
                raise ValueError(next(iter(notes)))
    finally:
        options.Dispose()
        categories.Dispose()


def _replace_route(doc, tray, points, sources):
    """Keep the original start and reconnect the far end in one transaction."""
    end = DB.XYZ(*points[-1])
    port = fire_boxes.nearest_connector(tray, end)
    start_port = fire_boxes.nearest_connector(tray, DB.XYZ(*points[0]))
    start_refs, refs = [_connected_ends(connector) for connector in (start_port, port)]
    for ref in refs:
        port.DisconnectFrom(ref)
    tray.Location.Curve = DB.Line.CreateBound(DB.XYZ(*points[0]), DB.XYZ(*points[1]))
    created = [tray] + _create_segments(doc, tray, points[1:])
    fittings = {}
    for first, second, point in zip(created, created[1:], points[1:-1]):
        fitting = fire_boxes.join(doc, [first, second], DB.XYZ(*point))
        doc.Regenerate()
        if fitting is None:
            # Fitting-free trays meet at directly connected ends.
            a, b = [fire_boxes.nearest_connector(el, DB.XYZ(*point)) for el in (first, second)]
            if not a.IsConnectedTo(b):
                raise ValueError(tr(u"Лотки не соединились.", u"The cable trays did not connect."))
            continue
        members = fire_boxes.fitting_members(fitting)
        connected = fire_boxes.connected_curves(fitting, members)
        if not all(_id_int(el.Id) in connected for el in (first, second)):
            raise ValueError(tr(u"\u041d\u0435 \u0432\u0441\u0435 \u043e\u0442\u0432\u043e\u0434\u044b \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0435\u043d\u044b.", u"Some bends are disconnected."))
        fittings.update(members)
    last = fire_boxes.nearest_connector(created[-1], end)
    for ref in refs:
        last.ConnectTo(ref)
    doc.Regenerate()
    first = fire_boxes.nearest_connector(tray, DB.XYZ(*points[0]))
    if (any(not first.IsConnectedTo(ref) for ref in start_refs) or
            any(not last.IsConnectedTo(ref) for ref in refs)):
        raise ValueError(tr(u"\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043f\u043e\u0434\u043a\u043b\u044e\u0447\u0438\u0442\u044c \u043a\u043e\u043d\u0435\u0446 \u043b\u043e\u0442\u043a\u0430.", u"Could not reconnect the tray end."))

    _check_route(created + list(fittings.values()), sources)
    return created


class _RejectFailedRoute(DB.IFailuresPreprocessor):
    """Reject invalid fittings at commit without asking Revit to repair them."""
    __namespace__ = "LowLife.TrayBypass.Failures_" + guid().replace("-", "")
    corrupted = False

    def PreprocessFailures(self, accessor):
        severity = accessor.GetSeverity()
        if severity == DB.FailureSeverity.DocumentCorruption:
            self.corrupted = True
        if self.corrupted or severity == DB.FailureSeverity.Error:
            return DB.FailureProcessingResult.ProceedWithRollBack
        return DB.FailureProcessingResult.Continue


def _build_first_valid(doc, tray_id, routes, sources):
    last_error = None
    for angle, route in routes:
        tx = DB.Transaction(doc, tr(u"Обход коммуникации лотком",
                                    u"Bypass cable tray communication"))
        try:
            if tx.Start() != DB.TransactionStatus.Started:
                raise RuntimeError(tr(u"Не удалось начать транзакцию.", u"Cannot start transaction."))
            options = tx.GetFailureHandlingOptions()
            options.SetClearAfterRollback(True)
            handler = _RejectFailedRoute()
            options.SetFailuresPreprocessor(handler)
            tx.SetFailureHandlingOptions(options)
            try:
                created = _replace_route(doc, doc.GetElement(tray_id), route, sources)
                status = tx.Commit()
            except _FATAL_ERRORS:
                raise
            except Exception as exc:
                last_error = unicode(exc)
                if tx.GetStatus() == DB.TransactionStatus.Started:
                    tx.RollBack()
            else:
                if status == DB.TransactionStatus.Committed and not handler.corrupted:
                    return created
                last_error = tr(u"Revit отклонил отводы.", u"Revit rejected the bends.")
            if handler.corrupted:
                raise RuntimeError(tr(u"Revit сообщил о повреждении документа.",
                                      u"Revit reported document corruption."))
            if tx.GetStatus() != DB.TransactionStatus.RolledBack:
                raise RuntimeError(tr(u"Revit не завершил транзакцию.",
                                      u"Revit has not finished the transaction."))
        finally:
            if tx.GetStatus() == DB.TransactionStatus.Started:
                tx.RollBack()
            tx.Dispose()
        _LOGGER.debug("Bypass %s deg: %s", angle, last_error)
    if last_error is None:
        raise ValueError(tr(u"Для отводов не хватает места между препятствиями или у конца лотка.",
                            u"Insufficient room for bends between obstacles or near a tray end."))
    raise ValueError(tr(u"Подходящий обход не найден. Последняя причина отказа — {}",
                        u"No suitable bypass found. Last failure was {}").format(last_error))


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
    sources = _validation_sources(doc)
    if not crossings:
        forms.alert(tr(u"\u0412 \u0441\u0432\u044f\u0437\u0430\u043d\u043d\u044b\u0445 \u043c\u043e\u0434\u0435\u043b\u044f\u0445 \u0438\u043d\u0436\u0435\u043d\u0435\u0440\u043d\u044b\u0435 \u043a\u043e\u043c\u043c\u0443\u043d\u0438\u043a\u0430\u0446\u0438\u0438 \u043d\u0435 \u043f\u0435\u0440\u0435\u0441\u0435\u043a\u0430\u044e\u0442 \u043b\u043e\u0442\u043e\u043a.",
                       u"No linked engineering communication crosses the tray."),
                    exitscript=True)
        return
    curve = tray.Location.Curve
    tray_id = tray.Id
    modes = sorted(set(hit["mode"] for hit in crossings))
    columns, nearby = [], []
    if modes == ["vertical"] and sources:
        columns = _blocking_columns(tray, sources)
        if columns:
            modes.append("side")
            reach = max(abs(hit[key] - curve.GetEndPoint(0).Z) for hit in crossings
                        for key in ("vertical_min", "vertical_max"))
            margin = reach + tray.Height + CLEARANCE_MM / FT_TO_MM
            nearby = [hit for hit in find_linked_crossings(doc, tray, margin)
                      if hit["mode"] == "vertical"]
    routes = core.automatic_routes(
        fire_boxes.coords(curve.GetEndPoint(0)), fire_boxes.coords(curve.GetEndPoint(1)),
        fire_boxes.coords(_side_vector(tray)), crossings, tray.Width / 2.0,
        CLEARANCE_MM / FT_TO_MM, tray.Height / 2.0,
        tolerance=doc.Application.ShortCurveTolerance,
        columns=columns, nearby=nearby,
        measure=lambda angle: _measure_bends(doc, tray_id, modes, angle))
    created = _build_first_valid(doc, tray_id, routes, sources)
    ids = List[DB.ElementId]()
    for element in created:
        ids.Add(element.Id)
    uidoc.Selection.SetElementIds(ids)


def run(doc, uidoc):
    try:
        run_tray_bypass(doc, uidoc)
    except OperationCanceledException:
        return
    except Exception as exc:
        _LOGGER.exception("Tray bypass failed")
        forms.alert(tr(u"\u041d\u0435 \u0443\u0434\u0430\u043b\u043e\u0441\u044c \u043f\u043e\u0441\u0442\u0440\u043e\u0438\u0442\u044c \u043e\u0431\u0445\u043e\u0434 \u043b\u043e\u0442\u043a\u0430:\n{}",
                       u"Could not create the tray bypass:\n{}").format(exc))

