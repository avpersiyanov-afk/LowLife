# -*- coding: utf-8 -*-
try:
    unicode
except NameError:
    unicode = str
ALIASES = {u"СКС":"SCS",u"SCS":"SCS",u"СКУД":"SKUD",u"SKUD":"SKUD",u"СПС":"SPS",u"SPS":"SPS",u"СОУЭ":"SOUE",u"SOUE":"SOUE"}
SCS_NETWORK = "data/SCS"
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
        if self.network == SCS_NETWORK:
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
        if name in (u"СОТС", u"СПА", u"АУГПТ", u"РФ"):
            return name
    return {"DATA": "SCS", "TELEPHONE": "SCS", "SECURITY": "SKUD",
            "FIREALARM": "SPS", "SPEAKERS": "SOUE"}.get(kind, kind)


def configure_circuit(record, system, addresses, ring=False):
    from lowlife.fire_alarm import address_suffix
    record.system_kind = normalize_system_kind(system)
    sequence = sequence_mode(system)
    record.route_mode = "sequence" if sequence else "per_device"
    record.ring = bool(sequence and ring)
    record.order_error = False
    if sequence and len(record.device_ids) > 1:
        values = {key: (addresses.get(key) or u"").strip() for key in record.device_ids}
        keys = {key: address_suffix(value) for key, value in values.items()}
        # SOUE addresses can contain a floor code just before the serial.
        prefixes = set()
        for value in values.values():
            prefix = value.rpartition(u".")[0]
            if record.system_kind == "SOUE" and u"." in prefix:
                prefix = prefix.rpartition(u".")[0]
            prefixes.add(prefix)
        if (None in keys.values() or len(set(keys.values())) != len(keys)
                or len(prefixes) != 1 or max(keys.values()) - min(keys.values()) != len(keys)-1):
            record.order_error = True
        else:
            record.device_ids.sort(key=keys.get)
    return record
