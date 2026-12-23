# -*- coding: utf-8 -*-
from lowlife.scs_circuits import FT_TO_M, find_closest_pair_between_sets
from lowlife.service_circuit_graph import attachment_options, shared_run, _distance
from lowlife.service_circuit_lengths import classify_lengths
from lowlife.service_circuit_routes import route_sequence
from lowlife.service_circuit_review import is_detour, return_runs
from lowlife.service_circuit_risers import vertical_travel
from lowlife.service_circuit_adapters import SCS_NETWORK, SKUD_NETWORK, FIRE_SYSTEMS


def calculate_circuit_paths(graph, circuits, point_by_id, snap_tolerance=1.5 / FT_TO_M,
                            vertical_tolerance=3.0 / FT_TO_M, alternate=False, preferred=None):
    # A cabinet may serve several circuit worksets. Cache by element and scope.
    circuits = list(circuits)
    cache = {}
    for circuit in circuits:
        for key in [circuit.source_id] + circuit.device_ids:
            point = point_by_id.get(key)
            scope = circuit.attachment_scope(key)
            if point is not None and (key, scope) not in cache:
                cache[key, scope] = attachment_options(graph, point, snap_tolerance, vertical_tolerance,
                                                       scope=None if alternate == "relaxed" else scope,
                                                       use_terminal=not alternate)

    gaps = {}
    members = {}
    results = []
    for circuit in circuits:
        ids = [circuit.source_id] + circuit.device_ids
        snaps = {i: cache[i, circuit.attachment_scope(i)] for i in ids if point_by_id.get(i) is not None}
        row = {"circuit": circuit, "paths": [], "length": None,
               "status": "missing_endpoint", "failed": [i for i in ids if i not in snaps]}
        results.append(row)
        if circuit.reserve:
            row.update(status="reserve", failed=circuit.device_ids)
            continue
        network, via = graph, []
        if circuit.via:
            network, via = graph.with_waypoints(circuit.via)
            if not network or len(circuit.device_ids) != 1 or circuit.system_kind != "SCS":
                row["status"] = "via"
                continue
        if circuit.order_error:
            failed = circuit.missing_addresses + circuit.ambiguous_addresses
            row.update(status="order", failed=failed or [i for i, _, _ in circuit.order_conflicts]
                       or circuit.device_ids)
            continue
        if row["failed"] or not circuit.device_ids:
            continue
        if (circuit.system_kind == "SOUE" and circuit.network == "call" and vertical_tolerance
                and getattr(graph, "allow_mezzanine_leads", False)):
            for i, (base, height) in circuit.mezzanine_leads.items():
                if snaps[i] or height <= vertical_tolerance:
                    continue
                # Local tap above the same storey. Never link the two networks.
                snaps[i] = attachment_options(graph, point_by_id[i], snap_tolerance, height,
                                               scope=circuit.attachment_scope(i), use_terminal=False,
                                               required_level=base)
                if snaps[i]:
                    row.setdefault("high_taps", []).append(i)
        if preferred is not None and circuit.route_mode == "sequence":
            # A disconnected leg must not move every other device to the
            # nearest parallel run in a different discipline.
            scoped = {i: preferred[i, circuit.attachment_scope(i)] for i in ids}
            for i in ids:
                if scoped[i]:
                    snaps[i] = dict(snaps[i])
                    snaps[i].update(scoped[i])
        else:
            scoped = None
        row["failed"] = [i for i in ids if not snaps[i]]
        if row["failed"]:
            row["status"] = "off_route"
            row["gap"] = [point_by_id[i] for i in row["failed"]]
            continue

        if circuit.route_mode == "sequence":
            chain = ids + ([ids[0]] if circuit.ring else [])
            pairs = circuit.pairs or list(zip(chain, chain[1:]))
            if (circuit.system_kind == "SOUE" and not circuit.ring and len(ids) > 2
                    and not circuit.pairs and not via):
                # The conductor between devices has a fixed order. Only the single
                # feed of the open loop can move to its other end.
                costs = []
                for endpoint in (ids[1], ids[-1]):
                    common = set(snaps[ids[0]]).intersection(snaps[endpoint])
                    cost = float("inf")
                    if common:
                        root = min(common, key=lambda k: (snaps[ids[0]][k][1] + snaps[endpoint][k][1], k))
                        start_node, a_drop = snaps[ids[0]][root]
                        end_node, b_drop = snaps[endpoint][root]
                        _, length = route_sequence(network, start_node, [end_node])
                        if length is not None:
                            cost = length + a_drop + b_drop
                    costs.append(cost)
                if costs[1] + 1e-6 < costs[0]:
                    pairs = pairs[1:] + [(ids[-1], ids[0])]
                    row["feed_end"] = ids[-1]
        else:
            pairs = [(ids[0], device) for device in ids[1:]]
        row["ordered_pairs"] = pairs
        total = 0.0
        branch = circuit.route_mode == "branch"
        feed = None
        if branch:
            roots = set.intersection(*(set(snaps[i]) for i in ids))
            if roots:
                feed = min(roots, key=lambda k: (sum(snaps[i][k][1] for i in ids), k))
        seen = set()
        origins = set()
        counted = []
        changes = []
        leg_lengths = []
        row["leads"] = []
        row["lead_vertical"] = []
        for start, end in pairs:
            common = {feed} if feed is not None else set(snaps[start]).intersection(snaps[end])
            if scoped:
                common = set(scoped[start]).intersection(scoped[end]) or common
            if not common:
                if not members:
                    coords = {node: {"pt": node} for node in graph.components}
                    for node, root in graph.components.items():
                        members.setdefault(root, []).append(node)
                roots = tuple(min(snaps[i], key=lambda k: (snaps[i][k][1], k)) for i in (start, end))
                if roots not in gaps:
                    gaps[roots] = find_closest_pair_between_sets(
                        coords, members[roots[0]], members[roots[1]], distance=_distance)[:2]
                row["gap"] = gaps[roots]
                row["failed"] = [start, end]
                row["status"] = "no_path"
                break
            # A zero-edge leg alone cannot establish a route. Prefer a connected
            # run with two distinct projections, still within both lead limits.
            if len(ids) == 2:
                distinct = [k for k in common if snaps[start][k][0] != snaps[end][k][0]]
                common = distinct or common
            component = min(common, key=lambda k: (snaps[start][k][1] + snaps[end][k][1], k))
            a, drop_a = snaps[start][component]
            b, drop_b = snaps[end][component]
            if not via and len(ids) == 2 and a == b and min(drop_a, drop_b) >= 1e-6:
                alternative = shared_run(graph, point_by_id[start], point_by_id[end],
                                         snap_tolerance, vertical_tolerance,
                                         None if alternate else circuit.attachment_scope(start),
                                         None if alternate else circuit.attachment_scope(end))
                if alternative:
                    (a, drop_a), (b, drop_b) = alternative
            paths, length = route_sequence(network, a, via + [b])
            level = circuit.level_ids.get(start)
            same_floor = (circuit.route_mode == "sequence" and level is not None
                          and level == circuit.level_ids.get(end))
            spa = (not branch and circuit.system_kind in (u"СПА", "SPA") and circuit.workset_id is not None
                   and level is not None and level == circuit.level_ids.get(end))
            axes = _distance(point_by_id[start], point_by_id[end])
            if (not via and length and a != b and circuit.system_kind != "SCS" and
                    ((spa and is_detour((length+drop_a+drop_b)*FT_TO_M, axes*FT_TO_M))
                     or ((same_floor or (len(ids) == 2 and not circuit.route_ids))
                         and length > 2 * (snap_tolerance + vertical_tolerance) and length > 2 * axes))):
                alternative = shared_run(graph, point_by_id[start], point_by_id[end],
                                         snap_tolerance, vertical_tolerance,
                                         circuit.attachment_scope(start), circuit.attachment_scope(end),
                                         assigned=circuit.route_ids, level=level if same_floor or spa else None,
                                         workset=circuit.workset_id if spa else None)
                if alternative:
                    (x, dx), (y, dy) = alternative
                    local, distance = route_sequence(graph, x, [y])
                    if distance and distance + dx + dy < length + drop_a + drop_b:
                        a, drop_a, b, drop_b = x, dx, y, dy
                        paths, length = local, distance
                        row["local_run"] = True
            if (spa and same_floor and not circuit.auxiliary and length is not None
                    and start != circuit.source_id and end != circuit.source_id and not via):
                tap = _loop_drop(network, row, point_by_id, (start, end), a, b, paths[0],
                                 snap_tolerance, vertical_tolerance, level)
                if tap and tap["length"] < length + drop_a + drop_b:
                    row.setdefault("tap_legs", []).append((start, end, tap["shared_drop"]))
                    paths, length = tap["paths"], tap["length"]
                    a, b = point_by_id[start], point_by_id[end]
                    drop_a = drop_b = 0.0
                    row["shared_drop"] = sorted(set(row.get("shared_drop", []) + tap["shared_drop"]))
            # Waypoints are on the graph. Only the two actual terminals have leads.
            leads = [0.0] * len(paths)
            heights = [0.0] * len(paths)
            leads[0] = drop_a
            leads[-1] += drop_b
            heights[0] = abs(point_by_id[start][2] - a[2])
            heights[-1] += abs(point_by_id[end][2] - b[2])
            row["leads"].extend(leads)
            row["lead_vertical"].extend(heights)
            row["paths"].extend(paths)
            if length is None:
                row["failed"] = [start, end]
                row["status"] = "via" if via else "no_path"
                break
            if (start, a) not in origins:
                changes.append(a[2] - point_by_id[start][2])
            changes.append(point_by_id[end][2] - b[2])
            if branch or circuit.pairs:
                # A cut edge can be just a fraction of a long model line.
                # The same line ID alone does not identify a shared section.
                added = 0.0
                path = paths[0]
                for edge, u, v, part in zip(path.edge_ids, path.node_ids, path.node_ids[1:], path.parts):
                    token = (edge, min(u, v), max(u, v))
                    # SOUE floor runs share only their common feed. Never
                    # suppress a repeated leg between two actual devices.
                    if circuit.pairs and start != circuit.source_id:
                        token = (start, end, token)
                    if token not in seen:
                        seen.add(token)
                        counted.append(part)
                        changes.append(v[2]-u[2])
                        added += part[0]
                if (start, a) in origins:
                    row["leads"][-1] -= drop_a
                    row["lead_vertical"][-1] = abs(point_by_id[end][2] - b[2])
                origins.add((start, a))
                leg_lengths.append(added + row["leads"][-1])
                total += leg_lengths[-1]
            else:
                changes.extend(v[2]-u[2] for path in paths
                               for u, v in zip(path.node_ids, path.node_ids[1:]))
                total += length + drop_a + drop_b
        else:
            row["status"] = "ok" if total > 1e-6 else "zero_path"
            if total > 1e-6 and not any(kind not in ("shaft", "shaft_clearance", "step")
                                        for path in row["paths"] for _, kind in path.parts):
                row["status"] = "leads_only"
                row["gap"] = [p.node_ids[0] for p in row["paths"] if p.node_ids]
            if row["status"] == "ok":
                parts = counted if branch or circuit.pairs else [part for path in row["paths"] for part in path.parts]
                if branch or circuit.pairs:
                    row["branch_legs"] = leg_lengths
                parts.extend((lead, "pipe") for lead in row["leads"])
                row["clearance"] = any(kind == "shaft_clearance" for _, kind in parts)
                row["parts"] = classify_lengths(parts, unknown_as=None)
                row["length"] = total
                row["vertical"] = vertical_travel(changes)
                for path in row["paths"]:
                    for edge, (_, kind) in zip(path.edge_ids, path.parts):
                        if kind == "shaft_clearance" and str(edge).startswith("J"):
                            row["junction"] = tuple(int(i) for i in edge[1:].split("-"))
                            break
    if not alternate:
        # Keep the same network and shaft policy. Only relax the ranking
        # of terminal projections when a preferred workset is disconnected.
        retries = {"relaxed": [], "line": []}
        for i, r in enumerate(results):
            c = r["circuit"]
            if not c.network or c.via:
                continue
            if r["status"] in ("leads_only", "no_path") and c.network != SCS_NETWORK:
                retries["relaxed"].append((i, c))
            elif (r["status"] == "ok" and c.level_ids.get(c.source_id) is not None
                  and all(c.level_ids.get(j) == c.level_ids[c.source_id] for j in c.device_ids)
                  and any(k in ("shaft", "shaft_clearance") for p in r["paths"] for _, k in p.parts)):
                retries["line"].append((i, c))
        for mode, retry in retries.items():
            if not retry:
                continue
            other = calculate_circuit_paths(graph, [c for _, c in retry], point_by_id,
                                            snap_tolerance, vertical_tolerance, alternate=mode,
                                            preferred=cache if mode == "relaxed" else None)
            for (i, c), row in zip(retry, other):
                if row["status"] == "ok" and (mode == "relaxed" or row["length"] < results[i]["length"]):
                    if (mode == "relaxed" and c.auxiliary and c.system_kind in (u"СПА", "SPA")
                            and results[i]["status"] == "leads_only" and not c.route_ids):
                        row["preferred_drop"] = results[i]
                    row["alternate_attachment"] = True
                    results[i] = row
    return results


