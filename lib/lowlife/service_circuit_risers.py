# -*- coding: utf-8 -*-
def mezzanine_pairs(names):
    """Match only unambiguous storey names with an explicit mezzanine."""
    import re
    from collections import defaultdict
    floors = defaultdict(list)
    for key, name in names.items():
        name = (name or u"").lower()
        match = re.search(u"этаж\\s*(\\d+)(?!\\d)", name)
        if match:
            floors[match.group(1), u"антресол" in name].append(key)
    return {frozenset(ids + floors[number, True])
            for (number, mezz), ids in list(floors.items())
            if not mezz and len(ids) == len(floors[number, True]) == 1}


def shaft_matches_type(type_name, keywords):
    from lowlife.ss1_easy_core import mask_letter
    value = u"".join(map(mask_letter, (type_name or u"").upper()))
    return any(k and u"".join(map(mask_letter, k.upper())) in value for k in keywords)

def vertical_travel(changes):
    """Split signed changes along counted edges and leads, in path order."""
    up = down = 0.0
    for dz in changes:
        if dz > 0:
            up += dz
        else:
            down -= dz
    return up, down


def direction_for_path(path, levels):
    values = [levels[n] for n in path if n in levels]
    if len(values) < 2:
        return "unknown"
    up, down = vertical_travel(b-a for a, b in zip(values, values[1:]))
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


def shaft_edges(curves, shafts, margin, clearance=0.0, sources=(), junction=0.0):
    """Join horizontal runs and panel origins inside one bounded shaft per network."""
    from lowlife.tray_tags_core import clip_segment, lerp
    from lowlife.tag_layout import rect_center, rect_inflate
    from lowlife.tray_connection_core import horizontal_distance
    result = []
    shafts = list(shafts)
    for key, lo, hi in shafts:
        bounds = (lo[0], lo[1], hi[0], hi[1])
        rect = rect_inflate(bounds, margin)
        x, y = rect_center(rect)
        entries = set()
        confirmed = set()
        tips = []
        for curve in curves:
            a, b = curve["p0"], curve["p1"]
            if abs(a[2]-b[2]) > 0.01 or not lo[2]-clearance <= a[2] <= hi[2]+clearance:
                continue
            interval = clip_segment(a[:2], b[:2], rect)
            if interval:
                entries.add(lerp(a, b, sum(interval) * 0.5))
                if junction and clip_segment(a[:2], b[:2], bounds):
                    confirmed.add((curve.get("workset_id"), curve.get("level_id")))
            elif junction and margin and curve.get("workset_id") is not None and curve.get("level_id") is not None:
                # The free end must point straight into this actual shaft.
                # A line parallel to its face cannot qualify by proximity.
                length = horizontal_distance(a, b)
                if length <= 0.01:
                    continue
                for back, tip in ((a, b), (b, a)):
                    reach = lerp(back, tip, 1 + (margin + junction) / length)
                    if not clip_segment(tip[:2], reach[:2], bounds):
                        continue
                    if any(i != key and low[2]-clearance <= tip[2] <= high[2]+clearance
                           and clip_segment(tip[:2], reach[:2], (low[0], low[1], high[0], high[1]))
                           for i, low, high in shafts):
                        continue
                    tips.append((tuple(tip), curve))
        if not entries:
            continue
        # A panel inside the actual shaft can feed a run on another level.
        # The shaft allowance applies to drawn lines only, never to panels.
        terminals = {p for p in sources if all(a <= v <= b for a, v, b in zip(lo, p, hi))}
        axis = {}
        entries.update(terminals)
        extension = {}
        # A single-plane shaft has no through route yet. Only one missing
        # entry, with a matching workset on the opposite level, is admissible.
        tips = [(p, c) for p, c in tips if any(
            ws == c["workset_id"] and level is not None and level != c["level_id"]
            for ws, level in confirmed)]
        if len(tips) == 1 and len({round(p[2], 4) for p in entries}) == 1:
            from lowlife.service_circuit_graph import _distance, _projection
            tip, line = tips[0]
            unique = all(_distance(tip, _projection({"a": c["p0"], "b": c["p1"]}, tip)[1]) > 0.01
                         for c in curves if c is not line and _distance(c["p0"], c["p1"]) > 0.01)
            if unique and all(abs(tip[2]-p[2]) > 0.01 for p in entries):
                entries.add(tip)
                extension[tip] = "J{}-{}".format(line["id"], key)
        levels = sorted(set(p[2] for p in entries))
        if not levels or levels[-1] - levels[0] < 0.01:
            continue
        for p in sorted(entries):
            center = (x, y, p[2])
            if horizontal_distance(p, center) > 0.01:
                result.append({"id": extension.get(p, key), "p0": p, "p1": center,
                               "install": "shaft_clearance" if p in extension else "shaft",
                               "terminals": [p] if p in terminals else []})
            elif p in terminals:
                axis.setdefault(p[2], []).append(p)
        for z, top in zip(levels, levels[1:]):
            kind = "shaft" if lo[2] <= z and top <= hi[2] else "shaft_clearance"
            result.append({"id": key, "p0": (x, y, z), "p1": (x, y, top), "install": kind,
                           "terminals": axis.get(z, []) + axis.get(top, [])})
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


