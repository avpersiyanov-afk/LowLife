# -*- coding: utf-8 -*-
"""Per-controller room frames on drafting views. Only mutate our recorded instances."""
from System import Guid
from pyrevit import DB
from Autodesk.Revit.DB.ExtensibleStorage import ExtensibleStorageFilter, Schema
from lowlife import json_entity
from lowlife.cloud_io import dumps_ascii
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.json_snapshot_common import xyz_mm, mm_xyz
from lowlife.params import get_string_param, worksharing_conflict
from lowlife.skud_security_core import frame_plan, POWER_SUPPLY, SUPPLY_ICON
from lowlife.skud_security_layout import GROUP_GAP_MM, GROUP_STEP_MM

SCHEMA = Guid("05c88565-4de5-423a-b9b4-a89313469d32")
NAME = "LowLifeSecurityFrames"


def tracked_views(doc):
    if Schema.Lookup(SCHEMA):
        for view in DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting).WherePasses(
                ExtensibleStorageFilter(SCHEMA)):
            if not view.IsTemplate:
                yield view


def read(view):
    definition = Schema.Lookup(SCHEMA)
    data = json_entity.read(view, definition) if definition else None
    if data and data.get("view") != view.UniqueId:
        raise ValueError(tr(u"Копия вида со схемой. Исходные группы защищены от изменений.",
                            u"Duplicate schematic view. Original groups are protected."))
    return data or {"view": view.UniqueId, "controllers": {}}


def address_source(item, controller):
    return controller if item.role in (POWER_SUPPLY, SUPPLY_ICON) else item.source


def signature(layout, controller, settings, scale, symbols, tag, styles, text_type):
    """Compare rendered content, including source identity and all effective types."""
    rows = []
    for item in layout.placements:
        source = address_source(item, controller)
        rows.append([item.role, float(item.x), float(item.y), symbols[item.family, item.type_name].UniqueId,
                     source.UniqueId if source else "",
                     (get_string_param(source, settings["device_address_param"]) or u"") if source else ""])
    styles_used = {"frame"} | {key for key, _ in layout.line_specs}
    return dumps_ascii([int(scale), layout.room, rows, layout.line_specs, layout.controller_notes,
                        float(layout.frame_width_mm), tag.UniqueId, text_type.UniqueId,
                        settings["schematic_address_param"],
                        [[key, styles[key].UniqueId if styles[key] else ""] for key in sorted(styles_used)]])


def geometry(doc, group, tags, address_key):
    """Translation-invariant snapshot. Moving a whole frame is allowed."""
    center = group.Location.Point

    def relative(point):
        return xyz_mm(point.Subtract(center), 3)

    records = []
    for element in [doc.GetElement(i) for i in group.GetMemberIds()] + tags:
        row = [element.UniqueId, int(id_value(element.GetTypeId())), bool(element.Pinned)]
        if isinstance(element, DB.IndependentTag):
            row.extend([relative(element.TagHeadPosition), bool(element.HasLeader)])
        elif isinstance(element, DB.TextNote):
            row.extend([relative(element.Coord), element.Text, float(element.Width)])
        elif isinstance(element, DB.CurveElement):
            curve = element.GeometryCurve
            row.extend([relative(curve.GetEndPoint(i)) for i in (0, 1)])
            row.append(int(id_value(element.LineStyle.Id)))
        else:
            location = element.Location
            row.extend([relative(location.Point), round(float(location.Rotation), 6),
                        get_string_param(element, address_key) or u""])
        records.append(row)
    return dumps_ascii(sorted(records))


def capture(doc, group, tags, origin, address_key):
    return {"uid": group.UniqueId, "type": group.GroupType.UniqueId,
            "members": [doc.GetElement(i).UniqueId for i in group.GetMemberIds()],
            "tags": [tag.UniqueId for tag in tags], "address_key": address_key,
            "origin": xyz_mm(origin, 5), "center": xyz_mm(group.Location.Point, 5),
            "geometry": geometry(doc, group, tags, address_key)}