# Revit ElectricalSystemType -> route-line panel. Never join separate networks
# just because their projections happen to coincide.
NETWORKS = {"NURSECALL": "call", "SECURITY": "security", "DATA": "data",
            "TELEPHONE": "data", "FIREALARM": "fire", "CONTROLS": "control"}


def _assigned_graph(curves):
    from lowlife.service_circuit_graph import build_graph
    from lowlife.service_circuit_risers import offset_edges
    return build_graph(curves + offset_edges(curves), intersections=True)


def assigned_spa_branch(circuit, graph, points, limits, options):
    """Keep the loop on its assigned lines, including a unique mezzanine tap."""
    from lowlife.service_circuit_risers import junction_candidates
    ids = set(circuit.route_ids)
    lines = graph.route_lines
    if not ids or not ids.issubset(lines) or circuit.workset_id is None:
        return None
    curves = [lines[i] for i in sorted(ids)]
    if any(e["network"] != circuit.network or e.get("workset_id") != circuit.workset_id
           or e.get("workset") != circuit.system_kind for e in curves):
        return None
    levels = frozenset(e.get("level_id") for e in curves)
    if None in levels or any(circuit.level_ids.get(i) not in levels
                             for i in [circuit.source_id] + circuit.device_ids):
        return None
    h = _assigned_graph(curves)
    transition = None
    if len(levels) > 1:
        margin = options.get("assigned_transition", 0.15) / FT_TO_M
        if levels not in graph.mezzanines or margin <= 0:
            return None
        links = junction_candidates(h, lines, circuit.system_kind, margin,
                                     require_shaft=True, mezzanines=graph.mezzanines)
        # At a mezzanine two projections can cross on plan. A single
        # matching pair of free ends takes priority over an interior tee.
        tips = [(link, unique) for link, unique in links if len(h.neighbors.get(link[-1], ())) == 1]
        links = tips or links
        if len(links) != 1 or not links[0][1]:
            return None
        p, edge, target, t, q = links[0][0]
        if (edge["level_id"] == target["level_id"] or
                abs((q[2]-p[2]) - (lines[target["id"]]["host_z"]-lines[edge["id"]]["host_z"])) > 0.01):
            return None
        token = "J{}-{}".format(edge["id"], target["id"])
        transition = (p, q)
        h = h.with_junction(p, target, t, q, token)
    if len(set(h.components.values())) != 1:
        return None
    h.spa_taps = options.get("shared_drop", "yes") == "yes"
    row = calculate_circuit_paths(h, [circuit], points, *limits)[0]
    used = set(i for path in row["paths"] for i in path.edge_ids)
    if row["status"] != "ok" or not ids.issubset(used):
        return None
    if transition:
        if token not in used:
            return None
        row.update(transition=transition, junction=(edge["id"], target["id"]))
    return dict(row, network=circuit.network, assigned_branch=True)