def _junction_targets(p, edge, other, ends, host, margin):
    """Match two tips, a projected tee, or an unfinished straight run."""
    from lowlife.scs_circuits import FT_TO_M
    from lowlife.service_circuit_graph import _key, _projection, _distance
    from lowlife.tray_connection_core import horizontal_distance
    from lowlife.link_datums_core import _point_line_distance
    tol = 0.01
    dz = other["a"][2] - p[2]
    if abs(host) > tol:
        if dz * host <= 0:
            return []
        # Prefer actual tips even when the two segments overlap slightly.
        tips = [(t, other[k]) for t, k in ((0., "a"), (1., "b"))
                if other[k] in ends and horizontal_distance(p, other[k]) <= margin]
        if tips:
            return tips if abs(dz-host) <= tol else []
    t, q = _projection(other, p)
    q = other["cuts"].get(t, _key(q))
    for at, k in ((0., "a"), (1., "b")):
        if _distance(q, other[k]) <= tol:
            t, q = at, other[k]
            break
    gap = horizontal_distance(p, q)
    if gap > min(margin, 0.05 / FT_TO_M):
        return []
    if abs(dz) <= tol:
        if gap <= tol or abs(host) > tol:
            return []
        # Either the tip continues to the main or an elbow continues to the tip.
        far = edge["b"] if p == edge["a"] else edge["a"]
        if (horizontal_distance(far, q) <= horizontal_distance(far, p)
                or _point_line_distance(q, far, p) > tol):
            if t not in (0., 1.) or q in ends:
                return []
            far = other["b"] if t == 0 else other["a"]
            if (horizontal_distance(far, p) <= horizontal_distance(far, q)
                    or _point_line_distance(p, far, q) > tol):
                return []
    elif not 0 < t < 1 or (abs(host) <= tol and gap > tol):
        return []
    return [(t, q)]


def junction_candidates(graph, lines, system, margin, require_shaft=False, mezzanines=()):
    """Find isolated free ends in one discipline, using the original topology."""
    from collections import Counter, defaultdict
    from lowlife.service_circuit_graph import _cells
    graph.refresh()
    levels = defaultdict(set)
    storeys = defaultdict(set)
    buckets = defaultdict(list)
    ends = {}
    tol = 0.01
    for edge in graph.edges.values():
        line = lines.get(edge["id"])
        if (not line or line["workset"] != system or line.get("host_z") is None
                or edge["install"] in ("step", "shaft", "shaft_clearance")
                or abs(edge["a"][2]-edge["b"][2]) > tol):
            continue
        ws = line.get("workset_id")
        levels[ws].add(round(line["host_z"], 4))
        if line.get("level_id") is not None:
            storeys[ws].add(round(line["host_z"], 4))
        for cell in _cells(edge["a"][:2], edge["b"][:2]):
            buckets[ws, cell].append(edge)
        for p in (edge["a"], edge["b"]):
            links = graph.neighbors[p]
            if (not any(part["install"] in ("shaft", "shaft_clearance", "step")
                        for _, part in links)
                    and sum(lines.get(part["id"], {}).get("workset") == system
                            for _, part in links) == 1):
                ends[p] = edge
    candidates = {}
    for p, edge in ends.items():
        a = lines[edge["id"]]
        ws = a.get("workset_id")
        for cell in _cells(p[:2], p[:2], margin):
            for other in buckets.get((ws, cell), ()):
                if graph.components[p] == graph.components[other["a"]]:
                    continue
                b = lines[other["id"]]
                host = b["host_z"] - a["host_z"]
                if abs(host) > tol:
                    pair = frozenset((a.get("level_id"), b.get("level_id")))
                    if require_shaft and len(pair) > 1 and not (
                            system in ("SPS", u"СПА", "SPA") and pair in mezzanines):
                        continue
                    planes = levels[ws]
                    if system == "SCS" and a.get("level_id") is not None and b.get("level_id") is not None:
                        planes = storeys[ws]
                    lo, hi = sorted((round(a["host_z"], 4), round(b["host_z"], 4)))
                    if any(lo < z < hi for z in planes):
                        continue
                for t, q in _junction_targets(p, edge, other, ends, host, margin):
                    pair = tuple(sorted((p, q)))
                    old = candidates.get(pair)
                    if old is None or (edge["id"], other["id"]) < (old[1]["id"], old[2]["id"]):
                        candidates[pair] = (p, edge, other, t, q)
    counts = Counter(node for pair in candidates for node in pair)
    return [(value, all(counts[n] == 1 for n in pair)) for pair, value in candidates.items()]
