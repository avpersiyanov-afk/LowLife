# -*- coding: utf-8 -*-
"""Read electrical circuit data and calculate reserve and voltage drop."""

from __future__ import division
from lowlife.element_ids import id_value
import math
import re


FT_TO_M = 0.3048
COPPER_RESISTIVITY = 0.018
# Escape Cyrillic units (В, мА, мм²) for IronPython source loaders using Latin-1.
_MODE = re.compile(u"(\\d+(?:[.,]\\d+)?)\\s*[\u0412V]\\b.*\\b[\u043cm][\u0410A]\\b", re.I)
_SECTION = re.compile(u"(?<![0-9.,+-])(\\d+(?:[.,]\\d+)?)\\s*(?:\u043c\u043c\\.?\\s*\u043a\u0432|\u043c\u043c[\u00b22]|mm[\u00b22])", re.I)


def conductor_parts(label, mask=u"{mark} {section}\u043c\u043c\u00b2", descriptions=()):
    """Extract conductor mark and copper cross-section using a configurable mask."""
    text = label or u""
    mark, section = text.strip(), None
    tokens = re.split(u"(\\{mark\\}|\\{section\\})", (mask or u"").strip())
    if (len(tokens) == 5 and tokens[1] != tokens[3] and tokens[2]
            and not any(u"{" in part or u"}" in part for part in tokens[::2])):
        fields = {u"{mark}": u"(?P<mark>.+?)",
                  u"{section}": u"(?P<section>[0-9]+(?:[.,][0-9]+)?)"}
        pattern = []
        for index, token in enumerate(tokens):
            if index % 2:
                pattern.append(fields[token])
            else:
                for literal in re.split(u"(\\s+)", token):
                    pattern.append(u"\\s+" if literal.isspace() else re.escape(literal))
        match = re.match(u"".join(pattern) + u"\\Z", mark, re.I)
        if match:
            mark = match.group("mark").strip(" -")
            section = float(match.group("section").replace(",", "."))

    # Keep explicit area units as a fallback, including compact labels like 3x2.5mm2.
    if section is None:
        for index, source in enumerate([text] + list(descriptions or ())):
            match = _SECTION.search(source or u"")
            if match:
                value = float(match.group(1).replace(",", "."))
                if value > 0 and not math.isinf(value):
                    section = value
                    if index == 0:
                        mark = text[:match.start()].strip(" -")
                    break
    elif section <= 0 or math.isinf(section):
        section = None
    return {"mark": mark, "section_mm2": section, "label": text, "mask": mask}


def voltage_drop(current_a, length_m, section_mm2, voltage_v, resistance=COPPER_RESISTIVITY):
    """Voltage drop for copper conductor using a two-conductor single-phase loop."""
    if current_a is None or not length_m or not section_mm2 or not voltage_v:
        return {"volts": None, "percent": None}
    factor = 2.0
    volts = factor * length_m * current_a * resistance / section_mm2
    return {"volts": volts, "percent": 100.0 * volts / voltage_v}


def equipment_type_summary(equipment):
    """Return stable ``category / type (count)`` labels for the circuit window."""
    counts = {}
    for item in equipment or []:
        key = item.get("category", u"")
        if item.get("type"):
            key += u" / " + item["type"]
        counts[key] = counts.get(key, 0) + 1
    return u", ".join(k + u" (" + str(v) + u")" for k, v in sorted(counts.items()))


def reading_text(value, estimated=False):
    """Preserve sub-amp readings and distinguish missing values from zero."""
    if value is None:
        return u"\u2014"
    return (u"\u2248 " if estimated else u"") + u"{:.5g}".format(float(value))


def equipment_rows(record):
    """Return plain row objects for reliable WPF binding of a selected circuit."""
    result = []
    for item in (record or {}).get("equipment", []):
        result.append(EquipmentRow(item))
    return result


class EquipmentRow(object):
    def __init__(self, item):
        self.Category = item.get("category", u"")
        self.Type = item.get("type", u"")
        self.Voltage = item.get("voltage_v")
        self.Current = item.get("current_a")
        self.CurrentText = reading_text(self.Current, item.get("estimated"))
        self.Power = item.get("power_w")
        self.Name = item.get("name", u"")
        if self.Name == self.Type:
            self.Name = item.get("family") or self.Name
        self.Id = item.get("id")


def filter_records(records, query, search_key=None):
    """Filter circuit records by circuit, panel, name, category, or equipment type."""
    from lowlife.text_search import rank
    if search_key is None:
        search_key = lambda row: u" ".join((
            row.get("number", u""), row.get("panel", u""), row.get("name", u""),
            row.get("wire", u""), equipment_type_summary(row.get("equipment"))))
    return rank(records, query, key=search_key) if query else list(records)


