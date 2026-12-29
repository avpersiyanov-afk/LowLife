# -*- coding: utf-8 -*-
"""Per-level coordination plans shared by manual boxes and VIS drafts."""
try:
    unicode
except NameError:
    unicode = str

from System.Collections.Generic import List
from Autodesk.Revit.DB import (BuiltInCategory, Color, DetailCurve, ElementId, ElementTypeGroup, XYZ, FillPatternElement, FilteredElementCollector,
    IndependentTag, OverrideGraphicSettings, SubTransaction, TextNote, TransactionStatus,
    ViewFamily, ViewFamilyType, ViewPlan, ViewDetailLevel)
from lowlife import equipment_tags as tags, equipment_tags_settings
from lowlife import opening_tasks_storage as store, opening_tasks_neighbors as neighbors
from lowlife import opening_tasks_views as views, tray_boxes as boxes, tray_boxes_core as core
from lowlife.ar_task_annotations import TextAnnotation
from lowlife.opening_tasks_core import MoveTargets, geometry_equal, source_ids, in_primary_model
from lowlife.box_revisions import task_sets
from lowlife.i18n import source_text, tr


class PositionLabels(TextAnnotation):
    """Use a selected Revit tag or automatically match the position."""
    strict_layout = True

    def __init__(self, doc, rows, cache, selected, advice):
        TextAnnotation.__init__(self, {}, doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType))
        self.positions = {inst.UniqueId:data['coord_position'] for inst, data in rows}
        self.advice = advice
        self.cache = cache
        self.selected = selected
        self.labels = []
        self.fallback = 0

    def create(self, doc, view, element, _type_id, point):
        text = self.positions[element.UniqueId]
        if _type_id == 'advice':
            note = TextNote.Create(doc, view.Id, point, self.advice[element.UniqueId], self.type_id)
            self.labels.append(note.UniqueId)
            view.SetElementOverrides(note.Id, OverrideGraphicSettings().SetProjectionLineColor(Color(175,35,20)))
            return note
        category = element.Category
        key = boxes._id_int(element.Symbol.Family.Id)
        if key not in self.cache:
            types = tags.tag_types_for_category(doc, category)
            if self.selected:
                self.cache[key] = [t for t in types if tags.tag_type_label(t) == self.selected]
            else:
                self.cache[key] = sorted(types,
                    key=lambda t: not any(word in tags.tag_type_label(t).lower()
                                          for word in (source_text(u'позици'), u'position')))
        note = None
        for symbol in self.cache[key]:
            trial = SubTransaction(doc)
            trial.Start()
            try:
                view.SetCategoryHidden(symbol.Category.Id, False)
                candidate = tags._create_tag(doc, view, element, symbol.Id, point)
                doc.Regenerate()
                if (core.accept_plan_tag(candidate.TagText, text, self.selected)
                        and trial.Commit() == TransactionStatus.Committed):
                    self.cache[key] = [symbol]
                    note = candidate
                    break
            except Exception:
                # A loaded tag may not label this family or this parameter.
                pass
            finally:
                if trial.GetStatus() == TransactionStatus.Started:
                    trial.RollBack()
                trial.Dispose()
        if note is None:
            # A selected field may be empty only on this instance.
            if not self.selected:
                self.cache[key] = []
            note = TextNote.Create(doc, view.Id, point, text, self.type_id)
            self.fallback += 1
        self.labels.append(note.UniqueId)
        return note

    def prepare(self, note, element):
        if isinstance(note, TextNote):
            self.center_leaders(note)

    def head(self, note):
        return note.TagHeadPosition if isinstance(note, IndependentTag) else TextAnnotation.head(self, note)

    def place(self, note, frame, head, depth, placement):
        if isinstance(note, IndependentTag):
            note.TagHeadPosition = frame.xyz(head, depth)
            tags._set_leader(note, list(note.GetTaggedReferences())[0],
                             frame.xyz(placement.end, depth), frame.xyz(placement.elbow, depth))
        else:
            TextAnnotation.place(self, note, frame, head, depth, placement)


ROUTE_COLOR = (135, 40, 175)
PROJECTED_COLOR = (0, 130, 155)
BOX_COLORS = dict(clear=(30,100,240), conflict=(220,35,35), error=(240,140,40),
                  moved=(255,105,0), target=(0,140,80))


