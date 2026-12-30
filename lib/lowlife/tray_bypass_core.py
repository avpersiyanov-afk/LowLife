# -*- coding: utf-8 -*-
"""Pure geometry for local cable-tray bypasses."""

import math
from collections import namedtuple
from lowlife.i18n import tr
from lowlife.tray_connection_core import offset_run
from lowlife.tray_tags_core import clip_segment, lerp


EPS = 1.0e-9
BendTrims = namedtuple("BendTrims", "before ramp_in entry exit ramp_out after")
_NO_TRIM = BendTrims(*([0.0] * 6))


def _direction_trims(trims, mode, sign):
    """A missing or failed signed probe is unavailable."""
    value = trims.get((mode, sign), trims.get(mode))
    if value is None:
        return None
    try:
        if len(value) == 2:  # Legacy symmetric (straight, ramp) measurements.
            straight, ramp = value
            value = (straight, ramp, straight, straight, ramp, straight)
        result = BendTrims(*map(float, value))
    except (TypeError, ValueError, OverflowError):
        return None
    if any(v < 0 or math.isnan(v) or math.isinf(v) for v in result):
        return None
    return result


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, value):
    return (a[0] * value, a[1] * value, a[2] * value)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _length(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    length = _length(a)
    if length <= EPS:
        raise ValueError("The tray axis is too short.")
    return _mul(a, 1.0 / length)


def _clean_points(points, tolerance):
    result = []
    for point in points:
        if not result or _length(_sub(point, result[-1])) > tolerance:
            result.append(point)
    return result


def route_crossing(first, second, spans, length, width, height, elevation):
    """Clip the obstacle axis in tray coordinates, including both sections."""
    dx, dy, dz = (span / 2.0 for span in spans)
    y, z = dy + width / 2.0, dz + height / 2.0
    interval = clip_segment(first[1:], second[1:], (-y, -z, y, z))
    if interval is None:
        return None
    a, b = [lerp(first, second, t) for t in interval]
    start, end = min(a[0], b[0]) - dx, max(a[0], b[0]) + dx
    if start >= length or end <= 0:
        return None
    axis = _sub(second, first)
    riser = abs(axis[2]) > math.hypot(axis[0], axis[1])
    return dict(start=start, end=end, mode="side" if riser else "vertical",
                perp_min=min(a[1], b[1]) - dy, perp_max=max(a[1], b[1]) + dy,
                vertical_min=elevation + min(a[2], b[2]) - dz,
                vertical_max=elevation + max(a[2], b[2]) + dz)


def _merged_crossings(crossings, length, clearance, tolerance, group_gap, bend_gaps=None):
    """Merge crossing intervals that would produce touching detours."""
    prepared = []
    for crossing in crossings:
        start = max(0.0, float(crossing["start"]) - clearance)
        end = min(length, float(crossing["end"]) + clearance)
        if end - start <= tolerance:
            continue
        prepared.append({
            "start": start,
            "end": end,
            "mode": crossing.get("mode", "side"),
            "perp_min": float(crossing.get("perp_min", 0.0)),
            "perp_max": float(crossing.get("perp_max", 0.0)),
            "vertical_min": crossing.get("vertical_min"),
            "vertical_max": crossing.get("vertical_max"),
        })
    prepared.sort(key=lambda item: (item["start"], item["end"]))

    merged = []
    for item in prepared:
        gap = max(group_gap, (bend_gaps or {}).get(item["mode"], 0.0))
        if (not merged or item["mode"] != merged[-1]["mode"] or
                item["start"] > merged[-1]["end"] + gap + tolerance):
            merged.append(item)
            continue
        current = merged[-1]
        current["end"] = max(current["end"], item["end"])
        current["perp_min"] = min(current["perp_min"], item["perp_min"])
        current["perp_max"] = max(current["perp_max"], item["perp_max"])
        if current["vertical_min"] is not None and item["vertical_min"] is not None:
            current["vertical_min"] = min(current["vertical_min"], item["vertical_min"])
        if current["vertical_max"] is not None and item["vertical_max"] is not None:
            current["vertical_max"] = max(current["vertical_max"], item["vertical_max"])
    return merged


def plan_bypass(start, end, perpendicular, crossings, tray_half_width,
                clearance, tolerance=1.0e-6, tray_half_height=None,
                group_gap=None, vertical_side=None, horizontal_side=None,
                angle_deg=None):
    """Return one route, honouring explicitly requested directions."""
    routes = _plan_routes(start, end, perpendicular, crossings, tray_half_width,
                          clearance, tolerance, tray_half_height, group_gap,
                          vertical_side, horizontal_side, angle_deg, False)
    return next(routes)


def automatic_routes(start, end, perpendicular, crossings, tray_half_width,
                     clearance, tray_half_height, tolerance=1.0e-6, measure=None,
                     columns=None, nearby=None):
    """measure(angle) returns {(mode, sign): BendTrims or None}, or None to skip.
    An empty map means no fittings. Fatal API errors propagate.
    """
    for angle in (45, 60, 30, 15):
        trims = measure(angle) if measure is not None else {}
        if trims is None:
            continue
        if trims:
            available = {}
            for mode in ("vertical", "side"):
                for sign in (1, -1):
                    trim = _direction_trims(trims, mode, sign)
                    if trim is not None:
                        available[mode, sign] = trim
            if not available:
                continue
            trims = available
        if columns:
            for route in _combined_routes(start, end, perpendicular, crossings,
                                          tray_half_width, clearance, tolerance,
                                          tray_half_height, angle, trims, columns, nearby):
                yield angle, route
        for route in _plan_routes(start, end, perpendicular, crossings, tray_half_width,
                                  clearance, tolerance, tray_half_height, None,
                                  None, None, angle, True, trims):
            yield angle, route


def _combined_routes(start, end, perpendicular, crossings, half_width, clearance,
                     tolerance, half_height, angle, trims, columns, nearby):
    """Wrap the vertical detour in a planar one without compound bends."""
    if not crossings or any(c["mode"] != "vertical" for c in crossings):
        return []
    axis = _unit(_sub(end, start))
    gap = max(2 * clearance, 2 * half_width + clearance)
    # Include adjacent tiers but never initiate a bypass for a remote pipe.
    groups = _merged_crossings(list(crossings) + list(nearby or ()),
                               _length(_sub(end, start)), clearance, tolerance, gap)
    bank = [dict(g, start=g["start"] + clearance, end=g["end"] - clearance)
            for g in groups if any(c["start"] <= g["end"] and c["end"] >= g["start"]
                                   for c in crossings)]
    variants = []
    for vertical in _plan_routes(start, end, perpendicular, bank, half_width,
                                 clearance, tolerance, half_height, None,
                                 None, None, angle, True, trims):
        first = _dot(_sub(vertical[1], start), axis)
        last = _dot(_sub(vertical[-2], start), axis)
        if trims:
            first -= trims["vertical", 1 if vertical[2][2] > start[2] else -1].before
            last += trims["vertical", 1 if vertical[-3][2] > start[2] else -1].after
        obstacle = dict(mode="side", start=min(first, min(c["start"] for c in columns)),
                        end=max(last, max(c["end"] for c in columns)),
                        perp_min=min(c["perp_min"] for c in columns),
                        perp_max=max(c["perp_max"] for c in columns))
        for lateral in _plan_routes(start, end, perpendicular, [obstacle], half_width,
                                    clearance, tolerance, half_height, None,
                                    None, None, angle, True, trims):
            delta = _sub(lateral[2], start)
            shift = _sub(delta, _mul(axis, _dot(delta, axis)))
            middle = [_add(p, shift) for p in vertical[1:-1]]
            variants.append((_length(shift), lateral[:3] + middle + lateral[3:]))
    return [pair[1] for pair in sorted(variants, key=lambda pair: pair[0])[:4]]


def _plan_routes(start, end, perpendicular, crossings, tray_half_width,
                 clearance, tolerance, tray_half_height, group_gap,
                 vertical_side, horizontal_side, angle_deg, automatic, trims=None):
    axis = _sub(end, start)
    length = _length(axis)
    if length <= tolerance:
        raise ValueError("The tray axis is too short.")
    direction = _mul(axis, 1.0 / length)
    side = _unit(perpendicular)
    side = _sub(side, _mul(direction, _dot(side, direction)))
    side = _unit(side)

    if group_gap is None:
        group_gap = max(clearance * 2.0, tray_half_width * 2.0 + clearance)
    bend_gaps = {}
    if trims:
        projection = math.cos(math.radians(angle_deg))
        minimum = max(tray_half_height, tolerance)
        for mode in ("vertical", "side"):
            padding = tray_half_height if mode == "vertical" else tray_half_width
            entries, exits = [], []
            for sign in (1, -1):
                trim = trims.get((mode, sign))
                if trim is None:
                    continue
                entries.append(padding + trim.before + trim.entry +
                               (trim.ramp_in + minimum) * projection)
                exits.append(padding + trim.exit + trim.after +
                             (trim.ramp_out + minimum) * projection)
            if entries:
                # Neighbouring groups can choose different signs. Merge only
                # if even the cheapest exit plus the cheapest entry won't fit.
                bend_gaps[mode] = min(exits) + min(entries)
    groups = _merged_crossings(crossings, length, clearance, tolerance, group_gap, bend_gaps)
    if not groups:
        if not automatic:
            yield [tuple(start), tuple(end)]
        return

    # Total offset, last station, polyline. Limit expensive Revit trials.
    paths = [(0.0, 0.0, [tuple(start)])]
    for group in groups:
        if group["mode"] == "vertical":
            if (group["vertical_min"] is None or
                    group["vertical_max"] is None or tray_half_height is None):
                raise ValueError("Vertical crossing geometry is incomplete.")
            entry_z = start[2] + direction[2] * group["start"]
            exit_z = start[2] + direction[2] * group["end"]
            positive = max(group["vertical_max"] - entry_z,
                           group["vertical_max"] - exit_z)
            positive += tray_half_height + clearance
            negative = min(entry_z - group["vertical_min"],
                           exit_z - group["vertical_min"])
            negative += tray_half_height + clearance
            detour_vector = (0.0, 0.0, 1.0)
            requested = vertical_side
        else:
            positive = group["perp_max"] + tray_half_width + clearance
            negative = -group["perp_min"] + tray_half_width + clearance
            detour_vector = side
            requested = horizontal_side

        if automatic:
            signs = (1, -1)
        elif requested in (-1, 1):
            signs = (requested,)
        else:
            signs = (1 if positive <= negative else -1,)

        padding = 0.0
        if angle_deg is not None:
            padding = tray_half_height if group["mode"] == "vertical" else tray_half_width
        candidates = []
        for sign in signs:
            trim = trims.get((group["mode"], sign)) if trims else _NO_TRIM
            if trim is None:
                continue
            offset = positive if sign > 0 else -negative
            first = group["start"] - padding - trim.entry
            last = group["end"] + padding + trim.exit
            run = offset_run(offset, angle_deg) if angle_deg is not None else 0.0
            if trims and math.hypot(run, offset) - max(trim.ramp_in, trim.ramp_out) < minimum:
                continue
            shift = _mul(detour_vector, offset)
            for cost, previous_exit, points in paths:
                if angle_deg is not None and (first - run - trim.before <= previous_exit + tolerance or
                                              last + run + trim.after >= length - tolerance):
                    continue
                section = [_add(start, _mul(direction, first - run)),
                           _add(_add(start, _mul(direction, first)), shift),
                           _add(_add(start, _mul(direction, last)), shift),
                           _add(start, _mul(direction, last + run))]
                candidates.append((cost + abs(offset), last + run + trim.after, points + section))
        if not candidates:
            if automatic:
                return
            raise ValueError(tr(u"Для отводов не хватает места между препятствиями или у конца лотка.",
                                u"Insufficient room for bends between obstacles or near a tray end."))
        paths = sorted(candidates, key=lambda row: row[0])[:4]
    for _, _, points in paths:
        yield _clean_points(points + [tuple(end)], tolerance)

