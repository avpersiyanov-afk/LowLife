# -*- coding: utf-8 -*-
from lowlife.scs_circuits import FT_TO_M, find_closest_pair_between_sets
from lowlife.service_circuit_graph import attachment_options, shared_run, _distance
from lowlife.service_circuit_lengths import classify_lengths
from lowlife.service_circuit_routes import route_sequence


def calculate_circuit_paths(graph, circuits, point_by_id, snap_tolerance=1.5 / FT_TO_M,
                            vertical_tolerance=3.0 / FT_TO_M):
    # Project once per element before searching. All paths see the same cuts.
    circuits = list(circuits)
    snaps = {}
    for circuit in circuits:
        for key in [circuit.source_id] + circuit.device_ids:
            point = point_by_id.get(key)
            if point is not None and key not in snaps:
                snaps[key] = attachment_options(graph, point, snap_tolerance, vertical_tolerance)

    gaps = {}
    members = {}
    results = []
    for circuit in circuits:
        ids = [circuit.source_id] + circuit.device_ids
        row = {"circuit": circuit, "paths": [], "length": None,
               "status": "missing_endpoint", "failed": [i for i in ids if i not in snaps]}
        results.append(row)
        if circuit.reserve:
            row.update(status="reserve", failed=circuit.device_ids)
            continue
        if circuit.order_error:
            row.update(status="order", failed=circuit.device_ids)
            continue
        if row["failed"] or not circuit.device_ids:
            continue
        row["failed"] = [i for i in ids if not snaps[i]]
        if row["failed"]:
            row["status"] = "off_route"
            row["gap"] = [point_by_id[i] for i in row["failed"]]
            continue

        if circuit.route_mode == "sequence":
            chain = ids + ([ids[0]] if circuit.ring else [])
            pairs = zip(chain, chain[1:])
        else:
            pairs = [(ids[0], device) for device in ids[1:]]
        total = 0.0
        row["leads"] = []
        for start, end in pairs:
            common = set(snaps[start]).intersection(snaps[end])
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
            if len(ids) == 2 and a == b and min(drop_a, drop_b) >= 1e-6:
                alternative = shared_run(graph, point_by_id[start], point_by_id[end],
                                         snap_tolerance, vertical_tolerance)
                if alternative:
                    (a, drop_a), (b, drop_b) = alternative
            row["leads"].append(drop_a + drop_b)
            paths, length = route_sequence(graph, a, [b])
            row["paths"].extend(paths)
            if length is None:
                row["failed"] = [start, end]
                row["status"] = "no_path"
                break
            total += length + drop_a + drop_b
        else:
            row["status"] = "ok" if total > 1e-6 else "zero_path"
            if total > 1e-6 and not any(kind not in ("shaft", "shaft_clearance", "step")
                                        for path in row["paths"] for _, kind in path.parts):
                row["status"] = "leads_only"
                row["gap"] = [p.node_ids[0] for p in row["paths"] if p.node_ids]
            if row["status"] == "ok":
                parts = [part for path in row["paths"] for part in path.parts]
                parts.extend((lead, "pipe") for lead in row["leads"])
                row["clearance"] = any(kind == "shaft_clearance" for _, kind in parts)
                row["parts"] = classify_lengths(parts, unknown_as=None)
                row["length"] = total
    return results


# Revit ElectricalSystemType -> route-line panel. Never join separate networks
# just because their projections happen to coincide.
NETWORKS = {"NURSECALL": "call", "SECURITY": "security", "DATA": "data",
            "TELEPHONE": "data", "FIREALARM": "fire", "CONTROLS": "control"}


def calculate_assigned_transition(circuit, lines, points, limits, margin):
    """Try a single unambiguous change of level on this circuit's own lines."""
    from lowlife.service_circuit_graph import build_graph
    from lowlife.service_circuit_risers import offset_edges
    from lowlife.tray_connection_core import horizontal_distance
    if margin <= 0:
        return None
    curves = [lines[i] for i in circuit.route_ids if i in lines]
    if len(curves) < 2 or any(e["network"] != circuit.network for e in curves):
        return None
    runs = curves + offset_edges(curves)
    graph = build_graph(runs, intersections=True)
    ends = {}
    for node, links in graph.neighbors.items():
        if len(links) == 1:
            edge = lines[links[0][1]["id"]]
            if edge.get("host_z") is not None:
                ends[node] = edge
    candidates = []
    for p, a in ends.items():
        for q, b in ends.items():
            if (a["host_z"] < b["host_z"] and p[2] < q[2] and
                    a["workset"] == b["workset"] and graph.components[p] != graph.components[q]
                    and horizontal_distance(p, q) <= margin):
                candidates.append((p, q, a["id"]))
    if len(candidates) != 1:
        return None
    p, q, edge_id = candidates[0]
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


