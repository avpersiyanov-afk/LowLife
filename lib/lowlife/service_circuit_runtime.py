# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_adapters import (
    CircuitRecord, element_point, collect_element_points, infer_system,
    SCS_NETWORK, SKUD_NETWORK, FIRE_SYSTEMS, FIRE_NETWORKS)


SYSTEM_NETWORKS = {"SCS": "data", "SKUD": "security", "SPS": "fire", "SOUE": "call",
                   u"СПА": "fire", u"АУГПТ": "fire"}


def route_family(family, system, families, siblings):
    """Match configured families first. Only the discipline token may vary."""
    for name in sorted(families, key=len, reverse=True):
        if name in family:
            prefix, sep, token = name.rpartition("_")
            if prefix and sep and token:
                pos = family.index(name) + len(prefix) + 1
                siblings.add((family[:pos], family[pos + len(token):]))
            return families[name]
    key = SYSTEM_NETWORKS.get(system, {u"СОТС": "security", u"РФ": "data"}.get(system))
    if key:
        for head, tail in siblings:
            token = family[len(head):len(family)-len(tail)]
            if family.startswith(head) and family.endswith(tail) and token and "_" not in token:
                return next((v for v in families.values() if v[0] == key), None)


def collect_route_curves(doc, shafts=None, options=None, shaft_names=None, skipped=None):
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory, LocationCurve, Level
    from lowlife.fire_boxes import connectors, coords
    from lowlife.geometry import get_curve_data, get_element_level
    from lowlife import route_lines_settings as settings
    from lowlife.scs import safe_element_name, get_workset_name
    from lowlife.service_circuit_adapters import infer_system
    config = settings.get_settings_silent()
    families = {}
    for key, _, _ in settings.PANELS:
        name = config[settings.family_key(key)].strip().lower()
        if name:
            families[name] = (key, {config[settings.type_key(key, role)]: role
                                    for role, _, _ in settings.ROLES})
    curves = []
    # Register configured patterns before resolving related route families.
    siblings = set()
    candidates = []
    lines = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_GenericModel)
    for el in lines.WhereElementIsNotElementType():
        symbol = getattr(el, "Symbol", None)
        if symbol is None:
            continue
        family = symbol.FamilyName.lower()
        if shafts is not None and options and options.get("shaft_family") and options["shaft_family"].lower() in family:
            from lowlife.service_circuit_risers import shaft_matches_type
            name = safe_element_name(symbol)
            if shaft_matches_type(name, [v.strip() for v in options["shaft_types"].split(",")]):
                box = el.get_BoundingBox(None)
                if box:
                    shafts.append((id_value(el.Id), coords(box.Min), coords(box.Max)))
                    if shaft_names is not None:
                        shaft_names[id_value(el.Id)] = name
            continue
        if not isinstance(el.Location, LocationCurve):
            continue
        candidates.append((el, family, route_family(family, None, families, siblings)))
    for el, family, match in candidates:
        system = infer_system("", get_workset_name(el))
        match = match or route_family(family, system, families, siblings)
        if not match:
            if skipped is not None and system:
                skipped.setdefault(("family", family), []).append(id_value(el.Id))
            continue
        key, types = match
        title = safe_element_name(el.Symbol) or u""
        matches = [label for label in types if label and label in title]
        if not matches and title.startswith(u"Поток в "):
            alias = title.replace(u"Поток в ", u"Линия в ", 1)
            matches = [label for label in types if label and label == alias]
        if not matches:
            if skipped is not None:
                skipped.setdefault(("type", family + u" / " + title), []).append(id_value(el.Id))
            continue
        role = types[max(matches, key=len)]
        curve = el.Location.Curve
        _, start, end = get_curve_data(el, None)
        if start is None or end is None:
            continue
        a, b = curve.GetEndPoint(0), curve.GetEndPoint(1)
        # A line hosted on a level can have an invalid LevelId. Conversely,
        # a placement plane on a linked face is not a storey.
        level = el.Host if isinstance(el.Host, Level) else get_element_level(doc, el)
        curves.append({"id": id_value(el.Id), "p0": coords(start),
                       "p1": coords(end), "length": curve.Length,
                       "workset": system or id_value(el.WorksetId),
                       "workset_id": id_value(el.WorksetId),
                       "level_id": id_value(level.Id) if level else None,
                       "host_z": a.Z if abs(a.Z-b.Z) < 1e-6 else None,
                       "install": role, "network": key})
    for category, install in ((BuiltInCategory.OST_CableTray, "tray"),
                              (BuiltInCategory.OST_Conduit, "pipe")):
        for el in FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType():
            if not isinstance(el.Location, LocationCurve):
                continue
            curve = el.Location.Curve
            curves.append({"id": id_value(el.Id), "p0": coords(curve.GetEndPoint(0)),
                           "p1": coords(curve.GetEndPoint(1)), "length": curve.Length,
                           "install": install})

    # Use connected ports only. A fitting joins the runs on either side of it.
    for category, install in ((BuiltInCategory.OST_CableTrayFitting, "tray"),
                              (BuiltInCategory.OST_ConduitFitting, "pipe")):
        for el in FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType():
            ports = [c.Origin for c in connectors(el) if c.IsConnected]
            if len(ports) < 2:
                continue
            center = getattr(el.Location, "Point", None)
            if center is None:
                continue
            for port in ports:
                curves.append({"id": id_value(el.Id), "p0": coords(port),
                               "p1": coords(center), "length": port.DistanceTo(center),
                               "install": install})
    return curves


