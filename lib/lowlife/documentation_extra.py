# -*- coding: utf-8 -*-
"""Opt-in checks for issued plans and drafting views."""

from collections import Counter, defaultdict
from Autodesk.Revit.DB import (BuiltInParameter, FamilyInstance, FilteredElementCollector,
                               IndependentTag, ScheduleSheetInstance, SectionType, ViewPlan, ViewType)
from lowlife.documentation_check_core import device_match_key
from lowlife import documentation_mapping as mapping
from lowlife.fire_alarm_circuits import device_category_id
from lowlife.geometry import find_level_for_elevation, get_document_levels, get_element_level
from lowlife.i18n import tr
from lowlife.json_snapshot_common import safe_name
from lowlife.loi_check import read_param
from lowlife.params import param_to_text
from lowlife.room_info import get_point
from lowlife.room_tags import _is_orphaned
from lowlife.schedule_excel import rendered_rows


class Extra(object):
    def __init__(self, doc, settings, keys, issue, status):
        self.doc, self.settings, self.keys = doc, settings, keys
        self.issue, self.status = issue, status
        self.designation = (settings.get("designation_param") or u"").strip()
        self.sch = keys & {"SCH-101", "SCH-103"}
        self.plan = keys & {"GEN-101", "GEN-103", "GEN-105", "GEN-106", "GEN-109"}
        self.levels = get_document_levels(doc) if "GEN-103" in keys else []
        self.seen, self.visited, self.covered = set(), set(), set()
        self.marks, self.points, self.visible = {}, {}, defaultdict(set)
        self.nodes, self.diagrams = Counter(), set()
        self.variants = defaultdict(list)

    def diagram(self, row, view, nodes):
        if view.Id in self.visited:
            return
        self.visited.add(view.Id)
        for node, kit, value, designation in nodes:
            if self.designation and not designation:
                for check in self.sch:
                    self.status[check] = tr(u"Есть узлы без обозначения", u"Some nodes have no designation")
                continue
            key = device_match_key(kit, value, designation)
            if key:
                self.nodes[key] += 1
                rules = self.settings.get("_family_rules")
                if rules and designation:
                    self.variants[key].append(rules.get((designation,) + mapping.describe(node)))
                self.diagrams.add(key[0])

    def sheet(self, row, placements):
        for p in placements:
            view = p.view
            if isinstance(p.element, ScheduleSheetInstance):
                if "GEN-108" in self.keys:
                    try:
                        empty = not any((cell or u"").strip() for line in rendered_rows(view, SectionType.Body)
                                        for cell in line)
                        self.covered.add("GEN-108")
                        if empty:
                            self.issue("GEN-108", row, p.element, tr(u"Пустая спецификация", u"Empty schedule"),
                                       safe_name(view), view=view)
                    except Exception:
                        self.status["GEN-108"] = tr(u"Не все таблицы доступны", u"Some schedules unavailable")
                continue
            tags = self.keys & {"GEN-110", "GEN-111"}
            if tags:
                self.covered.update(tags)
                for tag in FilteredElementCollector(self.doc, view.Id).OfClass(IndependentTag):
                    if _is_orphaned(tag):
                        if "GEN-110" in tags:
                            self.issue("GEN-110", row, tag, tr(u"Потеряна связь марки", u"Orphan tag"),
                                       safe_name(view), view=view)
                    elif "GEN-111" in tags and u"?" in (tag.TagText or u""):
                        self.issue("GEN-111", row, tag, tr(u"Вопросительный знак в марке", u"Question mark in tag"),
                                   tag.TagText, view=view)
            if not self.plan or not isinstance(view, ViewPlan) or view.ViewType == ViewType.AreaPlan:
                continue
            self.visible[row.kit]
            for el in FilteredElementCollector(self.doc, view.Id).OfClass(FamilyInstance):
                if el.ViewSpecific or device_category_id(el) is None:
                    continue
                self.visible[row.kit].add(el.Id)
                if el.Id in self.seen:
                    continue
                self.seen.add(el.Id)
                self.covered.update(self.plan)
                self.device(row, view, el)

    def device(self, row, view, el):
        def report(key, rule, detail):
            self.issue(key, row, el, rule, detail, view=view)
        kit = (read_param(self.doc, el, self.settings["sheet_kit_param"])[1] or u"").strip()
        if "GEN-105" in self.keys and not kit:
            report("GEN-105", tr(u"Нет комплекта", u"Missing set"), safe_name(el))
        if "GEN-109" in self.keys and kit:
            mark = param_to_text(el.get_Parameter(BuiltInParameter.ALL_MODEL_MARK))
            address = read_param(self.doc, el, self.settings["device_address_param"])[1]
            for field, value in enumerate((mark, address)):
                value = (value or u"").strip()
                if value:
                    designation = None
                    if field and self.designation:
                        designation = read_param(self.doc, el, self.designation)[1] or u""
                    group = device_match_key(kit, value, designation)
                    first = self.marks.setdefault((field, group), el.Id)
                    if first != el.Id:
                        report("GEN-109", tr(u"Повтор адреса", u"Duplicate address") if field else
                               tr(u"Повтор марки", u"Duplicate mark"), u"{} · #{}".format(u" · ".join(group), first))
        if not self.keys.intersection(("GEN-101", "GEN-103")):
            return
        point = get_point(el)
        if point is None:
            for key in self.keys.intersection(("GEN-101", "GEN-103")):
                self.status[key] = tr(u"Есть устройства без точки", u"Some devices have no point")
            return
        if "GEN-101" in self.keys:
            key = (el.GetTypeId(), round(point.X, 6), round(point.Y, 6), round(point.Z, 6))
            first = self.points.setdefault(key, el.Id)
            if first != el.Id:
                report("GEN-101", tr(u"Совпали точки устройств", u"Coincident devices"), u"#{}".format(first))
        if "GEN-103" in self.keys:
            actual = get_element_level(self.doc, el)
            expected = find_level_for_elevation(point.Z, self.levels)
            if expected and (not actual or abs(actual.Elevation-expected.Elevation) > 0.001):
                report("GEN-103", tr(u"Проверить уровень по высоте", u"Review level by height"),
                       u"{} → {}".format(safe_name(actual), safe_name(expected)))

    def finish(self, active, index):
        kits = set(r.kit for r in active)
        if "GEN-106" in self.keys:
            if kits - set(self.visible):
                self.status["GEN-106"] = tr(u"Нет планов · {}", u"No plans · {}").format(
                    u", ".join(sorted(kits - set(self.visible))))
            for el in FilteredElementCollector(self.doc).OfClass(FamilyInstance).WhereElementIsNotElementType():
                if el.ViewSpecific or device_category_id(el) is None:
                    continue
                kit = (read_param(self.doc, el, self.settings["sheet_kit_param"])[1] or u"").strip()
                if kit in self.visible:
                    self.covered.add("GEN-106")
                    if el.Id not in self.visible[kit]:
                        self.issue("GEN-106", None, el, tr(u"Нет на планах комплекта", u"Missing from set plans"), kit)
        if self.sch:
            from lowlife.documentation_check import _modeled_device_index
            if index is None:
                index = _modeled_device_index(self.doc, self.settings["sheet_kit_param"],
                                               self.settings["audit_device_match_param"], self.designation)
            for key in self.sch:
                if kits - self.diagrams:
                    self.status[key] = tr(u"Нет подходящих узлов · {}", u"No eligible nodes · {}").format(
                        u", ".join(sorted(kits - self.diagrams)))
            matched = kits.intersection(self.diagrams)
            for pair, devices in index.items():
                if pair[0] not in matched:
                    continue
                devices = [d for d in devices if device_category_id(d) is not None]
                if not devices:
                    continue
                if self.designation and not pair[2]:
                    for check in self.sch:
                        self.status[check] = tr(u"Есть устройства без обозначения", u"Some devices have no designation")
                    continue
                self.covered.update(self.sch)
                n = self.nodes[pair]
                detail = u" · ".join(pair)
                variants = self.variants.get(pair)
                missing = [] if n else devices
                if variants and all(variants):
                    allowed = [rule for options in variants for rule in options]
                    compatible = mapping.candidates(allowed, devices, mapping.describe)
                    found = set(el.Id for el in compatible)
                    missing = [el for el in devices if el.Id not in found]
                    n = sum(1 for options in variants if mapping.candidates(options, devices, mapping.describe))
                if "SCH-101" in self.sch:
                    for el in missing:
                        self.issue("SCH-101", None, el, tr(u"Нет узла схемы", u"Diagram node missing"), detail)
                if n != len(devices) and "SCH-103" in self.sch:
                    self.issue("SCH-103", None, devices[0], tr(u"Разное количество", u"Different counts"),
                               detail, expected=len(devices), actual=n)
        for key in self.keys - self.covered:
            self.status.setdefault(key, tr(u"Нет подходящих объектов", u"No eligible objects"))
