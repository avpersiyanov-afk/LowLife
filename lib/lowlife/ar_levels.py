# -*- coding: utf-8 -*-
"""Manual architectural snapshots. Only the comparison plans modify Revit."""
import hashlib
import os
from datetime import datetime

from Autodesk.Revit import DB
from lowlife.dialogs import Forms
from pyrevit import script
forms = Forms()
from lowlife import ar_levels_core as core, family_section, level_views
from lowlife.datum_filter_presets import document_key
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.json_snapshot_common import safe_name, xyz_mm, MM_IN_FOOT
from lowlife.json_snapshot_geometry import location_record
from lowlife.json_snapshot_rooms import boundary_mm
from lowlife.level_views_core import clean_view_name
from lowlife.linked_elements import loaded_links
from lowlife.loi_fill import _transform_bbox
from lowlife.select_list import SelectFromList
from lowlife.settings_core import JsonStore, _read_file, _write_file_atomically
from lowlife.geometry import get_element_level

STORE = JsonStore("LowLifeARLevels_settings.json", share=False)
CATEGORIES = core.POSITION_CATEGORIES + ('OST_Ceilings',
              'OST_Floors', 'OST_Rooms', 'OST_Columns', 'OST_StructuralColumns',
              'OST_Roofs', 'OST_Stairs', 'OST_GenericModel', 'OST_Furniture')
COLORS = {'added': (0, 155, 75), 'removed': (225, 40, 35), 'changed': (225, 128, 0)}


def _capture(model, transform, name, source, levels, categories, selected_ids=None):
    from lowlife import ar_plan, room_explication_settings
    number_param = (room_explication_settings.get_settings_silent().get('room_number_param') or u"").strip()
    whole_model = source[0] == 'model'
    selected_ids = sorted(levels if selected_ids is None else selected_ids)
    rows = dict((uid, {}) for uid in selected_ids)
    types = {}
    for category in categories:
        bic = getattr(DB.BuiltInCategory, category)
        elements = DB.FilteredElementCollector(model).OfCategory(bic).WhereElementIsNotElementType()
        for el in elements:
            level = get_element_level(model, el)
            uid = level.UniqueId if level and level.UniqueId in levels else 'unassigned'
            if not whole_model and uid not in levels:
                continue
            box = _transform_bbox(el.get_BoundingBox(None), transform)
            name_only = whole_model and category == 'OST_Rooms'
            if box is None and not name_only:
                continue
            row = dict(id=id_value(el.Id), category=el.Category.Name,
                       box=xyz_mm(box.Min) + xyz_mm(box.Max) if box is not None else None)
            rows.setdefault(uid, {})[el.UniqueId] = row
            if name_only:
                row.update(ar_plan.room_fields(el, number_param, keep_parking_name=True), room=True)
                continue
            tid = id_value(el.GetTypeId())
            if tid not in types:
                types[tid] = safe_name(model.GetElement(el.GetTypeId()))
            row.update(location=location_record(el), type=types[tid], type_id=tid)
            for field in ('Flipped', 'FacingFlipped', 'HandFlipped'):
                if hasattr(el, field):
                    row[field] = bool(getattr(el, field))
            if category == 'OST_Rooms':
                row.update(ar_plan.room_fields(el, number_param), boundary=boundary_mm(el, transform),
                           area=round(el.Area * MM_IN_FOOT ** 2))
            else:
                row['name'] = safe_name(el)
            if whole_model and category == 'OST_Walls' and (row['location'] or {}).get('shape'):
                row['location']['mid_mm'] = xyz_mm(el.Location.Curve.Evaluate(0.5, True))
            if whole_model and not row['location'] and isinstance(el, DB.FamilyInstance):
                # Curtain wall inserts can have a transform but no LocationPoint.
                point = family_section._instance_point(el)
                if point is not None:
                    row['location'] = dict(point_mm=xyz_mm(point))
    level_z = dict((uid, xyz_mm(transform.OfPoint(DB.XYZ(0, 0, lv.ProjectElevation)))[2])
                   for uid, lv in levels.items())
    frame = [xyz_mm(transform.OfPoint(point)) for point in
             (DB.XYZ.Zero, DB.XYZ.BasisX, DB.XYZ.BasisY, DB.XYZ.BasisZ)]
    names = dict((uid, safe_name(lv)) for uid, lv in levels.items())
    if 'unassigned' in rows:
        names['unassigned'] = tr(u"Без уровня", u"No level")
        selected_ids = sorted(rows)
    return dict(room_number_param=number_param, level_names=names,
                level_z_mm=level_z, link_frame_mm=frame,
                link_name=name, schema=1, categories=sorted(categories), source=source, levels=selected_ids, rows=rows,
                time=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))


