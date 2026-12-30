# -*- coding: utf-8 -*-
"""Opt-in registry checks. Read the model once per family of checks."""

from collections import Counter, defaultdict

from Autodesk.Revit.DB import (
    BoundingBoxIntersectsFilter, BuiltInCategory, FamilyInstance, FilteredElementCollector,
    RevitLinkInstance, SolidUtils,
)

from lowlife import documentation_registry_core as registry
from lowlife.documentation_check_core import contains, excluded
from lowlife.element_ids import id_value
from lowlife.fop_catalog import split_names
from lowlife.i18n import tr
from lowlife.link_datums import matching_links
from lowlife.json_snapshot_common import safe_name
from lowlife.loi_check import element_info, read_param
from lowlife.room_info import get_point


def _device_checks(doc, requested, issue, counts, notes, settings):
    from lowlife.json_snapshot_rooms import RoomIndex
    from lowlife.room_finder import _room_level_name, _room_name
    from lowlife.room_explication_core import SQ_FT_TO_SQ_M
    from lowlife.room_lots import LotRoom, group_by_lot
    room_keys = requested - {"SPA-011"}
    masks = {
        "SKS-018": split_names(settings.get("audit_outlet_tokens")),
        "GEN-028": split_names(settings.get("audit_access_tokens")),
        "SOUE-006": split_names(settings.get("audit_alarm_tokens")),
    }
    if requested & registry.LOT_CHECKS:
        room_keys = room_keys | {"SOUE-006"}
    points = defaultdict(list)
    types = {}
    mpt = []
    for el in FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
        if el.ViewSpecific:
            continue
        type_id = el.GetTypeId()
        if type_id not in types:
            name, family, _ = element_info(doc, el)
            supply = contains(name, u"ИВЭПР") or contains(family, u"ИВЭПР")
            roles = registry.room_devices(family, name)
            if contains(family, u"речево"):
                roles.add("SOUE-004")
            roles.update(key for key, tokens in masks.items() if excluded(family, tokens))
            types[type_id] = name, supply, room_keys & roles
        name, supply, roles = types[type_id]
        if supply and "SPA-011" in requested:
            counts["SPA-011"] += 1
            if registry.non_addressable(name):
                issue("SPA-011", el, tr(u"В имени типа нет слова «адресные»",
                                       u"Type name lacks the word “адресные”"), name,
                      expected=u"адресные", actual=name)
        if "SOUE-004" in requested and contains(name, u"МПТ"):
            mpt.append(el)
        if roles:
            point = get_point(el)
            for key in roles:
                if point is None:
                    notes[key].add(tr(u"Не определена точка устройства #{}",
                                      u"Cannot locate device #{}").format(el.Id))
                else:
                    points[key].append((el.Id, point))
    if not room_keys:
        return
    index = RoomIndex(doc)
    if mpt:
        _suppression(doc, index, mpt, points["SOUE-004"], issue, counts, notes)
    room_keys = room_keys - {"SOUE-004"}
    if not room_keys:
        return
    links = {safe_name(link): link for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance)}
    for source in index.sources:
        local = {key: [(eid, source.inverse.OfPoint(p)) for eid, p in points[key]] for key in room_keys}
        rooms, data = [], {}
        for entry in source.entries:
            if entry.kind != "room":
                continue
            room = entry.el
            name = _room_name(room)
            level = _room_level_name(room) or u""
            target = room if room.Document.Equals(doc) else links.get(source.label)
            detail = u"{} · {} · {} {} · #{}".format(source.label, level, room.Number, name, room.Id)
            keys = registry.room_checks(name, level)
            if requested & (registry.LOT_CHECKS | registry.TECH_CHECKS):
                _, use = read_param(room.Document, room, settings["room_type_param_name"])
                if registry.technical_room(use):
                    keys.update(registry.TECH_CHECKS)
                if requested & registry.LOT_CHECKS:
                    _, lot = read_param(room.Document, room, settings["audit_lot_number_param"])
                    if lot and lot.strip():
                        rooms.append(LotRoom(source.label, room.Id, room.Number, name, level, 0,
                                             lot.strip(), u""))
                        _, function = read_param(room.Document, room, settings["audit_function_param"])
                        data[room.Id] = (entry, registry.residential(use, function), target)
            for key in requested & keys:
                counts[key] += 1
                if any(entry.near(p) and entry.contains(p) for _, p in local[key]):
                    continue
                issue(key, target, tr(u"В помещении не найдено требуемое устройство",
                                      u"Required device missing from room"), detail, expected=u"≥ 1", actual=0,
                      linked=room if target is not room else None)
        for lot in group_by_lot(rooms):
            items = [data[r.room_id] for r in lot.rooms]
            if not any(item[1] for item in items):
                continue
            area = sum(entry.el.Area for entry, _, _ in items) * SQ_FT_TO_SQ_M
            alarms, halls = set(), []
            for entry, _, target in items:
                ids = {eid for eid, p in local["SOUE-006"] if entry.near(p) and entry.contains(p)}
                alarms.update(ids)
                if contains(_room_name(entry.el), u"прихож"):
                    halls.append(len(ids))
            counts.update(requested & registry.LOT_CHECKS)
            for key in requested & registry.lot_issues(area, len(alarms), halls):
                detail = tr(u"{} · лот {} · {:.2f} м² · всего {} · в прихожих {}",
                            u"{} · lot {} · {:.2f} m² · total {} · halls {}").format(
                                lot.link_name, lot.lot, area, len(alarms), halls)
                entry, _, target = items[0]
                if key == "SOUE-007":
                    entry, _, target = next((item for item in items if contains(_room_name(item[0].el),
                                                                              u"прихож")), items[0])
                issue(key, target, tr(u"Проверьте оповещатели лота", u"Check lot alarms"), detail,
                      linked=None if target is entry.el else entry.el,
                      expected=u"≥ 2" if key == "SOUE-006" else u"1",
                      actual=len(alarms) if key == "SOUE-006" else u"{}".format(halls))


