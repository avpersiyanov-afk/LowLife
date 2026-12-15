# -*- coding: utf-8 -*-
"""Pure comparison of linked architectural elements, grouped by source level."""
from collections import defaultdict


def differences(before, after):
    """Compare within each level so a level move is visible on both plans."""
    if any(before[k] != after[k] for k in ('source', 'levels', 'schema', 'categories')):
        raise ValueError('Incompatible AR snapshots')
    result = defaultdict(list)
    for level in after['levels']:
        old = before['rows'][level]
        new = after['rows'][level]
        for uid in sorted(set(old) | set(new)):
            a, b = old.get(uid), new.get(uid)
            if a == b:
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