def calculate_assigned_transition(circuit, lines, points, limits, margin, allowed=None):
    """Try a single unambiguous change of level on this circuit's own lines."""
    from lowlife.service_circuit_graph import build_graph
    from lowlife.service_circuit_risers import offset_edges
    from lowlife.tray_connection_core import horizontal_distance
    if margin <= 0:
        return None
    curves = [lines[i] for i in circuit.route_ids if i in lines]
    if len(curves) < 2 or any(e["network"] != circuit.network for e in curves):
        return None
    graph = _assigned_graph(curves)
    ends = {}
    for node, links in graph.neighbors.items():
        if len(links) == 1:
            edge = lines[links[0][1]["id"]]
            if edge.get("host_z") is not None:
                ends[node] = edge
    candidates = []
    for p, a in ends.items():
        for q, b in ends.items():
            if allowed is not None and (circuit.system_kind != "SPS" or
                    a["workset"] != "SPS" or a.get("workset_id") != b.get("workset_id") or
                    frozenset((a.get("level_id"), b.get("level_id"))) not in allowed):
                continue
            if (a["host_z"] < b["host_z"] and p[2] < q[2] and
                    a["workset"] == b["workset"] and graph.components[p] != graph.components[q]
                    and horizontal_distance(p, q) <= margin):
                candidates.append((p, q, a["id"]))
    if len(candidates) != 1:
        return None
    p, q, edge_id = candidates[0]
    runs = curves + offset_edges(curves)
    runs.append({"p0": p, "p1": q, "id": edge_id, "length": _distance(p, q),
                 "install": "step"})
    graph = build_graph(runs, intersections=True)
    row = calculate_circuit_paths(graph, [circuit], points, *limits)[0]
    if row["status"] == "ok" and any((a, b) in ((p, q), (q, p))
                                     for path in row["paths"]
                                     for a, b in zip(path.node_ids, path.node_ids[1:])):
        row["transition"] = (p, q)
        return row
    return None


def _loop_drop(graph, row, points, pair, a, b, path, horizontal, vertical, level):
    """Use a common drop for two consecutive modules on one real run."""
    from lowlife.tray_connection_core import horizontal_distance
    c = row["circuit"]
    isolated = getattr(graph, "spa_taps", False) and a == b
    limit = getattr(graph, "spa_tap_limit", 0)
    x, y = [points[i] for i in pair]
    if not isolated:
        if (not c.main_loop or not c.route_ids or limit <= 0 or path.length > limit
                or horizontal_distance(x, y) > limit or horizontal_distance(a, b) > limit):
            return None
        # A nonzero leg must be on the assigned line, not across a turn.
        if a != b and (not path.length or len(set(path.edge_ids)) != 1
                       or min(_distance(x, a), _distance(y, b)) <= 1e-6):
            return None
    ids = sorted(set(e["id"] for e in graph.nearby(a, 0.01)
                     if e.get("level_id") == level and e.get("workset_id") == c.workset_id
                     and e["install"] not in ("shaft", "shaft_clearance", "step")
                     and (a == b or e["id"] in path.edge_ids)
                     and (e["id"] in c.route_ids or (a == b and not isolated))
                     and a in e["cuts"].values() and b in e["cuts"].values()))
    if not ids:
        return None
    best = None
    for anchor in ([a] if a == b else [a, b]):
        if any(horizontal_distance(anchor, p) > horizontal + 2e-6
               or abs(anchor[2] - p[2]) > vertical + 2e-6 for p in (x, y)):
            continue
        tap = _spa_tap(row, anchor, points, pair, ids, loop=True)
        if tap and (not best or tap["length"] < best["length"]):
            best = tap
    return best


def _spa_tap(row, anchor, points, pair, ids, loop=False):
    """Split two orthogonal drops only along axes shared from the same tap."""
    start, end = [points[i] for i in pair]
    tol = 0.01
    if _distance(start, end) <= tol:
        return None
    # From the tap, keep the common prefix in each direction. Never
    # extrapolate beyond a device or connect arms across an empty gap.
    joint = tuple(sorted(values)[1] for values in zip(anchor, start, end))
    if not loop and abs(start[2] - end[2]) > tol:
        joint = joint[:2] + (anchor[2],)
    if _distance(anchor, joint) <= tol:
        return None
    legs = []
    for key in pair:
        point = points[key]
        nodes = [anchor]
        for target in (joint, point):
            for axis in range(3):
                previous = nodes[-1]
                nodes.append(previous[:axis] + (target[axis],) + previous[axis+1:])
        legs.append((key, nodes))
    return _drop_path(row, legs, ids)


