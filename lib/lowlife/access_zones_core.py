# -*- coding: utf-8 -*-
"""Geometry and identity rules for cable-route access zones (no Revit API)."""

from lowlife.fire_boxes_core import add, cross, dot, mul, sub, unit

TRAY_CLEARANCE_MM = 150.0
SIDES = ("top", "bottom", "left", "right")
BLOCKED = {"no_top": "top", "no_left": "left", "no_right": "right"}


def zone_profile(start, end, right, up, width, height, side=None, tray_depth=None):
    """Return profile vertices, unit extrusion direction and distance, or None.

    Side names use the actual section oriented toward the canonical run end.
    A tray cap follows its top surface but the extrusion is vertical in the model.
    Distances must all use the same units.
    """
    if min(width, height) <= 0:
        return None
    along = unit(sub(end, start))
    if tray_depth is not None:
        if tray_depth <= 0:
            return None
        vertical = (0.0, 0.0, 1.0)
        if abs(dot(unit(cross(along, right)), vertical)) < 1e-4:
            return None  # a riser has no extrudable overhead face
        top = mul(up, height / 2.0)
        half = mul(right, width / 2.0)
        a, b = add(start, top), add(end, top)
        return (sub(a, half), add(a, half), add(b, half), sub(b, half)), vertical, tray_depth

    if side not in SIDES:
        return None
    shift = {"top": mul(up, height), "bottom": mul(up, -height),
             "left": mul(right, -width), "right": mul(right, width)}[side]
    center = add(start, shift)
    w, h = mul(right, width / 2.0), mul(up, height / 2.0)
    return ((sub(sub(center, w), h), sub(add(center, w), h),
             add(add(center, w), h), add(sub(center, w), h)),
            along, dot(sub(end, start), along))


def source_key(uid, kind, side):
    return (uid, kind, side or "")


def service_face(default, existing, explicit_selection=False):
    """An explicit per-segment face is retained even in whole-model mode."""
    if explicit_selection:
        return default, default in SIDES
    for face, chosen in existing:
        if chosen and face in SIDES:
            return face, True
    if default in SIDES:
        return default, False
    return (existing[0][0], False) if existing else (None, False)


def envelope(start, end, right, up, width, height, section=None):
    """Oriented prism in feet. Subtract panel thickness from actual dimensions."""
    import math
    along = unit(sub(end, start))
    center = mul(add(start, end), 0.5)
    if section:
        width -= section['wall_width'] / 304.8
        height -= section['wall_height'] / 304.8
        center = add(center, add(mul(right, section['cavity_x'] / 304.8),
                                 mul(up, section['cavity_z'] / 304.8)))
    axes = (along, right, up)
    sizes = (dot(sub(end, start), along), width, height)
    if (any(not 1e-9 < size < float('inf') for size in sizes)
            or any(math.isnan(x) or math.isinf(x) for x in center)
            or not abs(abs(dot(cross(along, right), up)) - 1) < 1e-8):
        raise ValueError("Invalid section")
    return center, list(zip(axes, [s / 2.0 for s in sizes]))


def _split(vertices, center, normal, limit, plane):
    """Split a convex remainder. Two common supporting planes identify an edge."""
    outside, inside, boundary = [], [], []
    for point, faces in vertices:
        distance = dot(sub(point, center), normal) - limit
        if abs(distance) <= 1e-9:
            boundary.append((point, faces | set([plane])))
        elif distance > 0:
            outside.append((point, faces, distance))
        else:
            inside.append((point, faces, distance))
    if not outside:
        return [], vertices
    if not inside:
        return vertices, []
    for a, fa, da in outside:
        for b, fb, db in inside:
            edge = fa & fb
            if len(edge) >= 2:
                boundary.append((add(a, mul(sub(b, a), da / (da - db))), edge | set([plane])))
    if len(boundary) < 3:
        raise ValueError("Degenerate cut")
    return ([v[:2] for v in outside] + boundary, [v[:2] for v in inside] + boundary)


def fully_enclosed(tray, cavities):
    """Subtract each convex cavity once. Any remaining fragment needs a zone."""
    from itertools import product
    center, axes = tray
    vertices = []
    for signs in product((-1, 1), repeat=3):
        point = center
        for sign, (axis, radius) in zip(signs, axes):
            point = add(point, mul(axis, sign * radius))
        vertices.append((point, set(enumerate(signs))))
    remaining = [vertices]
    for origin, planes in cavities:
        fragments = []
        for part in remaining:
            for axis, radius in planes:
                for sign in (-1, 1):
                    outside, part = _split(part, origin, mul(axis, sign), radius, object())
                    if outside:
                        fragments.append(outside)
                    if not part:
                        break
                if not part:
                    break
            if len(fragments) > 2048:
                raise ValueError("Too many enclosure fragments")
        remaining = fragments
        if not remaining:
            return True
    return False
