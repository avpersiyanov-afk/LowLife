# -*- coding: utf-8 -*-
"""Offline sheet atlas in paper coordinates. Revit calls stay inside ExternalEvent."""

import io
import json
import os
from collections import defaultdict
from lowlife.i18n import tr
from lowlife.room_explication_core import MM_IN_FOOT


def paper(x, y):
    return [round(float(x * MM_IN_FOOT), 2), round(float(-y * MM_IN_FOOT), 2)]


def bounds(box):
    return paper(box[0], box[3]) + [round(float((box[i+2]-box[i])*MM_IN_FOOT), 2) for i in (0, 1)]


def marker(finding, placement, transform):
    from lowlife.linked_elements import Item, target_point
    if finding.point is not None:
        return paper(*finding.point)
    if placement is None or transform is None:
        return None
    target = finding.target
    if target is None or target.Id in (placement.view.Id, placement.element.Id, finding.sheet.Id):
        return None
    element = finding.linked if finding.linked is not None else target
    item = Item(element, element.Document, target if finding.linked is not None else None)
    point = target_point(item, placement.view)
    if point is not None:
        q = transform.OfPoint(point)
        x0, y0, x1, y1 = placement.boxes[0]
        if x0 <= q.X <= x1 and y0 <= q.Y <= y1:
            return paper(q.X, q.Y)
    return None


def sheet_image(doc, sheet):
    """Export only on explicit HTML save. Embed PNG, then release our temporary files."""
    import base64
    import tempfile
    import shutil
    from Autodesk.Revit.DB import (ImageExportOptions, ExportRange, ImageFileType,
                                   ZoomFitType, ElementId, FitDirectionType)
    from System.Collections.Generic import List
    folder = tempfile.mkdtemp(prefix="LowLifeQA-")
    options = ImageExportOptions()
    try:
        options.ExportRange = ExportRange.SetOfViews
        options.SetViewsAndSheets(List[ElementId]([sheet.Id]))
        options.FilePath = os.path.join(folder, "sheet")
        options.HLRandWFViewsFileType = ImageFileType.PNG
        options.ShadowViewsFileType = ImageFileType.PNG
        options.ZoomType = ZoomFitType.FitToPage
        options.FitDirection = FitDirectionType.Horizontal
        outline = sheet.Outline
        width = outline.Max.U - outline.Min.U
        height = outline.Max.V - outline.Min.V
        options.PixelSize = min(7200, max(2400, int(width * MM_IN_FOOT * 5)))
        if height > width:
            options.FitDirection = FitDirectionType.Vertical
            options.PixelSize = min(9600, max(3600, int(height * MM_IN_FOOT * 5)))
        doc.ExportImage(options)
        for name in os.listdir(folder):
            if name.lower().endswith(".png"):
                with open(os.path.join(folder, name), "rb") as src:
                    return base64.b64encode(src.read()).decode("ascii")
    finally:
        options.Dispose()
        shutil.rmtree(folder, ignore_errors=True)