def panel_circuit_ids(doc, selection):
    """Only direct outgoing circuits of explicitly selected panel instances."""
    from lowlife.level_assign import _systems
    result = set()
    for eid in selection:
        panel = doc.GetElement(eid)
        if panel is None:
            continue
        _, outgoing = _systems(panel)
        for circuit in outgoing:
            source = circuit.BaseEquipment
            if source is not None and id_value(source.Id) == id_value(panel.Id):
                result.add(id_value(circuit.Id))
    return result


def collect_electrical_circuits(doc, points=None):
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory
    from lowlife.scs import get_workset_name
    from lowlife.geometry import get_element_level
    levels = {}
    records = []
    generic = int(BuiltInCategory.OST_GenericModel)
    equipment = int(BuiltInCategory.OST_ElectricalEquipment)
    systems = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ElectricalCircuit)
    for circuit in systems.WhereElementIsNotElementType():
        elements, route_ids = [], []
        for element in circuit.Elements:
            if element.Category and id_value(element.Category.Id) == generic:
                route_ids.append(id_value(element.Id))
            else:
                elements.append(element)
        source = circuit.BaseEquipment
        if source is not None and source.Category and id_value(source.Category.Id) == generic:
            source = None
        elif source is None:
            panels = [e for e in elements if e.Category and id_value(e.Category.Id) == equipment]
            if len(panels) == 1 and len(elements) > 1:
                source = panels[0]
        source_id = id_value(source.Id) if source is not None else None
        devices = [e for e in elements if id_value(e.Id) != source_id]
        record = CircuitRecord(str(circuit.SystemType), id_value(circuit.Id), source_id,
                               [id_value(e.Id) for e in devices])
        record.workset = get_workset_name(circuit)
        record.workset_id = id_value(circuit.WorksetId)
        for element in [source] + devices:
            if element is None:
                continue
            key = id_value(element.Id)
            if points is not None and key not in points:
                points[key] = element_point(element)
            if key not in levels:
                level = get_element_level(doc, element)
                levels[key] = id_value(level.Id) if level else None
            record.level_ids[key] = levels[key]
            if key != source_id:
                record.device_worksets[key] = id_value(element.WorksetId)
        record.route_ids = route_ids
        record.number = circuit.CircuitNumber or ""
        records.append(record)
    return records


