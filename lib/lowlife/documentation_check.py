# -*- coding: utf-8 -*-
"""Read-only checks for documentation on Revit sheets."""

from lowlife.element_ids import id_value
from collections import Counter, defaultdict, namedtuple

from Autodesk.Revit.DB import (
    BuiltInCategory, FamilyInstance, FilteredElementCollector,
    RevitLinkInstance, ScheduleSheetInstance, ViewPlan, Viewport, ViewType, ViewSheet,
)

from lowlife import documentation_check_core as core
from lowlife import documentation_mapping as mapping
from lowlife import documentation_registry_core as registry
from lowlife.fop_catalog import split_names
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.loi_check import element_info, read_param
from lowlife.params import param_to_text
from lowlife.room_tags import _is_orphaned, _room_placed, _tagged_room_key
from lowlife.room_explication_core import MM_IN_FOOT
from lowlife.tag_layout import rect_center, rect_intersection


SheetRow = namedtuple("SheetRow", "kit number name sheet")
class Finding(object):
    """Keep the original host target for pyRevit links and an optional exact linked element."""
    def __init__(self, kit, number, sheet, target, rule, detail, view=None, linked=None,
                 expected=None, actual=None, point=None, peer=None, field=None):
        self.field = field
        self.point, self.peer = point, peer
        self.kit, self.number, self.sheet = kit, number, sheet
        self.check_id = None
        self.target, self.rule, self.detail = target, rule, detail
        self.view, self.linked = view, linked
        self.expected, self.actual = expected, actual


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
    for sheet in FilteredElementCollector(doc).OfClass(ViewSheet):
        if sheet.IsPlaceholder or sheet.IsTemplate:
            continue
        kit = param_to_text(sheet.LookupParameter(kit_param)).strip()
        if kit and core.kit_matches(kit, kit_filter, settings.get("release_kit_prefixes")):
            number = param_to_text(sheet.LookupParameter(number_param)).strip() if number_param else u""
            rows.append(SheetRow(kit, number, safe_name(sheet), sheet))
    return sorted(rows, key=core.sheet_sort_key)


def readiness(doc, settings, options):
    """Report dependencies without starting expensive geometry or circuit checks."""
    missing = defaultdict(list)
    for option in options:
        for name in option.required:
            if not settings.get(name):
                missing[name].append(option.key)
    lines = []
    if not settings.get("sheet_kit_param"):
        missing["sheet_kit_param"].append(tr(u"Листы", u"Sheets"))
    else:
        rows = [r for r in collect_sheets(doc, settings)
                if not core.excluded(r.name, split_names(settings.get("skip_sheet_names")))]
        plans = diagrams = schedules = 0
        for row in rows:
            for placement in _placements(doc, row.sheet):
                if isinstance(placement.element, ScheduleSheetInstance):
                    schedules += 1
                elif isinstance(placement.view, ViewPlan):
                    plans += 1
                elif placement.view.ViewType == ViewType.DraftingView:
                    diagrams += 1
        lines.append(tr(u"Листов {} · планов {} · чертёжных видов {} · таблиц {}",
                        u"Sheets {} · plans {} · drafting views {} · schedules {}").format(
                            len(rows), plans, diagrams, schedules))
        if not rows:
            lines.append(tr(u"Проверьте параметр комплекта и фильтр листов", u"Check set parameter and filters"))
        elif not plans or not diagrams:
            lines.append(tr(u"Некоторые проверки планов или схем недоступны",
                            u"Some plan or diagram checks are unavailable"))
    links = list(FilteredElementCollector(doc).OfClass(RevitLinkInstance))
    off = [safe_name(link) for link in links if link.GetLinkDocument() is None]
    lines.append(tr(u"Связей {} · выгружено {}", u"Links {} · unloaded {}").format(len(links), len(off)))
    lines.extend(off)
    if missing:
        lines.append(tr(u"Не заполнены настройки", u"Missing settings"))
        lines.extend(u"{} · {}".format(name, u", ".join(keys)) for name, keys in sorted(missing.items()))
    return u"\n".join(lines)


