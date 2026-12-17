# -*- coding: utf-8 -*-
from lowlife.scs_circuits import FT_TO_M, find_closest_pair_between_sets
from lowlife.service_circuit_graph import attachment_options, _distance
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
            if total > 1e-6 and all(not p.edge_ids for p in row["paths"]):
                row["status"] = "leads_only"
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


def calculate_document(doc, options=None, selected=None):
    from Autodesk.Revit.DB import ElementId
    from lowlife.params import get_string_param
    from lowlife.service_circuit_runtime import build_document_graph, collect_electrical_circuits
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
        c.network = {"SCS": "data", "SKUD": "security", "SPS": "fire", "SOUE": "call", u"СПА": "fire", u"АУГПТ": "fire"}.get(
            system, NETWORKS.get(c.system_kind))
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
    graph = build_document_graph(doc, options=options)
    limits = (options["horizontal"] / FT_TO_M, options["vertical"] / FT_TO_M)
    rows = {}
    for key, network in list(graph.networks.items()) + [("physical", graph)]:
        group = [c for c in circuits if c.network == key or
                 (key == "physical" and rows.get(c.circuit_id, {}).get("status") != "ok")]
        for row in calculate_circuit_paths(network, group, points, *limits):
            i = row["circuit"].circuit_id
            if (i not in rows or row["status"] == "ok" or (rows[i]["status"] == "off_route" and row["status"] in ("leads_only", "no_path"))
                    or (row["status"] == "leads_only" and rows[i]["status"] == "no_path")):
                row["network"] = key
                rows[i] = row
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
               tr(u"Участки, м", u"Legs, m"), tr(u"Разрыв / точки вне допуска XYZ, м", u"Gap / outliers XYZ, m"),
               tr(u"ID участков", u"Edge IDs"), tr(u"Перепад высоты", u"Elevation change"),
               tr(u"Номер цепи", u"Circuit number"), tr(u"Проверить переход", u"Check transition")]
    statuses = {"reserve": tr(u"Резервный порт", u"Spare port"),
                "no_path": tr(u"Разрыв трассы", u"Disconnected"),
                "off_route": tr(u"Вне допуска", u"Outside tolerance"),
                "order": tr(u"Проверьте адреса шлейфа", u"Check loop addresses"),
                "zero_path": tr(u"Нулевая длина", u"Zero length"),
                "missing_endpoint": tr(u"Нет координат", u"Missing coordinates"),
                "leads_only": tr(u"Только подводы", u"Leads only")}
    rows = []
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
        rows.append([str(c.circuit_id), str(c.source_id or "-"), c.system_kind] + values +
                    [row.get("network", ""), status,
                     u", ".join(str(i) for i in row["failed"] or c.device_ids if i is not None),
                     u" / ".join(legs),
                     u" → ".join(u"({:.2f}, {:.2f}, {:.2f})".format(*[x*FT_TO_M for x in p])
                                 for p in row.get("gap", [])), route_text(row) if parts else "",
                     u" / ".join(elevation), c.number,
                     tr(u"По допуску шахты", u"Shaft allowance") if row.get("clearance") else ""])
    summary = tr(u"Всего цепей {} · по графу {} · без расчёта {}",
                 u"Circuits {} · routed {} · unresolved {}")
    ok = sum(r[10] == "OK" for r in rows)
    return columns, rows, summary.format(len(rows), ok, len(rows)-ok)