def control_legend(doc, plan, anchors, colors, entries):
    """Refresh a legend on an existing status plan without touching user notes."""
    info = store.read(plan) or {}
    if info.get('role') == 'control_legend' and info.get('owner_uid') == plan.UniqueId:
        for uid in info.get('labels',[]):
            item = doc.GetElement(uid)
            if isinstance(item,(TextNote,DetailCurve)) and item.OwnerViewId == plan.Id:
                doc.Delete(item.Id)
    elif info and info.get('role') != 'control_legend':
        raise ValueError(tr(u'Проверьте назначение плана {}.',u'Check plan ownership for {}.').format(plan.Name))
    labels = []
    plan_legend(doc,plan,labels,colors,entries,anchors)
    store.write(plan,dict(role='control_legend',owner_uid=plan.UniqueId,labels=labels,schema=1))


def plan_legend(doc, plan, labels, colors, entries, anchors=None):
    """Attach the color key to the right of generated tags, in view coordinates."""
    from Autodesk.Revit.DB import Line
    from lowlife import detector_access
    doc.Regenerate()
    frame = tags.ViewFrame(plan)
    if anchors is None:
        anchors = [doc.GetElement(uid) for uid in labels]
    rects = [frame.rect(e.get_BoundingBox(plan)) for e in anchors]
    rects = [r for r in rects if r] or [(0,0,0,0)]
    unit = boxes.ft(plan.Scale)
    x = max(r[2] for r in rects) + 10*unit
    y = max(r[3] for r in rects)
    depth = frame.depth(XYZ(0,0,plan.GenLevel.ProjectElevation))
    typ = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
    lines = ElementId(BuiltInCategory.OST_Lines)
    if colors and plan.CanCategoryBeHidden(lines):
        plan.SetCategoryHidden(lines,False)
    for key, title in [(None,tr(u'Условные обозначения',u'Legend'))] + entries:
        at = frame.xyz((x if not key else x+12*unit,y),depth)
        note = TextNote.Create(doc,plan.Id,at,title,typ)
        labels.append(note.UniqueId)
        if key:
            v = y-2*unit
            curve = Line.CreateBound(frame.xyz((x,v),depth),frame.xyz((x+9*unit,v),depth))
            line = detector_access._curve(doc,plan,curve,None)
            style = OverrideGraphicSettings().SetProjectionLineColor(Color(*colors[key]))
            plan.SetElementOverrides(line.Id,style.SetProjectionLineWeight(6))
            labels.append(line.UniqueId)
        y -= 8*unit


def _guidance(doc, plan, level, proposals, labels, obstacles, state, draw=True):
    """Draw the proposed footprint and direction. Report vertical moves in elevation."""
    from lowlife import detector_access
    frame = tags.ViewFrame(plan)
    notes = {}
    style = OverrideGraphicSettings().SetProjectionLineColor(Color(*BOX_COLORS['target'])).SetProjectionLineWeight(4)
    for uid, (reason, box, delta, move_needed, kr) in proposals.items():
        moved = state[uid] == 'moved'
        lines = [reason]
        if moved:
            lines = [tr(u'Проверить — бокс смещён',u'Review — box moved'),
                     tr(u'До переноса — {}',u'Before moving — {}').format(reason)]
        if delta is None:
            if move_needed:
                lines.append(tr(u'Согласовать с КР', u'Consult structural team') if kr else
                             tr(u'Проверить вручную', u'Review manually'))
        else:
            if kr:
                lines.append(tr(u'Вариант для КР', u'For structural review'))
            dx, dy, dz = delta
            vector = XYZ(dx,dy,0)
            right, up = vector.DotProduct(frame.r), vector.DotProduct(frame.u)
            if abs(right) >= .5:
                lines.append((tr(u'Вправо', u'Right') if right > 0 else tr(u'Влево', u'Left')) +
                             tr(u' {:.0f} мм', u' {:.0f} mm').format(abs(right)))
            if abs(up) >= .5:
                lines.append((tr(u'Вверх по плану', u'Up on plan') if up > 0 else tr(u'Вниз по плану', u'Down on plan')) +
                             tr(u' {:.0f} мм', u' {:.0f} mm').format(abs(up)))
            if dz:
                lines.append((tr(u'Поднять', u'Raise') if dz > 0 else tr(u'Опустить', u'Lower')) +
                             tr(u' {:.0f} мм', u' {:.0f} mm').format(abs(dz)))
            if draw and not moved and vector.GetLength() > .5:
                start = XYZ(boxes.ft(box.center[0]), boxes.ft(box.center[1]), level.ProjectElevation)
                end = start.Add(vector.Multiply(boxes.ft(1)))
                curves = []
                if start.DistanceTo(end) > 2.1*doc.Application.ShortCurveTolerance:
                    curves.extend(detector_access._arrow(doc, plan, start, end, None))
                loop = neighbors.envelope_loop(end, boxes._xyz(box.x_dir), boxes.ft(box.width), boxes.ft(box.depth))
                obstacles.append(frame.rect_of_points([c.GetEndPoint(0) for c in loop]))
                obstacles.append(frame.rect_of_points([start, end]))
                curves.extend(detector_access._curve(doc, plan, c, None) for c in loop)
                for curve in curves:
                    plan.SetElementOverrides(curve.Id, style)
                    labels.append(curve.UniqueId)
        notes[uid] = u'\r'.join(lines)
    return notes