def _finding(row, rule, detail=u"", target=None, **context):
    return Finding(row.kit, row.number, row.sheet, target, rule, detail, **context)


def _number_findings(doc, rows, settings):
    invalid, duplicates, gaps = core.numbering(rows)
    findings = [
        _finding(row, tr(u"Неверный номер листа", u"Invalid sheet number"),
                 row.number or tr(u"Параметр пуст", u"Empty parameter"))
        for row in invalid
    ]
    for _, group in duplicates:
        for row in group:
            others = u", ".join(other.name for other in group if other is not row)
            findings.append(_finding(
                row, tr(u"Дубль номера листа", u"Duplicate sheet number"), others))
    for kit, start, end in gaps:
        label = u"{}".format(start) if start == end else u"{}–{}".format(start, end)
        findings.append(Finding(
            kit, label, None, None, tr(u"Пропуск номера листа", u"Missing sheet number"), u""))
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
    return (tuple(check.option for check in code_checks()) + core.placement_checks() + tuple(core.extra_options()) + tuple(registry.options())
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
                    actual[kit], expected[kit]), expected=expected[kit], actual=actual[kit]))
    for counts, label in (
            (missing, tr(u"Лишний лист в Revit", u"Extra sheet in Revit")),
            (extra, tr(u"Лист отсутствует в Revit", u"Sheet missing in Revit"))):
        for (kit, name), count in sorted(counts.items()):
            if counts is missing:
                for row in [r for r in rows if r.kit == kit and r.name == name][:count]:
                    findings.append(_finding(row, label, name, actual=name))
            else:
                findings.append(Finding(kit, u"", None, None, label, u"{} × {}".format(count, name),
                                        expected=name))
    for finding in findings:
        finding.check_id = "register"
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
        findings.append(_finding(row, tr(u"Рамка не найдена", u"Frame not found"), frame_token))
    else:
        for item in placements:
            boxes = [box for box in item.boxes if box]
            if not boxes:
                findings.append(_finding(row, tr(u"Границы вида недоступны", u"View bounds unavailable"),
                                         safe_name(item.view), item.element))
            elif not any(all(core.contains_box(frame, box, PAPER_TOLERANCE_FT)
                             for box in boxes) for frame in frames):
                findings.append(_finding(row, tr(u"За границей рамки", u"Outside the frame"),
                                         safe_name(item.view), item.element))
    return findings


def _candidate_pairs(placements):
    """Index view and label rectangles once for both overlap checks."""
    from lowlife.slab_marks_core import BoxGrid
    grid = BoxGrid(0.5)
    candidates = []
    for j, second in enumerate(placements):
        prior = set()
        for box in second.boxes:
            if box:
                prior.update(grid.overlapping(box))
        for i in sorted(prior):
            regions = list(_placement_overlap_regions(placements[i], second))
            if regions:
                candidates.append((i, j, regions))
        for box in second.boxes:
            if box:
                grid.add(j, box)
    return candidates


def _overlap_findings(row, placements, tolerance_mm, candidates):
    """Report one overlap per pair of placements, including viewport labels."""
    for item in placements:
        if not any(item.boxes):
            yield _finding(row, tr(u"Границы вида недоступны", u"View bounds unavailable"),
                           safe_name(item.view), item.element)
    for a, b, regions in candidates:
        first, second = placements[a], placements[b]
        # IronPython 2.7 fails to compile tuple unpacking in a comprehension inside a generator.
        hits = []
        for i, j, region in regions:
            depth = min(region[2] - region[0], region[3] - region[1]) * MM_IN_FOOT
            hits.append((depth, i, j, region))
        if not hits:
            continue
        depth, i, j, region = max(hits)
        if depth <= tolerance_mm:
            continue
        yield _finding(
            row, tr(u"Пересечение габаритов на листе", u"Bounds overlap on sheet"),
            tr(u"{} · {:.1f} мм", u"{} · {:.1f} mm").format(
                _placement_pair_label(first, second, i, j), depth), first.element,
            point=rect_center(region), peer=second.element, expected=u"≤ {} mm".format(tolerance_mm), actual=u"{:.2f} mm".format(depth))


