# -*- coding: utf-8 -*-
"""Read-only checks for documentation on Revit sheets."""

from lowlife.element_ids import id_value
from collections import Counter, defaultdict, namedtuple

from Autodesk.Revit.DB import (
    BuiltInCategory, FamilyInstance, FilteredElementCollector,
    RevitLinkInstance, ScheduleSheetInstance, ViewPlan, Viewport, ViewType,
)
from pyrevit.revit.db import query

from lowlife import documentation_check_core as core
from lowlife.fop_catalog import split_names
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.loi_check import element_info, read_param
from lowlife.params import param_to_text
from lowlife.room_tags import _is_orphaned, _room_placed, _tagged_room_key


SheetRow = namedtuple("SheetRow", "kit number name sheet")
Finding = namedtuple("Finding", "kit number sheet target check_id rule detail")
Placement = namedtuple("Placement", "element view boxes")
CodeCheck = namedtuple("CodeCheck", "option handler")
NodeMatch = namedtuple("NodeMatch", "sheet view node kit value devices")
PAPER_TOLERANCE_FT = 0.5 / 304.8


def collect_sheets(doc, settings):
    """Collect and sort sheets from the configured sets, including cover sheets."""
    kit_param = settings["sheet_kit_param"]
    number_param = settings.get("sheet_sequence_param", u"").strip()
    kit_filter = settings.get("kit_filter", u"").strip()
    rows = []
    for sheet in query.get_sheets(doc=doc, include_placeholders=False):
        kit = param_to_text(sheet.LookupParameter(kit_param)).strip()
        if kit and core.contains(kit, kit_filter):
            number = param_to_text(sheet.LookupParameter(number_param)).strip() if number_param else u""
            rows.append(SheetRow(kit, number, safe_name(sheet), sheet))
    return sorted(rows, key=core.sheet_sort_key)


def _finding(row, check_id, rule, detail=u"", target=None):
    return Finding(row.kit, row.number, row.sheet, target, check_id, rule, detail)


def _number_findings(doc, rows, settings):
    invalid, duplicates, gaps = core.numbering(rows)
    findings = [
        _finding(row, "numbering", tr(u"Неверный номер листа", u"Invalid sheet number"),
                 row.number or tr(u"Параметр пуст", u"Empty parameter"))
        for row in invalid
    ]
    for _, group in duplicates:
        for row in group:
            others = u", ".join(other.name for other in group if other is not row)
            findings.append(_finding(
                row, "numbering", tr(u"Дубль номера листа", u"Duplicate sheet number"), others))
    for kit, start, end in gaps:
        label = u"{}".format(start) if start == end else u"{}–{}".format(start, end)
        findings.append(Finding(
            kit, label, None, None, "numbering", tr(u"Пропуск номера листа", u"Missing sheet number"), u""))
    return findings


def code_checks():
    """Register a CheckOption and a handler (doc, audited sheets, settings)."""
    return (
        CodeCheck(
            core.CheckOption("numbering", tr(u"Последовательность номеров", u"Number sequence"),
                             ("sheet_sequence_param",)),
            _number_findings),
    )


def check_options(custom_rules=()):
    return (tuple(check.option for check in code_checks()) + core.placement_checks()
            + tuple(core.CheckOption(core.custom_check_key(rule.name), rule.name, ())
                    for rule in custom_rules))


def register_findings(rows, register):
    """Compare names and counts by set, preserving duplicate occurrences."""
    actual = Counter(row.kit for row in rows)
    expected = Counter(kit for kit, _ in register)
    missing, extra = core.compare_register(rows, register)
    findings = []
    for kit in sorted(set(actual) | set(expected)):
        if actual[kit] != expected[kit]:
            findings.append(Finding(
                kit, u"", None, None,
                tr(u"Количество листов отличается", u"Different sheet count"),
                tr(u"Revit: {}, реестр: {}", u"Revit: {}, register: {}").format(
                    actual[kit], expected[kit])))
    for counts, label in (
            (missing, tr(u"Лишний лист в Revit", u"Extra sheet in Revit")),
            (extra, tr(u"Лист отсутствует в Revit", u"Sheet missing in Revit"))):
        for (kit, name), count in sorted(counts.items()):
            findings.append(Finding(kit, u"", None, None, "register", label, u"{} × {}".format(count, name)))
    return findings


