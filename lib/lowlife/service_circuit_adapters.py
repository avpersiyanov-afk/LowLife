# -*- coding: utf-8 -*-
try:
    unicode
except NameError:
    unicode = str
ALIASES = {u"СКС":"SCS",u"SCS":"SCS",u"СКУД":"SKUD",u"SKUD":"SKUD",u"СПС":"SPS",u"SPS":"SPS",u"СОУЭ":"SOUE",u"SOUE":"SOUE"}
SCS_NETWORK = "data/SCS"
SKUD_NETWORK = "security/SKUD"
FIRE_SYSTEMS = ("SPS", "SOUE", u"СПА", "SPA")
FIRE_NETWORKS = ("fire", "call", "control")
def normalize_system_kind(value):
    value = unicode(value or u"").strip().upper()
    return ALIASES.get(value, value)
def sequence_mode(system_kind):
    return normalize_system_kind(system_kind) in ("SPS", "SOUE")

def collect_element_points(doc):
    from lowlife.service_circuit_runtime import collect_electrical_circuits
    points = {}
    collect_electrical_circuits(doc, points)
    return points


def element_point(element):
    """Return a usable connection point for any Revit family instance."""
    location = getattr(element, "Location", None)
    point = getattr(location, "Point", None) if location is not None else None
    if point is None and location is not None and hasattr(location, "Curve"):
        point = location.Curve.Evaluate(0.5, True)
    if point is None:
        mep = getattr(element, "MEPModel", None)
        manager = getattr(mep, "ConnectorManager", None) if mep is not None else None
        if manager is None:
            manager = getattr(element, "ConnectorManager", None)
        connectors = getattr(manager, "Connectors", None) if manager is not None else None
        if connectors is not None:
            for connector in connectors:
                if str(getattr(connector, "ConnectorType", "")) == "Logical":
                    continue
                point = getattr(connector, "Origin", None)
                if point is not None:
                    break
    return (float(point.X), float(point.Y), float(point.Z)) if point is not None else None


class CircuitRecord(object):
    def __init__(self, system_kind, circuit_id, source_id, device_ids, route_mode="per_device", ring=False):
        self.system_kind = normalize_system_kind(system_kind)
        self.electrical_kind = self.system_kind
        self.circuit_id = circuit_id
        self.source_id = source_id
        self.device_ids = list(device_ids or [])
        self.route_mode = route_mode
        self.ring = bool(ring)
        self.order_error = False
        self.order_conflicts = []
        self.pairs = []
        self.added_devices = []
        self.address_fields = []
        self.missing_addresses = []
        self.ambiguous_addresses = []
        self.auxiliary = False
        self.main_loop = False
        self.branch_ids = []
        self.mezzanine_leads = {}
        self.downstream = None
        self.reserve = False
        self.workset = None
        self.workset_id = None
        self.level_ids = {}
        self.device_worksets = {}
        self.network = None
        self.route_ids = []
        self.via = u""
        self.number = ""

    def attachment_scope(self, key):
        if self.network and self.network != "physical":
            return self.level_ids.get(key), self.device_worksets.get(key), self.workset_id


def adapt_revit_circuits(doc, system_kind="SCS", points=None):
    from lowlife.service_circuit_runtime import collect_electrical_circuits
    records = collect_electrical_circuits(doc, points)
    for record in records:
        if system_kind:
            record.system_kind = normalize_system_kind(system_kind)
            record.route_mode = "sequence" if sequence_mode(system_kind) else "per_device"
    return records


def route_points_for_circuit(doc, circuit, point_by_id):
    return point_by_id.get(circuit.source_id), [point_by_id[i] for i in circuit.device_ids if i in point_by_id]


def infer_system(kind, workset):
    import re
    tokens = re.split(u"[^A-ZА-ЯЁ0-9]+", (workset or u"").upper())
    for name in tokens:
        if name in ALIASES:
            return ALIASES[name]
        if name in (u"СОТ", u"СОТС", u"СПА", u"АУГПТ", u"РФ"):
            return name
    return {"DATA": "SCS", "TELEPHONE": "SCS", "SECURITY": "SKUD",
            "FIREALARM": "SPS", "SPEAKERS": "SOUE"}.get(kind, kind)