def route_lines(doc, plan, contours, color):
    """Draw route projections unavailable as native elements in this view."""
    from pyrevit.api import DB
    from lowlife import detector_access
    created = []
    category = ElementId(BuiltInCategory.OST_Lines)
    if contours and plan.CanCategoryBeHidden(category):
        plan.SetCategoryHidden(category, False)
    route_style=DB.OverrideGraphicSettings().SetProjectionLineColor(DB.Color(*color))
    route_style.SetProjectionLineWeight(3)
    tolerance=doc.Application.ShortCurveTolerance
    for hull in contours.values():
        points=[]
        for x,y in hull:
            point=DB.XYZ(boxes.ft(x),boxes.ft(-y),plan.GenLevel.ProjectElevation)
            if not points or point.DistanceTo(points[-1])>tolerance:
                points.append(point)
        if len(points)>2 and points[-1].DistanceTo(points[0])<=tolerance:
            points.pop()
        if len(points)<3:
            continue
        for start,end in zip(points,points[1:]+points[:1]):
            line=detector_access._curve(doc,plan,DB.Line.CreateBound(start,end),None)
            plan.SetElementOverrides(line.Id,route_style)
            created.append(line.UniqueId)
    return created


def show_hidden_routes(doc, plan, routes):
    """A view can show only one alternative per design option set."""
    from lowlife import box_report
    from lowlife.opening_tasks_mep import supported
    doc.Regenerate()
    visible = set(boxes._id_int(e.Id) for e in FilteredElementCollector(doc, plan.Id)
                  .WhereElementIsNotElementType() if supported(e))
    missing = [r for r in routes if boxes._id_int(r.Id) not in visible]
    if not missing:
        return [], []
    keys = [r.UniqueId for r in missing]
    warnings = []
    outlines = box_report.route_outlines(doc, dict(source_uid=keys[0],source_uids=keys), warnings, plan.Name)
    if warnings:
        raise ValueError(u' '.join(warnings))
    return route_lines(doc, plan, outlines, PROJECTED_COLOR), keys