def family_parameter_rules(text):
    result = {}
    for line in (text or u"").splitlines():
        if u"=" in line:
            family, parameter = line.split(u"=", 1)
            if family.strip() and parameter.strip():
                result[family.strip().lower()] = parameter.strip()
    return result


def _double(param, spec, unit):
    """Read only compatible values. Plain numbers use the configured SI unit."""
    from Autodesk.Revit.DB import SpecTypeId, StorageType, UnitUtils
    if param is None or not param.HasValue or param.StorageType != StorageType.Double:
        return None
    value = param.AsDouble()
    if math.isnan(value) or math.isinf(value):
        return None
    kind = param.Definition.GetDataType()
    if kind == spec:
        return UnitUtils.ConvertFromInternalUnits(value, unit)
    if kind == SpecTypeId.Number:
        if spec == SpecTypeId.Current and param.Definition.Name.lower().endswith((u"\u043c\u0430", "ma")):
            value /= 1000.0
        return value
    return None


def _measurements(element):
    """Index typed electrical quantities and explicit voltage-specific mA modes."""
    from Autodesk.Revit.DB import SpecTypeId as S, StorageType, UnitTypeId as U
    quantities = ((S.ElectricalPotential, U.Volts, "voltage_v"),
                  (S.Current, U.Amperes, "current_a"),
                  (S.ElectricalPower, U.Watts, "power_w"),
                  (S.ApparentPower, U.VoltAmperes, "load_va"))
    values, modes = {}, {}
    for p in element.Parameters:
        if p.StorageType != StorageType.Double or not p.HasValue:
            continue
        kind = p.Definition.GetDataType()
        name = p.Definition.Name
        if kind == S.Number or kind == S.Current:
            match = _MODE.search(name)
            if match:
                modes[name] = (float(match.group(1).replace(",", ".")),
                               _double(p, S.Current, U.Amperes))
                continue
        for spec, unit, key in quantities:
            if kind == spec:
                values.setdefault(key, []).append(_double(p, spec, unit))
    return dict((key, numbers[0]) for key, numbers in values.items()
                if len(numbers) == 1), modes


def _equipment(element, settings, family_rules, cache):
    from Autodesk.Revit.DB import SpecTypeId as S, UnitTypeId as U
    from lowlife.scs import safe_element_name
    type_id = element.GetTypeId()
    symbol = element.Document.GetElement(type_id)
    family = getattr(symbol, "FamilyName", u"") or u""
    power_name = family_rules.get(family.lower(), settings.get("power_param"))
    if type_id not in cache:
        cache[type_id] = _measurements(symbol) if symbol else ({}, {})
    defaults, type_modes = cache[type_id]
    instance, modes = _measurements(element)
    readings = defaults.copy()
    readings.update(instance)
    all_modes = type_modes.copy()
    all_modes.update(modes)
    for key, name, spec, unit in (
            ("voltage_v", settings.get("voltage_param"), S.ElectricalPotential, U.Volts),
            ("current_a", settings.get("current_param"), S.Current, U.Amperes),
            ("power_w", power_name, S.ElectricalPower, U.Watts)):
        if not name:
            continue
        for owner in (element, symbol):
            if owner is None:
                continue
            value = _double(owner.LookupParameter(name), spec, unit)
            if value is not None:
                readings[key] = value
                if key == "current_a" and name in all_modes:
                    readings["voltage_v"] = all_modes[name][0]
                break
    if not any(value for _, value in all_modes.values()):
        all_modes = {}
    return {"id": id_value(element.Id), "category": element.Category.Name,
            "family": family, "type": safe_element_name(symbol) or u"",
            "name": safe_element_name(element) or u"", "power_param": power_name,
            "readings": readings, "modes": all_modes}


