# -*- coding: utf-8 -*-
from lowlife.i18n import tr
from lowlife.scs_circuits import FT_TO_M
from lowlife.service_circuit_calculator import route_text


def output_values(row):
    if row["status"] != "ok":
        return {}
    values = vars(row.get("adjusted") or row["parts"]).copy()
    values.update(number=row["circuit"].number, route=route_text(row))
    return values


def mark_text(result):
    c = result["circuit"]
    if result["status"] == "ok":
        p = result.get("adjusted") or result["parts"]
        return tr(u"{} | {} м\rЛоток {} · труба {} · открыто {} · короб {} · прочее {}",
                  u"{} | {} m\rTray {} · pipe {} · exposed {} · trunking {} · other {}").format(
                      u"{}{}".format(c.number or c.circuit_id,
                                     tr(u" (внутри шкафа, оценка)", u" (inside cabinet, estimate)")
                                     if result.get("inside_panel") else
                                     tr(u" (общий подвод, оценка)", u" (shared drop, estimate)")
                                     if result.get("shared_drop") else
                                     tr(u" (стык, оценка)", u" (estimated junction)")
                                     if result.get("junction") else
                                     tr(u" (проверить переход)", u" (check transition)")
                                     if result.get("transition") else
                                     tr(u" (проверить шахту)", u" (check shaft)")
                                     if result.get("clearance") else u""),
                      *[u"{:.2f}".format(n*FT_TO_M) for n in
                        (p.total, p.tray, p.pipe, p.pipe_open, p.box, p.unknown)])
    if result["status"] == "reserve":
        return tr(u"{} | РЕЗЕРВ", u"{} | SPARE").format(c.circuit_id)
    if result["status"] == "no_path":
        return tr(u"{} | ПУТЬ НЕ НАЙДЕН", u"{} | NO PATH").format(c.circuit_id)
    return tr(u"{} | НЕТ ПОДКЛЮЧЕНИЯ", u"{} | NOT CONNECTED").format(c.circuit_id)


def mark_key(system_kind, circuit_id, view_id):
    return u"ServiceCircuit:{}:{}:{}".format(system_kind, circuit_id, view_id)


def write_parameters(doc, rows, settings, check_only=False):
    from Autodesk.Revit.DB import ElementId, StorageType, SpecTypeId
    from lowlife.service_circuit_settings import OUTPUTS, PARAMS
    fields = [(key, settings.get(PARAMS[key], "").strip()) for key, _ in OUTPUTS]
    fields = [(key, name) for key, name in fields if name]
    if (not fields or len(set(name for _, name in fields)) != len(fields)
            or any(name == (settings.get("scs_waypoints_param") or "").strip() for _, name in fields)):
        raise ValueError(tr(u"Задайте разные параметры записи через Shift+клик.",
                            u"Set distinct output parameters using Shift+click."))
    pending = []
    issues = {}
    for row in rows:
        values = None if check_only else output_values(row)
        if not check_only and not values:
            continue
        circuit = doc.GetElement(ElementId(row["circuit"].circuit_id))
        for key, name in fields:
            matches = list(circuit.GetParameters(name))
            p = matches[0] if len(matches) == 1 else None
            if (not p or p.IsReadOnly or
                    (key in ("number", "route") and p.StorageType != StorageType.String) or
                    (key not in ("number", "route") and
                     (p.StorageType != StorageType.Double or p.Definition.GetDataType() not in (SpecTypeId.Length, SpecTypeId.Number, SpecTypeId.Currency)))):
                if check_only:
                    issues.setdefault(name, []).append(row["circuit"].circuit_id)
                    continue
                raise ValueError(tr(u"Цепь {} — проверьте тип и доступность параметра {}",
                                    u"Circuit {} — check type and writability of {}").format(circuit.Id, name))
            if check_only:
                continue
            value = values[key]
            if key not in ("number", "route") and p.Definition.GetDataType() != SpecTypeId.Length:
                value *= FT_TO_M * (1000.0 if settings.get("units") == "mm" else 1.0)
            if value == "":
                raise ValueError(tr(u"Нет данных для {}", u"No data for {}").format(name))
            pending.append((p, value))
    if check_only:
        return issues
    for p, value in pending:
        if not p.Set(value):
            raise ValueError(tr(u"Не записан параметр {}", u"Failed to write {}").format(p.Definition.Name))
    return len(pending)


def update_notes(doc, view, rows):
    from System import Guid
    from Autodesk.Revit import DB
    from lowlife import ar_task_annotations as notes, tag_layout
    from lowlife.equipment_tags import ViewFrame
    from lowlife.element_ids import id_value
    if not isinstance(view, DB.ViewPlan) or view.IsTemplate:
        raise ValueError(tr(u"Для маркировки откройте план.", u"Open a plan for annotations."))
    schema_id = Guid("27b8fb01-7895-474d-8a5e-b96cda1a7ecb")
    existing = notes.owned_notes(doc, view, schema_id)
    visible = set(id_value(i) for i in DB.FilteredElementCollector(doc, view.Id)
                  .OfClass(DB.FamilyInstance).ToElementIds())
    frame = ViewFrame(view)
    type_id = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)
    adapter = notes.TextAnnotation({}, type_id)
    work = []
    for row in rows:
        c = row["circuit"]
        anchor = next((i for i in c.device_ids + [c.source_id] if i in visible), None)
        if anchor is None:
            continue
        el = doc.GetElement(DB.ElementId(anchor))
        rect = frame.rect(el.get_BoundingBox(view))
        if not rect:
            continue
        uid = doc.GetElement(DB.ElementId(c.circuit_id)).UniqueId
        matches = existing.get(uid, [])
        if len(matches) > 1:
            raise ValueError(tr(u"Дубли марок цепи {}", u"Duplicate notes for circuit {}").format(c.circuit_id))
        text = mark_text(row)
        if matches:
            note = matches[0]
            note.Text = text
            note.RemoveLeaders()
        else:
            point = frame.xyz(tag_layout.rect_center(rect), 0.0)
            note = DB.TextNote.Create(doc, view.Id, point, text, type_id)
            notes.identify_note(note, notes.schema(schema_id, "LowLifeCircuitNoteV1"), uid)
        work.append((note, rect))
    if not work:
        return 0
    doc.Regenerate()
    items, heads = [], {}
    for note, rect in work:
        box = frame.rect(note.get_BoundingBox(view))
        if not box:
            raise ValueError(tr(u"На виде скрыты текстовые примечания.", u"Text notes are hidden in this view."))
        key = id_value(note.Id)
        items.append(tag_layout.TagItem(key, tag_layout.rect_center(rect), rect,
                                        (tag_layout.rect_w(box), tag_layout.rect_h(box))))
        u, v = frame.uv(note.Coord)
        x, y = tag_layout.rect_center(box)
        heads[key] = (note, u-x, v-y)
    unit = view.Scale / 304.8
    for placement in tag_layout.layout(items, offset=5*unit, gap=unit, shelf=3*unit, cluster_dist=6*unit):
        note, du, dv = heads[placement.key]
        u, v = tag_layout.rect_center(placement.tag_rect)
        adapter.place(note, frame, (u+du, v+dv), frame.depth(note.Coord), placement)
    return len(work)