def _plan(doc, level, rows, mode, found, cache, styles, state, selected, proposals, targets, name, task=False, kind=None):
    plan, saved = found or (None, {})
    if plan is None:
        if not rows:
            return
        typ = next(t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
                   if t.ViewFamily == ViewFamily.FloorPlan)
        plan = ViewPlan.Create(doc, typ.Id, level.Id)
    if plan.Name != name and saved.get('requested_name') != name:
        plan.Name = views.unique_name(doc, name)
    previous_labels = List[ElementId]()
    for uid in saved.get('labels', []):
        label = doc.GetElement(uid)
        if isinstance(label, (TextNote, IndependentTag, DetailCurve)) and label.OwnerViewId == plan.Id:
            previous_labels.Add(label.Id)
    if previous_labels.Count:
        doc.Delete(previous_labels)
    for uid in saved.get('members', []) + saved.get('routes', []):
        previous = doc.GetElement(uid)
        if previous is not None:
            plan.SetElementOverrides(previous.Id, OverrideGraphicSettings())
    instances = [inst for inst, data in rows]
    links = set(data['host_link_uid'] for inst, data in rows)
    route_ids = set(uid for inst,data in rows for uid in source_ids(data)) if not task else set()
    routes = [doc.GetElement(uid) for uid in sorted(route_ids)]
    routes = [route for route in routes if route is not None and route.Category is not None and in_primary_model(route)]
    views.configure(doc, plan, instances + routes, structures=True, cache=cache, source_ids=links)
    if routes:
        plan.DetailLevel = ViewDetailLevel.Fine
        color = Color(*ROUTE_COLOR)
        route_style = OverrideGraphicSettings().SetProjectionLineColor(color).SetCutLineColor(color)
        route_style.SetProjectionLineWeight(3).SetCutLineWeight(3)
        for route in routes:
            plan.SetElementOverrides(route.Id, route_style)
    # Keep long review notes local to the penetration on dense working plans.
    plan.Scale = min(plan.Scale, 25 if proposals else 50)
    bounds = [inst.get_BoundingBox(None) for inst in instances + routes]
    bounds = [b for b in bounds if b is not None]
    bottom = min([b.Min.Z-level.ProjectElevation for b in bounds] + [0.0]) - boxes.ft(100)
    cut = max([b.Max.Z-level.ProjectElevation for b in bounds] + [boxes.ft(1200)]) + boxes.ft(50)
    views.set_plan_range(plan, level, cut+boxes.ft(300), cut, bottom)
    if not task:
        for inst in instances:
            plan.SetElementOverrides(inst.Id, styles[state[inst.UniqueId]])
    detail_ids, projected_routes = show_hidden_routes(doc, plan, routes) if routes else ([], [])
    if proposals:
        category = ElementId(BuiltInCategory.OST_Lines)
        if plan.CanCategoryBeHidden(category):
            plan.SetCategoryHidden(category, False)
    obstacles = []
    advice = _guidance(doc, plan, level, proposals, detail_ids, obstacles, state) if proposals else {}
    labels = PositionLabels(doc, rows, cache.setdefault('position_types', {}), selected, advice)
    if rows:
        doc.Regenerate()
        entries = [(inst, None, None) for inst in instances]
        entries.extend((inst, None, 'advice') for inst in instances if inst.UniqueId in advice)
        stats = tags.run(doc, plan, entries, equipment_tags_settings.load_settings(),
                         annotation=labels, extra_obstacles=obstacles)
        if stats['moved'] != len(entries):
            raise ValueError(tr(u'Не все боксы удалось промаркировать на плане {}.',
                                u'Could not label every box on plan {}.').format(plan.Name))
    if task:
        plan_legend(doc,plan,labels.labels,{},[
            (None,tr(u'Позиция  ·  Дисциплина-Этаж.Вид.Номер',u'Position  ·  Discipline-Floor.Kind.Number')),
            (None,tr(u'С  —  отверстие в стене',u'С  —  wall opening')),
            (None,tr(u'П  —  отверстие в перекрытии или кровле',u'П  —  slab or roof opening'))])
    else:
        legend = [('projection',tr(u'Проекция скрытой коммуникации',u'Hidden route projection'))] if projected_routes else []
        plan_legend(doc,plan,labels.labels,dict(BOX_COLORS,route=ROUTE_COLOR,projection=PROJECTED_COLOR),legend+[
            ('route',tr(u'Исходная коммуникация',u'Source route')),
            ('clear',tr(u'Без замечаний',u'Clear')),
            ('conflict',tr(u'Пересечение или нарушение',u'Clash or rule violation')),
            ('error',tr(u'Требуется проверка',u'Review required')),
            ('moved',tr(u'Бокс смещён — проверить трассу',u'Moved box — check routing')),
            ('target',tr(u'Предлагаемое положение',u'Proposed location'))])
    store.write(plan, dict(schema=1, role='box_task_plan' if task else 'coord_plan',
                           requested_name=name, owner_uid=plan.UniqueId, mode=mode, baseline=saved.get('baseline',{}),
                           level_uid=level.UniqueId, kind=kind, labels=labels.labels + detail_ids,
                           members=[inst.UniqueId for inst in instances], targets=targets,
                           routes=[route.UniqueId for route in routes], projected_routes=projected_routes))
    return plan, labels.fallback, advice


