# -*- coding: utf-8 -*-
"""Provision LL resources in a transaction owned by starter_library.install."""
from Autodesk.Revit import DB
from lowlife import starter_catalog as catalog, wire_catalog as wires, fop_catalog as fc
from lowlife import cable_tray_settings as trays
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.scs import safe_element_name

# Descriptive placeholders only, never infer ratings or manufacturer data.
CABLES = {
    'SCS': u'LL · UTP', 'SKUD': u'LL · СКУД', 'SOT': u'LL · IP',
    'SPS': u'LL · СПС', 'SOUE': u'LL · СОУЭ', 'SPA': u'LL · СПА',
    'SS1': u'LL · ВОЛС', 'CALL': u'LL · Вызов', 'SEC': u'LL · ОС',
}
KEY_NAME = u'LL · Справочник кабелей'
SCHEDULES = (
    (fc.EQUIPMENT, u'LL · Панели'),
    (fc.DATA, u'LL · Устройства данных'),
    (fc.COMM, u'LL · Устройства связи'),
    (fc.SECURITY, u'LL · Охранные устройства и камеры'),
    (fc.FIRE_DEVICES, u'LL · Пожарная автоматика и оповещение'),
    (fc.CIRCUITS, u'LL · Кабельный журнал'),
    ('OST_CableTray', u'LL · Кабельные лотки'),
    (fc.GENERIC, u'LL · Узлы и трассы'),
)
PLAN = u'LL · План систем'
DRAFT = u'LL · Схемы'
DIAGRAM = u'LL · Узлы и обозначения'


def cable_rows(doc, saved, field):
    """Reuse only our own catalogue. Do not edit any unrelated key schedule."""
    from lowlife.room_explication_key import create
    schedules = wires.list_key_schedules(doc)
    matches = [k for k in schedules if k.is_circuit and k.key_param_name == wires.DEFAULT_KEY_PARAM_NAME]
    if matches:
        ks = matches[0]
        if len(matches) != 1 or ks.schedule.UniqueId != saved.get('cable_schedule'):
            raise ValueError(tr(u'В проекте уже есть свой справочник «Проводник». Используйте выборочную загрузку.',
                                u'This project already has a conductor key schedule. Use selective loading.'))
    else:
        schedule = create(doc, KEY_NAME, DB.BuiltInCategory.OST_ElectricalCircuit,
                          wires.DEFAULT_KEY_PARAM_NAME)
        definition = schedule.Definition
        sf = next((f for f in definition.GetSchedulableFields() if f.GetName(doc) == field), None)
        if sf is None:
            raise ValueError(field)
        definition.AddField(sf)
        doc.Regenerate()
        ks = wires.refresh(doc, wires.KeySchedule(schedule, []))
        saved['cable_schedule'] = schedule.UniqueId
    existing = {wires.key_name(r): r for r in ks.rows}
    known = saved.get('cables', {})
    entries = [(None, {wires.KEY_COLUMN: name, field: name.split(u' · ')[-1]})
               for key, name in sorted(CABLES.items()) if name not in existing and
               not any(r.UniqueId == known.get(key) for r in ks.rows)]
    if entries:
        stats = wires.apply_entries(doc, ks, entries)
        if stats['errors']:
            raise ValueError(u'\n'.join(stats['errors']))
        doc.Regenerate()
        wires.refresh(doc, ks)
    ids = {wires.key_name(r): r.UniqueId for r in ks.rows}
    saved['cables'] = {key: ids.get(name) or known.get(key) for key, name in CABLES.items()}
    if not all(saved['cables'].values()):
        raise ValueError(KEY_NAME)


def tray_types(doc):
    from lowlife.cable_tray import find_cable_tray_types
    types = list(DB.FilteredElementCollector(doc).OfClass(DB.Electrical.CableTrayType))
    stock = [t for t in types if not t.IsWithFitting] or types
    if not stock:
        raise ValueError(tr(u'В проекте нет системного типа лотка.', u'No system cable tray type in this project.'))
    def ladder(t):
        label = safe_element_name(t).lower()
        return any(word in label for word in (u'ступен', u'лестнич', 'ladder'))
    base_tray = next((t for t in stock if safe_element_name(t) != catalog.ENCLOSURE), stock[0])
    enclosure = next((t for t in types if safe_element_name(t) == catalog.ENCLOSURE), None)
    if enclosure is None:
        enclosure = base_tray.Duplicate(catalog.ENCLOSURE)
    for panel, _, _ in trays.PANELS:
        base = next((t for t in stock if ladder(t) == (panel == 'TrayLadder')), stock[0])
        for button, _ in trays.SYSTEMS:
            name = trays.default_tray_type(panel, button)
            matches = find_cable_tray_types(doc, name)
            if not matches:
                base.Duplicate(u'LL_' + name)
            elif len(matches) > 1:
                raise ValueError(tr(u'Неоднозначный тип лотка {}.', u'Ambiguous cable tray type {}.').format(name))


    return enclosure.UniqueId, base_tray.UniqueId