def _rect(minimum, maximum):
    return (minimum.X, minimum.Y, maximum.X, maximum.Y)


def _box(element, sheet):
    box = element.get_BoundingBox(sheet)
    return _rect(box.Min, box.Max) if box is not None else None


def _outline_box(outline):
    return None if outline is None or outline.IsEmpty else _rect(
        outline.MinimumPoint, outline.MaximumPoint)


def _placements(doc, sheet, measure=False):
    for element_id in sheet.GetAllViewports():
        viewport = doc.GetElement(element_id)
        view = doc.GetElement(viewport.ViewId)
        if view is not None:
            boxes = [
                _outline_box(viewport.GetBoxOutline()),
                _outline_box(viewport.GetLabelOutline()),
            ] if measure else ()
            yield Placement(viewport, view, boxes)
    for instance in FilteredElementCollector(doc).OwnedByView(sheet.Id).OfClass(ScheduleSheetInstance):
        view = doc.GetElement(instance.ScheduleId)
        if view is not None and not view.IsTitleblockRevisionSchedule:
            yield Placement(instance, view, [_box(instance, sheet)] if measure else ())


def _frame_findings(doc, row, placements, frame_token):
    sheet = row.sheet
    title_blocks = (FilteredElementCollector(doc).OwnedByView(sheet.Id)
                    .OfCategory(BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType())
    frames = []
    for block in title_blocks:
        _, family_name, _ = element_info(doc, block)
        if core.contains(family_name, frame_token):
            frames.append(_box(block, sheet))
    frames = [frame for frame in frames if frame]
    findings = []
    if not frames:
        findings.append(_finding(row, "frame", tr(u"Рамка не найдена", u"Frame not found"), frame_token))
    else:
        for item in placements:
            boxes = [box for box in item.boxes if box]
            if not boxes:
                findings.append(_finding(row, "frame", tr(u"Границы вида недоступны", u"View bounds unavailable"),
                                         safe_name(item.view), item.element))
            elif not any(all(core.contains_box(frame, box, PAPER_TOLERANCE_FT)
                             for box in boxes) for frame in frames):
                findings.append(_finding(row, "frame", tr(u"За границей рамки", u"Outside the frame"),
                                         safe_name(item.view), item.element))
    return findings


def _required_placement_findings(row, placements, settings, checks):
    findings = []
    views = [(item.view.ViewType, safe_name(item.view)) for item in placements]
    if "required_view" in checks:
        prefix = settings["view_prefix"].strip()
        if not any(isinstance(item.element, Viewport) and item.view.ViewType != ViewType.Legend
                   and name.startswith(prefix) for item, (_, name) in zip(placements, views)):
            findings.append(_finding(row, "required_view", tr(u"Нет обязательного вида", u"Required view missing"), prefix))
    if "legend" in checks:
        legend = settings["legend_token"].strip()
        if not any(kind == ViewType.Legend and core.contains(name, legend) for kind, name in views):
            findings.append(_finding(row, "legend", tr(u"Нет обязательной легенды", u"Required legend missing"), legend))
    if "explication" in checks and core.contains(row.name, u"План"):
        explication = settings["explication_token"].strip()
        if not any(core.contains(name, explication) for _, name in views):
            findings.append(_finding(row, "explication", tr(u"Нет экспликации помещений", u"Room schedule missing"), explication))
    return findings


def _unmarked_rooms(doc, view, tag_token, links):
    marked = set()
    tags = (FilteredElementCollector(doc, view.Id).OfCategory(BuiltInCategory.OST_RoomTags)
            .WhereElementIsNotElementType())
    for tag in tags:
        type_name, family_name, _ = element_info(doc, tag)
        if not _is_orphaned(tag) and (core.contains(family_name, tag_token)
                                     or core.contains(type_name, tag_token)):
            marked.add(_tagged_room_key(tag))

    missing = []
    unavailable = []
    visible_link_ids = set(FilteredElementCollector(doc, view.Id).OfClass(RevitLinkInstance)
                           .ToElementIds()) if links else set()
    for link in [None] + [link for link in links if link.Id in visible_link_ids]:
        try:
            collector = (FilteredElementCollector(doc, view.Id) if link is None else
                         FilteredElementCollector(doc, view.Id, link.Id))
            rooms = list(collector.OfCategory(BuiltInCategory.OST_Rooms)
                         .WhereElementIsNotElementType())
        except Exception:
            unavailable.append(safe_name(link) if link is not None else doc.Title)
            continue
        source_id = id_value(link.Id) if link is not None else 0
        for room in rooms:
            if not _room_placed(room):
                continue
            if (source_id, id_value(room.Id)) not in marked:
                label = u"{} {}".format(room.Number, safe_name(room)).strip()
                if link is not None:
                    label = u"{} · {} [#{}]".format(label, safe_name(link), room.Id)
                missing.append((label, room if link is None else link))
    return missing, unavailable


def _modeled_device_index(doc, kit_param, match_param):
    devices = defaultdict(list)
    for element in FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
        if element.ViewSpecific:
            continue
        _, kit = read_param(doc, element, kit_param)
        if not (kit or u"").strip():
            continue
        _, value = read_param(doc, element, match_param)
        key = core.device_match_key(kit, value)
        if key is not None:
            devices[key].append(element)
    return devices


def _node_findings(doc, row, view, settings, keys, devices, matches):
    """Find model candidates for each view-specific family on a drafting view."""
    match_param = settings["audit_device_match_param"].strip()
    kit_param = settings["sheet_kit_param"]
    mask = settings.get("audit_node_family_token", u"").strip()
    view_name = safe_name(view)
    checked = 0
    findings = []
    for node in (FilteredElementCollector(doc).OwnedByView(view.Id).OfClass(FamilyInstance)
                 .WhereElementIsNotElementType()):
        if not node.ViewSpecific:
            continue
        if mask:
            _, family_name, _ = element_info(doc, node)
            if not core.contains(family_name, mask):
                continue
        found, value = read_param(doc, node, match_param)
        if not mask and not found:
            continue
        checked += 1
        _, kit = read_param(doc, node, kit_param)
        key = core.device_match_key(kit, value)
        if key is None:
            missing = [name for name, text in ((kit_param, kit), (match_param, value))
                       if not (text or u"").strip()]
            findings.append(_finding(
                row, "schematic", tr(u"У узла неполные данные сопоставления", u"Incomplete node matching data"),
                u"{} · {}".format(view_name, u", ".join(missing)), node))
            continue
        candidates = devices.get(key, ())
        if not candidates:
            findings.append(_finding(
                row, "schematic", tr(u"Устройство с таким комплектом и значением не найдено",
                        u"No device with this set and parameter value was found"),
                u"{} · {} · {} = {}".format(view_name, key[0], match_param, key[1]), node))
            continue
        if matches is not None:
            matches.append(NodeMatch(row.sheet, view, node, key[0], key[1], candidates))
        if len(candidates) > 1:
            findings.append(_finding(
                row, "schematic", tr(u"Несколько устройств подходят к узлу схемы", u"Multiple devices match the schematic node"),
                u"{} · {} · {} = {} · {}".format(view_name, key[0], match_param, key[1], len(candidates)), node))
            continue
        source = candidates[0]
        for name in keys:
            model_found, model = read_param(doc, source, name)
            node_found, schematic = read_param(doc, node, name)
            if model_found and node_found and (model or u"").strip() == (schematic or u"").strip():
                continue
            absent = tr(u"Параметр отсутствует", u"Parameter absent")
            findings.append(_finding(
                row, "schematic", tr(u"Параметр узла схемы", u"Schematic node parameter"),
                tr(u"{} · {} · модель [#{}]: {} · схема: {}",
                   u"{} · {} · model [#{}]: {} · schematic: {}").format(
                       view_name, name, source.Id, model if model_found else absent,
                       schematic if node_found else absent), node))
    return findings, checked


def _room_links(doc):
    links = []
    links_with_rooms = {}
    for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        linked_doc = link.GetLinkDocument()
        if linked_doc is None:
            continue
        if linked_doc not in links_with_rooms:
            links_with_rooms[linked_doc] = (FilteredElementCollector(linked_doc)
                .OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()
                .GetElementCount() > 0)
        if links_with_rooms[linked_doc]:
            links.append(link)
    return links


def _parameter_findings(doc, row, element, rules):
    findings = []
    for rule in rules:
        if rule.sheet_filter and not core.contains(row.name, rule.sheet_filter):
            continue
        target_name = safe_name(element)
        label = rule.parameter or tr(u"Имя", u"Name")
        found, value = (read_param(doc, element, rule.parameter)
                        if rule.parameter else (True, target_name))
        if core.rule_matches(rule, found, value):
            continue
        if not found:
            value = tr(u"Параметр отсутствует", u"Parameter absent")
        elif not (value or u"").strip():
            value = tr(u"Пусто", u"Empty")
        operation = tr(dict(core.RULE_OPERATION_LABELS)[rule.operation])
        expectation = u"{} {}".format(operation, rule.expected).strip()
        detail = tr(u"{} · {} · ожидается «{}», получено «{}»",
                    u"{} · {} · expected “{}”, got “{}”").format(target_name, label, expectation, value)
        findings.append(_finding(row, core.custom_check_key(rule.name), rule.name, detail, element))
    return findings


def run(doc, rows, settings, progress=None, checks=None, custom_rules=(), schematic_matches=None):
    """Run selected checks and optionally collect the schematic matches in a list."""
    checks = set(option.key for option in check_options()) if checks is None else set(checks)
    masks = split_names(settings["skip_sheet_names"])
    active = [row for row in rows if not core.excluded(row.name, masks)]
    findings = []
    for check in code_checks():
        if check.option.key in checks:
            findings.extend(check.handler(doc, active, settings))
    chosen_rules = [rule for rule in custom_rules if core.custom_check_key(rule.name) in checks]
    sheet_rules = [rule for rule in chosen_rules if rule.scope == "sheet"]
    view_rules = [rule for rule in chosen_rules if rule.scope == "placed_view"]
    match_param = settings.get("audit_device_match_param", u"").strip()
    check_nodes = "schematic" in checks and bool(match_param)
    keys = sorted(set(split_names(settings.get("audit_comparison_params"))) - {match_param})
    check_rooms = "room_tags" in checks
    check_frame = "frame" in checks
    placement_rules = checks.intersection(("required_view", "legend", "explication"))
    needs_placements = bool(placement_rules or check_frame or check_rooms or check_nodes or view_rules)
    if not needs_placements and not sheet_rules:
        return findings, active, 0

    links = _room_links(doc) if check_rooms else []
    tag_token = settings.get("room_tag_token", u"").strip()
    room_results = {}
    visited_schemes = set()
    device_index = None
    nodes_checked = 0
    for index, row in enumerate(active):
        if progress:
            progress(index + 1, len(active))
        if sheet_rules:
            findings.extend(_parameter_findings(doc, row, row.sheet, sheet_rules))
        if not needs_placements:
            continue
        placements = list(_placements(doc, row.sheet, measure=check_frame))
        if check_frame:
            findings.extend(_frame_findings(doc, row, placements, settings["titleblock_token"].strip()))
        if placement_rules:
            findings.extend(_required_placement_findings(row, placements, settings, placement_rules))
        for item in placements:
            view = item.view
            if view_rules:
                findings.extend(_parameter_findings(doc, row, view, view_rules))
            if check_rooms and isinstance(view, ViewPlan) and view.ViewType != ViewType.AreaPlan:
                if view.Id not in room_results:
                    room_results[view.Id] = _unmarked_rooms(doc, view, tag_token, links)
                missing, unavailable = room_results[view.Id]
                for label, target in missing:
                    findings.append(_finding(
                        row, "room_tags", tr(u"Нет требуемой марки помещения", u"Required room tag missing"),
                        u"{} · {}".format(safe_name(view), label), target))
                for label in unavailable:
                    findings.append(_finding(
                        row, "room_tags", tr(u"Помещения источника не проверены", u"Rooms could not be checked"),
                        u"{} · {}".format(safe_name(view), label), view))
            if check_nodes and view.ViewType == ViewType.DraftingView and view.Id not in visited_schemes:
                visited_schemes.add(view.Id)
                if device_index is None:
                    device_index = _modeled_device_index(doc, settings["sheet_kit_param"], match_param)
                node_findings, checked = _node_findings(
                    doc, row, view, settings, keys, device_index, schematic_matches)
                findings.extend(node_findings)
                nodes_checked += checked
    return findings, active, nodes_checked
