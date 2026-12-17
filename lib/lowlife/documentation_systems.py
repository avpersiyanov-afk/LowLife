# -*- coding: utf-8 -*-
"""System checks on model and linked elements, independent of sheet placement."""

from collections import defaultdict

from Autodesk.Revit.DB import (
    BuiltInCategory, FamilyInstance, FilteredElementCollector, RevitLinkInstance, Transform, XYZ,
)
from Autodesk.Revit.DB.Electrical import ElectricalSystem

from lowlife import documentation_registry_core as registry
from lowlife.documentation_check_core import contains
from lowlife.fire_alarm import is_isolator, is_riser
from lowlife.fire_alarm_circuits import device_category_id, isolator_branch_device_map
from lowlife.companion_placement import _electrical_systems_of
from lowlife.equipment_tags import id_int
from lowlife.geometry import get_document_levels, get_element_level
from lowlife.i18n import tr
from lowlife.json_snapshot_common import safe_name
from lowlife.link_datums import matching_links
from lowlife.loi_check import element_info, read_param
from lowlife.name_by_mask import _circuit_label, device_circuits
from lowlife.scs import classify_element
from lowlife.ss1_easy import _flag_checked
from lowlife.room_explication_core import MM_IN_FOOT
from lowlife.room_info import get_point
from lowlife.ss1_easy_core import match_level
from lowlife.tray_connection_core import horizontal_distance


def check_cables(doc, checks, issue, status):
    from lowlife.circuit_load import circuit_length_m, conductor_label
    from lowlife.circuit_builtins import circuit_load_name
    total = unavailable = 0
    for circuit in FilteredElementCollector(doc).OfClass(ElectricalSystem):
        total += 1
        detail = u"{} · {}".format(circuit.CircuitNumber or u"", circuit_load_name(circuit))
        if "CAB-103" in checks and circuit.BaseEquipment is None:
            issue("CAB-103", None, circuit, tr(u"Нет источника цепи", u"No circuit source"), detail)
        if "CAB-101" in checks:
            length = circuit_length_m(circuit)
            if length is None:
                unavailable += 1
            elif length <= 0:
                issue("CAB-101", None, circuit, tr(u"Нулевая длина цепи", u"Zero circuit length"),
                      detail, expected=u"> 0 m", actual=length)
        if "CAB-102" in checks and not (conductor_label(circuit) or u"").strip():
            issue("CAB-102", None, circuit, tr(u"Не назначен проводник", u"Missing conductor"), detail)
    if unavailable:
        status["CAB-101"] = tr(u"Длина недоступна у {} цепей",
                               u"Length unavailable for {} circuits").format(unavailable)
    if not total:
        for key in checks:
            status[key] = tr(u"Нет электрических цепей", u"No electrical circuits")


def _loops(doc, settings, issue, counts, notes):
    key = "SPS-004"
    param = settings["sheet_kit_param"]
    loops, isolators = [], set()
    for circuit in FilteredElementCollector(doc).OfClass(ElectricalSystem):
        panel = circuit.BaseEquipment
        if panel is None:
            continue
        _, kit = read_param(doc, circuit, param)
        if not kit:
            _, kit = read_param(doc, panel, param)
        if not contains(kit or u"", u"СПС"):
            continue
        name, family, _ = element_info(doc, panel)
        if not registry.control_panel(family, name):
            continue
        counts[key] += 1
        members = {id_int(e.Id) for e in circuit.Elements if isinstance(e, FamilyInstance) and not is_riser(e)}
        loops.append((circuit, kit, members))
        isolators.update(id_int(e.Id) for e in circuit.Elements if is_isolator(e))
    branches = {}
    while isolators:
        pending = set()
        for source, devices in isolator_branch_device_map(doc, isolators).items():
            branches[source] = {id_int(e.Id) for e in devices if isinstance(e, FamilyInstance) and not is_riser(e)}
            pending.update(id_int(e.Id) for e in devices if is_isolator(e))
        isolators = pending - set(branches)
    for circuit, kit, members in loops:
        used = registry.loop_size(members, branches)
        if registry.overloaded_loop(used):
            issue(key, circuit, tr(u"Резерв АЛС менее 30 %", u"Loop reserve below 30 percent"),
                  u"{} · {} · {} / 240".format(kit, _circuit_label(circuit), used), expected=u"≤ 168", actual=used)


def _source_items(doc, key, settings):
    from lowlife.room_finder import _room_name
    from lowlife.skud_door_placement import door_side_rooms
    elements = FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType()
    result = []
    if key == "SPA-004":
        from Autodesk.Revit.DB import ElementParameterFilter, ParameterElement, ParameterFilterRuleFactory
        names = {settings["audit_ss_assignment_param"], settings["audit_spa_assignment_param"]}
        ids = [p.Id for p in FilteredElementCollector(doc).OfClass(ParameterElement) if p.Name in names]
        if ids:
            seen = set()
            for param_id in ids:
                rule = ParameterFilterRuleFactory.CreateEqualsRule(param_id, 1)
                for el in (FilteredElementCollector(doc).OfClass(FamilyInstance)
                           .WherePasses(ElementParameterFilter(rule))):
                    if not el.ViewSpecific and el.Id not in seen:
                        seen.add(el.Id)
                        result.append(el)
        else:
            for el in elements:
                if not el.ViewSpecific and any(_flag_checked(el, name) for name in names):
                    result.append(el)
    elif key == "SPA-019":
        for door in elements.OfCategory(BuiltInCategory.OST_Doors):
            rooms = door_side_rooms(doc, door)
            if any(r is not None and contains(_room_name(r), u"ПБЗ") for r in rooms.values()):
                result.append(door)
    else:
        token = {"SPA-012": u"ШПК", "SPA-013": u"СПЖ", "SPA-014": u"задвижк"}.get(key)
        for el in elements:
            if el.ViewSpecific:
                continue
            family = el.Symbol.FamilyName or u""
            if key == "SPA-017":
                if contains(family, u"клапан") and contains(family, u"противопожар"):
                    result.append(el)
            elif contains(family, token) and not contains(family, u"рама для"):
                result.append(el)
    return result