def schedules(doc, rows):
    from lowlife import loi_check as loi
    existing = loi._schedules_by_name(doc)
    for category, name in SCHEDULES:
        if name in existing:
            continue
        cat = DB.Category.GetCategory(doc, getattr(DB.BuiltInCategory, category))
        view = loi._get_or_create_schedule(doc, cat, name=name, preserve=True)
        d = view.Definition
        by_id, by_name = loi._schedulable_index(doc, d)
        fields = [loi._first_by_bips(by_id, keys) for keys in
                  (loi._FAMILY_BIPS, loi._TYPE_BIPS, ('ALL_MODEL_MARK',),
                   ('RBS_ELEC_CIRCUIT_PANEL_PARAM',), ('RBS_ELEC_CIRCUIT_NUMBER',),
                   ('RBS_ELEC_CIRCUIT_NAME',), ('RBS_CALCULATED_SIZE',), ('CURVE_ELEM_LENGTH',))]
        fields.extend(by_name.get(loi.core.norm_name(label)) for label in
                      [wires.DEFAULT_KEY_PARAM_NAME] + [r.Name for r in rows if category in r.categories])
        seen = set()
        for field in fields:
            if field is not None and id_value(field.ParameterId) not in seen:
                seen.add(id_value(field.ParameterId))
                d.AddField(field)
        if not seen:
            raise ValueError(name)


def views(doc, saved):
    from lowlife.dwg_transfer import create_drafting_view
    all_views = list(DB.FilteredElementCollector(doc).OfClass(DB.View))
    plans = [v for v in all_views if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate]
    drafting = next((v for v in all_views if v.Name == DIAGRAM and not v.IsTemplate
                     and v.ViewType == DB.ViewType.DraftingView), None)
    if not drafting:
        drafting = create_drafting_view(doc, DIAGRAM, 1)
    if not saved.get('group') or doc.GetElement(saved['group']) is None:
        from System.Collections.Generic import List
        from lowlife.tray_section import mm_to_feet
        members = List[DB.ElementId]()
        for index, code in enumerate(('reader', 'lock', 'exit', 'door')):
            symbol = doc.GetElement(saved['symbols']['s_' + code])
            if not symbol.IsActive:
                symbol.Activate()
            point = DB.XYZ(mm_to_feet(25 * index), 0, 0)
            members.Add(doc.Create.NewFamilyInstance(point, symbol, drafting).Id)
        doc.Regenerate()
        group = doc.Create.NewGroup(members).GroupType
        group.Name = u'LL · Точка прохода'
        saved['group'] = group.UniqueId
    for name, view, key in ((PLAN, plans[0], 'plan_template'), (DRAFT, drafting, 'draft_template')):
        template = next((v for v in all_views if v.IsTemplate and v.Name == name), None)
        if not template:
            template = view.CreateViewTemplate()
            template.Name = name
        if template.ViewType != view.ViewType:
            raise ValueError(name)
        saved[key] = template.UniqueId


def symbol_lists(doc, saved):
    """Only seed an empty UGO registry. Leave edited lists and labels untouched."""
    from lowlife import ugo_core, ugo_revit
    data = ugo_revit.load(doc)
    if data['groups'] or data['rows']:
        return
    text_type = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)
    data['text_uid'] = doc.GetElement(text_type).UniqueId
    index = {r['uid']:r for r in ugo_revit.catalog(doc, data)}
    drafting = not any(v.CanViewBeDuplicated(DB.ViewDuplicateOption.Duplicate)
                       for v in ugo_revit.legends(doc))
    for system, label in catalog.GROUPS:
        if system not in catalog.SOURCES:
            continue
        group = dict(id='LL_' + system, name=label, systems=label, items=[], drafting=drafting)
        data['groups'].append(group)
        rows = []
        for model in catalog.MODELS:
            if model.group == system and model.system:
                uid = saved['symbols']['s_' + model.code]
                row = dict(index[uid], label=model.title, systems=label, groups=u'')
                data['rows'][uid] = row
                rows.append(row)
        ugo_revit.build(doc, data, group, rows)
    ugo_core.validate(list(data['rows'].values()), data['groups'])
    ugo_revit.save(doc, data)


def provision(doc, saved, rows):
    from lowlife.family_catalog import find_family_by_name
    saved['tags'] = {}
    for category, name in catalog.TAGS:
        family = find_family_by_name(doc, name)
        if not family or id_value(family.FamilyCategory.Id) != int(getattr(DB.BuiltInCategory, category)):
            raise ValueError(name)
        saved['tags'][category] = doc.GetElement(next(iter(family.GetFamilySymbolIds()))).UniqueId
    saved["enclosure"], saved["inner_tray"] = tray_types(doc)
    cable_rows(doc, saved, next(r.Name for r in rows if r.key == 'circuit_name_type_param'))
    schedules(doc, rows)
    views(doc, saved)
    symbol_lists(doc, saved)
    saved['complete'] = True