def calculate_shared_drop(graph, row, points):
    """Split overlapping leads at the branch, only for a verified terminal pair."""
    from lowlife.service_circuit_graph import build_graph
    from lowlife.tray_connection_core import horizontal_distance
    c = row["circuit"]
    if (row["status"] != "leads_only" or len(c.device_ids) != 1 or c.route_ids
            or not row["paths"] or any(p.edge_ids for p in row["paths"])):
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
    if horizontal_distance(start, end) <= tol:
        end = (start[0], start[1], end[2])
        turn = (start[0], anchor[1], anchor[2])
    else:
        axes = [i for i in (0, 1) if abs(start[i]-end[i]) <= tol]
        if len(axes) != 1:
            return None
        axis = axes[0]
        along = 1 - axis
        if (start[along]-anchor[along]) * (end[along]-anchor[along]) <= 0:
            return None
        end = end[:axis] + (start[axis],) + end[axis+1:]
        turn = anchor[:axis] + (start[axis],) + anchor[axis+1:]
    # Model both leads independently. The graph cuts the longer one at the
    # shorter one's end. No edge is added directly between equipment origins.
    runs = []
    for key, point in ((c.source_id, start), (c.device_ids[0], end)):
        bend = (point[0], point[1], anchor[2])
        for a, b in ((anchor, turn), (turn, bend), (bend, point)):
            if _distance(a, b) > 1e-6:
                runs.append(dict(id="D{}".format(key), p0=a, p1=b,
                                 install="pipe", length=_distance(a, b)))
    local = build_graph(runs, tolerance=1e-7)
    paths, length = route_sequence(local, start, [end], ring=c.ring)
    if (not length or not paths or paths[0].length <= tol
            or paths[0].length >= sum(e["length"] for e in runs) - tol):
        return None
    parts = classify_lengths([v for p in paths for v in p.parts], unknown_as=None)
    return dict(row, status="ok", paths=paths, leads=[0.0] * len(paths), length=length,
                parts=parts, shared_drop=ids, gap=paths[0].node_ids)


def retry_system_network(graph, rows, points, limits):
    """Try the electrical type's own network in isolation after workset routing."""
    groups = {}
    for row in rows.values():
        c = row["circuit"]
        key = NETWORKS.get(c.electrical_kind)
        if (row["status"] in ("off_route", "no_path", "leads_only") and not c.route_ids
                and key != c.network and key in graph.networks):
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
        if row["status"] != "no_path":
            continue
        if (row["network"] != c.network or c.network not in graph.networks
                or len(row["failed"]) != 2):
            row["gap_reason"] = "physical"
            continue
        h = graph.networks[c.network]
        key = (c.network, c.system_kind)
        if key not in cache:
            cache[key] = junction_candidates(h, graph.route_lines, c.system_kind, margin)
        left, right = [attachment_options(h, points[i], *limits) for i in row["failed"]]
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