def _linked(doc, key, local, levels, settings, issue, counts, notes, all_links):
    tolerance = settings.get("audit_distance_mm", 0.0)
    if tolerance <= 0:
        notes[key].add(tr(u"Задайте допуск в плане в настройках.", u"Set the plan tolerance in settings."))
        return
    tokens = {"SPA-012": (u"АР", u"ВК"), "SPA-019": (u"АР",), "SPA-017": (u"ОВ",),
              "SPA-004": (u"ОВ", u"АК", u"ЭОМ")}.get(key, (u"ПТ",))
    links = {link.Id: link for token in tokens for link in matching_links(all_links, token)}
    if not links and key != "SPA-019":
        notes[key].add(tr(u"Не найдены связи · {}", u"Missing links · {}").format(u", ".join(tokens)))
    sources = [(doc, Transform.Identity, None)] if key == "SPA-019" else []
    for link in links.values():
        source = link.GetLinkDocument()
        if source is None:
            notes[key].add(tr(u"Связь выгружена · {}", u"Link unloaded · {}").format(safe_name(link)))
        else:
            sources.append((source, link.GetTotalTransform(), link))
    marks = [(level, level.ProjectElevation) for level in levels]
    for source, transform, link in sources:
        for element in _source_items(source, key, settings):
            p = get_point(element)
            reference = get_element_level(source, element)
            label = u"{} · {} · #{}".format(safe_name(link) if link else source.Title,
                                           safe_name(element), element.Id)
            if key == "SPA-017" and not _flag_checked(element, settings["audit_ss_assignment_param"]):
                issue(key, link, tr(u"У клапана не отмечено задание для СС",
                                    u"Damper assignment for communications is unchecked"), label,
                      linked=element, expected=1, actual=0)
            if reference is None or p is None:
                notes[key].add(label)
                continue
            z = transform.OfPoint(XYZ(0, 0, reference.ProjectElevation)).Z
            level = match_level(z, marks, 1.0 / MM_IN_FOOT)
            if level is None:
                notes[key].add(tr(u"Не сопоставлен уровень · {}", u"Level not matched · {}").format(label))
                continue
            counts[key] += 1
            q = transform.OfPoint(p)
            if not any(horizontal_distance((q.X, q.Y), xy) * MM_IN_FOOT <= tolerance
                       for xy in (local[level.Id].at(q.X, q.Y) if level.Id in local else ())):
                rule = (tr(u"Рядом нет подключённого оборудования СПА",
                           u"No connected fire automation device nearby") if key == "SPA-004" else
                        tr(u"Нет устройства рядом на том же этаже", u"No nearby device on this storey"))
                issue(key, link if link else element, rule,
                      u"{} · {} · {} mm".format(label, level.Name, tolerance),
                      linked=element if link else None, expected=u"≥ 1 (≤ {} mm)".format(tolerance), actual=0)


def _addressed_module(doc, device, parameter):
    for circuit in device_circuits(device):
        panel = circuit.BaseEquipment
        if panel is None:
            continue
        if not classify_element(panel, [("module", [u"модул", u"метка адресн", u"блок управления"], [])]):
            continue
        _, address = read_param(doc, panel, parameter)
        if (address or u"").strip():
            return True
    return False


def check_systems(doc, selected, issue, counts, notes, settings):
    if "SPS-004" in selected:
        _loops(doc, settings, issue, counts, notes)
    linked = selected & registry.LINK_CHECKS
    if not linked:
        return
    levels = get_document_levels(doc)
    tokens = {"SPA-012": settings.get("audit_cabinet_device_token"), "SPA-019": u"СМК",
              "SPA-017": settings.get("audit_damper_token"),
              "SPA-013": settings.get("audit_flow_device_token"), "SPA-014": settings.get("audit_valve_device_token")}
    from lowlife.slab_marks_core import BoxGrid
    radius = max(0.01, settings.get("audit_distance_mm", 500.0)) / MM_IN_FOOT
    located = defaultdict(lambda: defaultdict(lambda: BoxGrid(radius * 2)))
    all_links = list(FilteredElementCollector(doc).OfClass(RevitLinkInstance))
    for el in FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
        if el.ViewSpecific:
            continue
        name = safe_name(el.Symbol)
        roles = {key for key in linked if tokens.get(key) and contains(name, tokens[key])}
        if "SPA-004" in linked and device_category_id(el) is not None:
            _, kit = read_param(doc, el, settings["sheet_kit_param"])
            if contains(kit or u"", u"СПА") and (device_circuits(el) or _electrical_systems_of(el)):
                roles.add("SPA-004")
        if not roles:
            continue
        if "SPA-017" in roles and not _addressed_module(doc, el, settings["device_address_param"]):
            issue("SPA-017", el, tr(u"Клапан не подключён к адресному модулю",
                                    u"Damper is not connected to an addressed module"), name,
                  expected=u"≥ 1", actual=0)
        level = get_element_level(doc, el)
        point = get_point(el)
        for key in roles:
            if point is not None and level:
                x, y = point.X, point.Y
                located[key][level.Id].add((x, y), (x-radius, y-radius, x+radius, y+radius))
            else:
                notes[key].add(tr(u"Не определены уровень или точка #{}",
                                  u"Missing level or point for #{}").format(el.Id))
    for key in linked:
        _linked(doc, key, located[key], levels, settings, issue, counts, notes, all_links)