def calculate_shared_drop(graph, row, points, inside=False, limits=None):
    """Split overlapping leads at the branch, only for a verified terminal pair."""
    from lowlife.tray_connection_core import horizontal_distance
    c = row["circuit"]
    if len(c.device_ids) != 1 or c.route_ids or c.via or not row["paths"]:
        return None
    if inside:
        if c.network != SCS_NETWORK or row["status"] != "ok" or row.get("junction"):
            return None
    elif row["status"] == "ok" and limits and c.auxiliary and c.system_kind in (u"СПА", "SPA"):
        # A sloping run can project vertically aligned ports a few cm
        # apart. Require a common feasible attachment before using one drop.
        start, end = points[c.source_id], points[c.device_ids[0]]
        path = row["paths"][0]
        anchor = path.node_ids[0]
        if (len(row["paths"]) != 1 or not path.length or not path.edge_ids
                or len(set(path.edge_ids)) != 1 or path.length > 0.05 / FT_TO_M
                or (horizontal_distance(start, end) > 0.01 and path.length > 0.01)
                or horizontal_distance(anchor, end) > limits[0] or abs(anchor[2]-end[2]) > limits[1]):
            return None
    elif row["status"] != "leads_only" or any(p.edge_ids for p in row["paths"]):
        return None
    anchor = row["paths"][0].node_ids[0]
    ids = sorted(set(e["id"] for e in graph.nearby(anchor, 0.01)
                     if e["install"] not in ("shaft", "shaft_clearance", "step")
                     and e["id"] is not None and anchor in e["cuts"].values()))
    if not ids:
        return None
    start, end = points[c.source_id], points[c.device_ids[0]]
    # Turn from the anchor onto the device row. Both terminals must be on
    # the same side of the turn, otherwise there is no shared run along it.
    tol = 0.01
    if _distance(start, end) <= tol:
        return None
    extension_axis = None
    if (not inside and c.auxiliary and c.system_kind in (u"СПА", "SPA")
            and c.workset_id is not None and not c.ring and horizontal_distance(start, end) > tol
            and ((len(ids) > 1 and all(abs(start[j]-end[j]) > tol for j in (0, 1)))
                 or abs(start[2] - end[2]) <= tol)):
        scoped = sorted(set(e["id"] for e in graph.nearby(anchor, tol) if e["id"] in ids
                            and e.get("workset_id") == c.workset_id
                            and e.get("level_id") == c.level_ids.get(c.source_id)))
        if scoped:
            tap = _spa_tap(row, anchor, points, (c.source_id, c.device_ids[0]), scoped)
            if tap:
                return tap
    if inside:
        # Both drops share the cabinet entry and stem. The port branches
        # at its own elevation instead of leaving the cabinet a second time.
        if (start[2]-anchor[2]) * (end[2]-anchor[2]) <= 0:
            return None
        turn = (start[0], anchor[1], anchor[2])
    elif horizontal_distance(start, end) <= tol:
        end = (start[0], start[1], end[2])
        turn = (start[0], anchor[1], anchor[2])
    else:
        axes = [i for i in (0, 1) if abs(start[i]-end[i]) <= tol]
        if len(axes) == 1:
            axis = axes[0]
            along = 1 - axis
            # Opposite arms can still share a nonzero perpendicular stem
            # from an SPA line to the actuator row. Never bridge the arms
            # if they would split at the anchor itself.
            if ((start[along]-anchor[along]) * (end[along]-anchor[along]) <= 0
                    and not (c.auxiliary and c.system_kind in (u"СПА", "SPA")
                             and abs(start[axis]-anchor[axis]) > tol)):
                return None
            end = end[:axis] + (start[axis],) + end[axis+1:]
            turn = anchor[:axis] + (start[axis],) + anchor[axis+1:]
        elif c.auxiliary and len(ids) == 1:
            # Both drops extend the same straight free end before branching.
            # A bend or an interior projection has no unique outgoing axis.
            graph.refresh()
            links = graph.neighbors.get(anchor, ())
            if len(links) != 1:
                return None
            previous = links[0][0]
            active = [i for i in range(3) if abs(previous[i]-anchor[i]) > tol]
            if len(active) != 1 or active[0] == 2:
                return None
            extension_axis = active[0]
            j = extension_axis
            if any((p[j]-anchor[j])*(anchor[j]-previous[j]) <= 0 for p in (start, end)):
                return None
        else:
            return None
    legs = []
    for key, point in ((c.source_id, start), (c.device_ids[0], end)):
        if inside:
            nodes = [anchor, turn, (start[0], start[1], anchor[2]),
                     (start[0], start[1], point[2]), (point[0], start[1], point[2]), point]
        else:
            if extension_axis is not None:
                j = extension_axis
                turn = anchor[:j] + (point[j],) + anchor[j+1:]
            nodes = [anchor, turn, (point[0], point[1], anchor[2]), point]
        legs.append((key, nodes))
    return _drop_path(row, legs, ids, c.ring, inside)


def _drop_path(row, legs, ids, ring=False, inside=False):
    """Only connected leads with a nonzero common section form a shared drop."""
    from lowlife.service_circuit_graph import build_graph
    tol = 0.01
    start, end = (leg[-1] for _, leg in legs)
    runs = []
    for key, nodes in legs:
        for a, b in zip(nodes, nodes[1:]):
            if _distance(a, b) > 1e-6:
                runs.append(dict(id="D{}".format(key), p0=a, p1=b,
                                 install="pipe", length=_distance(a, b)))
    local = build_graph(runs, tolerance=1e-7)
    paths, length = route_sequence(local, start, [end], ring=ring)
    if (not length or not paths or paths[0].length <= tol or (inside and length >= row["length"])
            or paths[0].length >= sum(e["length"] for e in runs) - tol):
        return None
    parts = classify_lengths([v for p in paths for v in p.parts], unknown_as=None)
    return dict(row, status="ok", paths=paths, leads=[0.0] * len(paths), length=length,
                lead_vertical=[0.0] * len(paths), parts=parts, shared_drop=ids,
                inside_panel=inside, gap=paths[0].node_ids,
                vertical=vertical_travel(v[2]-u[2] for path in paths
                                         for u, v in zip(path.node_ids, path.node_ids[1:])))


def retry_system_network(graph, rows, points, limits):
    """Try the electrical type's own network in isolation after workset routing."""
    from lowlife.service_circuit_runtime import shaft_network
    groups = {}
    for row in rows.values():
        c = row["circuit"]
        key = NETWORKS.get(c.electrical_kind)
        if c.auxiliary and c.system_kind in (u"СПА", "SPA") and key == "fire":
            key = "control"
        if getattr(graph, "shaft_groups", None):
            key = shaft_network(key, c.system_kind)
        if (row["status"] in ("off_route", "no_path", "leads_only") and not c.route_ids
                and c.network not in (SCS_NETWORK, SKUD_NETWORK) and key != c.network and key in graph.networks):
            groups.setdefault(key, []).append(c)
    for key, group in groups.items():
        for result in calculate_circuit_paths(graph.networks[key], group, points, *limits):
            if result["status"] == "ok":
                result.update(network=key, by_type=True)
                rows[result["circuit"].circuit_id] = result


