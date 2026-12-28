# -*- coding: utf-8 -*-
"""Place note-based ACS groups on a drafting view."""
from collections import defaultdict
from System.Collections.Generic import List
from pyrevit import DB
from lowlife import skud_security_core as core, skud_security_sync as sync
from lowlife.circuit_builtins import circuit_notes, panel_name
from lowlife.dwg_transfer import find_line_style, find_text_type, default_text_type
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.params import get_string_param, set_schematic_address
from lowlife.scs import safe_element_name
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.selection import pick_point
from lowlife.skud_schematic_sync import _make_line as make_detail_line
from lowlife.skud_security import assigned, equipment, forms, changes
from lowlife.skud_security_settings import choose
from lowlife.skud_security_layout import (
    symbol, fixed, block, controller_note, merge_layouts_by_room, power_line_endpoints, GroupLayout,
    TAG_GAP_MM, EXTRA_ROW_STEP_MM, FRAME_LEFT_MM, FRAME_WIDTH_MM,
    FRAME_BOTTOM_MM, FRAME_BODY_HEIGHT_MM, FRAME_HEADER_HEIGHT_MM, FRAME_WRAPPED_HEADER_HEIGHT_MM,
)
from lowlife.sot_schematic import place_node_annotation


def layouts_for(controller, ctrl_rule, supplies, settings, rules, previous=None):
    def room(element):
        return (get_string_param(element, settings["room_param_name"]) or u"").strip()

    groups = defaultdict(lambda: defaultdict(list))
    devices, missing = {}, set()
    for c in assigned(controller):
        note = circuit_notes(c).strip()
        for element in c.Elements:
            if not isinstance(element, DB.FamilyInstance) or element.Id == controller.Id:
                continue
            did = id_value(element.Id)
            family, name = element.Symbol.FamilyName, safe_element_name(element.Symbol)
            rule = core.find_rule(rules, family, name)
            if not rule or rule.role not in core.ORDER or not rule.detail_family:
                if not rule or rule.role != core.POWER_SUPPLY:
                    missing.add(u"{} \u2014 {}".format(family, name))
                continue
            devices[did] = element, rule
            groups[note, room(element)][id_value(c.Id)].append(did)
    if missing:
        raise ValueError(tr(u"Назначьте УГО через Shift+клик.\n{}", u"Map symbols via Shift+click.\n{}")
                         .format(u"\n".join(sorted(missing))))
    if not groups:
        raise ValueError(tr(u"Нет устройств в цепях Security.", u"No devices on Security circuits."))

    layouts, seen = [], set()
    controller_room = room(controller)
    supply_rule = any(r.role == core.POWER_SUPPLY for r in rules.values())
    for note, label in sorted(groups, key=lambda k: [(not v, natural_key(v)) for v in k]):
        items, texts = [], []
        if label not in seen:
            seen.add(label)
            if label == controller_room:
                items.append(symbol(ctrl_rule, 0, 0, controller))
                if not supply_rule:
                    items.append(fixed(rules, core.SUPPLY_ICON, 15, 0))
            if label and supply_rule:
                local = [(e, r) for e, r in supplies if room(e) == label]
                for i, (e, rule) in enumerate(sorted(local, key=lambda pair: id_value(pair[0].Id))):
                    items.append(symbol(rule, 15, -i * EXTRA_ROW_STEP_MM, e))
        if not any(item.role == core.CONTROLLER for item in items):
            signature = (previous or {}).get(label, {}).get("signature")
            texts.append((0, controller_note(note, panel_name(controller), signature)))
        circuits = groups[note, label]
        local_devices = {did: devices[did] for ids in circuits.values() for did in ids}
        placements, lines = block(local_devices, circuits, rules, items)
        power = power_line_endpoints(placements)
        if power:
            lines.append(("power", [power]))
        layouts.append(GroupLayout(label, placements, lines, texts, FRAME_WIDTH_MM))
    return merge_layouts_by_room(layouts)


