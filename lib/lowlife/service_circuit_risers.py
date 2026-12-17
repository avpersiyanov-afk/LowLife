# -*- coding: utf-8 -*-
def shaft_matches_type(type_name, keywords):
    value = (type_name or u"").upper()
    return any(k and k.upper() in value for k in keywords)

def direction_for_path(path, levels):
    values = [levels[n] for n in path if n in levels]
    if len(values) < 2:
        return "unknown"
    up = any(values[i+1] > values[i] for i in range(len(values)-1))
    down = any(values[i+1] < values[i] for i in range(len(values)-1))
    if up and down:
        return "up/down"
    if up:
        return "up"
    if down:
        return "down"
    return "same"

def shaft_bbox_contains_xy(bbox, point, tolerance=0.0):
    x, y = point
    return (bbox["min_x"] - tolerance <= x <= bbox["max_x"] + tolerance and
            bbox["min_y"] - tolerance <= y <= bbox["max_y"] + tolerance)


def shaft_edges(curves, shafts, margin, clearance=0.0):
    """Join only horizontal runs entering the same bounded shaft, within one network."""
    from lowlife.tray_tags_core import clip_segment, lerp
    from lowlife.tag_layout import rect_center, rect_inflate
    from lowlife.tray_connection_core import horizontal_distance
    result = []
    for key, lo, hi in shafts:
        rect = rect_inflate((lo[0], lo[1], hi[0], hi[1]), margin)
        x, y = rect_center(rect)
        entries = set()
        for curve in curves:
            a, b = curve["p0"], curve["p1"]
            if abs(a[2]-b[2]) > 0.01 or not lo[2]-clearance <= a[2] <= hi[2]+clearance:
                continue
            interval = clip_segment(a[:2], b[:2], rect)
            if interval:
                entries.add(lerp(a, b, sum(interval) * 0.5))
        levels = sorted(set(p[2] for p in entries))
        if not levels or levels[-1] - levels[0] < 0.01:
            continue
        for p in entries:
            center = (x, y, p[2])
            if horizontal_distance(p, center) > 0.01:
                result.append({"id": key, "p0": p, "p1": center, "install": "shaft"})
        for z, top in zip(levels, levels[1:]):
            kind = "shaft" if lo[2] <= z and top <= hi[2] else "shaft_clearance"
            result.append({"id": key, "p0": (x, y, z), "p1": (x, y, top), "install": kind})
    return result


def offset_edges(curves):
    """Model a change of offset at a shared plan endpoint on one host plane."""
    from collections import defaultdict
    ends = defaultdict(dict)
    for curve in curves:
        if curve.get("host_z") is None:
            continue
        for p in (curve["p0"], curve["p1"]):
            key = (curve.get("network"), curve["workset"], round(curve["host_z"], 4),
                   round(p[0], 4), round(p[1], 4))
            ends[key][round(p[2], 6)] = (p, curve["id"])
    steps = []
    for group in ends.values():
        points = sorted(group.values(), key=lambda item: item[0][2])
        for (lower, key), (upper, _) in zip(points, points[1:]):
            height = upper[2] - lower[2]
            if height > 0.01:
                steps.append({"id": key, "p0": lower, "p1": upper,
                              "length": height, "install": "step"})
    return steps