def retry_junctions(graph, rows, points, limits, margin):
    """Retry a broken leg only when exactly one junction can join its two sides."""
    from lowlife.service_circuit_risers import junction_candidates
    if margin <= 0:
        return
    cache = {}
    groups = {}
    for row in rows.values():
        c = row["circuit"]
        if row["status"] != "no_path" or row.get("gap_reason"):
            continue
        if (row["network"] != c.network or c.network not in graph.networks
                or len(row["failed"]) != 2):
            row["gap_reason"] = "physical"
            continue
        h = graph.networks[c.network]
        key = (c.network, c.system_kind)
        if key not in cache:
            cache[key] = junction_candidates(h, graph.route_lines, c.system_kind, margin,
                                             require_shaft=bool(getattr(graph, "shafts", None)),
                                             mezzanines=getattr(graph, "mezzanines", ()))
        if c.system_kind == "SPS" and c.route_ids and getattr(graph, "mezzanines", None):
            # A loop can climb and descend several times. Use only its own
            # unambiguous endpoints on the two planes of the same storey.
            local = h
            tokens = set()
            for (p, edge, target, t, q), unique in cache[key]:
                ids = edge["id"], target["id"]
                if not unique or not all(i in c.route_ids for i in ids):
                    continue
                levels = frozenset(graph.route_lines[i].get("level_id") for i in ids)
                if levels not in graph.mezzanines:
                    continue
                token = "J{}-{}-{}".format(ids[0], ids[1], len(tokens))
                tokens.add(token)
                local = local.with_junction(p, target, t, q, token)
            if tokens:
                result = calculate_circuit_paths(local, [c], points, *limits)[0]
                used = tokens.intersection(i for path in result["paths"] for i in path.edge_ids)
                if result["status"] == "ok" and used:
                    result.update(network=c.network, mezzanine=len(used))
                    rows[c.circuit_id] = result
                    continue
        left, right = [attachment_options(h, points[i], limits[0], limits[1],
                                          scope=c.attachment_scope(i)) for i in row["failed"]]
        matches = []
        for link, unique in cache[key]:
            p, edge, target, t, q = link
            a, b = h.components[p], h.components[target["a"]]
            if (a in left and b in right) or (a in right and b in left):
                matches.append((link, unique))
        if len(matches) == 1 and matches[0][1]:
            link = matches[0][0]
            row["gap_reason"] = "incomplete"
            groups.setdefault((key, link[0], link[-1]), (link, []))[1].append(c)
        else:
            row["gap_reason"] = "ambiguous" if matches else "none"
    for (key, p, q), (link, group) in groups.items():
        _, edge, target, t, _ = link
        ids = sorted([edge["id"], target["id"]])
        token = "J{}-{}".format(*ids)
        local = graph.networks[key[0]].with_junction(p, target, t, q, token)
        for result in calculate_circuit_paths(local, group, points, *limits):
            if result["status"] == "ok" and any(token in path.edge_ids for path in result["paths"]):
                result.update(network=key[0], junction=ids, gap=(p, q))
                rows[result["circuit"].circuit_id] = result


def prepare_document(doc, options, selected=None):
    from Autodesk.Revit.DB import ElementId
    from lowlife.service_circuit_runtime import (SYSTEM_NETWORKS, build_document_graph,
                                                  collect_electrical_circuits, configure_fire_routes)
    from lowlife.service_circuit_adapters import configure_circuit, infer_system
    points = {}
    circuits = collect_electrical_circuits(doc, points)
    # Shaft terminals are real graph nodes. Keep them even when their own
    # circuits are outside the selection, or the same path changes length.
    graph_circuits = circuits
    if selected is not None:
        selected = set(selected)
        full_fire = any(c.circuit_id in selected and infer_system(c.system_kind, c.workset) in FIRE_SYSTEMS
                        for c in circuits)
        circuits = [c for c in circuits if c.circuit_id in selected or
                    (full_fire and infer_system(c.system_kind, c.workset) in FIRE_SYSTEMS)]
    from lowlife.scs import is_excluded_device
    from lowlife.scs_settings import get_settings_silent
    scs = get_settings_silent()
    excluded = scs.get("excluded_device_keywords") or [u"резерв"]
    via_name = (options.get("scs_waypoints_param") or u"").strip()
    fire = []
    for c in circuits:
        system = options["system"]
        if system == "auto":
            system = infer_system(c.system_kind, c.workset)
        c.network = SYSTEM_NETWORKS.get(system, NETWORKS.get(c.system_kind))
        if system == "SCS" and via_name:
            from Autodesk.Revit.DB import StorageType
            params = list(doc.GetElement(ElementId(c.circuit_id)).GetParameters(via_name))
            if len(params) == 1 and params[0].StorageType == StorageType.String:
                c.via = (params[0].AsString() or u"").strip()
            else:
                c.via = "?"
        if system == "SCS" and c.device_ids:
            c.reserve = all(is_excluded_device(doc.GetElement(ElementId(i)), excluded)
                            for i in c.device_ids)
        if system in FIRE_SYSTEMS:
            c.system_kind = system
            fire.append(c)
        else:
            configure_circuit(c, system, {})
    if fire:
        configure_fire_routes(doc, fire, points, options)
    for c in circuits:
        if c.route_mode == "branch" and options.get("branch_mode") == "separate":
            c.route_mode = "per_device"
    if selected is not None:
        circuits = [c for c in circuits if c.circuit_id in selected]
    graph = build_document_graph(doc, options=options, circuits=graph_circuits, points=points)
    return graph, circuits, points, scs