def symbol_catalog(doc):
    found, tags = {}, {}
    for symbol_type in list_symbols_by_categories(doc, [DB.BuiltInCategory.OST_DetailComponents]):
        if symbol_type.Family.FamilyPlacementType == DB.FamilyPlacementType.ViewBased:
            found[safe_element_name(symbol_type.Family), safe_element_name(symbol_type)] = symbol_type
    for tag_type in list_symbols_by_categories(doc, [DB.BuiltInCategory.OST_DetailComponentTags]):
        tags[safe_element_name(tag_type.Family), safe_element_name(tag_type)] = tag_type
    return found, tags


def resolve_symbols(doc, layouts, rules):
    tag = fixed(rules, core.TAG, 0, 0)
    requested = {(item.family, item.type_name) for layout in layouts for item in layout.placements}
    found, tags = symbol_catalog(doc)
    missing = requested.difference(found)
    tag_symbol = tags.get((tag.family, tag.type_name))
    if not tag_symbol:
        missing.add((tag.family, tag.type_name))
    if missing:
        raise ValueError(tr(u"Загрузите или переназначьте УГО и марки.\n{}",
                            u"Load or remap symbols and tags.\n{}")
                         .format(u"\n".join(u" : ".join(k) for k in sorted(missing))))
    return {key: found[key] for key in requested}, tag_symbol


def offset_point(origin, view, x, y, units):
    return origin.Add(view.RightDirection.Multiply(x * units)).Add(view.UpDirection.Multiply(y * units))


def detail_line_ids(doc, view, origin, units, segments, line_style):
    ids = []
    for a, b in segments:
        if a == b:
            continue
        start = offset_point(origin, view, a[0], a[1], units)
        end = offset_point(origin, view, b[0], b[1], units)
        value = make_detail_line(doc, view, start, end, line_style)
        if value is None:
            raise ValueError(tr(u"Ошибка построения линии схемы.", u"Failed to draw a schematic line."))
        ids.append(DB.ElementId(value))
    return ids


def frame_ids(doc, view, origin, layout, units, text_options, line_style):
    left = FRAME_LEFT_MM
    right = left + layout.frame_width_mm
    top = FRAME_BOTTOM_MM + FRAME_BODY_HEIGHT_MM + FRAME_HEADER_HEIGHT_MM
    wrapped = False
    if layout.room:
        text_options.VerticalAlignment = DB.VerticalTextAlignment.Top
        center = offset_point(origin, view, (left + right) / 2.0, top, units)
        paper_width_feet = layout.frame_width_mm / 304.8
        title = DB.TextNote.Create(
            doc, view.Id, center, paper_width_feet, layout.room, text_options)
        doc.Regenerate()
        wrapped = title.Height * 304.8 > FRAME_HEADER_HEIGHT_MM
        text_ids = [title.Id]
    else:
        text_ids = []

    header_height = (FRAME_WRAPPED_HEADER_HEIGHT_MM if wrapped
                     else FRAME_HEADER_HEIGHT_MM)
    divider = top - header_height
    # Дополнительные ряды УГО продолжают рамку вниз от базовой высоты.
    bottom = FRAME_BOTTOM_MM + min(0, min(placement.y for placement in layout.placements))
    corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
    segments = list(zip(corners, corners[1:] + corners[:1]))
    segments.append(((left, divider), (right, divider)))
    line_ids = detail_line_ids(doc, view, origin, units, segments, line_style)
    text_options.VerticalAlignment = DB.VerticalTextAlignment.Middle
    for note_x, text in layout.controller_notes:
        center = offset_point(origin, view, note_x, -2.3, units)
        note = DB.TextNote.Create(doc, view.Id, center, text, text_options)
        text_ids.append(note.Id)
    return line_ids, text_ids


