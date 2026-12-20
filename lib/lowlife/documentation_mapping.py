# -*- coding: utf-8 -*-
"""Project-specific correspondences between drafting symbols and model families."""

from collections import defaultdict

from lowlife.documentation_check_core import contains, device_match_key
from lowlife.i18n import tr
from lowlife.settings_core import JsonStore


FIELDS = ("designation", "node_family", "node_type", "model_family", "model_type")


def store_for(title):
    from lowlife.documentation_check_settings import project_names
    return JsonStore(u"LowLifeDocumentationMappings_{}.json".format(project_names(title)[-1]), share=False)


def signature(row):
    return tuple((row.get(field) or u"").strip() for field in FIELDS)


def load_rows(title):
    data = store_for(title).read(strict=True, missing={})
    rows = data.get("rows", [])
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(tr(u"Неверный формат сопоставлений", u"Invalid mapping format"))
    return rows


def approved(rows):
    """Only explicit approvals take effect. Multiple allowed model variants are alternatives."""
    result = defaultdict(list)
    for i, row in enumerate(rows):
        if not row.get("enabled"):
            continue
        key = signature(row)
        if not all(key[:4]):
            raise ValueError(tr(u"Строка {} · заполните обозначение, семейство и тип узла, семейство модели.",
                                u"Row {} · fill in designation, node family and type, and model family.").format(i+1))
        if key[3:] not in result[key[:3]]:
            result[key[:3]].append(key[3:])
    return dict(result)


def candidates(variants, devices, describe):
    if not variants:
        return devices
    selected = []
    for device in devices:
        family, kind = describe(device)
        if any(family == name and (not token or contains(kind, token)) for name, token in variants):
            selected.append(device)
    return selected


def devices_without_nodes(devices, count, variants, describe):
    """Match types for SCH-101 without changing the actual SCH-103 count."""
    if not count:
        return devices
    if not variants or not all(variants):
        return []
    allowed = [rule for options in variants for rule in options]
    return [device for device in devices if not candidates(allowed, [device], describe)]


def propose(nodes, devices):
    """Input tuples: set, address, designation, family, type. Count distinct addresses."""
    exact, blank, by_code = defaultdict(set), defaultdict(set), defaultdict(set)
    kits = set(n[0] for n in nodes if n[0])
    for kit, address, code, family, kind in devices:
        if not code or (kit and kits and kit not in kits):
            continue
        pair = (family, kind)
        if kit:
            by_code[code].add(pair)
        if address:
            if kit:
                exact[device_match_key(kit, address, code)].add(pair)
            else:
                blank[address, code].add(pair)
    sources = defaultdict(set)
    for kit, address, code, family, kind in nodes:
        sources[code, family, kind].add((kit, address))
    result = []
    for source, positions in sorted(sources.items()):
        code = source[0]
        hits, incomplete = defaultdict(set), defaultdict(set)
        for kit, address in positions:
            if not (address and code):
                continue
            for pair in exact.get(device_match_key(kit, address, code), ()):
                hits[pair].add((kit, address))
            for pair in blank.get((address, code), ()):
                incomplete[pair].add(address)
        targets = set(hits) | set(incomplete)
        if not targets:
            targets = by_code.get(code) or {(u"", u"")}
        for target in sorted(targets):
            key = source + target
            row = dict(zip(FIELDS, key))
            row.update(enabled=False, origin=list(key), hits=len(hits[target]), blank=len(incomplete[target]))
            result.append(row)
    return result


def merge(saved, proposals):
    """Refresh evidence without rewriting local edits or re-enabling disabled rules."""
    evidence_by_pair = {signature(row): row for row in proposals}
    pending = dict(evidence_by_pair)
    sources = set(signature(row)[:3] for row in saved)
    result = []
    for row in saved:
        entry = dict(row)
        key = signature(entry)
        origin = tuple(entry.get("origin") or key)
        pending.pop(origin, None)
        pending.pop(key, None)
        result.append(entry)
        evidence = evidence_by_pair.get(key, {})
        for field in ("hits", "blank"):
            entry[field] = evidence.get(field, 0)
    result.extend(pending[k] for k in sorted(pending) if k[3] or k[:3] not in sources)
    return result


def describe(element):
    from lowlife.link_views import safe_name
    return element.Symbol.Family.Name, safe_name(element.Symbol)


def generate(doc, settings):
    from Autodesk.Revit.DB import ViewType
    from lowlife import documentation_check as audit
    from lowlife.documentation_check_core import excluded
    from lowlife.fop_catalog import split_names
    masks = split_names(settings["skip_sheet_names"])
    nodes, visited = [], set()
    for row in audit.collect_sheets(doc, settings):
        if excluded(row.name, masks):
            continue
        for placement in audit._placements(doc, row.sheet):
            view = placement.view
            if view.ViewType != ViewType.DraftingView or view.Id in visited:
                continue
            visited.add(view.Id)
            for node, kit, value, code in audit._nodes(doc, view, settings):
                nodes.append(((kit or u"").strip(), (value or u"").strip(), code or u"") + describe(node))
    if not nodes:
        return []
    devices = audit._model_keys(doc, settings["sheet_kit_param"], settings["audit_device_match_param"],
                                settings["designation_param"], include_incomplete=True)
    return propose(nodes, (key + describe(el) for el, key in devices))