def inspect_frame(doc, view, old):
    group = doc.GetElement(old["uid"])
    tags = [doc.GetElement(uid) for uid in old["tags"]]
    if group is None:
        if not any(tags) and not any(doc.GetElement(uid) for uid in old["members"]):
            return "gone", old["origin"]
        return "modified", old["origin"]
    if (not isinstance(group, DB.Group) or group.OwnerViewId != view.Id
            or group.GroupType.UniqueId != old["type"]):
        return "modified", old["origin"]
    origin = mm_xyz(old["origin"]).Add(group.Location.Point.Subtract(mm_xyz(old["center"])))
    if (group.Pinned or worksharing_conflict(doc, group)
            or any(t is None or t.OwnerViewId != view.Id or t.Pinned or
                   worksharing_conflict(doc, t) for t in tags)
            or geometry(doc, group, tags, old["address_key"]) != old["geometry"]):
        return "modified", xyz_mm(origin, 5)
    return "ok", xyz_mm(origin, 5)


def delete_frame(doc, view, old):
    if inspect_frame(doc, view, old)[0] != "ok":
        raise ValueError(tr(u"Изменённая рамка защищена.", u"Modified frame is protected."))
    group = doc.GetElement(old["uid"])
    allowed = {id_value(i) for i in group.GetMemberIds()}
    tags = [doc.GetElement(uid).Id for uid in old["tags"]]
    allowed.update(id_value(i) for i in tags + [group.Id])
    for eid in tags + [group.Id]:
        removed = doc.Delete(eid)
        if any(id_value(i) not in allowed for i in removed):
            raise ValueError(tr(u"У группы есть сторонние зависимости. Обновление отменено.",
                                u"External dependencies on the group. Update cancelled."))


def prepare(doc, view, controller, layouts, settings, resources, point=None, data=None):
    if data is None:
        data = read(view)
    current = data["controllers"].get(controller.UniqueId)
    if current is None and point is None:
        return None
    base = current["base"] if current else xyz_mm(point, 5)
    previous = current["rooms"] if current else {}
    states = {room: inspect_frame(doc, view, old) for room, old in previous.items()}
    wanted = [(layout.room, signature(layout, controller, settings, view.Scale, *resources),
               float(layout.frame_width_mm + GROUP_GAP_MM) * int(view.Scale)) for layout in layouts]
    reserved = []
    if current:
        # Keep new and expanding rooms clear of other linked controllers on this view.
        for uid, record in data["controllers"].items():
            if uid == controller.UniqueId:
                continue
            for other in record["rooms"].values():
                group = doc.GetElement(other["uid"])
                if group and isinstance(group, DB.Group):
                    center = xyz_mm(group.Location.Point, 5)
                    x = other["origin"][0] + center[0] - other["center"][0]
                    y = other["origin"][1] + center[1] - other["center"][1]
                    if abs(y - base[1]) < GROUP_STEP_MM * view.Scale:
                        reserved.append((x, x + other["width"]))
    actions = frame_plan(previous, states, wanted, base, reserved)
    return data, base, previous, actions


def apply(doc, view, controller, layouts, settings, resources, prepared):
    """Caller owns the transaction. Rebuild changed frames and their tags together."""
    from lowlife.skud_security_drawing import place_groups
    data, base, previous, actions = prepared
    symbols, tag, styles, text_type = resources
    if worksharing_conflict(doc, view):
        raise ValueError(tr(u"Чертёжный вид занят или устарел.", u"Drafting view is owned or out of date."))
    rooms = dict(previous)
    for room, action in actions.items():
        if action["op"] in ("replace", "remove"):
            delete_frame(doc, view, previous[room])
        if action["op"] in ("remove", "forget"):
            rooms.pop(room)
    changed = [layout for layout in layouts if actions[layout.room]["op"] in ("replace", "add")]
    warnings = []
    if changed:
        origins = {layout.room: mm_xyz(actions[layout.room]["origin"]) for layout in changed}
        records, warnings = place_groups(doc, view, origins, changed, symbols, tag, controller,
                                          settings, styles, text_type)
        for room, record in records.items():
            record.update(signature=actions[room]["signature"], width=actions[room]["width"])
            rooms[room] = record
    data["controllers"][controller.UniqueId] = {"base": base, "rooms": rooms}
    json_entity.write(view, json_entity.schema(SCHEMA, NAME), data)
    return warnings