def configure_fire_routes(doc, circuits, points, options):
    """Use the whole panel/loop even when only one circuit is selected."""
    from Autodesk.Revit.DB import BuiltInCategory, ElementId, FilteredElementCollector
    from lowlife.fire_alarm import is_isolator
    from lowlife.fop_catalog import CATALOG
    from lowlife.geometry import get_element_level
    from lowlife.params import get_string_param
    from lowlife.scs import get_workset_name
    from lowlife.service_circuit_adapters import configure_circuit, expand_loops, loop_span, link_circuit_branches
    from lowlife.fire_alarm import parse_panel_address
    from lowlife.service_circuit_adapters import normalize_system_kind
    from lowlife.documentation_check_settings import SETTINGS as audit_settings
    kit = audit_settings.get_settings_silent().get("sheet_kit_param")
    from lowlife.params import param_to_text
    configured = (options.get("device_address_param") or u"").strip()
    suffix = next(spec.example.lower() for spec in CATALOG if spec.key == "device_address_param")
    addresses, systems, devices, fields = {}, {}, {}, {}
    ambiguous = set()

    def read_device(i, device):
        if i in addresses:
            return
        matches = (list(device.GetParameters(configured)) if configured else
                   [p for p in device.Parameters if p.Definition.Name.lower().endswith(suffix)])
        addresses[i] = u""
        if len(matches) == 1:
            fields[i] = matches[0].Definition.Name
            addresses[i] = param_to_text(matches[0]).strip()
        elif matches:
            ambiguous.add(i)

    for c in circuits:
        for i in [c.source_id] + c.device_ids:
            if i is not None and i not in addresses:
                read_device(i, doc.GetElement(ElementId(i)))
    loops = [c for c in circuits if c.electrical_kind == "FIREALARM" and c.system_kind != "SOUE"]
    if loops:
        for category in (BuiltInCategory.OST_FireAlarmDevices, BuiltInCategory.OST_ElectricalEquipment,
                         BuiltInCategory.OST_ElectricalFixtures):
            for device in FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType():
                system = infer_system("", get_workset_name(device))
                if not system and kit:
                    system = normalize_system_kind(get_string_param(device, kit))
                if system not in ("SPS", u"СПА"):
                    continue
                i = id_value(device.Id)
                read_device(i, device)
                if loop_span(addresses[i]):
                    systems[i], devices[i] = system, device
    isolators = {c.source_id for c in loops if c.source_id is not None
                 and is_isolator(doc.GetElement(ElementId(c.source_id)))}
    feeds = {c.source_id for c in circuits if c.system_kind == "SOUE"}
    for c in circuits:
        # A controlled valve or cabinet belongs to its module's output. A mark
        # from a different discipline cannot make it a loop member.
        panel = parse_panel_address(addresses.get(c.source_id), allow_prefix=True)
        auxiliary = False
        if c.system_kind in (u"СПА", "SPA"):
            # A panel can feed an addressed device from another loop. Such a
            # connection is not the start of that device's address sequence.
            spans = [loop_span(addresses[i]) for i in c.device_ids]
            source = loop_span(addresses.get(c.source_id))
            loop = ((c.source_id in isolators and
                     (not source or all(not s or s[0] == source[0] for s in spans))) or
                    (panel is not None and all(not s or s[0][0] == panel for s in spans)))
            auxiliary = c.electrical_kind != "FIREALARM" or not loop
        relays = [i for i in c.device_ids if i in feeds and addresses.get(i, u"").count(u".") == 1]
        split = (c.system_kind == "SOUE" and len(relays) == 1 and len(c.device_ids) > 2
                 and all(addresses.get(i, u"").count(u".") >= 2 for i in c.device_ids if i not in relays))
        if split:
            c.downstream = relays[0]
            c.device_ids.remove(relays[0])
        configure_circuit(c, c.system_kind, addresses, options["ring"] == "yes", auxiliary=auxiliary)
        if split:
            if not c.pairs:
                chain = [c.source_id] + c.device_ids
                c.pairs = list(zip(chain, chain[1:]))
            c.device_ids.extend(relays)
            c.pairs.append((c.source_id, relays[0]))
    expand_loops([c for c in loops if not c.auxiliary], addresses, systems, isolators)
    for c in loops:
        if c.added_devices and not c.order_error:
            configure_circuit(c, c.system_kind, addresses, c.ring)
    link_circuit_branches(circuits, addresses)
    for c in circuits:
        if c.auxiliary:
            continue
        c.address_fields = sorted({fields[i] for i in c.device_ids if i in fields})
        c.ambiguous_addresses = sorted(ambiguous.intersection(c.device_ids))
        if c.ambiguous_addresses:
            c.missing_addresses = [i for i in c.missing_addresses if i not in ambiguous]
        if len(c.device_ids) == 1 and not c.ambiguous_addresses and not addresses[c.device_ids[0]]:
            c.missing_addresses = list(c.device_ids)
    for c in loops:
        for i in c.added_devices:
            device = devices[i]
            if i not in points:
                points[i] = element_point(device)
            level = get_element_level(doc, device)
            c.level_ids[i] = id_value(level.Id) if level else None
            c.device_worksets[i] = id_value(device.WorksetId)