def _host_levels(doc, link, levels, changes):
    hosts = level_views.document_levels(doc)
    options = dict((safe_name(h), h) for h in hosts)
    result = {}
    for uid in changes:
        level = levels[uid]
        z = link.GetTotalTransform().OfPoint(DB.XYZ(0, 0, level.ProjectElevation)).Z
        matches = [h for h in hosts if abs(h.ProjectElevation - z) * MM_IN_FOOT <= 10]
        if len(matches) == 1:
            result[uid] = matches[0]
        else:
            title = tr(u"Уровень проекта для плана АР «{}»", u"Host level for AR plan “{}”")
            choice = SelectFromList.show([safe_name(h) for h in hosts], title=title.format(safe_name(level)))
            if not choice:
                return None
            result[uid] = options[choice]
    return result


def _plans(doc, link, levels, changes, stamp):
    hosts = _host_levels(doc, link, levels, changes)
    if not hosts:
        return None
    plan_type = level_views._plan_types(doc)[DB.ViewFamily.FloorPlan]
    taken = family_section.existing_view_names(doc)
    views = {}
    tx = DB.Transaction(doc, tr(u"Планы изменений АР", u"AR change plans"))
    tx.Start()
    try:
        styles = {}
        for key, rgb in COLORS.items():
            style = DB.OverrideGraphicSettings()
            style.SetProjectionLineColor(DB.Color(*rgb))
            style.SetProjectionLineWeight(6)
            styles[key] = style
        for uid, items in changes.items():
            host = hosts[uid]
            view = DB.ViewPlan.Create(doc, plan_type.Id, host.Id)
            view.ViewTemplateId = DB.ElementId.InvalidElementId
            view.CropBoxActive = False
            view.AreAnnotationCategoriesHidden = False
            links = DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_RvtLinks)
            if links and view.CanCategoryBeHidden(links.Id):
                view.SetCategoryHidden(links.Id, False)
            lines = DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_Lines)
            if lines and view.CanCategoryBeHidden(lines.Id):
                view.SetCategoryHidden(lines.Id, False)
            if link.IsHidden(view):
                from System.Collections.Generic import List
                view.UnhideElements(List[DB.ElementId]([link.Id]))
            name = tr(u"АР изменения", u"AR changes") + u" - " + safe_name(levels[uid]) + u" - " + stamp
            view.Name = family_section.unique_name(clean_view_name(name), taken)
            views[uid] = view
            doc.Regenerate()
            z = host.ProjectElevation
            for change in items:
                for key, box, pad in core.markers(change):
                    points = [DB.XYZ(x / MM_IN_FOOT, y / MM_IN_FOOT, z)
                              for x, y in core.rectangle(box, pad)]
                    for a, b in zip(points, points[1:] + points[:1]):
                        line = doc.Create.NewDetailCurve(view, DB.Line.CreateBound(a, b))
                        view.SetElementOverrides(line.Id, styles[key])
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise RuntimeError(tr(u"Создание планов отменено", u"Plan creation cancelled"))
    except Exception:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        raise
    return views