def calculate_document(doc, options=None, selected=None):
    from Autodesk.Revit.DB import ElementId
    from lowlife.params import get_string_param
    from lowlife.service_circuit_runtime import SYSTEM_NETWORKS, build_document_graph, collect_electrical_circuits
    from lowlife.service_circuit_adapters import configure_circuit, infer_system
    from lowlife.service_circuit_settings import SETTINGS
    options = options or SETTINGS.get_settings_silent()
    points = {}
    circuits = collect_electrical_circuits(doc, points)
    if selected is not None:
        circuits = [c for c in circuits if c.circuit_id in selected]
    from lowlife.scs import is_excluded_device
    from lowlife.scs_settings import get_settings_silent
    excluded = get_settings_silent().get("excluded_device_keywords") or [u"резерв"]
    from lowlife.fop_catalog import CATALOG
    example = next(spec.example for spec in CATALOG if spec.key == "device_address_param")
    for c in circuits:
        system = options["system"]
        if system == "auto":
            system = infer_system(c.system_kind, c.workset)
        c.network = SYSTEM_NETWORKS.get(system, NETWORKS.get(c.system_kind))
        if system == "SCS" and c.device_ids:
            c.reserve = all(is_excluded_device(doc.GetElement(ElementId(i)), excluded)
                            for i in c.device_ids)
        addresses = {}
        name = options.get("device_address_param")
        if system in ("SPS", "SOUE") and len(c.device_ids) > 1:
            for i in c.device_ids:
                device = doc.GetElement(ElementId(i))
                names = [name] if name else [p.Definition.Name for p in device.Parameters
                                            if p.Definition.Name.lower().endswith(example.lower())]
                if len(names) == 1:
                    addresses[i] = get_string_param(device, names[0])
        configure_circuit(c, system, addresses, options["ring"] == "yes")
    graph = build_document_graph(doc, options=options, circuits=circuits, points=points)
    limits = (options["horizontal"] / FT_TO_M, options["vertical"] / FT_TO_M)
    rows = {}
    for key, network in list(graph.networks.items()) + [("physical", graph)]:
        group = [c for c in circuits if c.network == key or
                 (key == "physical" and rows.get(c.circuit_id, {}).get("status") != "ok")]
        for row in calculate_circuit_paths(network, group, points, *limits):
            i = row["circuit"].circuit_id
            if key != "physical" and row["status"] == "no_path":
                row = calculate_assigned_transition(
                    row["circuit"], graph.route_lines, points, limits,
                    options.get("assigned_transition", 0.15) / FT_TO_M) or row
            if (i not in rows or row["status"] == "ok" or (rows[i]["status"] == "off_route" and row["status"] in ("leads_only", "no_path"))
                    or (row["status"] == "leads_only" and rows[i]["status"] == "no_path")):
                row["network"] = key
                rows[i] = row
    if options["system"] == "auto":
        retry_system_network(graph, rows, points, limits)
    retry_junctions(graph, rows, points, limits, options.get("junction", 0.15) / FT_TO_M)
    if options.get("shared_drop", "yes") == "yes":
        from lowlife.service_circuit_runtime import verified_drop_ports
        for c in circuits:
            row = rows[c.circuit_id]
            if row["status"] == "leads_only" and verified_drop_ports(doc, c, points):
                network = graph.networks.get(row["network"], graph)
                rows[c.circuit_id] = calculate_shared_drop(network, row, points) or row
    return [rows[c.circuit_id] for c in circuits]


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
               tr(u"Участки, м", u"Legs, m"), tr(u"Разрыв / привязка / переход XYZ, м", u"Gap / attachment / transition XYZ, m"),
               tr(u"ID участков", u"Edge IDs"), tr(u"Перепад высоты", u"Elevation change"),
               tr(u"Номер цепи", u"Circuit number"), tr(u"Проверить маршрут", u"Review route")]
    statuses = {"reserve": tr(u"Резервный порт", u"Spare port"),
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
        if c.source_id is None:
            status = tr(u"Нет панели", u"No panel")
        elif not c.device_ids:
            status = tr(u"Нет устройств", u"No devices")
        parts = row.get("parts")
        values = [u"{:.2f}".format(getattr(parts, k)*FT_TO_M) if parts else u"—"
                  for k in ("total", "tray", "pipe", "pipe_open", "box", "unknown")]
        legs = [u"{:.2f}".format((path.length+lead)*FT_TO_M)
                for path, lead in zip(row["paths"], row.get("leads", [])) if path.length is not None]
        directions = {"same": u"=", "up": u"↑", "down": u"↓", "up/down": u"↕", "unknown": u"—"}
        elevation = [directions[direction_for_path(p.node_ids, {n: n[2] for n in p.node_ids})]
                     for p in row["paths"]]
        checks = []
        if row.get("gap_reason"):
            checks.append(gap_reasons[row["gap_reason"]])
        if row.get("shared_drop"):
            drops += 1
            checks.append(tr(u"Общий подвод (оценка), привязка ID {}", u"Shared drop (estimate), anchor ID {}").format(
                u", ".join(str(i) for i in row["shared_drop"])))
        if row.get("by_type"):
            checks.append(tr(u"Сеть по типу цепи", u"Network by circuit type"))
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
                     u" / ".join(elevation), c.number, u" · ".join(checks)])
    summary = tr(u"Всего цепей {} · по графу {} · без расчёта {}",
                 u"Circuits {} · routed {} · unresolved {}")
    ok = sum(r[10] == "OK" for r in rows)
    summary = summary.format(len(rows), ok, len(rows)-ok)
    if junctions:
        summary += tr(u" · оценочных стыков в цепях {}", u" · circuits with estimated junctions {}").format(junctions)
    if drops:
        summary += tr(u" · оценок общего подвода в расчёте {}", u" · shared drop estimates included {}").format(drops)
    return columns, rows, summary
