# -*- coding: utf-8 -*-
"""Registry checks for placed plans, equipment tags and notification diagrams."""

from Autodesk.Revit.DB import (
    Dimension, FamilyInstance, FilteredElementCollector, Grid, IndependentTag,
    RevitLinkInstance, ScheduleSheetInstance, ViewPlan, ViewType,
)

from lowlife import documentation_registry_core as registry
from lowlife.companion_placement import _electrical_systems_of
from lowlife.documentation_check_core import contains
from lowlife.equipment_tags import is_taggable_view, tags_by_element
from lowlife.equipment_tags_links import equipment_key
from lowlife.fire_alarm_circuits import device_category_id
from lowlife.i18n import tr
from lowlife.link_datums_core import loose_name
from lowlife.link_views import safe_name
from lowlife.name_by_mask import device_circuits
from lowlife.room_tags import _is_orphaned


def _between_grids(doc, view):
    for dimension in FilteredElementCollector(doc, view.Id).OfClass(Dimension):
        seen = set()
        for ref in dimension.References or ():
            element = doc.GetElement(ref.ElementId)
            if isinstance(element, RevitLinkInstance):
                linked = element.GetLinkDocument()
                element = linked.GetElement(ref.LinkedElementId) if linked else None
            if isinstance(element, Grid):
                seen.add((ref.ElementId, element.Id))
                if len(seen) > 1:
                    return True
    return False


def check_sheet(doc, row, placements, checks, report, counts):
    if "SOUE-025" in checks and contains(row.kit, u"СОУЭ"):
        schemes = [p for p in placements if p.view.ViewType == ViewType.DraftingView and
                   (contains(row.name, u"схем") or contains(safe_name(p.view), u"схем"))]
        if schemes:
            counts["SOUE-025"] += 1
            if not any(isinstance(p.element, ScheduleSheetInstance)
                       and contains(loose_name(safe_name(p.view)), u"таблица зон оповещения")
                       for p in placements):
                report("SOUE-025", row, row.sheet, tr(u"Нет таблицы зон оповещения", u"Zone schedule missing"),
                       safe_name(schemes[0].view), view=schemes[0].view, expected=u"таблица зон оповещения", actual=0)
    devices = checks & registry.DEVICE_CHECKS
    if not contains(row.kit, u"СКС"):
        devices = devices - {"SKS-025"}
    for placement in placements:
        view = placement.view
        if not is_taggable_view(view):
            continue
        if isinstance(view, ViewPlan) and view.ViewType != ViewType.AreaPlan:
            if "GEN-049" in checks:
                counts["GEN-049"] += 1
                if not _between_grids(doc, view):
                    report("GEN-049", row, view, tr(u"Нет размера между осями", u"No grid-to-grid dimension"),
                           safe_name(view), view=view, expected=u"≥ 1", actual=0)
            if "SPA-039" in checks and contains(row.kit, u"СПА"):
                counts["SPA-039"] += 1
                if not any(contains(tag.TagText or u"", u"АЛС")
                           for tag in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag)
                           if not _is_orphaned(tag)):
                    report("SPA-039", row, view, tr(u"Нет марки с текстом АЛС", u"No tag containing АЛС"),
                           safe_name(view), view=view, expected=u"АЛС", actual=0)
        if not devices:
            continue
        tags = tags_by_element(doc, view) if "GEN-012" in devices else {}
        for el in FilteredElementCollector(doc, view.Id).OfClass(FamilyInstance):
            if el.ViewSpecific or device_category_id(el) is None:
                continue
            counts.update(devices)
            if "GEN-012" in devices and equipment_key(el) not in tags:
                report("GEN-012", row, el, tr(u"Нет марки оборудования", u"Equipment tag missing"),
                       u"{} · {}".format(safe_name(view), safe_name(el)), view=view, expected=u"≥ 1", actual=0)
            if "SKS-025" in devices and not (device_circuits(el) or _electrical_systems_of(el)):
                report("SKS-025", row, el, tr(u"Нет подключения к цепи", u"No circuit connection"),
                       u"{} · {}".format(safe_name(view), safe_name(el)), view=view, expected=u"≥ 1", actual=0)