def _settings():
    if os.path.exists(STORE.path()):
        return STORE.read(strict=True)
    # Older releases kept both options with the documentation checks.
    legacy = JsonStore("LowLifeDocumentationCheck_settings.json", share=False).read()
    return {key: legacy[key] for key in ('ar_folder', 'ar_categories') if key in legacy}


def configure():
    saved = _settings()
    folder = saved.get('ar_folder')
    if not folder or not os.path.isdir(folder) or forms.alert(
            tr(u"Папка снимков АР\n{}\n\nВыбрать другую?", u"AR snapshot folder\n{}\n\nChange folder?").format(folder),
            yes=True, no=True):
        try:
            folder = forms.pick_folder(title=tr(u"Папка снимков АР", u"AR snapshot folder"))
        except TypeError:
            folder = forms.pick_folder()
    if not folder:
        return
    options = []
    for key in CATEGORIES:
        label = DB.LabelUtils.GetLabelFor(getattr(DB.BuiltInCategory, key))
        item = forms.TemplateListItem(label, checked=key in saved.get('ar_categories', CATEGORIES[:8]))
        item.key = key
        options.append(item)
    selected = SelectFromList.show(sorted(options, key=lambda x: x.name), multiselect=True,
                                   return_all=True, title=tr(u"Категории для сравнения АР", u"AR categories to compare"),
                                   settings_window=True, button_name=tr(u"Сохранить", u"Save"))
    if selected is None:
        return
    categories = sorted(item.key for item in selected if item.state)
    if not categories:
        forms.alert(tr(u"Отметьте хотя бы одну категорию.", u"Select at least one category."))
        return
    if STORE.update(dict(ar_folder=folder, ar_categories=categories)):
        return folder, categories


def _report(before, current, changes, views):
    out = script.get_output()
    labels = dict(added=tr(u"Добавлено", u"Added"), removed=tr(u"Удалено", u"Removed"),
                  changed=tr(u"Изменено", u"Changed"))
    out.print_md(u"**{} → {}**".format(before['time'], current['time']))
    if 'link_frame_mm' in before and before['link_frame_mm'] != current['link_frame_mm']:
        out.print_md(tr(u"Изменено положение связи АР.", u"The AR link placement changed."))
    level_rows = []
    for uid in core.level_differences(before, current):
        level_rows.append([before['level_names'].get(uid, u"—"), before.get('level_z_mm', {}).get(uid, u"—"),
                           current['level_names'].get(uid, u"—"), current['level_z_mm'].get(uid, u"—")])
    if level_rows:
        out.print_table(level_rows, title=tr(u"Изменения уровней АР", u"AR level changes"), columns=[
            tr(u"Уровень ранее", u"Previous level"), tr(u"Отметка ранее, мм", u"Previous elevation, mm"),
            tr(u"Уровень сейчас", u"Current level"), tr(u"Отметка сейчас, мм", u"Current elevation, mm")])
    out.print_md(tr(u"Зелёный — новое положение, красный — прежнее, оранжевый — изменение на месте.",
                    u"Green marks new positions, red previous positions, orange in-place changes."))
    out.print_md(tr(u"В скобках — центр рамки в плане и нижняя отметка, далее габариты XYZ в мм.",
                    u"Parentheses show plan centre and bottom elevation, followed by XYZ dimensions in mm."))
    for uid, items in changes.items():
        view = views.get(uid)
        name = view.Name if view else before['level_names'].get(uid, uid)
        rows = []
        for kind, a, b in items:
            obj = b or a
            rows.append([labels[kind], str(obj['id']), obj['category'],
                         core.description(a), core.description(b)])
        out.print_table(rows, title=name, columns=[
            tr(u"Изменение", u"Change"), u"ID", tr(u"Категория", u"Category"),
            tr(u"Было", u"Before"), tr(u"Стало", u"After")])