def apply_mode(record, mode=None):
    """Recalculate from cached readings without querying Revit on each UI change."""
    equipment = record["equipment"]
    for item in equipment:
        data = item["readings"]
        voltage = data.get("voltage_v") or record["source_voltage"]
        current = data.get("current_a")
        power = data.get("power_w")
        apparent = data.get("load_va")
        if mode and item["modes"] and not record["source_voltage"]:
            voltage, current = item["modes"].get(mode, (None, None))
            if not current:
                voltage = current = None
            power = apparent = None
        estimated = False
        if not current and voltage and (apparent or power):
            current = (apparent or power) / voltage
            estimated = not apparent
        item.update(voltage_v=voltage, current_a=current, power_w=power,
                    estimated=estimated)
    voltages = set(round(e["voltage_v"], 6) for e in equipment if e["voltage_v"])
    voltage = record["source_voltage"]
    if not voltage and len(voltages) == 1:
        voltage = next(iter(voltages))
    current = record["source_current"] or None
    compatible = len(voltages) <= 1 and (
        not voltage or not voltages or round(voltage, 6) in voltages)
    if current is None and equipment and compatible and all(
            e["current_a"] is not None for e in equipment):
        current = sum(e["current_a"] for e in equipment)
    load = record["source_load"] or None
    if load is None and voltage and current is not None:
        load = current * voltage
    power = None
    if equipment and all(e["power_w"] is not None for e in equipment):
        power = sum(e["power_w"] for e in equipment)
    drop = voltage_drop(current, record["length_m"], record["conductor"]["section_mm2"],
                        voltage, record["resistance"])
    limit = record["ampacity_a"]
    record.update(voltage_v=voltage, current_a=current, load_va=load, power_w=power,
                  estimated=not record["source_current"] and any(e["estimated"] for e in equipment),
                  reserve_a=limit-current if current is not None and limit is not None else None,
                  voltage_drop_v=drop["volts"], voltage_drop_pct=drop["percent"])
    return record


def circuit_length_m(circuit):
    """Revit cannot calculate a route length until a panel is assigned."""
    if circuit.BaseEquipment is None:
        return None
    from Autodesk.Revit.Exceptions import InvalidOperationException
    try:
        return circuit.Length * FT_TO_M
    except InvalidOperationException:
        return None


def conductor_label(circuit):
    """Use the cable catalog key when present, otherwise the built-in wire type."""
    from Autodesk.Revit.DB import StorageType
    from lowlife import wire_catalog
    from lowlife.scs import safe_element_name
    wire = getattr(circuit, "WireType", None)
    key = circuit.LookupParameter(wire_catalog.DEFAULT_KEY_PARAM_NAME)
    label = u""
    if key and key.HasValue and (key.StorageType != StorageType.ElementId or id_value(key.AsElementId()) > 0):
        label = wire_catalog.param_text(circuit, wire_catalog.DEFAULT_KEY_PARAM_NAME)
    if not key:
        label = safe_element_name(wire) or u""
    return label


def circuit_record(circuit, settings=None, cache=None):
    """Read one circuit. Share the type cache only within one model refresh."""
    from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter as B, SpecTypeId as S,
                                   StorageType, UnitTypeId as U)
    from lowlife import circuit_builtins
    settings = settings or {}
    cache = {} if cache is None else cache
    rules = family_parameter_rules(settings.get("family_rules"))
    equipment = [_equipment(e, settings, rules, cache) for e in circuit.Elements
                 if e.Category and id_value(e.Category.Id) != int(BuiltInCategory.OST_GenericModel)]
    voltage = _double(circuit.get_Parameter(B.RBS_ELEC_VOLTAGE), S.ElectricalPotential, U.Volts) or None
    load = _double(circuit.get_Parameter(B.RBS_ELEC_APPARENT_LOAD), S.ApparentPower, U.VoltAmperes)
    current = _double(circuit.get_Parameter(B.RBS_ELEC_APPARENT_CURRENT_PARAM), S.Current, U.Amperes)
    wire = getattr(circuit, "WireType", None)
    label = conductor_label(circuit)
    descriptions = (p.AsString() for p in circuit.Parameters
                    if p.StorageType == StorageType.String and p.HasValue)
    conductor = conductor_parts(label, settings.get("conductor_mask"), descriptions)
    if not conductor["section_mm2"]:
        conductor["section_mm2"] = settings.get("section_mm2")
    limit = None
    if wire:
        for name in (u"Допустимый ток", u"Ampacity", u"Номинальный ток"):
            limit = _double(wire.LookupParameter(name), S.Current, U.Amperes)
            if limit is not None:
                break
    return apply_mode({
        "id": id_value(circuit.Id), "number": circuit.CircuitNumber or u"",
        "panel": circuit_builtins.circuit_panel_name(circuit),
        "name": circuit_builtins.circuit_load_name(circuit),
        "equipment": equipment, "element_count": len(equipment),
        "source_voltage": voltage, "source_load": load if voltage else None,
        "source_current": current if voltage else None,
        "length_m": circuit_length_m(circuit), "wire": label, "conductor": conductor,
        "ampacity_a": limit, "resistance": settings.get("resistance_ohm_mm2_m", COPPER_RESISTIVITY),
    })


def summarize(records):
    return {
        "count": len(records),
        "load_va": sum((r["load_va"] or 0.0) for r in records),
        "overloaded": sum(1 for r in records if r["reserve_a"] is not None and r["reserve_a"] < 0),
        "drop_over_5": sum(1 for r in records if r["voltage_drop_pct"] is not None and r["voltage_drop_pct"] > 5.0),
    }