def _suppression(doc, index, devices, speech, issue, counts, notes):
    from lowlife.companion_placement import _electrical_systems_of
    from lowlife.name_by_mask import device_circuits
    key = "SOUE-004"
    for el in devices:
        counts[key] += 1
        circuits = _electrical_systems_of(el) + device_circuits(el)
        others = [e for c in circuits for e in list(c.Elements) + [c.BaseEquipment]
                  if e is not None and e.Id != el.Id]
        if not any(contains(u" ".join(element_info(doc, e)[:2]), u"звуковой") for e in others):
            issue(key, el, tr(u"Нет звукового устройства в цепи МПТ", u"No audible device on suppression circuit"),
                  safe_name(el), expected=u"звуковой", actual=0)
        room = index.find(get_point(el), u"room")
        if room is None:
            notes[key].add(tr(u"Не определено помещение МПТ #{}", u"Cannot locate suppression device room #{}").format(el.Id))
        elif not any(room.contains(room.source.inverse.OfPoint(p)) for _, p in speech):
            issue(key, el, tr(u"Нет семейства с «речево» в помещении", u"No speech alarm family in room"),
                  safe_name(room.el), expected=u"речево", actual=0)


def _clashes(element, links, cache, notes, exclusions=(), category_filter=None,
             strict_options=None, allow_contact=None, return_elements=False):
    """Compare in each source's coordinates. None denotes the host instance.

    With strict_options, require complete solids and propagate API failures to
    the transaction owner. Only host pairs can share a physical connector.
    """
    from lowlife.loi_fill import get_element_solids
    from lowlife.opening_tasks_neighbors import overlaps_volume
    from lowlife.tray_boxes import _box_points, _outline, _solids
    strict = strict_options is not None

    def bodies_for(item, document, instance, masks=()):
        key = (document, instance, id_value(item.Id))
        if key not in cache:
            if masks:
                name, family, _ = element_info(document, item)
                if any(excluded(value, masks) for value in (family, name, safe_name(item))):
                    cache[key] = []
                    return cache[key]
            solids = _solids(item, strict_options, strict=True) if strict else get_element_solids(item)
            if strict and not solids:
                raise ValueError(tr(u"Нет геометрии элемента #{}",
                                    u"No geometry for element #{}").format(item.Id))
            cache[key] = solids
        return cache[key]

    bodies = bodies_for(element, element.Document, None) if strict else get_element_solids(element)
    if not bodies:
        notes.add(tr(u"Нет геометрии элемента #{}", u"No geometry for element #{}").format(element.Id))
        return
    for link, document, inverse in links:
        host = link is None and document.Equals(element.Document)
        instance = id_value(link.Id) if link is not None else None
        if strict:
            label = document.Title if host else u"{} · #{}".format(document.Title, instance)
        else:
            label = safe_name(link)
        for body in bodies:
            local = SolidUtils.CreateTransformed(body, inverse)
            try:
                bounds = _outline(_box_points(local.GetBoundingBox()))
                candidates = (FilteredElementCollector(document).WhereElementIsNotElementType()
                              .WherePasses(BoundingBoxIntersectsFilter(bounds)))
                if category_filter is not None:
                    candidates = candidates.WherePasses(category_filter)
                for other in candidates:
                    if other.ViewSpecific or other.Category is None:
                        continue
                    if host and element.Id == other.Id:
                        continue
                    solids = bodies_for(other, document, instance, exclusions)
                    contact = None
                    if host and allow_contact is not None:
                        contact = lambda hit: allow_contact(element, other, hit)
                    try:
                        if any(overlaps_volume(local, solid, allow_contact=contact, strict=strict,
                                               retry_scaled=strict and not host)
                               for solid in solids):
                            if return_elements:
                                yield other, inverse
                            else:
                                yield u"{} · {} · #{}".format(label, safe_name(other), other.Id)
                    except Exception as exc:
                        if strict:
                            raise
                        notes.add(u"#{} · {} · #{} · {}".format(element.Id, label, other.Id, exc))
            finally:
                local.Dispose()