def run_command(doc, uidoc, compare, config_mode):
    title = (tr(u"Проверить изменения АР", u"Check AR changes") if compare
             else tr(u"Снимок уровней АР", u"AR level snapshot"))
    if doc is None or doc.IsFamilyDocument:
        forms.alert(tr(u"Откройте проект Revit.", u"Open a Revit project."), title=title)
        return
    try:
        if config_mode:
            configure()
        else:
            run(doc, uidoc, compare)
    except Exception as exc:
        script.get_logger().error("AR snapshot failed", exc_info=True)
        forms.alert(tr(u"Не удалось обработать снимок АР.\n{}", u"Unable to process AR snapshot.\n{}").format(exc), title=title)


def _source(model, key):
    closed = []
    if model.IsWorkshared:
        worksets = DB.FilteredWorksetCollector(model).OfKind(DB.WorksetKind.UserWorkset)
        closed = sorted(w.Name for w in worksets if not w.IsOpen)
    return [key, model.ProjectInformation.UniqueId, closed]


def _open_html(path, snapshot=None):
    message = tr(u"Открыть отчёт HTML?\n{}", u"Open HTML report?\n{}").format(path)
    if snapshot:
        message += u"\n\nJSON\n" + snapshot
    if forms.alert(message, yes=True, no=True):
        try:
            os.startfile(path)
        except OSError as exc:
            forms.alert(u"{}\n{}".format(path, exc))


def _run_model(doc, compare):
    """Compare revisions in internal coordinates, independent of RVT filename."""
    from lowlife import ar_plan, ar_levels_html
    source = _source(doc, 'model')
    folder = _settings().get('ar_folder') or u""
    if compare:
        previous = forms.pick_file(file_ext='json', init_dir=folder, title=tr(
            u"Исходный JSON команды «Снимок уровней АР»", u"Original JSON from AR level snapshot"))
        if not previous:
            return
        before = _read_file(previous, strict=True)
        if before.get('source') != source:
            forms.alert(tr(u"Выберите снимок открытой модели из команды «Снимок уровней АР». "
                           u"Проверьте, что это тот же проект и открыты те же рабочие наборы.",
                           u"Choose an open-model JSON from AR level snapshot. "
                           u"Check that the project and open worksets match."))
            return
        folder = os.path.dirname(previous)
    now = datetime.now()
    stamp = now.strftime('%Y-%m-%d_%H-%M-%S_') + ('%06d' % now.microsecond)
    filename = u"LowLife_AR_{}.json".format(stamp)
    if compare:
        path = os.path.join(folder, filename)
    else:
        path = forms.save_file(file_ext='json', init_dir=folder, default_name=filename,
                               title=tr(u"Снимок АР · стены, двери, окна и названия помещений",
                                        u"AR snapshot · walls, doors, windows and room names"))
        if not path:
            return
    html_path = os.path.splitext(path)[0] + '.html'
    if os.path.exists(path) or (compare and os.path.exists(html_path)):
        forms.alert(tr(u"Файл уже существует. Выберите новое имя.", u"File already exists. Choose a new name."))
        return
    levels = dict((lv.UniqueId, lv) for lv in level_views.document_levels(doc))
    transform = DB.Transform.Identity
    with forms.WarningBar(title=tr(u"Сбор данных АР…", u"Reading AR data…")):
        current = _capture(doc, transform, doc.Title, source, levels, core.MODEL_CATEGORIES)
    if compare:
        before, aligned = core.model_comparison(before, current)
        changes = core.differences(before, aligned)
    if not _write_file_atomically(path, current):
        forms.alert(tr(u"Не удалось сохранить снимок АР.\n{}", u"Could not save AR snapshot.\n{}").format(path))
        return
    if not compare:
        forms.alert(tr(u"Снимок сохранён. Элементов: {}\n{}", u"Snapshot saved. Elements: {}\n{}").format(
            sum(map(len, current['rows'].values())), path))
        return
    affected = set(changes).union(core.level_differences(before, aligned))
    try:
        with forms.WarningBar(title=tr(u"Чтение планов АР…", u"Reading AR floor plans…")):
            plans = ar_plan.collect(doc, transform, affected, current['room_number_param'])
            ar_levels_html.save(html_path, before, aligned, changes, plans)
    except Exception as exc:
        script.get_logger().error("AR HTML failed", exc_info=True)
        forms.alert(tr(u"Новый снимок сохранён в {}. Не удалось создать HTML.\n{}",
                       u"New snapshot saved to {}. Could not create HTML.\n{}").format(path, exc))
        return
    _open_html(html_path, path)