def plan_mode(settings, manual):
    return source_text(u'Боксы') if manual else source_text(u'ВИС-') + settings.get('opening_recipient','KR')


def managed_plans(doc):
    """Only original plans, even when a user renames or duplicates a view."""
    for plan in FilteredElementCollector(doc).OfClass(ViewPlan):
        if plan.IsTemplate:
            continue
        data = store.read(plan)
        if data and data.get('owner_uid') == plan.UniqueId:
            yield plan,data


def vis_plan_members(doc, rows):
    """Match original split coordination plans by identity, even after a view rename."""
    by_uid={row['uid']:row for row in rows if row.get('uid') and not row.get('missing_box')}
    matches=[]
    if not by_uid:
        return matches
    mode=plan_mode({'opening_recipient':'KR'},False)
    for plan,data in managed_plans(doc):
        if (data.get('mode')!=mode or data.get('role')!='coord_plan'
                or data.get('kind') not in (core.WALL,core.FLOOR)):
            continue
        members=[by_uid[uid] for uid in data.get('members',[]) if uid in by_uid]
        if members:
            matches.append((plan,members))
    return matches


def report_pages(doc, settings, progress=None):
    """Rebuild the live VIS report without creating views or rerunning optional KR rules."""
    from pyrevit.api import DB
    from lowlife import opening_tasks_ui, box_report
    eligible,_=opening_tasks_ui.managed_boxes(doc,settings)
    groups=core.plan_members(((e,d) for e,level,d in eligible.values()),set(level for e,level,d in eligible.values()))
    result=boxes.Result()
    options=DB.Options()
    options.DetailLevel=DB.ViewDetailLevel.Fine
    if groups:
        _process(doc,groups,plan_mode(settings,False),[],options,result,'report',progress=progress)
    def drawing(index,total):
        progress(len(groups)+index,len(groups)+total)
    pages,warnings=box_report.pages_for(result,drawing if progress else None)
    if progress and pages:
        progress(len(groups)+len(pages),len(groups)+len(pages))
    covered=set(item['box_uid'] for page in pages for item in page['items'])
    if not covered:
        raise ValueError(tr(u'Нет боксов на координационных планах ВИС–КР. Сначала расставьте боксы.',
                            u'No boxes on VIS–KR coordination plans. Place boxes first.'))
    missing=set(eligible)-covered
    if missing:
        warnings.append(tr(u'Нет на актуальных планах или не удалось прочитать — {}.',
                           u'Missing from current plans or unreadable — {}.').format(
                               u', '.join(sorted(eligible[k][2]['coord_position'] for k in missing))))
    return pages,warnings


def refresh(doc, placer, sources, options, action='place', movable=None):
    """Check all boxes on affected floors. One failed view never undoes placement."""
    result = placer.result
    mode = plan_mode(placer.settings,placer.manual)
    groups = core.plan_members(placer.managed.values(), result.touched)
    _process(doc, groups, mode, sources, options, result, action, movable, placer)


