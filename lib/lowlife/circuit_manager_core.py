# -*- coding: utf-8 -*-
"""Detached circuit rows and selection rules. No Revit or WPF objects."""
try:
    basestring
except NameError:
    basestring = str

from collections import Counter

from lowlife.circuit_load import filter_records
from lowlife.link_datums_core import natural_key
from lowlife.name_mask import render_mask
from lowlife.i18n import tr


class Member(object):
    def __init__(self, uid, number, name, category, level, mark, workset):
        self.uid, self.number = uid, number
        self.name, self.category, self.level = name, category, level
        self.mark, self.workset = mark, workset
        self.search = u" ".join((name, category, level, mark, workset, str(number)))


class Circuit(object):
    def __init__(self, uid, element_id, number, name, system, panel, members, wire, workset):
        self.uid, self.element_id = uid, element_id
        self.number, self.name, self.system = number, name, system
        self.panel_uid = panel.uid if panel else None
        self.panel_id = panel.number if panel else None
        self.panel = panel.name if panel else u""
        self.members = members
        self.count = len(members)
        self.wire, self.workset = wire, workset
        self.related = set(m.uid for m in members)
        self.related.add(uid)
        if panel:
            self.related.add(panel.uid)
        self.search = u" ".join([number, name, system, wire, workset, str(element_id),
                                 panel.search if panel else u""] + [m.search for m in members])


def filter_rows(rows, query=u"", system=None, selection=None, issue=0):
    """None means unfiltered. An empty selection must never match everything."""
    candidates = [r for r in rows if (not system or system == r.system)
                  and (selection is None or not r.related.isdisjoint(selection))
                  and (not issue or (issue == 1 and not r.panel_uid)
                       or (issue == 2 and not r.name.strip()) or (issue == 3 and not r.count))]
    return filter_records(candidates, query.strip(), search_key=lambda r: r.search)


def panel_groups(rows):
    """Group by identity. Similar or empty panel names do not merge sources."""
    counts = Counter(r.panel_uid for r in rows)
    names = {r.panel_uid: r.panel for r in rows if r.panel_uid}
    ids = {r.panel_uid: r.panel_id for r in rows}
    duplicates = Counter(names.values())
    result = []
    if None in counts:
        result.append((None, tr(u"Без панели"), counts[None]))
    for uid in sorted(names, key=lambda k: (natural_key(names[k]), k)):
        label = names[uid]
        if duplicates[label] > 1:
            label += u" · ID {}".format(ids[uid])
        result.append((uid, label, counts[uid]))
    return result


def edit_members(current, targets, panel_uid, removing):
    """Compute the exact postcondition before any model write."""
    if not targets or panel_uid in targets:
        raise ValueError(tr(u"Выберите устройства без панели-источника."))
    if removing:
        if not targets.issubset(current):
            raise ValueError(tr(u"Состав изменился. Обновите список цепей."))
        if current == targets:
            raise ValueError(tr(u"Оставьте в цепи хотя бы одно устройство."))
        return current - targets
    if current.intersection(targets):
        raise ValueError(tr(u"Часть выделенных устройств уже входит в цепь."))
    return current | targets


def load_name(mask, old, number):
    value = render_mask(mask, {1: old, 2: number})
    if not value:
        raise ValueError(tr(u"Получилось пустое имя нагрузки. Проверьте шаблон."))
    return value


def panel_key(rows, current):
    """Selected circuits take precedence over the left-hand panel filter."""
    keys = set(row.panel_uid for row in rows) if rows else {current}
    if len(keys) == 1:
        key = next(iter(keys))
        if key and key != u"*":
            return key
    return None


class PanelData(object):
    """Values that may outlive the Revit external event. No API handles."""
    def __init__(self, rows, slots, fields, panel_fields):
        self.rows = rows
        self.original = slots
        self.fields = fields
        self.panel_fields = panel_fields
        self.state = {r.uid: (r.panel_uid, r.panel, r.number, r.name, r.related) for r in rows}

    def check_current(self, current, values, panel_values):
        # Compare by identity even when Revit returns a different row order.
        conflict = self.original != current.original or self.state != current.state
        for uid, edits in values.items():
            for key in edits:
                if self.fields[key][uid] != current.fields.get(key, {}).get(uid):
                    conflict = True
        for key in panel_values:
            if self.panel_fields[key] != current.panel_fields.get(key):
                conflict = True
        if conflict:
            raise ValueError(tr(u"Данные щита изменились в Revit. Отмените правки и откройте щит заново."))


def panel_layout(layout, available):
    """Resolve saved keys before changing the grid. Parameter IDs can differ across models."""
    invalid = tr(u"Повреждена конфигурация столбцов.", u"Invalid column configuration.")
    if not isinstance(layout, list) or not layout:
        raise ValueError(invalid)
    by_name = {}
    for key in available:
        if u" [ID " in key:
            by_name.setdefault(key.rsplit(u" [ID ", 1)[0], []).append(key)
    result, missing, seen = [], [], set()
    saved_names = Counter()
    for entry in layout:
        if not isinstance(entry, list) or len(entry) != 3:
            raise ValueError(invalid)
        key, width, star = entry
        if (not isinstance(key, basestring) or not isinstance(star, bool)
                or not isinstance(width, (int, float)) or not 0 < width < float("inf")):
            raise ValueError(invalid)
        if key in seen:
            raise ValueError(invalid)
        seen.add(key)
        saved_names[key.rsplit(u" [ID ", 1)[0]] += 1
    for key, width, star in layout:
        if key not in available:
            name = key.rsplit(u" [ID ", 1)[0]
            candidates = by_name.get(name, [])
            if len(candidates) != 1 or saved_names[name] != 1:
                missing.append(key)
                continue
            key = candidates[0]
        result.append((key, float(width), star))
    return result, missing


def shift_slots(positions, selected, step):
    """Move each selected run past one neighbour, preserving free slots and row order."""
    result = dict(positions)
    neighbour = None
    for uid in sorted(positions, key=positions.get, reverse=step > 0):
        if uid not in selected:
            neighbour = uid
        elif neighbour is not None:
            result[uid], result[neighbour] = result[neighbour], result[uid]
    return result


def slot_moves(original, requests):
    """Plan swaps by circuit identity, including displaced circuits and vacant slots."""
    positions = dict(original)
    occupied = {slot: uid for uid, slot in original.items()}
    if len(occupied) != len(original) or any(slot < 1 for slot in occupied):
        raise ValueError(tr(u"Не удалось однозначно определить позиции цепей щита."))
    targets = {}
    for uid, value in requests.items():
        value = u"{}".format(value or u"").strip()
        if not value:
            continue
        if not value.isdecimal() or int(value) < 1:
            raise ValueError(tr(u"Укажите целую позицию от 1."))
        slot = int(value)
        if slot in targets:
            raise ValueError(tr(u"Позиция {} указана дважды.").format(slot))
        targets[slot] = uid
    moves = []
    for dst, uid in sorted(targets.items()):
        src = positions[uid]
        if src == dst:
            continue
        other = occupied.pop(dst, None)
        del occupied[src]
        if other is not None:
            positions[other] = src
            occupied[src] = other
        moves.append((uid, src, dst, other))
        positions[uid] = dst
        occupied[dst] = uid
    return moves, positions
