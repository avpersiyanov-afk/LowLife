# -*- coding: utf-8 -*-
"""Pure comparison of architectural elements, grouped by source level."""
from collections import defaultdict
from lowlife import parking_marks_core as parking

_PARKING_WORDS = parking.split_words(next(g.words for g in parking.GROUPS if g.key == 'parking'))
POSITION_CATEGORIES = ('OST_Walls', 'OST_Doors', 'OST_Windows')
MODEL_CATEGORIES = POSITION_CATEGORIES + ('OST_Rooms',)


def model_comparison(before, current):
    """Align whole-model snapshots for reporting without changing either file."""
    if current.get('source', [])[:1] != ['model']:
        raise ValueError('Expected an open AR model snapshot')
    legacy = before.get('categories') == sorted(POSITION_CATEGORIES)
    if legacy:
        # A previous export without rooms cannot establish additions or renames.
        before = dict(before, categories=sorted(MODEL_CATEGORIES), missing_room_names=True)
    for data in (before, current):
        if (data.get('schema') != 1 or data.get('source') != current['source']
                or data.get('categories') != sorted(MODEL_CATEGORIES)
                or not data.get('levels') or set(data['levels']) != set(data.get('rows', {}))
                or set(data['levels']) != set(data.get('level_names', {}))):
            raise ValueError('Incompatible AR model snapshot')
    if legacy:
        rows = {level: {uid: row for uid, row in items.items() if not row.get('room')}
                for level, items in current['rows'].items()}
        if not rows.get('unassigned'):
            rows.pop('unassigned', None)
        current = dict(current, rows=rows, levels=sorted(rows),
                       level_names={k: current['level_names'][k] for k in rows})
    levels = sorted(set(before['levels']) | set(current['levels']))
    return tuple(dict(data, levels=levels,
                      rows=dict((uid, data['rows'].get(uid, {})) for uid in levels))
                 for data in (before, current))


def room_name(name):
    """Keep the number and geometry of parking spaces, omit their name."""
    name = (name or u"").strip()
    compact = u"".join(name.split())
    return u"" if parking.has_word(compact, _PARKING_WORDS) else name


def _room_row(snapshot, row):
    if not row or 'boundary' not in row or 'room_number_param' in snapshot:
        return row
    # Legacy Room.Name includes Revit's built-in number. It is not the project number.
    name = row['name']
    suffix = u" " + (row.get('number') or u"")
    if name.endswith(suffix):
        name = name[:-len(suffix)]
    return dict(row, name=room_name(name), number=u"")


def differences(before, after):
    """Compare within each level so a level move is visible on both plans."""
    if any(before[k] != after[k] for k in ('source', 'levels', 'schema', 'categories')):
        raise ValueError('Incompatible AR snapshots')
    result = defaultdict(list)
    for level in after['levels']:
        old = before['rows'][level]
        new = after['rows'][level]
        for uid in sorted(set(old) | set(new)):
            a, b = _room_row(before, old.get(uid)), _room_row(after, new.get(uid))
            if a and b and a.get('room') and b.get('room') and a['name'] == b['name']:
                continue  # Room number and bounds provide context for the name check.
            if a == b or (a and b and 'boundary' in a and 'boundary' in b
                          and before.get('room_number_param') != after.get('room_number_param')
                          and dict(a, number=b['number']) == b):
                continue
            kind = 'added' if not a else 'removed' if not b else 'changed'
            result[level].append((kind, a, b))
    return dict(result)


def level_differences(before, after):
    """Compare names and host elevations. Old snapshots lack elevations."""
    old_names, new_names = before['level_names'], after['level_names']
    old_z = before.get('level_z_mm', {})
    new_z = after.get('level_z_mm', {})
    return [uid for uid in after['levels']
            if old_names.get(uid) != new_names.get(uid)
            or (uid in old_z and uid in new_z and old_z[uid] != new_z[uid])]


def markers(change):
    """Emit distinct host-space boxes in mm, even for overlapping positions."""
    kind, old, new = change
    if (new or old).get('room'):
        box = (new or {}).get('box') or (old or {}).get('box')
        if box:
            yield kind, box, 100
        return
    if old and new and old['box'][:2] + old['box'][3:5] == new['box'][:2] + new['box'][3:5]:
        yield 'changed', new['box'], 100
    else:
        if old:
            yield 'removed', old['box'], 150
        if new:
            yield 'added', new['box'], 50


def rectangle(box, pad):
    x, y, _, right, top, _ = box
    return [(x-pad, y-pad), (right+pad, y-pad), (right+pad, top+pad), (x-pad, top+pad)]


def latest(folder, prefix):
    """Use only completed snapshots for this host and link instance."""
    import os
    names = [name for name in os.listdir(folder)
             if name.startswith(prefix) and name.endswith('.json')
             and len(name) == len(prefix) + 25 and name[len(prefix):-5].isdigit()]
    return os.path.join(folder, max(names)) if names else None


def description(row, show_location=False):
    if not row:
        return u"\u2014"
    fields = [row.get('number'), row['name']]
    if row.get('room'):
        return u" · ".join(v for v in fields if v) or u"—"
    if row['type'] != row['name']:
        fields.append(row['type'])
    label = u" ".join(v for v in fields if v).replace(u"|", u"/")
    x, y, z, right, top, upper = row['box']
    text = u"{} \u00b7 ({:.1f}, {:.1f}, {:.1f}) \u00b7 {:.1f} \u00d7 {:.1f} \u00d7 {:.1f}".format(
        label, (x + right) / 2.0, (y + top) / 2.0, float(z), float(right - x), float(top - y), float(upper - z))
    loc = row.get('location') or {}
    if show_location and loc:
        points = [u"({:.1f}, {:.1f}, {:.1f})".format(*map(float, loc[key]))
                  for key in ('point_mm', 'start_mm', 'mid_mm', 'end_mm') if key in loc]
        text += u" · XYZ " + u" → ".join(points)
        if 'rotation_deg' in loc:
            text += u" · {:.2f}°".format(float(loc['rotation_deg']))
    return text