def run(doc, uidoc, compare):
    links = dict((u"{} [{}]".format(safe_name(x), id_value(x.Id)), x) for x in loaded_links(doc))
    active = tr(u"Открытая модель · стены, двери, окна и названия помещений · все уровни",
                u"Open model · walls, doors, windows and room names · all levels")
    choice = SelectFromList.show([active] + sorted(links),
                                 title=tr(u"Источник данных АР", u"AR source")) if links else active
    if not choice:
        return
    if choice == active:
        return _run_model(doc, compare)
    link = links[choice]
    model = link.GetLinkDocument()
    transform = link.GetTotalTransform()
    saved = _settings()
    config = (saved.get('ar_folder'), saved.get('ar_categories'))
    if not all(config) or not os.path.isdir(config[0]):
        config = configure()
    if not config:
        return
    folder, categories = config
    path_name = doc.PathName
    if doc.IsWorkshared:
        central = doc.GetWorksharingCentralModelPath()
        if central:
            path_name = DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(central)
    host = document_key(doc.Title, path_name)
    key = u"|".join((host, doc.ProjectInformation.UniqueId, link.UniqueId))
    prefix = 'LowLife_AR_' + hashlib.sha256(key.encode('utf-8')).hexdigest()[:24] + '_'
    source = _source(model, key)
    previous = core.latest(folder, prefix)
    before = _read_file(previous, strict=True) if previous and compare else None
    available = level_views.document_levels(model)
    by_id = dict((lv.UniqueId, lv) for lv in available)
    if compare:
        if (not before or before.get('source') != source or before.get('schema') != 1
                or before.get('categories') != sorted(categories)
                or not before.get('levels')):
            forms.alert(tr(u"Нет совместимого снимка. Проверьте папку, связь, категории, рабочие наборы и уровни. Создайте снимок уровней АР.",
                           u"No compatible snapshot. Check folder, link, categories, worksets and levels. Create an AR level snapshot."))
            return
        levels = dict((uid, by_id[uid]) for uid in before['levels'] if uid in by_id)
    else:
        selected = SelectFromList.show([safe_name(lv) for lv in available], multiselect=True,
                                       title=tr(u"Уровни связи АР", u"Linked AR levels"),
                                       button_name=tr(u"Создать снимок", u"Create snapshot"))
        if not selected:
            return
        levels = dict((lv.UniqueId, lv) for lv in available if safe_name(lv) in selected)
    now = datetime.utcnow()
    path = os.path.join(folder, prefix + now.strftime('%Y%m%d%H%M%S') + ('%06d' % now.microsecond) + '.json')
    with forms.WarningBar(title=tr(u"Сбор данных АР…", u"Reading AR data…")):
        current = _capture(model, transform, safe_name(link), source, levels, categories,
                           before['levels'] if before else None)
    changes = core.differences(before, current) if compare else {}
    level_changes = core.level_differences(before, current) if compare else []
    link_moved = bool(compare and 'link_frame_mm' in before
                      and before['link_frame_mm'] != current['link_frame_mm'])
    changed = bool(changes or level_changes or link_moved)
    plannable = dict((uid, items) for uid, items in changes.items() if uid in levels)
    views = {}
    if compare:
        from lowlife.ar_levels_html import save
        preview = tr(u"Только HTML (без нового снимка)", u"HTML only (keep baseline)")
        normal = (tr(u"HTML, новый снимок и планы ({})", u"HTML, new snapshot and plans ({})").format(len(plannable))
                  if plannable else tr(u"HTML и новый снимок", u"HTML and new snapshot"))
        message = tr(u"Изменений элементов: {}. Затронуто уровней: {} из {}.",
                     u"Element changes: {}. Affected levels: {} of {}.").format(
                         sum(map(len, changes.values())), len(set(changes).union(level_changes)), len(current['levels']))
        if link_moved:
            message += u"\n" + tr(u"Изменено положение связи АР.", u"The AR link placement changed.")
        action = forms.alert(message, options=[preview, normal])
        if action not in (preview, normal):
            return
        analyze = changes and forms.alert(
            tr(u"Проверить оборудование и трассы СС в проекте и загруженных связях?",
               u"Check low-voltage devices and routes in the project and loaded links?"),
            yes=True, no=True)
        impact = None
        html_path = os.path.splitext(path)[0] + '.html'
        try:
            from lowlife import ar_plan
            with forms.WarningBar(title=tr(u"Чтение планов АР…", u"Reading AR floor plans…")):
                plans = ar_plan.collect(model, transform, set(changes).union(level_changes), current.get('room_number_param'))
                if analyze:
                    from lowlife import ar_impact
                    impact = ar_impact.analyze(doc, link, changes, before, current)
                save(html_path, before, current, changes, plans, impact)
        except Exception as exc:
            script.get_logger().error("AR HTML failed", exc_info=True)
            forms.alert(tr(u"Не удалось сохранить HTML. Исходный снимок сохранён без изменений.\n{}",
                           u"Could not save HTML. Baseline unchanged.\n{}").format(exc))
            return
        _open_html(html_path)
        if impact and impact['rows']:
            out = script.get_output()
            targets = sorted(set((r['linkId'], r['id']) for r in impact['rows']))
            out.print_table([[out.linkify(DB.ElementId(int(instance or eid))), eid]
                             for instance, eid in targets],
                            columns=[tr(u"Элемент или экземпляр связи", u"Element or link instance"), "ID"])
            linked = {u"{} · {} / {}".format(r['name'], r['linkId'], r['id']): r
                      for r in impact['rows'] if r['linkId']}
            if linked and forms.alert(tr(u"Выделить элемент СС в связи?", u"Select a linked device or route?"),
                                      yes=True, no=True):
                from lowlife.linked_elements import Item, select_items
                choice = SelectFromList.show(sorted(linked), title=tr(u"Элементы СС", u"Low voltage"))
                if choice:
                    target = linked[choice]
                    instance = doc.GetElement(target['link'])
                    source_doc = instance.GetLinkDocument()
                    select_items(uidoc, [Item(source_doc.GetElement(target['uid']), source_doc, instance)])
        if action == preview:
            return
    if plannable:
        views = _plans(doc, link, levels, plannable, now.strftime('%Y-%m-%d_%H-%M-%S'))
        if not views:
            return
    if core.latest(folder, prefix) != previous or (previous and path <= previous) or not _write_file_atomically(path, current):
        forms.alert(tr(u"Новый снимок не сохранён. Проверьте доступ к папке и наличие более свежего снимка.",
                       u"Snapshot not saved. Check folder access and whether a newer snapshot exists."))
    else:
        title = tr(u"Изменений нет.", u"No changes.") if compare and not changed else tr(u"Снимок сохранён.", u"Snapshot saved.")
        forms.alert(u"{}\n{}\n{}".format(title, u", ".join(safe_name(lv) for lv in levels.values()), path))
    if changed:
        _report(before, current, changes, views)
    if views:
        plans = dict((view.Name, view) for view in views.values())
        name = SelectFromList.show(sorted(plans), title=tr(u"Открыть план изменений АР", u"Open AR change plan"))
        if name:
            uidoc.RequestViewChange(plans[name])