def loop_span(value):
    """Numeric loop address, optionally a device occupying several slots."""
    from lowlife.fire_alarm import parse_device_address
    first, sep, last = (value or u"").strip().partition(u"-")
    address = parse_device_address(first, allow_prefix=True)
    if not address or (sep and (not last.isdigit() or int(last) < address[2])):
        return None
    return address[:2], address[2], int(last) if sep else address[2]


def link_circuit_branches(records, addresses):
    """Prove a branch by its source ID, not just by adjacent serial numbers."""
    from collections import defaultdict
    from lowlife.fire_alarm import address_suffix
    children = defaultdict(list)
    for c in records:
        if c.source_id is not None and not c.auxiliary:
            children[c.system_kind, c.source_id].append(c)
    for c in records:
        if c.auxiliary:
            continue
        members = set(c.device_ids)
        pending = list(members)
        seen = set()
        branch_ids = set(c.branch_ids)
        while pending:
            i = pending.pop()
            if i in seen:
                continue
            seen.add(i)
            for child in children[c.system_kind, i]:
                if child is c or not child.device_ids:
                    continue
                branch_ids.add(child.circuit_id)
                child.ring = False
                pending.extend(child.device_ids)
        c.branch_ids = sorted(branch_ids)
        if c.system_kind != "SOUE" or not c.order_error or not branch_ids:
            continue
        # A discontinuity in a serial line is valid if its own child circuits
        # account for every missing number, including nested branches.
        values = [addresses.get(i) or u"" for i in seen]
        prefixes = {v.rpartition(u".")[0].rpartition(u".")[0] for v in values}
        numbers = {address_suffix(v) for v in values}
        if (len(prefixes) == 1 and None not in numbers and len(numbers) == len(values)
                and max(numbers)-min(numbers)+1 == len(numbers)):
            c.order_error = False
            c.device_ids.sort(key=lambda i: address_suffix(addresses[i]))


def expand_loops(records, addresses, systems, isolators):
    """Partition main loops and isolator outputs before filtering selected circuits."""
    from collections import defaultdict
    from lowlife.fire_alarm import parse_panel_address
    spans = {}
    groups = defaultdict(list)
    for i, value in addresses.items():
        span = loop_span(value)
        if span and systems.get(i):
            spans[i] = span
            groups[systems[i], span[0]].append(i)
    branches = defaultdict(list)
    mains = defaultdict(list)
    for c in records:
        if not c.device_ids or not all(i in spans for i in c.device_ids):
            continue
        key = spans[c.device_ids[0]][0]
        if not all(spans[i][0] == key and systems.get(i) == c.system_kind for i in c.device_ids):
            continue
        src = c.source_id
        if src in spans and spans[src][0] == key and systems.get(src) == c.system_kind:
            branches[c.system_kind, key].append(c)
            c.ring = False
        elif parse_panel_address(addresses.get(src), allow_prefix=True) == key[0]:
            mains[c.system_kind, key].append(c)
    for key, ids in groups.items():
        ids.sort(key=lambda i: spans[i][1])
        outputs = branches[key]
        if len(mains[key]) > 1 or any(spans[i][2] >= spans[j][1] for i, j in zip(ids, ids[1:])):
            for c in mains[key]:
                c.order_error = True
            continue
        owners = set(i for c in outputs for i in c.device_ids)
        for c in outputs:
            low = min(spans[i][1] for i in c.device_ids)
            high = max(spans[i][2] for i in c.device_ids)
            if low <= spans[c.source_id][2]:
                c.order_conflicts = [(i, addresses[i], addresses[c.source_id]) for i in c.device_ids
                                     if spans[i][1] <= spans[c.source_id][2]]
                c.order_error = True
                continue
            between = [i for i in ids if low <= spans[i][1] <= high]
            extra = [i for i in between if i not in c.device_ids]
            if (c.source_id not in isolators or any(len(m.device_ids) > 1 for m in mains[key])
                    or any(i in owners or i in isolators for i in extra)):
                continue
            c.added_devices = extra
            owners.update(extra)
            c.device_ids = between
        for c in mains[key]:
            c.main_loop = True
            c.branch_ids = sorted(b.circuit_id for b in outputs)
            if owners.intersection(c.device_ids):
                c.order_error = True
                continue
            if len(c.device_ids) > 1:
                continue
            main = [i for i in ids if i not in owners]
            c.added_devices = [i for i in main if i not in c.device_ids]
            c.device_ids = main
            c.route_mode = "sequence"


