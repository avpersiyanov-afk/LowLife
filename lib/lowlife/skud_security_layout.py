# -*- coding: utf-8 -*-
"""Paper coordinates in mm, independent of the Revit drafting view scale."""
from collections import defaultdict, namedtuple
import json
from lowlife import skud_security_core as mapping
from lowlife.i18n import source_text, tr

CABLE_CONNECTION_Y_MM = 2.5
TAG_GAP_MM = 1.5
GROUP_STEP_MM = 80
EXTRA_ROW_STEP_MM = 50
FRAME_LEFT_MM = -25
FRAME_WIDTH_MM = 77
FRAME_BOTTOM_MM = -7.5
FRAME_BODY_HEIGHT_MM = 55.5
FRAME_HEADER_HEIGHT_MM = 6
FRAME_WRAPPED_HEADER_HEIGHT_MM = 9
GROUP_GAP_MM = GROUP_STEP_MM - FRAME_WIDTH_MM

Placement = namedtuple("Placement", "family type_name x y source role")
GroupLayout = namedtuple(
    "GroupLayout", "room placements line_specs controller_notes frame_width_mm")
DEVICE_POSITIONS = (
    (mapping.EXIT_BUTTON, -15, 10),
    (mapping.READER, -15, 20),
    (mapping.LONG_READER, -15, 20),
    (mapping.INTERCOM, -15, 25),
    (mapping.RELEASE_BUTTON, 37, 5),
    (mapping.LOCK, 37, 25.75),
)


def controller_note(note, panel, previous_signature=None):
    """Model text is independent of the UI. Retain English in existing frames."""
    template = source_text(u"Группа кабелей {}\rк контроллеру {}")
    if previous_signature:
        # Field 4 of the v1 signature contains the rendered (offset, caption) pairs.
        captions = json.loads(previous_signature)[4]
        if captions and captions[0][1].startswith(u"Cable group "):
            template = u"Cable group {}\rto controller {}"
    return template.format(note or u"\u2014", panel or u"\u2014")


def symbol(rule, x, y, source=None):
    if not rule.detail_family or not rule.detail_type:
        raise ValueError(tr(u"Не задано УГО «{}» (Shift+клик).",
                            u"No symbol for '{}' (Shift+click).").format(rule.model_family))
    return Placement(rule.detail_family, rule.detail_type, x, y, source, rule.role)


def fixed(rules, role, x, y):
    rule = rules.get((role, u""))
    if rule is None:
        raise ValueError(tr(u"Не назначено УГО «{}» (Shift+клик).",
                            u"Assign a symbol for '{}' (Shift+click).").format(role))
    return symbol(rule, x, y)