def verified_drop_ports(doc, circuit, points, inside=False):
    """Confirm a unique load port and an unambiguous panel origin on one level."""
    from Autodesk.Revit.DB import ElementId
    from lowlife.fire_boxes import connectors, coords
    from lowlife.service_circuit_graph import _distance
    if circuit.route_ids or len(circuit.device_ids) != 1 or circuit.source_id is None:
        return False
    panel = doc.GetElement(ElementId(circuit.circuit_id)).BaseEquipment
    load = doc.GetElement(ElementId(circuit.device_ids[0]))
    if (panel is None or load is None or id_value(panel.Id) != circuit.source_id
            or panel.LevelId != load.LevelId or id_value(panel.LevelId) < 0):
        return False
    source = points[circuit.source_id]
    target = points[circuit.device_ids[0]]
    try:
        if inside:
            from Autodesk.Revit.DB import BuiltInCategory, Outline
            if (circuit.network != SCS_NETWORK or not panel.Category or
                    id_value(panel.Category.Id) != int(BuiltInCategory.OST_ElectricalEquipment)):
                return False
            outer, inner = panel.get_BoundingBox(None), load.get_BoundingBox(None)
            if not outer or not inner:
                return False
            bounds = Outline(outer.Min, outer.Max)
            if not (bounds.Contains(inner.Min, 1e-6) and bounds.Contains(inner.Max, 1e-6)):
                return False
        origins = [coords(con.Origin) for con in connectors(panel)]
        ports = [coords(con.Origin) for con in connectors(load)
                 if any(id_value(ref.Owner.Id) == circuit.circuit_id for ref in con.AllRefs)]
        return (bool(origins) and all(_distance(source, p) < 1e-5 for p in origins)
                and len(ports) == 1 and _distance(target, ports[0]) < 1e-5)
    except Exception:
        # A family with an inaccessible connector cannot confirm this branch.
        return False


def shaft_network(key, system):
    """Keep distinct riser sets even when two systems use the same line family."""
    if not key:
        return key
    fire = system in FIRE_SYSTEMS
    if fire == (key in FIRE_NETWORKS):
        return key
    return key + ("/SPZ" if fire else "/SB")