def configure_circuit(record, system, addresses, ring=False, auxiliary=False):
    from lowlife.fire_alarm import address_suffix
    record.system_kind = normalize_system_kind(system)
    sequence = sequence_mode(system)
    record.route_mode = "sequence" if sequence else "per_device"
    ids = record.device_ids
    if record.system_kind in ("SKUD", u"СОТС", u"СПА", "SPA", u"РФ", u"АУГПТ") and len(ids) > 1:
        record.route_mode = "branch"
    record.order_error = False
    record.order_conflicts = []
    record.pairs = []
    record.ring = bool(record.system_kind == "SPS" and ring)
    record.auxiliary = auxiliary
    record.missing_addresses = []
    if auxiliary:
        record.route_mode = "branch" if len(ids) > 1 else "per_device"
        record.ring = False
        return record
    if len(ids) < 2:
        return record
    values = {i: (addresses.get(i) or u"").strip() for i in ids}
    if record.system_kind in FIRE_SYSTEMS:
        record.missing_addresses = [i for i in ids if not values[i]]
        if all(value.isdigit() for value in values.values()):
            # A local number is meaningful only within this explicit circuit.
            numbers = {i: int(values[i]) for i in ids}
            record.route_mode = "sequence"
            record.order_error = len(set(numbers.values())) != len(ids)
            if not record.order_error:
                ids.sort(key=numbers.get)
            return record
    if record.system_kind in ("SPS", u"СПА", "SPA"):
        spans = {i: loop_span(values[i]) for i in ids}
        if all(spans.values()):
            ids.sort(key=lambda i: spans[i][1])
            record.route_mode = "sequence"
            record.order_error = any(spans[i][0] != spans[j][0] or spans[i][2] >= spans[j][1]
                                     for i, j in zip(ids, ids[1:]))
        elif sequence or any(spans.values()) or record.electrical_kind == "FIREALARM":
            record.order_error = True
    elif record.system_kind == "SOUE":
        from collections import defaultdict
        if all(values[i].count(u".") == 1 for i in ids):
            # Interconnected expansion modules have two-part addresses.
            from lowlife.fire_alarm import parse_device_address
            modules = {i: parse_device_address(u"0." + values[i]) for i in ids}
            record.order_error = None in modules.values() or len(set(modules.values())) != len(ids)
            if not record.order_error:
                ids.sort(key=modules.get)
            return record
        keys = {i: address_suffix(values[i]) for i in ids}
        floors = defaultdict(list)
        lines = set()
        for i in ids:
            prefix = values[i].rpartition(u".")[0]
            floors[prefix].append(i)
            lines.add(prefix.rpartition(u".")[0] if u"." in prefix else prefix)
        if None in keys.values() or len(lines) != 1:
            record.order_error = True
        elif len(set(keys.values())) == len(ids):
            ids.sort(key=keys.get)
            record.order_error = keys[ids[-1]] - keys[ids[0]] != len(ids)-1
        elif len(floors) > 1 and all(sorted(keys[i] for i in group) == list(range(1, len(group)+1))
                                     for group in floors.values()):
            ids[:] = []
            for prefix in sorted(floors):
                chain = [record.source_id] + sorted(floors[prefix], key=keys.get)
                ids.extend(chain[1:])
                record.pairs.extend(zip(chain, chain[1:]))
        else:
            record.order_error = True
    return record
