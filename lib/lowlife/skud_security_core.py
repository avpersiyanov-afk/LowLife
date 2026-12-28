# -*- coding: utf-8 -*-
"""Rules, ordered connector plan, address groups and schedule notes (no Revit)."""
from collections import defaultdict, namedtuple
import re

from lowlife.i18n import tr
from lowlife.scs_circuits import make_load_name
from lowlife.skud_door_layout import normalize_family_name

CONTROLLER, READER, LONG_READER, INTERCOM = "controller", "reader", "long_reader", "intercom"
EXIT_BUTTON, DETECTOR, LOCK, RELEASE_BUTTON = "exit", "detector", "lock", "release"
POWER_SUPPLY, BOX, RELAY, TAG, SUPPLY_ICON = "supply", "box", "relay", "tag", "supply_icon"
ORDER = (READER, LONG_READER, INTERCOM, EXIT_BUTTON, DETECTOR, LOCK, RELEASE_BUTTON)
MODEL = (CONTROLLER,) + ORDER + (POWER_SUPPLY,)
FIXED = (BOX, RELAY, SUPPLY_ICON, TAG)
Rule = namedtuple("Rule", "role model_family model_type detail_family detail_type wire1 wire2")
Circuit = namedtuple("Circuit", "ports wire pair")
Device = namedtuple("Device", "id family role count wire1 wire2")


def rule_key(role, family, name):
    if role in FIXED:
        return (role, u"")
    return (normalize_family_name(family), normalize_family_name(name))


def index_rules(rows):
    rules = {}
    for row in rows:
        rule = Rule(*row)
        key = rule_key(*rule[:3])
        if (key in rules or rule.role not in MODEL + FIXED or not key[0]
                or (rule.role in FIXED and not all(rule[3:5]))):
            raise ValueError(tr(u"Проверьте соответствие СКУД «{}».",
                                u"Check the ACS mapping '{}'.").format(key))
        rules[key] = rule
    return rules


def find_rule(rules, family, name):
    key = rule_key(None, family, name)
    return rules.get(key) or rules.get((key[0], u""))


def merge_group_mapping(current, saved):
    """Import the optional per-project five-field format without losing wire settings."""
    aliases = {"power_supply": POWER_SUPPLY, "exit_button": EXIT_BUTTON, "release_button": RELEASE_BUTTON}
    rows = saved.get("rules", []) if isinstance(saved, dict) else saved
    additions = []
    for row in rows:
        role = aliases.get(row["role"], row["role"])
        key = rule_key(role, row["model_family"], row.get("model_type") or u"")
        existing = current.get(key)
        if existing and existing.role == LONG_READER and role == READER:
            role = LONG_READER
        wires = existing[-2:] if existing and existing.role == role else (u"", u"")
        additions.append(Rule(role, row["model_family"], row.get("model_type") or u"",
                              row["detail_family"], row.get("detail_type") or u"", *wires))
    tag = saved.get("tag") if isinstance(saved, dict) else None
    if tag:
        additions.append(Rule(TAG, u"", u"", tag["family"], tag["type_name"], u"", u""))
    merged = dict(current)
    merged.update(index_rules(additions))
    return merged


def connection_plan(devices, pairs, power_exit):
    """Pairs are lock ID -> release ID or list of IDs. Port indices are one-based."""
    groups = defaultdict(list)
    for device in sorted(devices, key=lambda d: (d.family, d.id)):
        groups[device.role].append(device)
    plans = []
    for role in ORDER[:-1] + (None, RELEASE_BUTTON):
        items = groups[role]
        if not items:
            continue
        if role in (DETECTOR, RELEASE_BUTTON):
            number = 1 if role == DETECTOR else 2
            wires = set((d.wire1 if number == 1 else d.wire2) for d in items)
            wires.discard(u"")
            if len(wires) > 1:
                raise ValueError(tr(u"Разные проводники для общей цепи.",
                                    u"Inconsistent conductors for a shared circuit."))
            plans.append(Circuit([(d.id, number) for d in items], next(iter(wires), u""), None))
            continue
        for d in items:
            dual = (role in (LONG_READER, INTERCOM) or (role == EXIT_BUTTON and power_exit)
                    or (role is None and d.count == 2))
            ports = [(d.id, 1)]
            if role == LOCK and d.id in pairs:
                releases = pairs[d.id]
                if not isinstance(releases, (list, tuple)):
                    releases = [releases]
                ports.extend((rid, 1) for rid in releases)
            plans.append(Circuit(ports, d.wire1, d.id if dual else None))
            if dual:
                plans.append(Circuit([(d.id, 2)], d.wire2, d.id))
    return plans


