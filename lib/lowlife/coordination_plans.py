# -*- coding: utf-8 -*-
"""Per-level coordination plans shared by manual boxes and VIS drafts."""
try:
    unicode
except NameError:
    unicode = str

from System.Collections.Generic import List
from Autodesk.Revit.DB import (BuiltInCategory, Color, DetailCurve, ElementId, ElementTypeGroup, XYZ, FillPatternElement, FilteredElementCollector,
    IndependentTag, OverrideGraphicSettings, SubTransaction, TextNote, TransactionStatus,
    ViewFamily, ViewFamilyType, ViewPlan)
from lowlife import equipment_tags as tags, equipment_tags_settings
from lowlife import opening_tasks_storage as store, opening_tasks_neighbors as neighbors
from lowlife import opening_tasks_views as views, tray_boxes as boxes, tray_boxes_core as core
from lowlife.ar_task_annotations import TextAnnotation
from lowlife.opening_tasks_core import MoveTargets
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


def _guidance(doc, plan, level, proposals, labels, obstacles):
    """Draw the proposed footprint and direction. Report vertical moves in elevation."""
    from lowlife import detector_access
    frame = tags.ViewFrame(plan)
    notes = {}
    style = OverrideGraphicSettings().SetProjectionLineColor(Color(0,140,80)).SetProjectionLineWeight(4)
    for uid, (reason, box, delta, move_needed, kr) in proposals.items():
        lines = [reason]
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
            if vector.GetLength() > .5:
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


def _plan(doc, level, rows, mode, found, cache, styles, state, selected, proposals, targets):
    plan, saved = found or (None, {})
    if plan is None:
        if not rows:
            return
        typ = next(t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
                   if t.ViewFamily == ViewFamily.FloorPlan)
        plan = ViewPlan.Create(doc, typ.Id, level.Id)
        plan.Name = views.unique_name(doc, source_text(u'LowLife | Координация | {} | {}').format(mode, level.Name))
    previous_labels = List[ElementId]()
    for uid in saved.get('labels', []):
        label = doc.GetElement(uid)
        if isinstance(label, (TextNote, IndependentTag, DetailCurve)) and label.OwnerViewId == plan.Id:
            previous_labels.Add(label.Id)
    if previous_labels.Count:
        doc.Delete(previous_labels)
    for uid in saved.get('members', []):
        previous = doc.GetElement(uid)
        if previous is not None:
            plan.SetElementOverrides(previous.Id, OverrideGraphicSettings())
    instances = [inst for inst, data in rows]
    links = set(data['host_link_uid'] for inst, data in rows)
    views.configure(doc, plan, instances, structures=True, cache=cache, source_ids=links)
    # Keep long review notes local to the penetration on dense working plans.
    plan.Scale = min(plan.Scale, 25 if proposals else 50)
    bounds = [inst.get_BoundingBox(None) for inst in instances]
    bounds = [b for b in bounds if b is not None]
    bottom = min([b.Min.Z-level.ProjectElevation for b in bounds] + [0.0]) - boxes.ft(100)
    cut = max([b.Max.Z-level.ProjectElevation for b in bounds] + [boxes.ft(1200)]) + boxes.ft(50)
    views.set_plan_range(plan, level, cut+boxes.ft(300), cut, bottom)
    for inst in instances:
        plan.SetElementOverrides(inst.Id, styles[state[inst.UniqueId]])
    detail_ids = []
    if proposals:
        category = ElementId(BuiltInCategory.OST_Lines)
        if plan.CanCategoryBeHidden(category):
            plan.SetCategoryHidden(category, False)
    obstacles = []
    advice = _guidance(doc, plan, level, proposals, detail_ids, obstacles) if proposals else {}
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
    store.write(plan, dict(schema=1, role='coord_plan', owner_uid=plan.UniqueId, mode=mode,
                           level_uid=level.UniqueId, labels=labels.labels + detail_ids,
                           members=[inst.UniqueId for inst in instances], targets=targets))
    return plan, labels.fallback, advice


