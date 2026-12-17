# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_adapters import CircuitRecord, element_point, collect_element_points


def collect_route_curves(doc, shafts=None, options=None):
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory, LocationCurve
    from lowlife.fire_boxes import connectors, coords
    from lowlife.geometry import get_curve_data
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
    # Only configured route-line symbols supply geometry. They are never loads.
    lines = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_GenericModel)
    for el in lines.WhereElementIsNotElementType():
        symbol = getattr(el, "Symbol", None)
        if symbol is None:
            continue
        family = symbol.FamilyName.lower()
        if shafts is not None and options and options.get("shaft_family") and options["shaft_family"].lower() in family:
            from lowlife.service_circuit_risers import shaft_matches_type
            if shaft_matches_type(safe_element_name(symbol), [v.strip() for v in options["shaft_types"].split(",")]):
                box = el.get_BoundingBox(None)
                if box:
                    shafts.append((id_value(el.Id), coords(box.Min), coords(box.Max)))
            continue
        if not isinstance(el.Location, LocationCurve):
            continue
        for name, (key, types) in families.items():
            if name in family:
                title = safe_element_name(symbol) or u""
                role = types.get(title)
                if not role:
                    # Prefixed/suffixed type variants. Longest wins for exposed pipe.
                    matches = [label for label in types if label and label in title]
                    if matches:
                        role = types[max(matches, key=len)]
                if role:
                    curve = el.Location.Curve
                    _, start, end = get_curve_data(el, None)
                    if start is None or end is None:
                        continue
                    a, b = curve.GetEndPoint(0), curve.GetEndPoint(1)
                    curves.append({"id": id_value(el.Id), "p0": coords(start),
                                   "p1": coords(end), "length": curve.Length,
                                   "workset": infer_system("", get_workset_name(el)) or id_value(el.WorksetId),
                                   "host_z": a.Z if abs(a.Z-b.Z) < 1e-6 else None,
                                   "install": role, "network": key})
                break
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


def collect_electrical_circuits(doc, points=None):
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory
    from lowlife.scs import get_workset_name
    records = []
    generic = int(BuiltInCategory.OST_GenericModel)
    equipment = int(BuiltInCategory.OST_ElectricalEquipment)
    systems = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_ElectricalCircuit)
    for circuit in systems.WhereElementIsNotElementType():
        elements = [e for e in circuit.Elements if not e.Category or id_value(e.Category.Id) != generic]
        source = circuit.BaseEquipment
        if source is not None and source.Category and id_value(source.Category.Id) == generic:
            source = None
        elif source is None:
            panels = [e for e in elements if e.Category and id_value(e.Category.Id) == equipment]
            if len(panels) == 1 and len(elements) > 1:
                source = panels[0]
        source_id = id_value(source.Id) if source is not None else None
        devices = [e for e in elements if id_value(e.Id) != source_id]
        if points is not None:
            for element in [source] + devices:
                if element is not None and id_value(element.Id) not in points:
                    points[id_value(element.Id)] = element_point(element)
        record = CircuitRecord(str(circuit.SystemType), id_value(circuit.Id), source_id,
                               [id_value(e.Id) for e in devices])
        record.workset = get_workset_name(circuit)
        record.number = circuit.CircuitNumber or ""
        records.append(record)
    return records


def build_document_graph(doc, tolerance=0.01, options=None):
    from collections import defaultdict
    networks = defaultdict(list)
    from lowlife.service_circuit_risers import shaft_edges, offset_edges
    from lowlife.service_circuit_settings import SETTINGS
    from lowlife.scs_circuits import FT_TO_M
    options = options or SETTINGS.get_settings_silent()
    shafts = []
    for curve in collect_route_curves(doc, shafts, options):
        networks[curve.get("network")].append(curve)
    used = set()
    for curves in networks.values():
        links = shaft_edges(curves, shafts, options["shaft_margin"] / FT_TO_M,
                            options.get("shaft_clearance", 0.0) / FT_TO_M)
        used.update(link["id"] for link in links)
        curves.extend(offset_edges(curves))
        curves.extend(links)
    graph = build_graph(networks.pop(None, []), tolerance)
    graph.shafts = shafts
    graph.used_shafts = used
    graph.networks = {key: build_graph(curves, tolerance, intersections=True) for key, curves in networks.items()}
    return graph