def adjacent(first, second):
    a, b = [re.match(r"^(.*?)(\d+)$", x or u"") for x in (first, second)]
    return bool(a and b and a.group(1) == b.group(1) and int(b.group(2)) == int(a.group(2)) + 1)


def note_lines(current, note, remove):
    """A note is a whole line. Keep unrelated lines, spacing and order."""
    note = note.strip()
    if not note or len(note.splitlines()) != 1:
        raise ValueError(tr(u"Выберите непустое однострочное примечание.",
                            u"Select a non-empty single-line note."))
    lines = current.splitlines()
    kept = [line for line in lines if line.strip() != note]
    if remove:
        return current if len(kept) == len(lines) else u"\n".join(kept)
    return current if len(kept) != len(lines) else u"\n".join(lines + [note])


def address_plan(base, rows, families=None):
    """Rows in panel order: (circuit id, note, [(device id, designation)]).
    One note identifies one passage. Without notes, count each designation separately.
    """
    addresses, loads, counters, groups = {}, {}, defaultdict(int), {}
    if families is not None:
        # Original Security numbering ignores circuit notes and uses creation order.
        rows = [(cid, u"", devices) for cid, _, devices in sorted(rows)]
    notes = set(note for _, note, _ in rows if note)
    if notes and any(not note for _, note, _ in rows):
        raise ValueError(tr(u"Заполните примечания во всех цепях контроллера.",
                            u"Fill the notes on all circuits of this controller."))
    for cid, note, devices in rows:
        names = []
        for did, code in sorted(devices):
            if note:
                index = groups.setdefault(note, len(groups) + 1)
            elif did not in addresses:
                key = families[did] if families is not None else code
                counters[key] += 1
                index = counters[key]
            if note or did not in addresses:
                address = u"{}.{}".format(base, index)
                if addresses.setdefault(did, address) != address:
                    raise ValueError(tr(u"ID {} входит в разные точки прохода.",
                                        u"ID {} belongs to different access points.").format(did))
            names.append(make_load_name(code, addresses[did]))
        if names:
            loads[cid] = names[0] if families is not None else u"; ".join(sorted(names))
    return addresses, loads


def frame_plan(previous, states, wanted, base, reserved=()):
    """Reserve unchanged frames first. Never move a neighbour to fit a larger frame."""
    desired = {room for room, _, _ in wanted}
    actions, occupied = {}, list(reserved)
    for room, old in previous.items():
        state, origin = states[room]
        if state == "modified":
            actions[room] = {"op": "protect"}
        elif room not in desired:
            actions[room] = {"op": "forget" if state == "gone" else "remove"}
    for room, signature, width in wanted:
        if room not in previous or room in actions:
            continue
        if states[room][0] == "ok" and signature == previous[room]["signature"]:
            actions[room] = {"op": "keep"}
    for room, action in actions.items():
        if action["op"] in ("protect", "keep"):
            x = states[room][1][0]
            occupied.append((x, x + previous[room]["width"]))
    for room, signature, width in sorted(wanted, key=lambda row: row[0] not in previous):
        if room in actions:
            continue
        origin = list(states[room][1] if room in previous else base)
        if room not in previous and occupied:
            origin[0] = max(origin[0], max(end for _, end in occupied))
        if any(origin[0] < end - 0.001 and origin[0] + width > start + 0.001
               for start, end in occupied):
            origin[0] = max(end for _, end in occupied)
        occupied.append((origin[0], origin[0] + width))
        op = "replace" if room in previous and states[room][0] == "ok" else "add"
        actions[room] = dict(op=op, origin=origin, signature=signature, width=width)
    return actions