def refresh(doc, placer, sources, options):
    """Check all boxes on affected floors. One failed view never undoes placement."""
    result = placer.result
    selected = placer.settings.get('box_plan_tag')
    mode = source_text(u'Боксы') if placer.manual else source_text(u'ВИС-') + placer.settings.get('opening_recipient', 'KR')
    groups = core.plan_members(placer.managed.values(), result.touched)
    by_source = {s.link.UniqueId if s.link is not None else '':s for s in sources}
    plans, saved_targets = {}, {}
    for plan in FilteredElementCollector(doc).OfClass(ViewPlan):
        if plan.IsTemplate:
            continue
        data = store.read(plan)
        if not (data and data.get('role') == 'coord_plan' and data.get('owner_uid') == plan.UniqueId):
            continue
        if data.get('mode') == mode:
            plans[data['level_uid']] = (plan, data)
        if data.get('targets'):
            saved_targets[plan.UniqueId] = [g for g in data['targets']
                                            if doc.GetElement(g['owner_uid']) is not None]
    solid = next((p.Id for p in FilteredElementCollector(doc).OfClass(FillPatternElement)
                  if p.GetFillPattern().IsSolidFill), None)
    styles = {key: views.box_style(rgb, solid).SetProjectionLineWeight(5).SetCutLineWeight(5)
              for key, rgb in
              [('clear',(30,100,240)), ('conflict',(220,35,35)), ('error',(240,140,40))]}
    cache = {}
    route_sources = None
    for level_uid, rows in sorted(groups.items()):
        level = doc.GetElement(level_uid)
        if level is None:
            continue
        # Rebuild this plan from scratch. Other modes and untouched plans keep
        # their destinations until their own plan transaction succeeds.
        found = plans.get(level_uid)
        previous = found[0].UniqueId if found else None
        targets = MoveTargets(g for uid in sorted(saved_targets) if uid != previous
                              for g in saved_targets[uid])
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
        state, proposals = {}, {}
        geometries, by_host, unreadable = {}, {}, {}
        for inst, data in rows:
            src = plan_sources.get(data['host_link_uid'])
            if src is None or not src.kr or data.get('host_category') == 'roof':
                continue
            key = data['host_link_uid'], data['host_uid']
            try:
                g = neighbors.api.host_geometry(inst,data,None)
                geometries[inst.UniqueId] = g
                by_host.setdefault(key,[]).append(g)
            except Exception as ex:
                unreadable[key] = unicode(ex)
        for inst, data in rows:
            hits, errors = neighbors.check_sources(inst, data, plan_sources, options)
            src = plan_sources.get(data['host_link_uid'])
            if src is None:
                errors.append((inst.Id, tr(u'Связь конструкции не загружена.', u'Host link is unloaded.')))
            key = data['host_link_uid'], data['host_uid']
            rules, reasons, reviews = None, [], []
            if key in unreadable:
                errors.append((inst.Id,unreadable[key]))
            elif inst.UniqueId in geometries:
                try:
                    rules, reasons = neighbors.kr_review(geometries[inst.UniqueId],src,options,level,by_host[key])
                    reviews = rules.review
                except Exception as ex:
                    errors.append((inst.Id, tr(u'Проверка КР — {}',u'Structural check — {}').format(ex)))
            conflict = data.get('opening_warning')
            if conflict:
                result.opening_conflicts += 1
                result.warnings.append((inst.Id, conflict))
                if conflict not in reasons:
                    reasons.insert(0,conflict)
            if data.get('opening_check_error'):
                errors.append((inst.Id, data['opening_check_error']))
            if hits:
                reasons.append(tr(u'Пересечение с конструкцией', u'Structure clash'))
            if reasons or reviews:
                box, delta = None, None
                if reasons and not errors and not (rules and rules.manual):
                    try:
                        if route_sources is None:
                            # VIS may select just a structural link. MEP can be in any loaded model.
                            route_sources = boxes.sources(doc, {})
                        box, delta = neighbors.proposed_move(inst, data, plan_sources, options, level,
                                                             hits, rules, route_sources, reasons, targets)
                    except Exception as ex:
                        errors.append((inst.Id, unicode(ex)))
                if reasons and delta is None:
                    errors.append((inst.Id, tr(u'Не найдено проверенное положение. Проверьте перенос вручную.',
                                               u'No verified target found. Review the move manually.')))
                proposals[inst.UniqueId] = (u'\r'.join(reasons+reviews), box, delta, bool(reasons), rules is not None)
            result.conflicts.extend(hits)
            result.warnings.extend(errors)
            state[inst.UniqueId] = 'conflict' if reasons else 'error' if errors or reviews else 'clear'
        sub = SubTransaction(doc)
        sub.Start()
        try:
            built = _plan(doc, level, rows, mode, found, cache, styles, state, selected,
                          proposals, targets.current)
            if sub.Commit() != TransactionStatus.Committed:
                raise ValueError(tr(u'План не сохранён.', u'Plan was not saved.'))
            if built:
                saved_targets[built[0].UniqueId] = targets.current
                result.plans.append(built[0])
                result.text_labels += built[1]
                for inst, data in rows:
                    if inst.UniqueId in built[2]:
                        result.guidance.append((inst.Id,data['coord_position'],built[2][inst.UniqueId]))
                if selected and built[1]:
                    result.warnings.append((built[0].Id, tr(
                        u'Марка «{}» недоступна или не вывела значение. Выносок с позицией на плане — {}.',
                        u'Tag “{}” is unavailable or has no value. Position text leaders on this plan — {}.'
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