def _placement_overlap_regions(first, second):
    for i, a in enumerate(first.boxes):
        if a is None:
            continue
        for j, b in enumerate(second.boxes):
            region = rect_intersection(a, b) if b is not None else None
            if region is not None:
                yield i, j, region


def _placement_pair_label(first, second, i, j):
    labels = []
    for item, box_index in ((first, i), (second, j)):
        name = safe_name(item.view)
        if box_index:
            name = tr(u"Подпись вида «{}»", u"View label “{}”").format(name)
        labels.append(u"{} [#{}]".format(name, item.element.Id))
    return u" ↔ ".join(labels)


def _graphic_overlap_findings(doc, row, placements, candidates):
    # Avoid IronPython 2.7 generator compilation errors on comprehensions.
    results = []
    from lowlife.sheet_graphics import read_placement_graphics
    from lowlife.sheet_graphics_core import Graphics, find_contact, uncertain_contact

    regions_by_placement = defaultdict(list)
    for i, first in enumerate(placements):
        if not any(first.boxes):
            results.append(_finding(row, tr(u"Границы вида недоступны", u"View bounds unavailable"),
                           safe_name(first.view), first.element))
    for i, j, regions in candidates:
        for a, b, region in regions:
            if a == 0:
                regions_by_placement[i].append(region)
            if b == 0:
                regions_by_placement[j].append(region)
    graphics = {index: read_placement_graphics(doc, placements[index], regions)
                for index, regions in regions_by_placement.items()}

    for i, j, regions in candidates:
        first, second = placements[i], placements[j]
        possible = None
        for a, b, region in regions:
            ink_a = graphics[i] if a == 0 else Graphics((), (region,))
            ink_b = graphics[j] if b == 0 else Graphics((), (region,))
            contact = find_contact(ink_a.shapes, ink_b.shapes, region)
            if contact is not None:
                x, y = rect_center(contact)
                results.append(_finding(row, tr(u"Наложение графики подтверждено", u"Graphics overlap confirmed"),
                               tr(u"{} · участок X {:.1f}, Y {:.1f} мм на листе",
                                  u"{} · sheet area X {:.1f}, Y {:.1f} mm").format(
                                      _placement_pair_label(first, second, a, b),
                                      x * MM_IN_FOOT, y * MM_IN_FOOT), first.element, point=(x, y), peer=second.element))
                break
            if possible is None and uncertain_contact(ink_a, ink_b, region):
                possible = (a, b)
        else:
            if possible is not None:
                results.append(_finding(row, tr(u"Графика проверена частично", u"Graphics checked partially"),
                               _placement_pair_label(first, second, *possible), first.element, peer=second.element))
    return results


def _required_placement_findings(row, placements, settings, checks):
    findings = []
    views = [(item.view.ViewType, safe_name(item.view)) for item in placements]
    if "required_view" in checks:
        prefix = settings["view_prefix"].strip()
        if not any(isinstance(item.element, Viewport) and item.view.ViewType != ViewType.Legend
                   and name.startswith(prefix) for item, (_, name) in zip(placements, views)):
            findings.append(("required_view", _finding(
                row, tr(u"Нет обязательного вида", u"Required view missing"), prefix)))
    if "legend" in checks:
        legend = settings["legend_token"].strip()
        if not any(kind == ViewType.Legend and core.contains(name, legend) for kind, name in views):
            findings.append(("legend", _finding(
                row, tr(u"Нет обязательной легенды", u"Required legend missing"), legend)))
    if "explication" in checks and core.contains(row.name, u"План"):
        explication = settings["explication_token"].strip()
        if not any(core.contains(name, explication) for _, name in views):
            findings.append(("explication", _finding(
                row, tr(u"Нет экспликации помещений", u"Room schedule missing"), explication)))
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
                missing.append((label, room if link is None else link, room if link is not None else None))
    return missing, unavailable


