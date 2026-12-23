# -*- coding: utf-8 -*-
"""Per-level coordination plans shared by manual boxes and VIS drafts."""
try:
    unicode
except NameError:
    unicode = str

from Autodesk.Revit.DB import (ElementTypeGroup, FillPatternElement, FilteredElementCollector,
    IndependentTag, OverrideGraphicSettings, SubTransaction, TextNote, TransactionStatus,
    ViewFamily, ViewFamilyType, ViewPlan)
from lowlife import equipment_tags as tags, equipment_tags_settings
from lowlife import opening_tasks_storage as store, opening_tasks_neighbors as neighbors
from lowlife import opening_tasks_views as views, tray_boxes as boxes, tray_boxes_core as core
from lowlife.ar_task_annotations import TextAnnotation
from lowlife.i18n import source_text, tr


class PositionLabels(TextAnnotation):
    """Keep the normal equipment layout. Only accept tags displaying the actual position."""
    def __init__(self, doc, rows, cache):
        TextAnnotation.__init__(self, {}, doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType))
        self.positions = {inst.UniqueId:data['coord_position'] for inst, data in rows}
        self.cache = cache
        self.labels = []
        self.fallback = 0

    def create(self, doc, view, element, _type_id, point):
        text = self.positions[element.UniqueId]
        category = element.Category
        key = boxes._id_int(element.Symbol.Family.Id)
        if key not in self.cache:
            # Try likely names first, then verify even tags with project-specific names.
            self.cache[key] = sorted(tags.tag_types_for_category(doc, category),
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
                if candidate.TagText.strip() == text and trial.Commit() == TransactionStatus.Committed:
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
            self.cache[key] = []
            note = TextNote.Create(doc, view.Id, point, text, self.type_id)
            self.fallback += 1
        self.labels.append(note.UniqueId)
        return note

    def prepare(self, note, element):
        # Only newly created annotations enter this layout.
        pass

    def head(self, note):
        return note.TagHeadPosition if isinstance(note, IndependentTag) else TextAnnotation.head(self, note)

    def place(self, note, frame, head, depth, placement):
        if isinstance(note, IndependentTag):
            note.TagHeadPosition = frame.xyz(head, depth)
            tags._set_leader(note, list(note.GetTaggedReferences())[0],
                             frame.xyz(placement.end, depth), frame.xyz(placement.elbow, depth))
        else:
            TextAnnotation.place(self, note, frame, head, depth, placement)


def _plan(doc, level, rows, mode, found, cache, styles, state):
    plan, saved = found or (None, {})
    if plan is None:
        if not rows:
            return
        typ = next(t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
                   if t.ViewFamily == ViewFamily.FloorPlan)
        plan = ViewPlan.Create(doc, typ.Id, level.Id)
        plan.Name = views.unique_name(doc, source_text(u'LowLife | Координация | {} | {}').format(mode, level.Name))
    for uid in saved.get('labels', []):
        label = doc.GetElement(uid)
        if isinstance(label, (TextNote, IndependentTag)) and label.OwnerViewId == plan.Id:
            doc.Delete(label.Id)
    for uid in saved.get('members', []):
        previous = doc.GetElement(uid)
        if previous is not None:
            plan.SetElementOverrides(previous.Id, OverrideGraphicSettings())
    instances = [inst for inst, data in rows]
    links = set(data['host_link_uid'] for inst, data in rows)
    views.configure(doc, plan, instances, structures=True, cache=cache, source_ids=links)
    bounds = [inst.get_BoundingBox(None) for inst in instances]
    bounds = [b for b in bounds if b is not None]
    bottom = min([b.Min.Z-level.ProjectElevation for b in bounds] + [0.0]) - boxes.ft(100)
    cut = max([b.Max.Z-level.ProjectElevation for b in bounds] + [boxes.ft(1200)]) + boxes.ft(50)
    views.set_plan_range(plan, level, cut+boxes.ft(300), cut, bottom)
    for inst in instances:
        plan.SetElementOverrides(inst.Id, styles[state[inst.UniqueId]])
    labels = PositionLabels(doc, rows, cache.setdefault('position_types', {}))
    if rows:
        doc.Regenerate()
        entries = [(inst, None, None) for inst in instances]
        stats = tags.run(doc, plan, entries, equipment_tags_settings.load_settings(), annotation=labels)
        if stats['moved'] != len(rows):
            raise ValueError(tr(u'Не все боксы удалось промаркировать на плане {}.',
                                u'Could not label every box on plan {}.').format(plan.Name))
    store.write(plan, dict(schema=1, role='coord_plan', owner_uid=plan.UniqueId, mode=mode,
                           level_uid=level.UniqueId, labels=labels.labels,
                           members=[inst.UniqueId for inst in instances]))
    return plan, labels.fallback


def refresh(doc, placer, sources, options):
    """Check all boxes on affected floors. One failed view never undoes placement."""
    result = placer.result
    mode = source_text(u'Боксы') if placer.manual else source_text(u'ВИС-') + placer.settings.get('opening_recipient', 'KR')
    groups = core.plan_members(placer.managed.values(), result.touched)
    by_source = {s.link.UniqueId if s.link is not None else '':s for s in sources}
    plans = {}
    for plan in FilteredElementCollector(doc).OfClass(ViewPlan):
        if plan.IsTemplate:
            continue
        data = store.read(plan)
        if (data and data.get('role') == 'coord_plan' and data.get('mode') == mode
                and data.get('owner_uid') == plan.UniqueId):
            plans[data['level_uid']] = (plan, data)
    solid = next((p.Id for p in FilteredElementCollector(doc).OfClass(FillPatternElement)
                  if p.GetFillPattern().IsSolidFill), None)
    styles = {key: views.box_style(rgb, solid) for key, rgb in
              [('clear',(30,100,240)), ('conflict',(220,35,35)), ('error',(240,140,40))]}
    cache = {}
    for level_uid, rows in groups.items():
        level = doc.GetElement(level_uid)
        if level is None:
            continue
        selected = dict(by_source)
        for inst, data in rows:
            uid = data['host_link_uid']
            if uid not in selected:
                link = doc.GetElement(uid) if uid else None
                if not uid:
                    selected[uid] = boxes._Source(doc)
                elif link is not None and link.GetLinkDocument() is not None:
                    selected[uid] = boxes._Source(link.GetLinkDocument(), link)
        state = {}
        for inst, data in rows:
            hits, errors = neighbors.check_sources(inst, data, selected, options)
            if data['host_link_uid'] not in selected:
                errors.append((inst.Id, tr(u'Связь конструкции не загружена.', u'Host link is unloaded.')))
            result.conflicts.extend(hits)
            result.warnings.extend(errors)
            state[inst.UniqueId] = 'conflict' if hits else 'error' if errors else 'clear'
        sub = SubTransaction(doc)
        sub.Start()
        try:
            built = _plan(doc, level, rows, mode, plans.get(level_uid), cache, styles, state)
            if sub.Commit() != TransactionStatus.Committed:
                raise ValueError(tr(u'План не сохранён.', u'Plan was not saved.'))
            if built:
                result.plans.append(built[0])
                result.text_labels += built[1]
        except Exception as ex:
            if sub.GetStatus() == TransactionStatus.Started:
                sub.RollBack()
            result.warnings.append((level.Id, tr(u'Координационный план {} — {}',
                                                 u'Coordination plan {} — {}').format(level.Name, ex)))
        finally:
            sub.Dispose()
