# -*- coding: utf-8 -*-
"""Per-document audit state. Only matching complete scopes may resolve issues."""

import hashlib
import json
from collections import Counter
from datetime import datetime
from lowlife.i18n import tr


def digest(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def check_scopes(keys, status, settings, rules, links, sheets, register):
    """Compare like scopes even when unrelated checks are enabled or disabled."""
    from lowlife import documentation_registry_core as registry
    from lowlife.documentation_check_core import CAB_IDS
    from lowlife.documentation_mapping import approved

    config = dict(settings)
    rows = config.pop("mapping_rows", [])
    common = digest([config, rules, links])
    mapped = set(registry.SCHEMES) | {"schematic", "SCH-101", "SCH-103"}
    approved_pairs = None
    if mapped.intersection(keys):
        approved_pairs = sorted((key, sorted(values)) for key, values in approved(rows).items())
    result = {}
    for key in keys:
        model = key in registry.MODEL_CHECKS or key in CAB_IDS
        if key in status or (not model and not sheets):
            continue
        scope = [common, [] if model else sheets, register if key == "register" else None]
        if config.get("designation_param") and (key in mapped or key == "GEN-109"):
            scope.append("match-by-designation")
        if key in mapped and approved_pairs:
            scope.append(approved_pairs)
        if key == "SCH-103":
            scope.append("physical-counts")
        result[key] = digest(scope)
    return result


def compare(previous, current, scopes):
    """current contains pairs of stable issue key and compact display data."""
    state = dict(previous)
    changes = []
    active = set()
    for uid, data in current:
        key = data[0]
        before = previous.get(uid)
        label = (tr(u"Новое", u"New") if not before else
                 tr(u"Вернулось", u"Returned") if before["closed"] else
                 tr(u"Осталось", u"Remaining"))
        active.add(uid)
        state[uid] = dict(data=data, closed=False, scope=scopes.get(key) or (before or {}).get("scope"))
        changes.append([label] + data)
    for uid, item in sorted(previous.items()):
        if uid in active or item["closed"]:
            continue
        data = item["data"]
        scope = scopes.get(data[0])
        if scope and scope == item["scope"]:
            state[uid] = dict(item, closed=True)
            label = tr(u"Исправлено", u"Fixed")
        else:
            label = tr(u"Не проверено", u"Not checked")
        changes.append([label] + data)
    return state, changes


def primary_groups(rows, locations, findings):
    """Only collapse known dependencies. Keep independent rules on one object separate."""
    groups, keys = {}, []
    priority = {"graphic_overlap": 0, "SCH-101": 0, "GEN-105": 0}
    for i, (row, loc, finding) in enumerate(zip(rows, locations, findings)):
        peer = getattr(finding, "peer", None)
        if peer and row.key in ("overlap", "graphic_overlap"):
            key = ("overlap", loc.sheet, tuple(sorted((loc.target, peer.UniqueId))))
        elif row.key in ("SCH-101", "SCH-103") and row.detail:
            key = ("diagram", row.kit, row.detail)
        elif row.key == "schematic" and isinstance(getattr(finding, "field", None), tuple):
            key = (row.key, getattr(row, "kit", None), loc.view, finding.field) if loc.view else (i,)
        elif row.key == "GEN-109":
            key = (row.key, row.kit, row.rule, row.detail)
        elif row.key == "GEN-105" and loc.view:
            key = (row.key, row.kit, loc.view, row.family or loc.target)
        elif loc.target:
            key = (row.key, loc.target, loc.linked, row.rule)
        else:
            key = (i,)
        keys.append(key)
        score = (priority.get(row.key, 1), i + 1)
        groups[key] = min(score, groups.get(key, score))
    return [groups[key][1] for key in keys]


def track(doc, rows, locations, findings, scopes):
    from lowlife.settings_core import JsonStore
    model = digest([doc.ProjectInformation.UniqueId, doc.PathName or doc.Title])
    store = JsonStore("LowLifeDocumentationHistory_" + model + ".json", share=False)
    saved = store.read(strict=True, missing={})
    current = []
    repeats = Counter()
    causes = primary_groups(rows, locations, findings)
    for row, loc, finding in zip(rows, locations, findings):
        peer = getattr(finding, "peer", None)
        target = [loc.target, loc.linked, loc.view, loc.sheet, peer.UniqueId if peer else None]
        if not any(target):
            target.extend([row.kit, row.number, row.detail])
        discriminator = getattr(finding, "field", None)
        # Keep the original identity when a missing-field explanation changes.
        rule = (tr(u"У узла неполные данные сопоставления", u"Incomplete node matching data")
                if isinstance(discriminator, tuple) else row.rule)
        base = digest([row.key, target, rule, discriminator])
        repeats[base] += 1
        uid = base + "-" + str(repeats[base])
        current.append((uid, [row.key, row.kit, row.number, row.element_id, row.rule, row.detail]))
    state, changes = compare(saved.get("items", {}), current, scopes)
    for i, change in enumerate(changes):
        change.append(u"#{}".format(causes[i]) if i < len(causes) else u"")
    runs = saved.get("runs", [])[-29:]
    runs.append(dict(time=datetime.now().isoformat(), counts=dict(Counter(r[0] for r in changes)),
                     scopes=scopes))
    if not store.write(dict(items=state, runs=runs), notify=False):
        raise IOError(store.path())
    return changes, causes


def history_table(changes):
    header = [tr(u"Статус", u"Status"), tr(u"Проверка", u"Check"), tr(u"Комплект", u"Set"),
              tr(u"Лист", u"Sheet"), tr(u"ID элемента", u"Element ID"),
              tr(u"Замечание", u"Finding"), tr(u"Описание", u"Details"), tr(u"Группа", u"Group")]
    return (tr(u"Динамика", u"Changes"), [header] + changes, [22, 21, 40, 14, 17, 44, 75, 12])