def calculate_document(doc, options=None, selected=None, review=None):
    from lowlife.service_circuit_settings import SETTINGS
    from lowlife.service_circuit_review import project_checks, inspect_path
    options = options or SETTINGS.get_settings_silent()
    graph, circuits, points, scs = prepare_document(doc, options, selected)
    if review is not None:
        review["checks"] = project_checks(doc, graph, circuits, points, options)
        review["points"] = points
    limits = (options["horizontal"] / FT_TO_M, options["vertical"] / FT_TO_M)
    rows = {}
    physical = [("physical", graph), ("physical/SPZ", graph.fire_physical)]
    for key, network in list(graph.networks.items()) + physical:
        group = [c for c in circuits if c.network == key or
                 (key.startswith("physical") and (key == "physical/SPZ") == (c.system_kind in FIRE_SYSTEMS)
                  and not c.via and rows.get(c.circuit_id, {}).get("status") != "ok")]
        for row in calculate_circuit_paths(network, group, points, *limits):
            i = row["circuit"].circuit_id
            if ((not graph.shafts or (row["circuit"].system_kind == "SPS" and graph.mezzanines))
                    and not key.startswith("physical")
                    and row["status"] == "no_path"):
                row = calculate_assigned_transition(
                    row["circuit"], graph.route_lines, points, limits,
                    options.get("assigned_transition", 0.15) / FT_TO_M,
                    graph.mezzanines if graph.shafts else None) or row
            if (i not in rows or row["status"] == "ok" or (rows[i]["status"] == "off_route" and row["status"] in ("leads_only", "no_path"))
                    or (row["status"] == "leads_only" and rows[i]["status"] == "no_path")):
                row["network"] = key
                rows[i] = row
        if key in (SCS_NETWORK, SKUD_NETWORK):
            # Give an unambiguous junction on the discipline's own lines
            # priority over an unrelated physical tray across the building.
            scoped = {c.circuit_id: rows[c.circuit_id] for c in group}
            retry_junctions(graph, scoped, points, limits, options.get("junction", 0.15) / FT_TO_M)
            rows.update(scoped)
    if options["system"] == "auto":
        retry_system_network(graph, rows, points, limits)
    retry_junctions(graph, rows, points, limits, options.get("junction", 0.15) / FT_TO_M)
    for c in circuits:
        if (c.system_kind in (u"СПА", "SPA") and not c.auxiliary and c.route_ids
                and c.route_mode == "sequence" and not c.order_error and not c.via):
            row = rows[c.circuit_id]
            if row["status"] == "no_path" or inspect_path(row, points):
                assigned = assigned_spa_branch(c, graph, points, limits, options)
                if assigned:
                    rows[c.circuit_id] = assigned
    if options.get("shared_drop", "yes") == "yes":
        from lowlife.service_circuit_runtime import verified_drop_ports
        for c in circuits:
            row = rows[c.circuit_id]
            inside = row["status"] == "ok" and row["network"] == SCS_NETWORK
            candidate = row.get("preferred_drop", row)
            close = (c.auxiliary and c.system_kind in (u"СПА", "SPA") and candidate["status"] == "ok"
                     and not c.route_ids and len(c.device_ids) == 1 and candidate.get("paths")
                     and candidate["paths"][0].length <= 0.05 / FT_TO_M and inspect_path(candidate, points))
            if (inside or candidate["status"] == "leads_only" or close) and verified_drop_ports(doc, c, points, inside):
                network = graph.networks.get(row["network"], graph.fire_physical
                                             if row["network"] == "physical/SPZ" else graph)
                local = calculate_shared_drop(network, candidate, points, inside, limits)
                if local and (row["length"] is None or local["length"] < row["length"]):
                    rows[c.circuit_id] = dict(local, network=row["network"])
    # Do not let a relaxed SPA retry turn a single in-scope tap into a
    # detour via another workset. A verified shared drop above takes priority.
    for i, row in list(rows.items()):
        preferred = row.pop("preferred_drop", None)
        if preferred is None:
            continue
        c = row["circuit"]
        if len(c.device_ids) != 1 or c.workset_id is None or not preferred["paths"]:
            continue
        h = graph.networks.get(row["network"])
        if not h or any(p.edge_ids for p in preferred["paths"]):
            continue
        anchor = preferred["paths"][0].node_ids[0]
        if not any(e.get("workset_id") == c.workset_id and anchor in e["cuts"].values()
                   for e in h.nearby(anchor, 0.01)):
            continue
        ids = row["paths"][0].edge_ids
        foreign = [key for key in ids if key in graph.route_lines and
                   graph.route_lines[key].get("workset_id") not in (None, c.workset_id)]
        if foreign and inspect_path(row, points):
            rows[i] = dict(preferred, network=row["network"], rejected_workset=foreign[0])
    # A missing SCS network must never bypass a requested waypoint.
    for c in circuits:
        if c.circuit_id not in rows:
            rows[c.circuit_id] = dict(circuit=c, status="reserve" if c.reserve else "via",
                                      length=None, paths=[], failed=[])
    if options.get("scs_stock", "common") == "yes" and any(
            r["status"] == "ok" and r["circuit"].system_kind == "SCS" for r in rows.values()):
        from lowlife.service_circuit_lengths import apply_scs_stock
        try:
            factors = tuple(float(str(scs[k]).replace(",", ".")) for k in
                            ("horiz_tray_coef", "horiz_pipe_coef", "vertical_coef"))
        except (KeyError, ValueError, TypeError):
            from lowlife.i18n import tr
            raise ValueError(tr(u"Проверьте значения коэффициентов в настройках СКС.",
                                u"Check the length factors in SCS settings."))
        for row in rows.values():
            apply_scs_stock(row, factors)
    from lowlife.service_circuit_lengths import apply_route_stock
    for row in rows.values():
        if row["circuit"].system_kind != "SCS" or options.get("scs_stock", "common") == "common":
            apply_route_stock(row, options.get("stock_percent", 15.0))
        if row["status"] == "ok":
            row["detours"] = inspect_path(row, points)
            row["returns"] = return_runs(row)
        elif row["status"] != "reserve":
            diagnose_route(graph, row, options.get("shaft_clearance", 0.0) / FT_TO_M)
    return [rows[c.circuit_id] for c in circuits]


def diagnose_route(graph, row, clearance):
    """Report the actual graph edges at a failure, without adding any connections."""
    from lowlife.service_circuit_graph import _key, _projection
    from lowlife.tray_connection_core import horizontal_distance
    c = row["circuit"]
    key = row.get("network")
    h = graph.networks.get(key, graph.fire_physical if key == "physical/SPZ" else graph)
    gap = row.get("gap", ())
    if row["status"] == "off_route":
        nearest = []
        for point in gap:
            choices = []
            for edge in h.edges.values():
                if edge["install"] in ("step", "shaft", "shaft_clearance") or edge["id"] is None:
                    continue
                _, q = _projection(edge, point)
                choices.append((_distance(point, q), edge["id"], horizontal_distance(point, q),
                                abs(q[2] - point[2]), q))
            if choices:
                _, i, xy, dz, projection = min(choices)
                row.setdefault("projections", []).append(projection)
                nearest.append((i, xy * FT_TO_M, dz * FT_TO_M))
        row["nearest"] = nearest
    elif row["status"] in ("no_path", "leads_only"):
        h.refresh()
        row["gap_ids"] = [sorted(set(part["id"] for _, part in h.neighbors.get(_key(p), ())
                                     if part["id"] is not None)) for p in gap]
        if len(gap) != 2 or abs(gap[0][2] - gap[1][2]) < 0.01:
            return
        group = u"СПЗ" if c.system_kind in FIRE_SYSTEMS else u"СБ"
        shaft_distances = []
        for i, lo, hi in graph.shafts:
            if graph.shaft_groups.get(i) != group or not all(lo[2]-clearance <= p[2] <= hi[2]+clearance
                                                             for p in gap):
                continue
            distance = max(horizontal_distance(p, tuple(max(lo[j], min(hi[j], p[j])) for j in (0, 1)))
                           for p in gap)
            shaft_distances.append((distance * FT_TO_M, i))
        row["shaft_check"] = group, min(shaft_distances) if shaft_distances else None


