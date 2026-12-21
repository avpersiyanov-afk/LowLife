# -*- coding: utf-8 -*-
"""Project UGO lists; pure decisions, independent of Revit and WPF."""
try:
    unicode
except NameError:
    unicode = str
try:
    basestring
except NameError:
    basestring = str

import uuid
from lowlife.text_search import normalize
from lowlife.level_views_core import clean_view_name
from lowlife.i18n import tr
from lowlife.slab_marks_core import split_words


def tokens(text):
    """Comma/semicolon separated memberships, unique, preserving spelling."""
    return split_words(text, preserve_case=True)


def selected_rows(rows, group):
    """Explicit list membership OR intersection with the list's systems."""
    systems = set(tokens(group.get('systems')))
    return [row for row in rows if group['name'] in tokens(row.get('groups'))
            or systems.intersection(tokens(row.get('systems')))]


def validate(rows, groups):
    names = [g['name'].strip() for g in groups]
    if any(not name for name in names) or len(set(names)) != len(names):
        raise ValueError(tr(u'Имена списков должны быть непустыми и уникальными.',
                            u'List names must be nonempty and unique.'))
    known = set(names)
    for row in rows:
        unknown = set(tokens(row.get('groups'))) - known
        if unknown:
            raise ValueError(tr(u'Неизвестные списки: {}', u'Unknown lists: {}').format(
                u', '.join(sorted(unknown))))


def legend_name(group):
    return clean_view_name(u'УГО - ' + group['name'])


def rename_group(rows, old, new):
    """Rename explicit memberships together with a list (identity stays stable)."""
    for row in rows:
        row['groups'] = u', '.join(new if name == old else name
                                  for name in tokens(row.get('groups')))


def merge_catalog(catalog, saved):
    """Keep custom labels, including blanks; retain missing types in saved data."""
    result = []
    present = set()
    for uid, name in catalog:
        present.add(uid)
        row = dict(saved.get(uid, {}))
        row.update(uid=uid, name=name, available=True)
        row.setdefault('label', name)
        row.setdefault('systems', u'')
        row.setdefault('groups', u'')
        result.append(row)
    for uid in sorted(set(saved) - present):
        row = dict(saved[uid], uid=uid, available=False)
        row.setdefault('name', uid)
        row.setdefault('label', row['name'])
        row.setdefault('systems', u'')
        row.setdefault('groups', u'')
        result.append(row)
    return result


def make_profile(rows, groups, text_name):
    """Only portable data. No model IDs, legend ownership or generated items."""
    validate(rows, groups)
    return dict(version=1, text_name=text_name,
                groups=[dict(name=g['name'], systems=g.get('systems', u'')) for g in groups],
                rows=[dict(name=r['name'], label=r['label'], systems=r.get('systems', u''),
                           groups=r.get('groups', u'')) for r in rows
                      if r.get('groups') or r.get('systems') or r['label'] != r['name']])


def seed_profile(data, profile):
    """Populate only a new registry. Temporary keys never go to Revit as IDs."""
    if data['groups'] or data['rows'] or not profile:
        return
    if profile.get('version') != 1:
        raise ValueError(tr(u'Неизвестная версия шаблона УГО.', u'Unknown UGO preset version.'))
    rows, groups = profile.get('rows'), profile.get('groups')
    if (not isinstance(rows, list) or not isinstance(groups, list)
            or not isinstance(profile.get('text_name', u''), basestring)
            or any(not isinstance(entry, dict)
                   or not isinstance(entry.get('name'), basestring)
                   or not entry['name'].strip()
                   or not isinstance(entry.get('systems', u''), basestring)
                   for entry in rows + groups)
            or any(not isinstance(r.get('label'), basestring)
                   or not isinstance(r.get('groups', u''), basestring) for r in rows)
            or any(tokens(g['name']) != [g['name']] for g in groups)):
        raise ValueError(tr(u'Неверный формат шаблона УГО.', u'Invalid UGO preset format.'))
    # Apply the export whitelist on import too, even for hand-edited files.
    profile = make_profile(rows, groups, profile.get('text_name', u''))
    data['groups'] = [dict(name=g['name'], systems=g.get('systems', u''),
                           id=unicode(uuid.uuid4()), items=[]) for g in profile['groups']]
    data['rows'] = {u'preset-{}'.format(i): dict(row)
                    for i, row in enumerate(profile['rows'])}
    data['text_name'] = profile.get('text_name', u'')


def _name_parts(name):
    family, _, typ = normalize(name).partition(u' : ')
    return tuple(tuple(s.replace(u'_', u' ').split()) for s in (family, typ))


def _similar_parts(left, right):
    """Allow a different prefix, never discard a type number or a final qualifier."""
    fam, typ = left
    other, variant = right
    if not fam or not typ or not other or not variant:
        return False
    if typ != variant and not (typ == fam and variant == other):
        return False
    if fam == other:
        return True
    # Revit adds a numeric suffix to a duplicate family. Keep type numbers intact.
    if fam[:-1] == other[:-1] and min(len(fam[-1]), len(other[-1])) >= 4:
        if (fam[-1].rstrip('0123456789') == other[-1] or
                other[-1].rstrip('0123456789') == fam[-1]):
            return True
    # Match the complete shorter name or at least two common trailing words.
    size = min(len(fam), len(other))
    while size and fam[-size:] != other[-size:]:
        size -= 1
    return (size > 0 and len(u' '.join(fam[-size:])) >= 6 and
            (size >= 2 or size == min(len(fam), len(other))))


def _same_type(left, right):
    """A descriptive type can survive a complete family rename. Ignore short codes."""
    fam, typ = left
    other, variant = right
    return (typ == variant and len(typ) >= 2 and len(u' '.join(typ)) >= 10
            and typ != fam and variant != other)


def match_catalog(catalog, saved, point_ids=None, defaults=None):
    """Prefer live IDs, then exact names, then unique suffixes in both directions."""
    names = dict(catalog)
    result = {uid: row for uid, row in saved.items() if uid in names}
    missing = {uid: _name_parts(row.get('name', u'')) for uid, row in saved.items()
               if uid not in names}
    available = {uid: _name_parts(name) for uid, name in catalog
                 if uid not in result and (point_ids is None or uid in point_ids)}
    ambiguous = set()
    for compare in (None, _similar_parts, _same_type):
        candidates = {}
        claims = {}
        for old, parts in missing.items():
            if old in ambiguous:
                continue
            if compare is None:
                hits = [uid for uid, target in available.items() if parts == target]
            else:
                hits = [uid for uid, target in available.items()
                        if compare(parts, target)]
            if hits:
                candidates[old] = hits
                for uid in hits:
                    claims[uid] = claims.get(uid, 0) + 1
        for old, hits in candidates.items():
            uid = hits[0]
            if len(hits) == 1 and claims[uid] == 1:
                result[uid] = dict(saved[old], matched=saved[old]['name'])
                del missing[old]
            else:
                ambiguous.add(old)
        for uid in claims:
            del available[uid]
    for old in missing:
        result[old] = dict(saved[old], ambiguous=old in ambiguous)
    # Engineering defaults must not reserve a type before matching a preset.
    for uid, row in (defaults or {}).items():
        if uid in names:
            result.setdefault(uid, row)
    return merge_catalog(catalog, result)