def _process(doc, groups, mode, sources, options, result, action, movable=None, placer=None, progress=None):
    """Report uses the same checks, stopping before any model write."""
    report = action == 'report'
    by_source = {s.link.UniqueId if s.link is not None else '':s for s in sources}
    if not report:
        from lowlife import level_views, level_views_settings
        template = level_views_settings.level_template()
        selected = placer.settings.get('box_plan_tag')
    result.action = action
    movable = movable or set()
    plans, tasks, saved_targets = {}, {}, {}
    registry = store.registry(doc) if action == 'move' and not placer.manual else None
    for plan,data in managed_plans(doc):
        if data.get('role') == 'box_task_plan' and data['mode'] == mode:
            tasks.setdefault(data['level_uid'], {})[data.get('kind')] = (plan,data)
        if data.get('role') != 'coord_plan':
            continue
        if data.get('mode') == mode:
            plans.setdefault(data['level_uid'], {})[data.get('kind')] = (plan, data)
        if data.get('targets'):
            saved_targets[plan.UniqueId] = [g for g in data['targets']
                                            if doc.GetElement(g['owner_uid']) is not None]
    if not report:
        solid = next((p.Id for p in FilteredElementCollector(doc).OfClass(FillPatternElement)
                      if p.GetFillPattern().IsSolidFill), None)
        styles = {key: views.box_style(rgb, solid).SetProjectionLineWeight(5).SetCutLineWeight(5)
                  for key, rgb in BOX_COLORS.items() if key!='target'}
    cache = {}
    route_sources = None
    for index,(level_uid, rows) in enumerate(sorted(groups.items())):
        if progress:
            progress(index,len(groups)+sum(len(group) for group in plans.values()))
        level = doc.GetElement(level_uid)
        if level is None:
            continue
        # Rebuild this plan from scratch. Other modes and untouched plans keep
        # their destinations until their own plan transaction succeeds.
        existing = plans.get(level_uid, {})
        previous = set(view.UniqueId for view, info in existing.values())
        rows.sort(key=lambda row:boxes._id_int(row[0].Id))
        plan_sources = dict(by_source)
        for inst, data in rows:
            uid = data['host_link_uid']
            if uid not in plan_sources:
                link = doc.GetElement(uid) if uid else None
                if not uid:
                    plan_sources[uid] = boxes._Source(doc)
                elif link is not None and link.GetLinkDocument() is not None:
                    plan_sources[uid] = boxes._Source(link.GetLinkDocument(), link)
        state, proposals, transfers = {}, {}, []
        geometries, by_host, unreadable = {}, {}, {}
        for inst, data in rows:
            src = plan_sources.get(data['host_link_uid'])
            if src is None:
                continue
            key = data['host_link_uid'], data['host_uid']
            try:
                g = dict(neighbors.api.host_geometry(inst,data,None),owner_uid=inst.UniqueId,
                         position=data['coord_position'],host_link_uid=data['host_link_uid'])
                geometries[inst.UniqueId] = g
                by_host.setdefault(key,[]).append(g)
            except Exception as ex:
                unreadable[key] = unicode(ex)
        # Existing boxes are obstacles too. Only proposed destinations are persisted.
        actual = MoveTargets(geometries.values())
        targets = MoveTargets([g for uid in sorted(saved_targets) if uid not in previous
                               for g in saved_targets[uid]] + list(geometries.values()))
        for inst, data in rows:
            hits, errors = neighbors.check_sources(inst, data, plan_sources, options)
            src = plan_sources.get(data['host_link_uid'])
            if src is None:
                errors.append((inst.Id, tr(u'Связь конструкции не загружена.', u'Host link is unloaded.')))
            key = data['host_link_uid'], data['host_uid']
            rules, reasons, reviews = None, [], []
            if key in unreadable:
                errors.append((inst.Id,unreadable[key]))
            elif (action == 'kr' and inst.UniqueId in geometries and src.kr
                  and data.get('host_category') != 'roof'):
                try:
                    rules, reasons = neighbors.kr_review(geometries[inst.UniqueId],src,options,level,by_host[key])
                    reviews = rules.review
                except Exception as ex:
                    errors.append((inst.Id, tr(u'Проверка КР — {}',u'Structural check — {}').format(ex)))
            uid = inst.UniqueId
            if action != 'place' and uid in geometries and data['kind']==core.WALL:
                data = dict(data)
                check_box = neighbors._model_box(geometries[uid])
                check_box.center = tuple(boxes.ft(x) for x in check_box.center)
                check_box.width,check_box.height = boxes.ft(check_box.width),boxes.ft(check_box.height)
                data['opening_warning'],data['opening_check_error'] = boxes.check_opening(
                    check_box,src.doc.GetElement(data['host_uid']),src,options,level)
            try:
                route_issues = neighbors.route_warnings(inst, data, options, src)
            except Exception as ex:
                route_issues = [tr(u'Проверить проход трассы — {}', u'Check route passage — {}').format(ex)]
            if route_issues:
                reviews.extend(route_issues)
                errors.extend((inst.Id, text) for text in route_issues)
            peers = actual.overlapping_positions(geometries[uid]) if uid in geometries else []
            if peers:
                review = tr(u'Итоговый габарит пересекает бокс {}. Проверить объединение.',
                            u'Final envelope overlaps box {}. Review grouping.').format(u', '.join(peers))
                reviews.append(review)
                result.warnings.append((inst.Id, review))
            conflict = data.get('opening_warning')
            if conflict:
                result.opening_conflicts += 1
                result.warnings.append((inst.Id, conflict))
                if conflict not in reasons:
                    reasons.insert(0,conflict)
            if data.get('opening_check_error'):
                errors.append((inst.Id, data['opening_check_error']))
            adjacent = [el for _,_,others in hits for el in others]
            if hits:
                ids = u', '.join(unicode(boxes._id_int(el.Id)) for el in adjacent)
                reasons.append(tr(u'Пересечение с конструкцией (ID {})',u'Structure clash (ID {})').format(ids))
            categories = {int(BuiltInCategory.OST_Walls):core.WALL, int(BuiltInCategory.OST_Floors):core.FLOOR}
            move = core.can_relocate(action,data,uid in movable,
                                     [categories.get(boxes._id_int(el.Category.Id)) for el in adjacent])
            earlier = data.get('box_move')
            if earlier and not errors and not reasons and uid in geometries and geometry_equal(earlier['after'],geometries[uid]):
                state[uid] = 'moved'
                proposals[uid] = (u'\r'.join([earlier['reason']]+reviews),None,earlier['delta_mm'],False,False)
                continue
            if reasons or reviews:
                box, delta = None, None
                if reasons and not errors and not (rules and rules.manual):
                    try:
                        if route_sources is None:
                            # VIS may select just a structural link. MEP can be in any loaded model.
                            route_sources = boxes.sources(doc, {})
                        box, delta = neighbors.proposed_move(inst, data, plan_sources, options, level,
                                                             hits, rules, route_sources, reasons, targets,move)
                    except Exception as ex:
                        errors.append((inst.Id, unicode(ex)))
                if reasons and delta is None:
                    errors.append((inst.Id, tr(u'Не найдено проверенное положение. Проверьте перенос вручную.',
                                               u'No verified target found. Review the move manually.')))
                proposals[inst.UniqueId] = (u'\r'.join(reasons+reviews), box, delta, bool(reasons), rules is not None)
                if move and delta is not None:
                    transfers.append((inst,data,src,delta,proposals[uid][0]))
            result.report_hits[uid] = hits
            result.conflicts.extend(hits)
            result.warnings.extend(errors)
            state[inst.UniqueId] = 'conflict' if reasons else 'error' if errors or reviews else 'clear'
        if report:
            for kind,(plan,info) in existing.items():
                if kind not in (core.WALL,core.FLOOR):
                    continue
                members = set(info.get('members',[]))
                subset = [(e,d) for e,d in rows if e.UniqueId in members and d['kind']==kind]
                if not subset:
                    continue
                notes = {e.UniqueId:proposals[e.UniqueId] for e,d in subset if e.UniqueId in proposals}
                advice = _guidance(doc,plan,level,notes,None,None,state,draw=False) if notes else {}
                clean = tasks.get(level_uid,{}).get(kind,(None,))[0]
                result.pages.append((level,subset,state,notes,advice,plan_sources,plan,clean))
                saved_targets[plan.UniqueId] = [g for g in targets.current if g['owner_uid'] in members]
            continue
        sub = SubTransaction(doc)
        sub.Start()
        moved = []
        try:
            for inst,data,src,delta,reason in transfers:
                try:
                    _relocate(doc,inst,data,src,placer,registry,delta,reason,options,plan_sources)
                    moved.append(inst)
                    state[inst.UniqueId] = 'moved'
                    proposals[inst.UniqueId] = (reason,None,delta,False,False)
                except Exception as ex:
                    result.warnings.append((inst.Id,tr(u'Бокс не смещён — {}',u'Box not moved — {}').format(ex)))
            values = level_views.level_values(level,template)
            grouped, built_plans, clean_plans = {}, [], {}
            for row in rows:
                grouped.setdefault(row[1]['kind'], []).append(row)
            for kind, subset, found in core.coordination_sets(grouped, existing):
                owners = set(inst.UniqueId for inst, data in subset)
                notes = {k:v for k,v in proposals.items() if k in owners}
                reserved = [g for g in targets.current if g['owner_uid'] in owners]
                name = core.box_plan_name(placer.settings, mode, values, False, kind)
                built = _plan(doc, level, subset, mode, found, cache, styles, state, selected,
                              notes, reserved, name, kind=kind)
                built_plans.append((kind, built, subset, notes, reserved))
            empty_kind = next(iter(existing)) if len(existing) == 1 else None
            for kind, subset, found in task_sets(grouped, tasks.get(level_uid, {}), empty_kind):
                name = core.box_plan_name(placer.settings, mode, values, True, kind)
                clean_plans[kind] = _plan(doc, level, subset, mode, found, cache, styles, state,
                                          selected, {}, [], name, task=True, kind=kind)
            if sub.Commit() != TransactionStatus.Committed:
                raise ValueError(tr(u'План не сохранён.', u'Plan was not saved.'))
            result.shifted.extend(moved)
            result.conflicts[:] = [row for row in result.conflicts if row[0] not in moved]
            for kind, built, subset, notes, reserved in built_plans:
                clean = clean_plans.get(kind)
                saved_targets[built[0].UniqueId] = reserved
                if not subset or not clean:
                    continue
                result.task_plans.append(clean[0])
                result.pages.append((level,subset,state,notes,built[2],plan_sources,built[0],clean[0]))
                result.plans.append(built[0])
                result.text_labels += built[1]
                for inst, data in subset:
                    if inst.UniqueId in built[2]:
                        result.guidance.append((inst.Id,data['coord_position'],built[2][inst.UniqueId]))
                if selected and built[1]:
                    result.warnings.append((built[0].Id, tr(
                        u'Марка «{}» недоступна или не вывела позицию бокса. Выносок с позицией на плане — {}.',
                        u'Tag “{}” is unavailable or did not display the box mark. Position text leaders on this plan — {}.'
                    ).format(selected, built[1])))
        except Exception as ex:
            if sub.GetStatus() == TransactionStatus.Started:
                sub.RollBack()
            for inst, data in rows:
                if inst.UniqueId in proposals:
                    result.guidance.append((inst.Id,data['coord_position'],proposals[inst.UniqueId][0]))
            result.warnings.append((level.Id, tr(u'Координационный план {} — {}',
                                                 u'Coordination plan {} — {}').format(level.Name, ex)))
        finally:
            sub.Dispose()