def route_text(row):
    from itertools import groupby
    return u" / ".join(u" > ".join(str(i) for i, _ in groupby(path.edge_ids)) for path in row["paths"])


def report_table(results):
    from lowlife.i18n import tr
    from lowlife.service_circuit_risers import direction_for_path
    columns = [tr(u"Цепь", u"Circuit"), tr(u"Панель", u"Panel"), tr(u"Система", u"System"),
               tr(u"Всего, м", u"Total, m"), tr(u"Лоток", u"Tray"), tr(u"Труба", u"Pipe"),
               tr(u"Открыто", u"Exposed"), tr(u"Короб", u"Trunking"), tr(u"Не определено", u"Unknown"),
               tr(u"Сеть", u"Network"), tr(u"Статус", u"Status"), tr(u"Устройства / ошибки ID", u"Devices / failed IDs"),
               tr(u"Участки без запаса, м", u"Raw legs, m"), tr(u"Разрыв / привязка / переход XYZ, м", u"Gap / attachment / transition XYZ, m"),
               tr(u"ID участков", u"Edge IDs"), tr(u"Перепад высоты, м", u"Elevation change, m"),
               tr(u"Номер цепи", u"Circuit number"), tr(u"Граф, м", u"Graph, m"),
               tr(u"Запас, м", u"Extra, m"), tr(u"Проверить маршрут", u"Review route")]
    statuses = {"reserve": tr(u"Резервный порт", u"Spare port"),
                "via": tr(u"Проверьте параметр и точки СКС", u"Check SCS parameter and waypoints"),
                "no_path": tr(u"Разрыв трассы", u"Disconnected"),
                "off_route": tr(u"Вне допуска", u"Outside tolerance"),
                "order": tr(u"Проверьте адреса шлейфа", u"Check loop addresses"),
                "zero_path": tr(u"Нулевая длина", u"Zero length"),
                "missing_endpoint": tr(u"Нет координат", u"Missing coordinates"),
                "leads_only": tr(u"Только подводы", u"Leads only")}
    gap_reasons = {
        "physical": tr(u"Проверьте соединения лотков и коробов", u"Check physical tray and conduit connections"),
        "none": tr(u"Нет подходящего стыка в пределах допуска", u"No eligible junction within tolerance"),
        "ambiguous": tr(u"Несколько возможных стыков", u"Multiple possible junctions"),
        "incomplete": tr(u"Одного стыка недостаточно для всей цепи", u"One junction cannot route the entire circuit")}
    rows = []
    drops = junctions = 0
    for row in results:
        c = row["circuit"]
        status = statuses.get(row["status"], "OK")
        if c.source_id is None and not c.reserve:
            status = tr(u"Нет панели", u"No panel")
        elif not c.device_ids and not c.reserve:
            status = tr(u"Нет устройств", u"No devices")
        parts = row.get("adjusted") or row.get("parts")
        raw = row.get("parts")
        extra = [u"{:.2f}".format(n * FT_TO_M) for n in (
            raw.total, parts.total - raw.total)] if raw else [u"—", u"—"]
        values = [u"{:.2f}".format(getattr(parts, k)*FT_TO_M) if parts else u"—"
                  for k in ("total", "tray", "pipe", "pipe_open", "box", "unknown")]
        legs = [u"{:.2f}".format((path.length+lead)*FT_TO_M)
                for path, lead in zip(row["paths"], row.get("leads", [])) if path.length is not None]
        directions = {"same": u"=", "up": u"↑", "down": u"↓", "up/down": u"↕", "unknown": u"—"}
        elevation = [directions[direction_for_path(p.node_ids, {n: n[2] for n in p.node_ids})]
                     for p in row["paths"]]
        if row.get("vertical"):
            up, down = row["vertical"]
            elevation.append(u"↑ {:.2f} / ↓ {:.2f}".format(up * FT_TO_M, down * FT_TO_M))
        checks = []
        for device, length in row.get("returns", ()):
            checks.append(tr(u"Обратный проход от ID {} по тем же рёбрам {:.2f} м · проверить адрес и ветвь",
                             u"From ID {} retraces {:.2f} m · check address and branch").format(device, length))
        if row.get("assigned_branch"):
            checks.append(tr(u"По назначенным линиям СПА", u"On assigned SPA lines"))
        if row.get("rejected_workset"):
            checks.append(tr(u"Отклонён обход через другой рабочий набор · линия {}",
                             u"Rejected detour via a different workset · line {}").format(row["rejected_workset"]))
        if row.get("detours"):
            worst = row["detours"][0]
            checks.append(tr(u"Обходы {} · ID {} → {} · {:.2f} м по графу, по осям {:.2f} м",
                             u"Detours {} · IDs {} → {} · graph {:.2f} m, axes {:.2f} m").format(
                len(row["detours"]), worst["start"], worst["end"], worst["metres"], worst["axes"]))
        if row.get("high_taps"):
            checks.append(tr(u"Подъём к приборам антресоли ID {}", u"Mezzanine device leads {}").format(
                u", ".join(str(i) for i in row["high_taps"])))
        if row.get("gap_ids"):
            checks.append(tr(u"Участки ID {}", u"Edge IDs {}").format(
                u" → ".join(u", ".join(str(i) for i in ids) or u"—" for ids in row["gap_ids"])))
        for i, xy, dz in row.get("nearest", ()):
            checks.append(tr(u"Ближайшая линия {} · план {:.2f} м · высота {:.2f} м",
                             u"Closest line {} · XY {:.2f} m · Z {:.2f} m").format(i, xy, dz))
        if row.get("shaft_check"):
            group, match = row["shaft_check"]
            if match:
                checks.append(tr(u"До шахты {} ID {} до {:.2f} м в плане",
                                 u"To shaft {} ID {} up to {:.2f} m in plan").format(group, match[1], match[0]))
            else:
                checks.append(tr(u"Нет шахты {} на обеих отметках", u"No {} shaft at both heights").format(group))
        for i, address, source in c.order_conflicts:
            checks.append(tr(u"ID {} · адрес {} не больше адреса источника {}",
                             u"ID {} · address {} does not follow source {}").format(i, address, source))
        if c.auxiliary:
            checks.append(tr(u"Отдельная цепь СПА", u"Separate automation circuit"))
        elif c.route_mode == "sequence" and len(c.device_ids) > 1:
            if not c.order_error:
                checks.append(tr(u"Порядок по адресу", u"Ordered by address"))
        if c.missing_addresses:
            checks.append(tr(u"Адрес не найден или пуст, ID {}", u"Missing or empty address, IDs {}").format(
                u", ".join(str(i) for i in c.missing_addresses)))
        if c.ambiguous_addresses:
            checks.append(tr(u"Несколько параметров адреса, ID {}", u"Ambiguous address fields, IDs {}").format(
                u", ".join(str(i) for i in c.ambiguous_addresses)))
        if row.get("feed_end"):
            checks.append(tr(u"Единственный подвод у последнего прибора ID {}",
                             u"Single feed at last device ID {}").format(row["feed_end"]))
        if c.branch_ids:
            checks.append(tr(u"Ответвления ID {}", u"Branch circuit IDs {}").format(
                u", ".join(str(i) for i in c.branch_ids)))
        if c.added_devices:
            checks.append(tr(u"По адресам добавлено {}", u"Added by address {}").format(len(c.added_devices)))
        if c.downstream:
            checks.append(tr(u"Отдельный подвод к модулю ID {}", u"Separate module feed ID {}").format(c.downstream))
        if c.pairs and sum(a == c.source_id and b != c.downstream for a, b in c.pairs) > 1:
            checks.append(tr(u"Ответвления по этажам", u"Floor branches"))
        if row.get("branch_legs"):
            legs = [u"{:.2f}".format(n * FT_TO_M) for n in row["branch_legs"]]
            if not c.pairs or sum(a == c.source_id for a, _ in c.pairs) > 1:
                checks.append(tr(u"Общие участки один раз", u"Shared sections counted once"))
        if row.get("alternate_attachment"):
            checks.append(tr(u"Запасная привязка в сети", u"Alternative attachment in network"))
        if row.get("local_run"):
            checks.append(tr(u"Местная трасса у устройств", u"Local run near devices"))
        if c.via:
            checks.append(tr(u"Точки СКС {}", u"SCS waypoints {}").format(c.via))
        offsets = [u"{} ({:+.2f})".format(edge_id, (b[2] - a[2]) * FT_TO_M)
                   for path in row["paths"]
                   for edge_id, (_, kind), a, b in zip(path.edge_ids, path.parts,
                                                         path.node_ids, path.node_ids[1:])
                   if kind == "step" and abs(b[2] - a[2]) > 0.01]
        if offsets:
            checks.append(tr(u"Перепады ID (м) {}", u"Height changes ID (m) {}").format(
                u", ".join(offsets)))
        if (parts and len(set(c.level_ids.values()) - {None}) > 1 and
                not any(k in ("shaft", "shaft_clearance") for p in row["paths"] for _, k in p.parts)):
            checks.append(tr(u"Разные уровни без шахты", u"Different levels without a shaft"))
        if parts and c.route_ids:
            used = set(i for p in row["paths"] for i in p.edge_ids)
            unused = len(set(c.route_ids) - used)
            if unused:
                checks.append(tr(u"Вне пути линий цепи {}", u"Assigned lines outside path {}").format(unused))
        if row.get("gap_reason"):
            checks.append(gap_reasons[row["gap_reason"]])
        if row.get("shared_drop"):
            drops += 1
            label = (tr(u"Внутри шкафа (оценка), привязка ID {}", u"Inside cabinet (estimate), anchor ID {}")
                     if row.get("inside_panel") else
                     tr(u"Общий подвод (оценка), привязка ID {}", u"Shared drop (estimate), anchor ID {}"))
            checks.append(label.format(u", ".join(str(i) for i in row["shared_drop"])))
        if row.get("tap_legs"):
            checks.append(tr(u"Общие подводы между приборами, пар {}", u"Shared drops between device pairs {}").format(
                len(row["tap_legs"])))
        if row.get("by_type"):
            checks.append(tr(u"Сеть по типу цепи", u"Network by circuit type"))
        if row.get("mezzanine"):
            junctions += 1
            checks.append(tr(u"Переходы на антресоль (оценка) {}", u"Mezzanine transitions (estimate) {}").format(
                row["mezzanine"]))
        if row.get("transition"):
            checks.append(tr(u"По концам линий цепи", u"Assigned line ends"))
        if row.get("junction"):
            junctions += 1
            checks.append(tr(u"Стык трасс (оценка), ID {} и {}", u"Estimated junction, IDs {} and {}").format(
                *row["junction"]))
        if row.get("clearance"):
            checks.append(tr(u"По допуску шахты", u"Shaft allowance"))
        rows.append([str(c.circuit_id), str(c.source_id or "-"), c.system_kind] + values +
                    [row.get("network", ""), status,
                     u", ".join(str(i) for i in row["failed"] or c.device_ids if i is not None),
                     u" / ".join(legs),
                     u" → ".join(u"({:.2f}, {:.2f}, {:.2f})".format(*[x*FT_TO_M for x in p])
                                 for p in row.get("gap", row.get("transition", []))), route_text(row) if parts else "",
                     u" / ".join(elevation), c.number] + extra + [u" · ".join(checks)])
    summary = tr(u"Всего цепей {} · по графу {} · без расчёта {}",
                 u"Circuits {} · routed {} · unresolved {}")
    ok = sum(r[10] == "OK" for r in rows)
    reserves = sum(r[10] == statuses["reserve"] for r in rows)
    summary = summary.format(len(rows), ok, len(rows)-ok-reserves)
    fields = sorted({name for row in results for name in row["circuit"].address_fields})
    if fields:
        summary += tr(u" · адрес устройств — {}", u" · device address — {}").format(u", ".join(fields))
    elif any(row["circuit"].system_kind in FIRE_SYSTEMS and not row["circuit"].auxiliary for row in results):
        summary += tr(u" · проверьте параметр «Адрес устройства» через Shift+клик",
                      u" · check the device address parameter with Shift+click")
    if reserves:
        summary += tr(u" · резервных портов {}", u" · spare ports {}").format(reserves)
    detours = sum(1 for r in results if r.get("detours"))
    if detours:
        summary += tr(u" · проверить обходы в цепях {}", u" · review detours in {} circuits").format(detours)
    if junctions:
        summary += tr(u" · оценочных стыков в цепях {}", u" · circuits with estimated junctions {}").format(junctions)
    if drops:
        summary += tr(u" · оценок общего подвода в расчёте {}", u" · shared drop estimates included {}").format(drops)
    factors = next((r["factors"] for r in results if "factors" in r), None)
    if factors:
        summary += tr(u" · СКС с запасом (лоток и прочее ×{}, труба ×{}, вертикаль ×{})",
                      u" · SCS incl. extra (tray and other ×{}, pipe ×{}, vertical ×{})").format(*factors)
    percent = next((r["stock_percent"] for r in results if "stock_percent" in r), None)
    if percent is not None:
        summary += tr(u" · запас {}%", u" · extra {}%").format(percent)
    return columns, rows, summary