def _model_keys(doc, kit_param, match_param, designation_param=None, include_incomplete=False):
    for element in FilteredElementCollector(doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
        if element.ViewSpecific:
            continue
        _, kit = read_param(doc, element, kit_param)
        if not include_incomplete and not (kit or u"").strip():
            continue
        _, value = read_param(doc, element, match_param)
        designation = None
        if designation_param and (include_incomplete or (value or u"").strip()):
            designation = read_param(doc, element, designation_param)[1] or u""
        key = core.device_match_key(kit, value, designation)
        if key is not None:
            yield element, key
        elif include_incomplete and designation:
            yield element, ((kit or u"").strip(), (value or u"").strip(), designation.strip())


def _modeled_device_index(doc, kit_param, match_param, designation_param=None):
    devices = defaultdict(list)
    for element, key in _model_keys(doc, kit_param, match_param, designation_param):
        devices[key].append(element)
    return devices


def _nodes(doc, view, settings):
    match_param = settings["audit_device_match_param"].strip()
    kit_param = settings["sheet_kit_param"]
    designation_param = (settings.get("designation_param") or u"").strip()
    mask = settings.get("audit_node_family_token", u"").strip()
    result = []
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
        kit_found, kit = read_param(doc, node, kit_param)
        designation = None
        if designation_param:
            present, raw = read_param(doc, node, designation_param)
            if present:
                designation = (raw or u"").strip()
        result.append((node, (kit or u"") if kit_found else None, (value or u"") if found else None, designation))
    return result


def _node_findings(doc, row, view, settings, keys, devices, matches, kit_token=None, nodes=None):
    """Find model candidates for each view-specific family on a drafting view."""
    match_param = settings["audit_device_match_param"].strip()
    kit_param = settings["sheet_kit_param"]
    view_name = safe_name(view)
    checked = 0
    findings = []
    designation_param = (settings.get("designation_param") or u"").strip()
    available = defaultdict(list)
    if designation_param:
        for device_key in devices:
            available[device_key[:2]].append(device_key[2] or tr(u"пусто", u"blank"))
    for node, kit, value, designation in (_nodes(doc, view, settings) if nodes is None else nodes):
        if kit_token and kit and not core.contains(kit, kit_token):
            continue
        checked += 1
        key = core.device_match_key(kit, value, designation)
        if key is None or (designation_param and not designation):
            reason, action, expected, actual, missing = core.node_match_problem(
                kit_param, kit, match_param, value, row.kit, designation_param, designation)
            findings.append(_finding(row, reason, action, node, view=view, field=missing,
                                     expected=expected, actual=actual))
            continue
        candidates = devices.get(key, ())
        label = key[1]
        if designation_param:
            label += u" · {} = {}".format(designation_param, designation)
        if not candidates and available.get(key[:2]):
            variants = u", ".join(sorted(available[key[:2]]))
            findings.append(_finding(
                row, tr(u"Адрес найден, обозначение не совпадает", u"Address found, designation differs"),
                tr(u"{} = {} · {} у узла «{}», в модели по этому адресу — {}",
                   u"{} = {} · node {} “{}”, model designations at this address — {}").format(
                       match_param, key[1], designation_param, designation, variants),
                node, view=view, expected=variants, actual=designation, field=designation_param))
            continue
        if not candidates:
            findings.append(_finding(
                row, tr(u"Устройство с таким комплектом и значением не найдено",
                        u"No device with this set and parameter value was found"),
                u"{} · {} · {} = {}".format(view_name, key[0], match_param, label), node))
            continue
        rules = settings.get("_family_rules")
        if rules and designation:
            variants = rules.get((designation,) + mapping.describe(node))
            selected = mapping.candidates(variants, candidates, mapping.describe)
            if not selected:
                expected = u" / ".join(u" · ".join(pair).strip(u" ·") for pair in variants)
                actual = u" / ".join(sorted(set(u" · ".join(mapping.describe(el)) for el in candidates)))
                findings.append(_finding(
                    row, tr(u"Семейство или тип не соответствует узлу схемы",
                            u"Family or type does not match the diagram node"),
                    u"{} · {} · {}".format(label, expected, actual), node, view=view,
                    expected=expected, actual=actual))
                continue
            candidates = selected
        if matches is not None:
            matches.append(NodeMatch(row.sheet, view, node, key[0], label, candidates))
        if len(candidates) > 1:
            findings.append(_finding(
                row, tr(u"Несколько устройств подходят к узлу схемы", u"Multiple devices match the schematic node"),
                u"{} · {} · {} = {} · {}".format(view_name, key[0], match_param, label,
                    u", ".join(u"#{}".format(el.Id) for el in candidates)), node, view=view,
                expected=1, actual=len(candidates)))
            continue
        source = candidates[0]
        for name in keys:
            if name == designation_param:
                continue
            model_found, model = read_param(doc, source, name)
            node_found, schematic = read_param(doc, node, name)
            if (model_found and node_found and (model or u"").strip() == (schematic or u"").strip()
                    and (not kit_token or (model or u"").strip())):
                continue
            absent = tr(u"Параметр отсутствует", u"Parameter absent")
            findings.append(_finding(
                row, tr(u"Параметр узла схемы", u"Schematic node parameter"),
                tr(u"{} · {} · модель [#{}]: {} · схема: {}",
                   u"{} · {} · model [#{}]: {} · schematic: {}").format(
                       view_name, name, source.Id, model if model_found else absent,
                       schematic if node_found else absent), node, view=view,
                expected=model if model_found else absent, actual=schematic if node_found else absent, field=name))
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
        observed = value if found else None
        if not found:
            value = tr(u"Параметр отсутствует", u"Parameter absent")
        elif not (value or u"").strip():
            value = tr(u"Пусто", u"Empty")
        operation = tr(dict(core.RULE_OPERATION_LABELS)[rule.operation])
        expectation = u"{} {}".format(operation, rule.expected).strip()
        detail = tr(u"{} · {} · ожидается «{}», получено «{}»",
                    u"{} · {} · expected “{}”, got “{}”").format(target_name, label, expectation, value)
        finding = _finding(row, rule.name, detail, element, expected=expectation, actual=value)
        finding.observed = observed
        findings.append((core.custom_check_key(rule.name), finding))
    return findings


def run(doc, rows, settings, progress=None, checks=None, custom_rules=(), schematic_matches=None,
        findings_by_check=None, status_by_check=None, inventory=None):
    """Run selected checks and optionally collect matches and findings by check key."""
    if checks is None:
        checks = {option.key for option in check_options()} - core.OPT_IN_CHECKS - registry.REGISTRY_IDS
    else:
        checks = set(checks)
    if checks.intersection(set(registry.SCHEMES) | {"schematic", "SCH-101", "SCH-103"}):
        settings = dict(settings)
        if "mapping_rows" not in settings:
            settings["mapping_rows"] = mapping.load_rows(doc.Title)
        from lowlife.engineering_revit import documentation_rules
        settings["_family_rules"] = documentation_rules(doc, mapping.approved(settings["mapping_rows"]))
    masks = split_names(settings["skip_sheet_names"])
    active = [row for row in rows if not core.excluded(row.name, masks)]
    findings = []

    def record(check_key, finding):
        finding.check_id = check_key
        findings.append(finding)
        if findings_by_check is not None:
            findings_by_check.setdefault(check_key, []).append(finding)

    status = status_by_check if status_by_check is not None else {}
    for option in check_options(custom_rules):
        if option.key in checks:
            missing = [key for key in option.required if not settings.get(key)]
            if missing:
                checks.discard(option.key)
                status[option.key] = tr(u"Заполните настройки · {}", u"Missing settings · {}").format(
                    u", ".join(missing))
    for key in checks & registry.PENDING:
        status[key] = registry.clarification(key)

    def registry_issue(key, row, target, rule, detail, **context):
        if row is None:
            record(key, Finding(u"", u"", None, target, rule, detail, **context))
        else:
            record(key, _finding(row, rule, detail, target, **context))

    if checks & core.CAB_IDS:
        from lowlife.documentation_systems import check_cables
        check_cables(doc, checks & core.CAB_IDS, registry_issue, status)
    if checks & registry.MODEL_CHECKS:
        from lowlife import documentation_registry
        documentation_registry.run(doc, checks, registry_issue, status, settings, progress)
    extra = None
    if checks & core.EXTRA_IDS:
        from lowlife.documentation_extra import Extra
        extra = Extra(doc, settings, checks & core.EXTRA_IDS, registry_issue, status)
    scoped = checks & registry.SCOPED
    counts = Counter()
    if scoped:
        from lowlife import documentation_scope

    for check in code_checks():
        if check.option.key in checks:
            for finding in check.handler(doc, active, settings):
                record(check.option.key, finding)
    chosen_rules = [rule for rule in custom_rules if core.custom_check_key(rule.name) in checks]
    sheet_rules = [rule for rule in chosen_rules if rule.scope == "sheet"]
    view_rules = [rule for rule in chosen_rules if rule.scope == "placed_view"]
    match_param = settings.get("audit_device_match_param", u"").strip()
    designation_param = (settings.get("designation_param") or u"").strip()
    check_nodes = "schematic" in checks and bool(match_param)
    keys = sorted(set(split_names(settings.get("audit_comparison_params"))) - {match_param})
    check_rooms = "room_tags" in checks
    check_frame = "frame" in checks
    check_overlap = "overlap" in checks
    check_graphic_overlap = "graphic_overlap" in checks
    explication_audit = None
    if "explication_content" in checks:
        from lowlife.documentation_explication import ExplicationAudit
        explication_audit = ExplicationAudit(doc, settings)
    placement_rules = checks.intersection(("required_view", "legend", "explication"))
    needs_placements = bool(placement_rules or check_frame or check_overlap or check_graphic_overlap or explication_audit
                            or check_rooms or check_nodes or view_rules or scoped)
    if extra:
        needs_placements = True
    if not needs_placements and not sheet_rules:
        return findings, active, 0

    links = _room_links(doc) if check_rooms else []
    tag_token = settings.get("room_tag_token", u"").strip()
    room_results = {}
    node_cache = {}
    visited_schemes = set()
    visited_registry = set()
    device_index = None
    nodes_checked = 0
    for index, row in enumerate(active):
        if progress:
            progress(index + 1, len(active))
        for check_key, finding in _parameter_findings(doc, row, row.sheet, sheet_rules):
            record(check_key, finding)
        if not needs_placements:
            continue
        placements = list(_placements(doc, row.sheet, measure=check_frame or check_overlap or check_graphic_overlap))
        if inventory is not None:
            inventory[row.sheet.UniqueId] = [p.element.UniqueId for p in placements]
        if extra:
            extra.sheet(row, placements)
        if scoped:
            documentation_scope.check_sheet(doc, row, placements, scoped, registry_issue, counts)
        if check_frame:
            for finding in _frame_findings(doc, row, placements, settings["titleblock_token"].strip()):
                record("frame", finding)
        if check_overlap or check_graphic_overlap:
            pairs = _candidate_pairs(placements)
        if check_overlap:
            for finding in _overlap_findings(row, placements, settings.get("overlap_tolerance_mm", 2.0), pairs):
                record("overlap", finding)
        if check_graphic_overlap:
            for finding in _graphic_overlap_findings(doc, row, placements, pairs):
                if finding.point is None:
                    status["graphic_overlap"] = tr(u"Часть графики недоступна", u"Some graphics unavailable")
                record("graphic_overlap", finding)
        if explication_audit:
            for entry in explication_audit.findings(row, placements):
                target, rule, detail = entry[:3]
                record("explication_content", _finding(row, rule, detail, target,
                                                        **(entry[3] if len(entry) > 3 else {})))
        if placement_rules:
            for check_key, finding in _required_placement_findings(row, placements, settings, placement_rules):
                record(check_key, finding)
        for item in placements:
            view = item.view
            for check_key, finding in _parameter_findings(doc, row, view, view_rules):
                record(check_key, finding)
            if check_rooms and isinstance(view, ViewPlan) and view.ViewType != ViewType.AreaPlan:
                if view.Id not in room_results:
                    room_results[view.Id] = _unmarked_rooms(doc, view, tag_token, links)
                missing, unavailable = room_results[view.Id]
                for label, target, linked in missing:
                    record("room_tags", _finding(
                        row, tr(u"Нет требуемой марки помещения", u"Required room tag missing"),
                        u"{} · {}".format(safe_name(view), label), target,
                        linked=linked, view=view, expected=tag_token, actual=0))
                if unavailable:
                    status["room_tags"] = tr(u"Недоступны источники помещений", u"Room sources unavailable")
                for label in unavailable:
                    record("room_tags", _finding(
                        row, tr(u"Помещения источника не проверены", u"Rooms could not be checked"),
                        u"{} · {}".format(safe_name(view), label), view))
            if view.ViewType == ViewType.DraftingView and (
                    check_nodes or scoped.intersection(registry.SCHEMES) or (extra and extra.sch)):
                if view.Id not in node_cache:
                    node_cache[view.Id] = _nodes(doc, view, settings)
                if extra and extra.sch:
                    extra.diagram(row, view, node_cache[view.Id])
            if check_nodes and view.ViewType == ViewType.DraftingView and view.Id not in visited_schemes:
                visited_schemes.add(view.Id)
                if device_index is None:
                    device_index = _modeled_device_index(doc, settings["sheet_kit_param"], match_param, designation_param)
                node_findings, checked = _node_findings(
                    doc, row, view, settings, keys, device_index, schematic_matches, nodes=node_cache[view.Id])
                for finding in node_findings:
                    record("schematic", finding)
                nodes_checked += checked
            if view.ViewType == ViewType.DraftingView:
                for key in scoped.intersection(registry.SCHEMES):
                    token = registry.SCHEMES[key]
                    if not core.contains(row.kit, token) or (key, view.Id) in visited_registry:
                        continue
                    visited_registry.add((key, view.Id))
                    if device_index is None:
                        device_index = _modeled_device_index(doc, settings["sheet_kit_param"], match_param, designation_param)
                    issues, checked = _node_findings(
                        doc, row, view, settings, [settings["designation_param"]], device_index, None, token, node_cache[view.Id])
                    counts[key] += checked
                    for issue in issues:
                        record(key, issue)
    if extra:
        extra.finish(active, device_index)
    if check_rooms and any(link.GetLinkDocument() is None
                           for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance)):
        status["room_tags"] = tr(u"Выгруженные связи не проверены", u"Unloaded links were not checked")
    if check_rooms and not room_results:
        status["room_tags"] = tr(u"Нет размещённых планов", u"No placed plans")
    if check_nodes and not nodes_checked:
        status["schematic"] = tr(u"Нет подходящих узлов схемы", u"No eligible diagram nodes")
    for key in scoped:
        if not counts[key]:
            status[key] = tr(u"Нет подходящих объектов на выбранных листах",
                             u"No applicable objects on the selected sheets")
    return findings, active, nodes_checked