def place_groups(doc, view, origins, layouts, symbols, tag, controller, settings, styles, text_type):
    units = float(view.Scale) / 304.8
    options = DB.TextNoteOptions(text_type.Id)
    options.HorizontalAlignment = DB.HorizontalTextAlignment.Center
    lines = List[DB.ElementId]()
    groups, tags, warnings = {}, defaultdict(list), defaultdict(list)
    for item in list(symbols.values()) + [tag]:
        if not item.IsActive:
            item.Activate()
    doc.Regenerate()
    for layout in layouts:
        ids = List[DB.ElementId]()
        origin = origins[layout.room]
        for item in layout.placements:
            location = offset_point(origin, view, item.x, item.y, units)
            instance = doc.Create.NewFamilyInstance(location, symbols[item.family, item.type_name], view)
            source = sync.address_source(item, controller)
            if source is not None:
                address = get_string_param(source, settings["device_address_param"])
                if not address or not set_schematic_address(instance, settings["schematic_address_param"], address):
                    warnings[layout.room].append(u"ID {} \u2192 {}".format(source.Id, instance.Id))
            ids.Add(instance.Id)
            tags[layout.room].append((instance, location))
        line_ids, text_ids = frame_ids(doc, view, origin, layout, units, options, styles["frame"])
        for name, segments in layout.line_specs:
            line_ids.extend(detail_line_ids(doc, view, origin, units, segments, styles[name]))
        for line_id in line_ids:
            ids.Add(line_id)
            lines.Add(line_id)
        for text_id in text_ids:
            ids.Add(text_id)
        groups[layout.room] = ids
    doc.Regenerate()
    DB.DetailElementOrderUtils.SendToBack(doc, view, lines)
    placed = {room: doc.Create.NewGroup(ids) for room, ids in groups.items()}
    doc.Regenerate()
    annotations = defaultdict(list)
    for room, pairs in tags.items():
        for instance, location in pairs:
            box = instance.get_BoundingBox(view)
            x = (box.Min.X + box.Max.X) / 2 if box else location.X
            top = box.Max.Y if box else location.Y
            annotation = place_node_annotation(doc, view, instance, tag, x, top, TAG_GAP_MM * view.Scale)
            if not annotation:
                raise ValueError(tr(u"Не удалось поставить марку УГО ID {}.",
                                    u"Could not tag symbol ID {}.").format(instance.Id))
            annotations[room].append(annotation)
    doc.Regenerate()
    records = {room: sync.capture(doc, group, annotations[room], origins[room],
                                  settings["schematic_address_param"])
               for room, group in placed.items()}
    for room, problems in warnings.items():
        records[room]["warnings"] = problems
    return records, [issue for problems in warnings.values() for issue in problems]


def resources_for(doc, layouts, rules, settings):
    symbols, tag = resolve_symbols(doc, layouts, rules)
    styles, missing = {}, []
    for key in {"frame"} | {k for layout in layouts for k, _ in layout.line_specs}:
        name = settings["security_" + key]
        styles[key] = find_line_style(doc, name) if name else None
        if name and not styles[key]:
            missing.append(name)
    name = settings["security_text"]
    text_type = find_text_type(doc, name) if name else default_text_type(doc)
    if not text_type:
        raise ValueError(tr(u"Не найден тип текста «{}».", u"Missing text type '{}'.").format(name))
    return (symbols, tag, styles, text_type), missing


