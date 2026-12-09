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