def block(devices, circuits, rules, equipment):
    """devices maps IDs to (source, rule). One box with optional relays per group."""
    placements = list(equipment)
    lines = []
    by_role = defaultdict(list)
    connections = defaultdict(set)
    for cid, ids in circuits.items():
        for did in ids:
            connections[did].add(cid)
    for did in sorted(devices):
        by_role[devices[did][1].role].append(did)

    def wire(style, *points):
        lines.append((style, [(a, b) for a, b in zip(points, points[1:]) if a != b]))

    def feed(style, x, y, lane):
        wire(style, (x, y), (lane, y), (lane, CABLE_CONNECTION_Y_MM))

    locks = by_role[mapping.LOCK]
    box = fixed(rules, mapping.BOX, 10, 16)
    if locks:
        box = box._replace(source=devices[locks[0]][0])
    placements.append(box)
    wire("power", (2.5, 2.5), (2.5, 16), (10, 16))
    button = by_role[mapping.EXIT_BUTTON]
    powered = button and len(connections[button[0]]) > 1
    readers = by_role[mapping.READER] + by_role[mapping.LONG_READER]
    intercoms = by_role[mapping.INTERCOM]
    for role, x, y in DEVICE_POSITIONS:
        for index, did in enumerate(by_role[role]):
            source, rule = devices[did]
            dy = y - index * EXTRA_ROW_STEP_MM
            if role in (mapping.READER, mapping.LONG_READER):
                pos = readers.index(did)
                if button:
                    dy = 22 - pos * EXTRA_ROW_STEP_MM
                elif len(readers) > 1 or intercoms:
                    dy = (10, 22)[pos % 2] - (pos // 2) * EXTRA_ROW_STEP_MM
                lower = dy == 10
                feed("data", x, 22 if dy == 20 else dy, -3.75 if lower else (-1.25 if powered else -2.5))
                if role == mapping.LONG_READER and len(connections[did]) > 1:
                    feed("power", x, dy - 1, 0)
            elif role == mapping.EXIT_BUTTON:
                dual = len(connections[did]) > 1
                feed("monitor", x, dy - 1 if dual else dy, -3.75)
                if dual:
                    feed("power", x, dy + 1, -2.5)
            elif role == mapping.INTERCOM:
                feed("monitor", x, dy, -1.25 if powered else -2.5)
                feed("data", x, dy + 2, 0 if powered else -1.25)
            elif role == mapping.LOCK:
                relay_y = 16 + dy - y
                placements.append(fixed(rules, mapping.RELAY, 37, relay_y))
                wire("control", (10, 16), (10, relay_y), (37, relay_y))
                wire("power", (10, 17.5), (27.5, 17.5), (27.5, dy), (37, dy))
            elif role == mapping.RELEASE_BUTTON:
                wire("monitor", (3.75, 2.5), (3.75, 11.5), (25.5, 11.5), (25.5, dy-1), (37, dy-1))
                if len(connections[did]) > 1:
                    wire("power", (10, 14.5), (27.5, 14.5), (27.5, dy+1), (37, dy+1))
            placements.append(symbol(rule, x, dy, source))

    seen, row = set(), 0
    detectors = set(by_role[mapping.DETECTOR])
    batches = [detectors.intersection(circuits[cid]) for cid in sorted(circuits)]
    for batch in sorted(batches, key=len, reverse=True):
        ids = sorted(batch - seen)
        for index, did in enumerate(ids):
            source, rule = devices[did]
            x = 10 if index % 2 == 0 else 37
            y = 35.5 - (row + index // 2) * EXTRA_ROW_STEP_MM
            placements.append(symbol(rule, x, y, source))
            if index % 2 or index == len(ids) - 1:
                wire("monitor", (1.25, 2.5), (1.25, y), (x, y))
        row += (len(ids)+1) // 2
        seen.update(ids)
    return placements, lines


def power_line_endpoints(placements):
    controller = next((item for item in placements if item.role == mapping.CONTROLLER), None)
    supply = next((item for item in placements if item.role == mapping.POWER_SUPPLY), None)
    if controller is None or supply is None:
        return None
    return (controller.x, controller.y), (supply.x, supply.y)


def merge_layouts_by_room(layouts):
    by_room = defaultdict(list)
    room_order = []
    for layout in layouts:
        if layout.room not in by_room:
            room_order.append(layout.room)
        by_room[layout.room].append(layout)

    merged = []
    for room in room_order:
        indexed = list(enumerate(by_room[room]))
        # Блок с контроллером ставится первым, остальные сохраняют исходный порядок.
        indexed.sort(key=lambda entry: (
            not any(item.role == mapping.CONTROLLER for item in entry[1].placements),
            entry[0]))
        placements, line_specs, controller_notes = [], [], []
        block_count = len(indexed)
        for index, (_, layout) in enumerate(indexed):
            block_offset = index * GROUP_STEP_MM
            placements.extend(item._replace(x=item.x + block_offset)
                              for item in layout.placements)
            for style_name, segments in layout.line_specs:
                shifted = [((start[0] + block_offset, start[1]),
                            (end[0] + block_offset, end[1]))
                           for start, end in segments]
                line_specs.append((style_name, shifted))
            controller_notes.extend((block_offset + note_x, text)
                                    for note_x, text in layout.controller_notes)
        merged.append(GroupLayout(
            room, placements, line_specs, controller_notes,
            FRAME_WIDTH_MM + (block_count - 1) * GROUP_STEP_MM))
    return merged