def build_document_graph(doc, tolerance=0.01, options=None, circuits=(), points=None,
                         curves=None, shafts=None, shaft_names=None):
    from lowlife.service_circuit_settings import SETTINGS
    from collections import defaultdict
    from lowlife.service_circuit_risers import shaft_edges, offset_edges, shaft_matches_type
    from lowlife.scs_circuits import FT_TO_M
    options = options or SETTINGS.get_settings_silent()
    if shafts is None:
        shafts = []
    if shaft_names is None:
        shaft_names = {}
    skipped = {}
    if curves is None:
        curves = collect_route_curves(doc, shafts, options, shaft_names, skipped)
    networks = defaultdict(list)
    by_id = {}
    for curve in curves:
        networks[curve.get("network")].append(curve)
        if curve.get("network"):
            by_id[curve["id"]] = curve
    sources = defaultdict(set)
    scs = [e for e in networks.get("data", ()) if e.get("workset") == "SCS"]
    if scs:
        # Separate before splitting crossings or constructing shaft edges.
        networks[SCS_NETWORK] = scs
    security = networks.get("security", ())
    if any(e.get("workset") == "SKUD" for e in security):
        networks[SKUD_NETWORK] = [e for e in security if e.get("workset") == "SKUD"
                                  or isinstance(e.get("workset"), int)]
    from lowlife.service_circuit_calculator import NETWORKS
    for circuit in circuits:
        system = circuit.system_kind
        if not circuit.network:
            system = infer_system(system, circuit.workset)
            circuit.network = SYSTEM_NETWORKS.get(system, NETWORKS.get(circuit.electrical_kind))
        assigned = set(by_id[i]["network"] for i in circuit.route_ids if i in by_id)
        use_assigned = len(assigned) == 1 and options.get("system") == "auto"
        if use_assigned:
            circuit.network = next(iter(assigned))
        if scs and circuit.network == "data" and system == "SCS" and not circuit.route_ids:
            circuit.network = SCS_NETWORK
        if SKUD_NETWORK in networks and circuit.network == "security" and system == "SKUD":
            circuit.network = SKUD_NETWORK
        for key in (circuit.network, NETWORKS.get(circuit.electrical_kind)):
            if key and key in networks and shaft_names:
                variant = shaft_network(key, system)
                if variant not in networks:
                    networks[variant] = list(networks[key])
        if shaft_names:
            circuit.network = shaft_network(circuit.network, system)
        levels = set(circuit.level_ids.values()) - {None}
        if use_assigned or (circuit.network == SKUD_NETWORK and len(levels) > 1):
            point = points.get(circuit.source_id) if points else None
            if point is not None:
                sources[circuit.network].add(tuple(point))
    used = set()
    groups = {}
    for i, name in shaft_names.items():
        matches = [k for k in (u"СПЗ", u"СБ") if shaft_matches_type(name, [k])]
        if len(matches) == 1:
            groups[i] = matches[0]
    if None in networks:
        networks["physical/SPZ"] = list(networks[None])
    for network, curves in networks.items():
        fire = network in FIRE_NETWORKS or (network or "").endswith("/SPZ")
        required = u"СПЗ" if fire else u"СБ"
        allowed = [s for s in shafts if not shaft_names or groups.get(s[0]) == required]
        # Physical trays are split by shaft class as well.
        links = shaft_edges(curves, allowed, options["shaft_margin"] / FT_TO_M,
                            options.get("shaft_clearance", 0.0) / FT_TO_M, sources[network],
                            options.get("junction", 0.0) / FT_TO_M if network == SCS_NETWORK and shaft_names else 0.0)
        used.update(link["id"] for link in links if link["id"] in groups or not shaft_names)
        curves.extend(offset_edges(curves))
        curves.extend(links)
    graph = build_graph(networks.pop(None, []), tolerance)
    graph.fire_physical = build_graph(networks.pop("physical/SPZ", []), tolerance)
    graph.shafts = shafts
    graph.mezzanines = set()
    if doc is not None and any(c.system_kind in FIRE_SYSTEMS for c in circuits):
        from collections import defaultdict
        from lowlife.geometry import get_document_levels
        from lowlife.service_circuit_risers import mezzanine_pairs
        levels = get_document_levels(doc)
        graph.mezzanines = mezzanine_pairs({id_value(e.Id): e.Name for e in levels})
        heights = defaultdict(list)
        for level in levels:
            heights[round(level.ProjectElevation, 4)].append(id_value(level.Id))
        for line in by_id.values():
            if line.get("workset") == "SPS" and line.get("level_id") is None and line.get("host_z") is not None:
                ids = heights[round(line["host_z"], 4)]
                if len(ids) == 1 and any(ids[0] in pair for pair in graph.mezzanines):
                    line["level_id"] = ids[0]
        elevations = {id_value(e.Id): e.ProjectElevation for e in levels}
        for c in circuits:
            if c.system_kind != "SOUE" or not c.route_ids:
                continue
            base = c.level_ids.get(c.source_id)
            if base not in elevations or not all(i in by_id and by_id[i].get("level_id") == base
                    and by_id[i].get("workset") == "SOUE" for i in c.route_ids):
                continue
            for i in c.device_ids:
                upper = c.level_ids.get(i)
                if frozenset((base, upper)) in graph.mezzanines and elevations[upper] > elevations[base]:
                    c.mezzanine_leads[i] = (base, elevations[upper] - elevations[base])
    graph.shaft_groups = groups
    graph.used_shafts = used
    graph.networks = {key: build_graph(curves, tolerance, intersections=True) for key, curves in networks.items()}
    if options.get("shared_drop", "yes") == "yes":
        for key in FIRE_NETWORKS:
            if key in graph.networks:
                graph.networks[key].spa_tap_limit = options.get("spa_tap", 0.5) / FT_TO_M
    if "call" in graph.networks:
        graph.networks["call"].allow_mezzanine_leads = True
    graph.skipped_lines = skipped
    graph.route_lines = by_id
    return graph