def update(doc, view, controller, rule, supplies, settings, rules, uidoc=None):
    if not all(settings.get(k) for k in ("room_param_name", "device_address_param", "schematic_address_param")):
        raise ValueError(tr(u"Проверьте параметры схемы через Shift+клик.", u"Check schematic settings via Shift+click."))
    data = sync.read(view)
    previous = data["controllers"].get(controller.UniqueId, {}).get("rooms")
    layouts = layouts_for(controller, rule, supplies, settings, rules, previous)
    resources, missing = resources_for(doc, layouts, rules, settings)
    prepared = sync.prepare(doc, view, controller, layouts, settings, resources, data=data)
    if prepared is None and uidoc is None:
        return []
    if prepared is not None:
        actions = prepared[-1]
        protected = [room or u"\u2014" for room, a in actions.items() if a["op"] == "protect"]
        messages = []
        if protected:
            messages.append(tr(u"Сохранены ручные изменения или закреплённые группы — {}",
                               u"Preserved manually edited or pinned groups \u2014 {}").format(u", ".join(protected)))
        for room, action in actions.items():
            if action["op"] == "keep" and prepared[2][room].get("warnings"):
                messages.append(tr(u"Проверьте адреса УГО — {}", u"Check symbol addresses \u2014 {}").format(room or u"\u2014"))
        if all(a["op"] in ("keep", "protect") for a in actions.values()):
            return messages or ([tr(u"Схема актуальна.", u"The schematic is up to date.")] if uidoc else [])
    else:
        messages = []
    if missing:
        msg = tr(u"Отсутствуют стили линий — {}", u"Missing line styles \u2014 {}").format(u", ".join(missing))
        if not uidoc:
            return [msg]
        if not forms.alert(msg + tr(u"\nИспользовать обычные линии?", u"\nUse default lines?"), yes=True, no=True):
            return []
    if not uidoc and u"" not in prepared[2] and any(not layout.room for layout in layouts):
        return [tr(u"Схема не обновлена. Заполните помещения.", u"Update skipped. Fill in missing rooms.")]
    if any(not layout.room for layout in layouts) and uidoc and not forms.alert(
            tr(u"У части устройств не заполнено помещение. Объединить такие блоки в рамку без заголовка?",
               u"Some devices have no room. Group those blocks in a frame without a heading?"),
            yes=True, no=True):
        return []
    if prepared is None:
        point = pick_point(uidoc, tr(u"Укажите начало новой схемы.", u"Pick the origin of the new schematic."))
        if point is None:
            return []
        prepared = sync.prepare(doc, view, controller, layouts, settings, resources, point, data=data)
    with changes(doc, tr(u"Схема СКУД", u"ACS schematic")):
        warnings = sync.apply(doc, view, controller, layouts, settings, resources, prepared)
    if warnings:
        messages.append(tr(u"Проверьте адреса УГО.\n{}", u"Check symbol addresses.\n{}").format(u"\n".join(warnings)))
    counts = [a["op"] for a in prepared[-1].values()]
    messages.append(tr(u"Добавлено рамок — {}. Обновлено — {}. Удалено — {}. Без изменений — {}.",
                       u"Frames added \u2014 {}. Updated \u2014 {}. Removed \u2014 {}. Unchanged \u2014 {}.").format(
                           counts.count("add"), counts.count("replace"), counts.count("remove"), counts.count("keep")))
    return messages


def refresh_existing(doc, controllers, settings, rules):
    """Follow successful source edits only. Each view/controller has an independent rollback."""
    by_uid = {c.UniqueId: c for c in controllers}
    messages = []
    supplies = None
    for view in list(sync.tracked_views(doc)):
        try:
            targets = set(sync.read(view)["controllers"]).intersection(by_uid)
        except Exception as exc:
            messages.append(u"{} \xb7 {}".format(view.Name, exc))
            continue
        for uid in sorted(targets):
            controller = by_uid[uid]
            try:
                if supplies is None:
                    supplies = equipment(doc, rules, (core.POWER_SUPPLY,))[core.POWER_SUPPLY]
                rule = core.find_rule(rules, controller.Symbol.FamilyName, safe_element_name(controller.Symbol))
                result = update(doc, view, controller, rule, supplies, settings, rules)
                messages.extend(u"{} \xb7 {}".format(view.Name, msg) for msg in result)
            except Exception as exc:
                messages.append(u"{} \xb7 ID {} \xb7 {}".format(view.Name, controller.Id, exc))
    return messages


def draw(doc, uidoc, settings, rules):
    view = uidoc.ActiveView
    if not isinstance(view, DB.ViewDrafting):
        raise ValueError(tr(u"Откройте чертёжный вид.", u"Open a drafting view."))
    items = equipment(doc, rules, (core.CONTROLLER, core.POWER_SUPPLY))
    options = {}
    for e, rule in items[core.CONTROLLER]:
        name = panel_name(e) or get_string_param(e, settings["device_address_param"]) or rule.model_family
        options[u"{} \xb7 ID {}".format(name, e.Id)] = e, rule
    controller, rule = choose(options, tr(u"Контроллер СКУД", u"Access controller"))
    result = update(doc, view, controller, rule, items[core.POWER_SUPPLY], settings, rules, uidoc)
    if result:
        forms.alert(u"\n".join(result))
