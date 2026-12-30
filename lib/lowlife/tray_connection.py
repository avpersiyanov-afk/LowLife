# -*- coding: utf-8 -*-
"""Connect two cable trays or two ducts with a fixed-angle segment."""

from itertools import combinations
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife import fire_boxes, tray_connection_core

from Autodesk.Revit import DB
from Autodesk.Revit.DB.Electrical import CableTray
from Autodesk.Revit.DB.Mechanical import Duct, MechanicalSystemType


_POINT_TOLERANCE = 1e-6


def _point(connector):
    return connector.Origin


def _horizontal_direction(connector):
    try:
        basis = connector.CoordinateSystem.BasisZ
    except Exception:
        basis = fire_boxes._connector_axis(connector)
    if basis is None:
        return None
    length = (basis.X * basis.X + basis.Y * basis.Y) ** 0.5
    if length <= _POINT_TOLERANCE:
        basis = connector.CoordinateSystem.BasisX
        length = (basis.X * basis.X + basis.Y * basis.Y) ** 0.5
    if length <= _POINT_TOLERANCE:
        return None
    return basis.X / length, basis.Y / length


def _free(connector):
    """Return whether an end connector can accept a new fitting."""
    return not connector.IsConnected


def _end_pair(first_ports, second_ports):
    if not first_ports or not second_ports:
        raise ValueError(tr(
            u"У выбранных участков нет двух свободных торцевых соединителей.",
            u"The selected segments do not have two free end connectors."
        ))
    pairs = [(a, b) for a in first_ports for b in second_ports]
    pairs.sort(key=lambda pair: _point(pair[0]).DistanceTo(_point(pair[1])))
    for first_port, second_port in pairs:
        if abs(_point(first_port).Z - _point(second_port).Z) > _POINT_TOLERANCE:
            return first_port, second_port
    raise ValueError(tr(
        u"Выберите участки с концами на разных отметках.",
        u"Select segments with ends at different elevations."
    ))


def _duct_system_type(doc, first, second):
    parameter = DB.BuiltInParameter.RBS_DUCT_SYSTEM_TYPE_PARAM
    first_system = first.get_Parameter(parameter)
    second_system = second.get_Parameter(parameter)
    if first_system is not None and second_system is not None:
        system_id = first_system.AsElementId()
        if system_id != DB.ElementId.InvalidElementId and system_id == second_system.AsElementId():
            system_type = doc.GetElement(system_id)
            if isinstance(system_type, MechanicalSystemType):
                return system_type
    raise ValueError(tr(
        u"У обоих воздуховодов должен быть задан один и тот же тип системы.",
        u"Both ducts must have the same assigned system type."
    ))


def _create_segments(doc, source_port, points, end_level_id, system_type):
    source = source_port.Owner
    element_type = doc.GetElement(source.GetTypeId())
    dimensions_mm = [value * 304.8 for value in fire_boxes.connector_dimensions(source_port)]
    width = dimensions_mm[0]
    height = dimensions_mm[1] if len(dimensions_mm) == 2 else None
    segments = []
    point_pairs = list(zip(points[:-1], points[1:]))
    for index, (start, end) in enumerate(point_pairs):
        if start.DistanceTo(end) <= doc.Application.ShortCurveTolerance:
            raise ValueError(tr(
                u"Получился слишком короткий участок соединения.",
                u"The planned connection contains a segment that is too short."
            ))
        level_id = fire_boxes.reference_level_id(source) if index == 0 else end_level_id
        segment = fire_boxes.create_curve(
            doc, element_type, system_type, level_id, start, end, width, height
        )
        segments.append(segment)
        if getattr(doc, "IsWorkshared", False):
            fire_boxes.assign_workset(segment, source.WorksetId)
    if not segments:
        raise ValueError(tr(
            u"Не удалось построить участок соединения.",
            u"No connection segment could be created."
        ))
    return segments


def connection_pairs(doc, selected, angle_deg):
    """Plan a batch before changing the model. Keep the original two-piece flow."""
    if len(selected) == 2:
        return [(selected[0], selected[1], None)]
    items = sorted(selected, key=lambda el: id_value(el.Id))
    ports = [[c for c in fire_boxes.connectors(el) if _free(c)] for el in items]
    candidates = []
    for i, j in combinations(range(len(items)), 2):
        first, second = items[i], items[j]
        if not (isinstance(first, CableTray) and isinstance(second, CableTray)
                or isinstance(first, Duct) and isinstance(second, Duct)):
            continue
        try:
            a, b = _end_pair(ports[i], ports[j])
            start, end = a.Origin, b.Origin
            delta = end.Subtract(start)
            if (a.CoordinateSystem.BasisZ.DotProduct(delta) < -_POINT_TOLERANCE
                    or b.CoordinateSystem.BasisZ.DotProduct(delta) > _POINT_TOLERANCE):
                continue
            if not fire_boxes.matching_sections(a, b):
                continue
            if isinstance(first, Duct):
                _duct_system_type(doc, first, second)
            tray_connection_core.plan_points(
                (start.X, start.Y, start.Z), (end.X, end.Y, end.Z), angle_deg,
                direction=_horizontal_direction(a))
        except ValueError:
            continue
        candidates.append((delta.GetLength(), (i, a.Id), (j, b.Id)))
    pairs = tray_connection_core.mutual_pairs(candidates, _POINT_TOLERANCE)
    return [(items[i], items[j], (a, b)) for (i, a), (j, b) in pairs]


def create_connection(doc, first, second, angle_deg, port_ids=None):
    """Create the planned segments and connect every endpoint with fittings.

    The angle is measured from horizontal on the first, sloped piece.  The
    selected segments remain in place.  A horizontal tail is added when the ends
    have more plan distance than the requested slope requires.
    """
    is_duct_pair = isinstance(first, Duct) and isinstance(second, Duct)
    is_tray_pair = isinstance(first, CableTray) and isinstance(second, CableTray)
    if not (is_tray_pair or is_duct_pair):
        raise ValueError(tr(
            u"Выберите два кабельных лотка или два воздуховода.",
            u"Select two cable trays or two ducts."
        ))
    if first.Id == second.Id:
        raise ValueError(tr(
            u"Нужно выбрать два разных участка.",
            u"Select two different segments."
        ))
    # Re-read connectors after Regenerate and fitting placement on adjacent pieces.
    free = [[c for c in fire_boxes.connectors(el) if _free(c)
             and (port_ids is None or c.Id == port_ids[index])]
            for index, el in enumerate((first, second))]
    first_port, second_port = _end_pair(*free)
    if not fire_boxes.matching_sections(first_port, second_port):
        raise ValueError(tr(
            u"У выбранных участков должны совпадать форма и размеры сечения.",
            u"The selected segments must have the same cross-section shape and size."
        ))

    system_type = _duct_system_type(doc, first, second) if is_duct_pair else None
    start = _point(first_port)
    end = _point(second_port)
    point_values = tray_connection_core.plan_points(
        (start.X, start.Y, start.Z), (end.X, end.Y, end.Z), angle_deg,
        direction=_horizontal_direction(first_port)
    )
    points = [DB.XYZ(*values) for values in point_values]
    segments = _create_segments(
        doc, first_port, points, fire_boxes.reference_level_id(second), system_type
    )
    doc.Regenerate()

    fire_boxes.join(doc, [first, segments[0]], points[0])
    for previous, current, point in zip(segments[:-1], segments[1:], points[1:-1]):
        fire_boxes.join(doc, [previous, current], point)
    fire_boxes.join(doc, [segments[-1], second], points[-1])
    doc.Regenerate()
    return segments