def atlas(doc, active, rows, locations, items, changes, causes, images=True, progress=None):
    from lowlife.documentation_check import _placements
    from lowlife.sheet_graphics import sheet_transform
    from lowlife.link_views import safe_name
    from lowlife.documentation_report import result_cards
    cards = result_cards(rows, items)
    pages, issues = [], []
    by_sheet = defaultdict(list)
    for i, (row, loc) in enumerate(zip(rows, locations)):
        by_sheet[loc.sheet].append(i)
        issues.append(dict(sheet=loc.sheet, view=loc.view, xy=None, key=row.key, title=row.rule,
                           text=row.detail, kit=row.kit, id=row.element_id, actual=row.actual,
                           expected=row.expected, group=causes[i] if causes else i+1,
                           change=changes[i][0] if changes else u"", **cards[i]))
    for index, row in enumerate(active):
        if progress:
            progress(index+1, len(active))
        sheet = row.sheet
        outline = sheet.Outline
        try:
            image = sheet_image(doc, sheet) if images else None
        except Exception as exc:
            raise IOError(tr(u"Не удалось выгрузить лист {} · {}", u"Sheet export failed {} · {}").format(
                sheet.SheetNumber, exc))
        views, placed = [], {}
        for p in _placements(doc, sheet, True):
            box = p.boxes[0]
            if not box:
                continue
            uid = p.view.UniqueId
            views.append(dict(uid=uid, name=safe_name(p.view), box=bounds(box)))
            try:
                transform = sheet_transform(p.element, p.view, drafting=True)
            except Exception:
                transform = None
            placed[uid] = p, transform
        for i in by_sheet[sheet.UniqueId]:
            try:
                issues[i]["xy"] = marker(items[i], *placed.get(locations[i].view, (None, None)))
            except Exception:
                issues[i]["xy"] = None
        pages.append(dict(image=image, uid=sheet.UniqueId, name=u"{} · {} · {}".format(row.kit, row.number, row.name),
                          box=bounds((outline.Min.U, outline.Min.V, outline.Max.U, outline.Max.V)), views=views))
    return pages, issues


def render(title, pages, issues, status, changes):
    for page in pages:
        if not page.get("image"):
            raise ValueError(tr(u"Нет изображения листа · {}", u"Missing sheet image · {}").format(page["name"]))
    labels = [tr(u"Все виды", u"All views"), tr(u"Без листа", u"Unassigned"),
              tr(u"Поиск по замечаниям", u"Search findings"), tr(u"Без точки", u"No point"),
              tr(u"Графика частичная", u"Partial graphics"), tr(u"Лист", u"Sheet"),
              tr(u"Ограничения и динамика", u"Limitations and changes"), tr(u"Все листы", u"All sheets"),
              tr(u"Показать целиком", u"Fit"), tr(u"Колесо — масштаб, перетаскивание — сдвиг",
                                               u"Scroll to zoom, drag to pan"),
              tr(u"Все проверки", u"All checks"), tr(u"Нет графики", u"No graphics"),
              tr(u"Только с точкой", u"With marker"), tr(u"Замечания", u"Findings"),
              tr(u"Печать листа", u"Print sheet"),
              tr(u"Фактически", u"Actual"), tr(u"Ожидается", u"Expected"),
              tr(u"Вся динамика", u"All changes"), tr(u"Сбросить", u"Reset"),
              tr(u"Ничего не найдено. Измените фильтры.", u"No findings match these filters."),
              tr(u"В модели", u"In model"), tr(u"На схеме", u"On diagram"),
              tr(u"Ограничения", u"Limitations"), tr(u"Группы", u"Groups"),
              tr(u"Схема", u"Diagram"), tr(u"Габариты на листе", u"Sheet bounds"),
              tr(u"Графика на листе", u"Sheet graphics"), tr(u"Рамка", u"Frame"),
              tr(u"Легенда", u"Legend"), tr(u"Обязательный вид", u"Required view"),
              tr(u"Все уровни важности", u"All priorities"), tr(u"Что сделать", u"Action"),
              tr(u"Показать все", u"Show all"), tr(u"Свернуть", u"Collapse")]
    return render_template("documentation_atlas.html", [title, pages, issues, status, changes, labels])


def render_template(template, payload):
    """Embed report data without letting model text close the script tag."""
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    with io.open(os.path.join(os.path.dirname(__file__), template), encoding="utf-8") as src:
        html = src.read()
    if "__PLAN_NAVIGATION__" in html:
        with io.open(os.path.join(os.path.dirname(__file__), "plan_navigation.js"), encoding="utf-8") as nav:
            html = html.replace("__PLAN_NAVIGATION__", nav.read())
    return html.replace("__DATA__", data.replace("<", r"\u003c"))


def export(path, doc, active, rows, locations, items, changes, causes, status, progress=None):
    pages, issues = atlas(doc, active, rows, locations, items, changes, causes, images=True, progress=progress)
    html = render(doc.Title, pages, issues, status, changes)
    with io.open(path, "w", encoding="utf-8") as out:
        out.write(html)