def _relocate(doc, inst, data, src, placer, registry, delta, reason, options, sources):
    """Apply a verified move and its review note as one reversible operation."""
    from Autodesk.Revit.DB import ElementTransformUtils
    api = neighbors.api
    if not placer.manual:
        api.prepare_drafts(doc,[inst],placer.settings)
    from lowlife.box_revisions import current_routes
    routes=current_routes(doc,data)
    if not routes or routes!=data.get('route_stamp'):
        raise ValueError(tr(u'Проверьте трассу и повторите расстановку перед переносом.',
                            u'Check routing and repeat placement before moving.'))
    before = api.host_geometry(inst,data,None)
    target = dict(before,center_mm=[a+d for a,d in zip(before['center_mm'],delta)])
    step = SubTransaction(doc)
    step.Start()
    try:
        ElementTransformUtils.MoveElement(doc,inst.Id,boxes._xyz([boxes.ft(x) for x in delta]))
        doc.Regenerate()
        after = api.host_geometry(inst,data,None)
        hits,errors = neighbors.check_sources(inst,data,sources,options)
        if hits or errors or not geometry_equal(target,after):
            raise ValueError(tr(u'Фактическое положение не прошло проверку.',u'Actual position failed verification.'))
        if data.get('box_move'):
            boxes.review_note(inst,data,placer.settings,False)
        updated = dict(data,box_move=dict(after=after,delta_mm=delta,reason=reason))
        boxes.review_note(inst,updated,placer.settings,True)
        if not placer.manual:
            api.draft_writer(doc,src.link,placer.settings,registry)(inst,updated)
        store.write(inst,updated)
        if step.Commit() != TransactionStatus.Committed:
            raise ValueError(tr(u'Перенос отменён.',u'Move rolled back.'))
    finally:
        if step.GetStatus()==TransactionStatus.Started:
            step.RollBack()
        step.Dispose()