def _trays(doc, requested, issue, counts, notes, progress, exclusions):
    from lowlife.family_section import base_level
    links = []
    categories = [BuiltInCategory.OST_CableTray]
    if "KNS-002" in requested:
        candidates = FilteredElementCollector(doc).OfClass(RevitLinkInstance)
        for link in matching_links(candidates, u"КР"):
            linked_doc = link.GetLinkDocument()
            if linked_doc is None:
                notes["KNS-002"].add(tr(u"Связь выгружена · {}", u"Link unloaded · {}").format(safe_name(link)))
            else:
                links.append((link, linked_doc, link.GetTotalTransform().Inverse))
        if not links:
            notes["KNS-002"].add(tr(u"Нет загруженных связей КР", u"No loaded КР links"))
        else:
            categories.append(BuiltInCategory.OST_CableTrayFitting)
    cache = {}
    for category in categories:
        elements = list(FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType())
        for i, element in enumerate(elements):
            if progress and (i % 25 == 0 or i + 1 == len(elements)):
                progress(i + 1, len(elements))
            if category == BuiltInCategory.OST_CableTray and "KNS-019" in requested:
                level = safe_name(base_level(doc, element))
                if not level:
                    notes["KNS-019"].add(tr(u"Нет опорного уровня · #{}", u"No reference level · #{}").format(element.Id))
                elif contains(level, u"кровля"):
                    counts["KNS-019"] += 1
                    type_name = safe_name(doc.GetElement(element.GetTypeId()))
                    if registry.roof_tray_problem(level, type_name):
                        issue("KNS-019", element, tr(u"Нет ГЦ в имени типа", u"Type name lacks ГЦ"),
                              u"{} · {}".format(level, type_name), expected=u"ГЦ", actual=type_name)
            if links:
                try:
                    hits = set(_clashes(element, links, cache, notes["KNS-002"], exclusions))
                    counts["KNS-002"] += 1
                    for detail in sorted(hits):
                        issue("KNS-002", element, tr(u"Пересечение с элементом КР",
                                                    u"Structural clash"), detail, expected=0, actual=u"> 0")
                except Exception as exc:
                    notes["KNS-002"].add(u"#{} · {}".format(element.Id, exc))


def run(doc, checks, report, status, settings, progress=None):
    """Report untested scopes separately from model findings."""
    def issue(key, target, rule, detail, **context):
        report(key, None, target, rule, detail, **context)

    counts = Counter()
    notes = defaultdict(set)
    selected = checks & registry.MODEL_CHECKS
    trays = selected & {"KNS-002", "KNS-019"}
    if trays:
        _trays(doc, trays, issue, counts, notes, progress, split_names(settings.get("kr_exclusions")))
    if selected & (registry.LINK_CHECKS | registry.CIRCUIT_CHECKS):
        from lowlife.documentation_systems import check_systems
        check_systems(doc, selected, issue, counts, notes, settings)
    devices = selected - trays - registry.LINK_CHECKS - registry.CIRCUIT_CHECKS
    if devices:
        _device_checks(doc, devices, issue, counts, notes, settings)
    for key in selected:
        messages = sorted(notes[key])
        if not counts[key]:
            messages.insert(0, tr(u"Нет подходящих объектов для проверки", u"No applicable objects to check"))
        if messages:
            status[key] = u"\n".join(messages)
