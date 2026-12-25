# -*- coding: utf-8 -*-
"""Leaderless detail item tags, measured in the plane of the view."""
from Autodesk.Revit.DB import (BuiltInCategory, ElementId, FamilyInstance,
                               FilteredElementCollector, IndependentTag)
from lowlife import equipment_tags as tags, settings_core, tag_layout
from lowlife.element_ids import id_value
from lowlife.i18n import N_, tr
from lowlife.name_by_mask import selected_or_picked
from lowlife.scs_settings import TypeOption, list_symbols_by_categories


TITLE = N_(u"Марки элементов узлов")


def settings():
    return settings_core.TextSettings(
        "LowLifeDetailTags_settings.json", TITLE, TITLE,
        N_(u"марок элементов узлов"), [
            settings_core.NumberField(
                "gap_mm", N_(u"Отступ от верхнего края УГО, мм на листе"), u"",
                default=2.0, minimum=0),
        ], intro=N_(u"Марка без выноски центрируется над УГО. Отступ измеряется до нижнего края марки."))


def place(doc, view, elements, type_id, gap_mm):
    """Create or align tags in the caller's transaction."""
    frame = tags.ViewFrame(view)
    gap = gap_mm * view.Scale * tags.MM_TO_FT
    existing = {}
    for tag in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag):
        for key in tags.tagged_local_ids(tag):
            existing.setdefault(key, []).append(tag)

    pending = []
    skipped = 0
    for el in elements:
        found = existing.get(id_value(el.Id), [])
        tag = found[0] if found else None
        if tag is not None and (len(found) != 1 or tag.GetTypeId() != type_id
                                or tag.Pinned or tag.HasLeader
                                or len(tags.tagged_local_ids(tag)) != 1):
            skipped += 1
            continue
        rect = tags.symbol_rect(el, view, frame)
        if rect is None:
            skipped += 1
            continue
        if tag is None:
            target = (tag_layout.rect_center(rect)[0], rect[3] + gap)
            box = el.get_BoundingBox(view)
            depth = frame.depth(box.Min) if box is not None else 0.0
            tag = tags._create_tag(doc, view, el, type_id, frame.xyz(target, depth))
        pending.append((tag, rect, not found))

    # On a section Revit can include the reference point in a new tag's
    # first bounding box. Measure again after moving the head.
    for attempt in range(2):
        if not pending:
            break
        doc.Regenerate()
        batch, pending = pending, []
        for tag, rect, created in batch:
            bounds = frame.rect(tag.get_BoundingBox(view))
            if bounds is None:
                if created:
                    doc.Delete(tag.Id)
                skipped += 1
                continue
            dx, dy = tag_layout.shift_above(rect, bounds, gap)
            if abs(dx) + abs(dy) > 1e-8:
                tag.TagHeadPosition = (tag.TagHeadPosition + frame.r.Multiply(dx)
                                       + frame.u.Multiply(dy))
                if created and attempt == 0:
                    pending.append((tag, rect, created))
    return skipped


def run(uidoc, configure=False):
    from lowlife.dialogs import Forms
    from pyrevit import revit
    forms = Forms()
    from lowlife.select_list import SelectFromList
    config = settings()
    if configure:
        config.get_settings_interactive()
        return
    doc = uidoc.Document
    view = uidoc.ActiveView
    symbols = list_symbols_by_categories(doc, [BuiltInCategory.OST_DetailComponentTags])
    if not symbols:
        forms.alert(tr(u"Загрузите в проект семейство марок элементов узлов."))
        return
    last = config.store.read().get("tag")
    options = sorted((TypeOption(s) for s in symbols),
                     key=lambda opt: (opt.name != last, opt.name))
    choice = SelectFromList.show(
        options, name_attr="name", title=tr(u"Тип марки элемента узла"),
        button_name=tr(u"Выбрать"), multiselect=False)
    if not choice:
        return
    config.save_values({"tag": choice.name})
    gap = config.get_settings_silent()["gap_mm"]
    category = ElementId(BuiltInCategory.OST_DetailComponents)
    elements, _ = selected_or_picked(
        uidoc, doc, tr(u"Выберите элементы узлов рамкой или кликами."),
        keep=lambda el: isinstance(el, FamilyInstance) and el.Category is not None
        and el.Category.Id == category and el.OwnerViewId == view.Id)
    if not elements:
        forms.alert(tr(u"В выборе нет элементов узлов текущего вида."))
        return
    with revit.Transaction(tr(TITLE), doc=doc):
        skipped = place(doc, view, elements, choice.symbol.Id, gap)
    if skipped:
        forms.alert(tr(u"Пропущено элементов узлов: {}. Проверьте существующие марки и видимость УГО.").format(skipped))
