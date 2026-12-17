# -*- coding: utf-8 -*-
"""Create SCS drafting views from portable rack layouts."""
from System.Collections.Generic import List
from Autodesk.Revit import DB
from lowlife import dwg_transfer, equipment_tags, slab_marks
from lowlife.circuit_builtins import circuit_panel_name
from lowlife.element_ids import id_value
from lowlife.family_section import mm_to_ft
from lowlife.tray_section import feet_to_mm
from lowlife.i18n import tr
from lowlife.params import get_string_param, set_string_param, get_double_param, set_element_id_param
from lowlife.scs import safe_element_name
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.settings_core import JsonStore
from lowlife.scs_rack_core import block_count, selected_ports, check_config, layout

STORE = JsonStore('LowLifeRack_settings.json', share=False)
MARK = DB.BuiltInParameter.ALL_MODEL_MARK


def panel_ports(doc, cfg):
    """Count Data circuits once, including separate circuits of double outlets."""
    panels = {}
    circuits = DB.FilteredElementCollector(doc).OfClass(DB.Electrical.ElectricalSystem)
    for circuit in circuits:
        if circuit.SystemType != DB.Electrical.ElectricalSystemType.Data:
            continue
        panel = circuit.BaseEquipment
        if not panel:
            continue
        families = [e.Symbol.FamilyName for e in circuit.Elements
                    if isinstance(e, DB.FamilyInstance)
                    and e.Symbol.FamilyName in cfg['port_families']]
        if families:
            key = (circuit_panel_name(circuit), id_value(panel.Id))
            row = panels.setdefault(key, [0, 0])
            spare = all(f == cfg['reserve_family'] for f in families)
            row[1 if spare else 0] += 1
    return panels


def catalog(doc, cfg):
    """Match loaded family/type pairs, including types without placed instances."""
    symbols = list_symbols_by_categories(doc, [DB.BuiltInCategory.OST_DetailComponents,
                                               DB.BuiltInCategory.OST_DetailComponentTags])
    lookup = {(s.FamilyName, safe_element_name(s)): s for s in symbols}
    types = {k: lookup.get(tuple(pair)) for k, pair in cfg['catalog'].items()}
    fields = cfg['fields']
    cabinets = []
    for symbol in symbols:
        if (symbol.Category.Id != DB.ElementId(DB.BuiltInCategory.OST_DetailComponents)
                or symbol.FamilyName != cfg['rack_family']):
            continue
        units = symbol.LookupParameter(fields['units'])
        dims = [get_double_param(symbol, [fields[k]]) for k in ('width', 'height', 'depth')]
        if units and units.AsInteger() > 0 and all(dims):
            width, height, depth = [round(feet_to_mm(x), 2) for x in dims]
            cabinets.append((int(units.AsInteger()), width, height, depth, symbol))
    return types, cabinets


def plan(cfg, types, cabinet, profile, ports):
    units, width, height, depth, symbol = cabinet
    rows, free = layout(cfg, profile, units, ports)
    roles = set(row[0] for row in rows)
    roles.add('tag')
    if 'din' in roles:
        roles.add('outlet')
    if 'access' in roles or 'dist' in roles:
        roles.add('sfp')
    if roles.intersection(('server1', 'server2', 'nvr')):
        roles.add('address_tag')
    if profile.get('vertical') and width >= 800 and units == 42:
        roles.add('vertical')
    for role in sorted(roles - {'reserve'}):
        item = types.get(role)
        if item is None:
            raise ValueError(tr(u"Не загружен тип {}", u"Missing type {}").format(
                u" / ".join(cfg['catalog'][role])))
        required = get_double_param(item, [cfg['fields']['depth']])
        if required and feet_to_mm(required) > depth + 0.1:
            raise ValueError(tr(u"Глубина {} мм, требуется {} мм ({})",
                                u"Depth {} mm, need {} mm ({})").format(
                                    int(depth), int(round(feet_to_mm(required))), item.FamilyName))
    if width < 485 or height < units * 44.45:
        raise ValueError(tr(u"Проверьте размеры шкафа.", u"Check cabinet dimensions."))
    return rows, free, roles


def build(doc, cfg, profile, name, ports, cabinet, types):
    """Caller owns the transaction. All coordinates here are millimetres."""
    rows, free, roles = plan(cfg, types, cabinet, profile, ports)
    fields = cfg['fields']
    units, width, height, depth, rack = cabinet
    name = name.strip()
    racks = DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance).OfCategory(
        DB.BuiltInCategory.OST_DetailComponents)
    if not name or any(e.Symbol.FamilyName == cfg['rack_family'] and
                       (get_string_param(e, fields['rack']) or '').strip().lower() == name.lower()
                       for e in racks):
        raise ValueError(tr(u"Укажите уникальную марку шкафа.", u"Enter a unique rack mark."))
    view = dwg_transfer.create_drafting_view(doc, u'СКС - ' + name, 10)
    pitch = 44.45
    base = (height - units * pitch) / 2.0
    front = (width - 445) / 2.0
    rear = width + 100
    positions = {key: u"{}.{}".format(profile['prefix'], i + 1)
                 for i, key in enumerate(profile['positions'])}
    children = []
    tags = []
    counters = {}

    def point(x, y):
        return DB.XYZ(mm_to_ft(x), mm_to_ft(y), 0.0)

    def put(e, field, value):
        if not set_string_param(e, fields[field], value):
            raise ValueError(tr(u"Не удалось записать {}", u"Cannot set {}").format(fields[field]))

    def region(key, x, y, w, h, position, description):
        style = slab_marks.region_type(doc, cfg[key])
        if not style or safe_element_name(style) != cfg[key]:
            raise ValueError(tr(u"Не найден тип заливки {}", u"Missing fill type {}").format(cfg[key]))
        polygon = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        loops = List[DB.CurveLoop](slab_marks._curve_loops([polygon], 0.0))
        area = DB.FilledRegion.Create(doc, style.Id, view.Id, loops)
        for field in ('rack', 'owner', 'group'):
            put(area, field, name)
        put(area, 'position', position)
        put(area, 'description', description)
        return area

    def place(role, x, y, group=None, position=None):
        symbol = rack if role == 'rack' else types[role]
        if not symbol.IsActive:
            symbol.Activate()
        e = doc.Create.NewFamilyInstance(point(x, y), symbol, view)
        counters[role] = counters.get(role, 0) + 1
        number = counters[role]
        put(e, 'rack', name)
        put(e, 'position', positions[position or role])
        put(e, 'owner', name + '-UPS-1' if role == 'battery' else name)
        put(e, 'group', group or name)
        suffix = {'ups': 'UPS', 'ups_big': 'UPS', 'access': 'SWA', 'dist': 'SWC'}.get(role)
        if suffix:
            mark = u"{}-{}-{}".format(name, suffix, number)
            if not e.get_Parameter(MARK).Set(mark):
                raise ValueError(mark)
            if role == 'dist':
                put(e, 'distribution', name + '-SWD-' + str(number))
            if suffix == 'UPS' and e.LookupParameter(fields['address']):
                put(e, 'address', mark)
        if role in ('fan', 'access', 'dist', 'nvr', 'server1', 'server2') and roles.intersection(('ups', 'ups_big')):
            if e.LookupParameter(fields['power']):
                put(e, 'power', name + '-UPS-1')
        options = profile.get('rack_options', {}) if role == 'rack' else cfg['nested'].get(role, {})
        for key, choice in options.items():
            if role == 'dist' and number > 1 and choice == 'dac':
                choice = 'empty'
            target = types.get(choice)
            if target is None:
                # Non-shared nested choices exist only in the parent family.
                param = e.LookupParameter(key)
                if param:
                    candidates = symbol.Family.GetFamilyTypeParameterValues(param.Id)
                    target = next((doc.GetElement(i) for i in candidates if
                                   [doc.GetElement(i).FamilyName, safe_element_name(doc.GetElement(i))]
                                   == cfg['catalog'][choice]), None)
            if not target or not set_element_id_param(e, key, target.Id):
                raise ValueError(u"{} / {}".format(key, choice))
        if options:
            children.append(e)
        return e

    frame = place('rack', 0, 0)
    for field, value in [('rear', 1), ('side', 0), ('bottom', 0), ('gap', mm_to_ft(100))]:
        p = frame.LookupParameter(fields[field])
        if not p or not p.Set(value):
            raise ValueError(fields[field])
    tags.append((frame, -132, height - 35, True))
    if cfg.get('header_type'):
        header = region('header_type', 0, height - base, width, base, profile['prefix'],
                        u"Шкаф {} в составе:".format(name))
        put(header, 'unit', u'компл.')
        put(header, 'grouping', u'Оборудование')
    for role, slot, back, size in rows:
        x = front + (rear if back else 0)
        y = base + slot * pitch
        if role == 'earth':
            y += 12.1
        if role == 'reserve':
            e = region('reserve_type', x - 20, y, 485, size * pitch,
                       positions[role], profile['reserve_label'])
        else:
            e = place(role, x, y)
        cy = y + size * pitch / 2.0
        tags.append((e, rear + width + 132 if back else -132, cy, True))
        if role == 'din':
            tags.append((place('outlet', x + 98, y + 1.5 * pitch), rear + width + 132, cy - 44, True))
        if role in ('server1', 'server2', 'nvr'):
            label = (u'NVR ' + str(counters[role]) if role == 'nvr'
                     else u'Сервер ' + role[-1])
            put(e, 'address', label)
            tags.append((e, x + 222.5, cy, False))
        if role in ('access', 'dist'):
            mark = e.get_Parameter(MARK).AsString()
            for n in range(4 if role == 'dist' else 2):
                module = place('sfp', x + 378 + 15 * (n % 2), cy - 12 * (n // 2),
                               mark, 'sfp')
                if n == 0:
                    tags.append((module, width - 58 if width >= 800 else width + 25, cy, True))
    if 'vertical' in roles:
        right = place('vertical', front + 465, base)
        left = place('vertical', front - 20, base)
        plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisX, left.Location.Point)
        DB.ElementTransformUtils.MirrorElements(doc, List[DB.ElementId]([left.Id]), plane, False)
        tags.append((right, width + 25, base + 3 * pitch, True))
    doc.Regenerate()
    nested = {id_value(s.Id): positions[k] for k, s in types.items() if s and k in positions}
    for parent in children:
        for child_id in parent.GetSubComponentIds():
            child = doc.GetElement(child_id)
            value = nested.get(id_value(child.GetTypeId()))
            if value:
                put(child, 'position', value)
    for e, x, y, leader in tags:
        sym = types['tag' if leader else 'address_tag']
        tag = equipment_tags._create_tag(doc, view, e, sym.Id, point(x, y))
        if leader:
            tag.HasLeader = True
            tag.TagHeadPosition = point(x, y)
    note = dwg_transfer.find_text_type(doc, cfg.get('text_type')) or dwg_transfer.default_text_type(doc)
    options = DB.TextNoteOptions(note.Id)
    options.HorizontalAlignment = DB.HorizontalTextAlignment.Center
    for offset, caption in [(0, u'Вид спереди'), (rear, u'Вид сзади')]:
        DB.TextNote.Create(doc, view.Id, point(offset + width / 2.0, height + 82),
                           u"Шкаф {} ({})".format(name, caption), options)
    doc.Regenerate()
    return view


def manage_profiles(forms, cfg):
    """Keep layouts local to the user, never tied to a document or ElementId."""
    from lowlife.select_list import SelectFromList
    from lowlife.settings_transfer import _export
    load = tr(u"Загрузить JSON", u"Load JSON")
    save = tr(u"Экспортировать JSON", u"Export JSON")
    clone = tr(u"Сохранить новую компоновку на основе существующей", u"Save a layout variant")
    title = tr(u"Компоновки шкафов", u"Rack layouts")
    action = SelectFromList.show([clone, save, load], title=title) if cfg.get('version') == 2 else load
    if action == save:
        _export(STORE.read, title)
    elif action == load:
        path = forms.pick_file(file_ext='json', title=tr(
            u"Выберите JSON компоновки шкафа", u"Choose rack layout JSON"))
        if path:
            data = check_config(JsonStore(path, share=False).read(strict=True))
            if STORE.write(data):
                forms.alert(tr(u"Настройки сохранены в {}", u"Settings saved to {}").format(STORE.path()))
    elif action == clone:
        profiles = {p['name']: p for p in check_config(cfg)['profiles']}
        source = SelectFromList.show(sorted(profiles), title=title)
        if not source:
            return
        name = forms.ask_for_string(prompt=tr(u"Новое имя компоновки", u"New layout name"))
        if not name or not name.strip():
            return
        variant = dict(profiles[source], name=name.strip())
        prefix = forms.ask_for_string(default=variant['prefix'], prompt=tr(
            u"Префикс позиций оборудования", u"Item number prefix"))
        if not prefix or not prefix.strip():
            return
        variant['prefix'] = prefix.strip()
        for key, title in [('top', tr(u"Сверху вниз", u"Top down")),
                           ('block', tr(u"Повторяемый блок", u"Repeating block")),
                           ('bottom', tr(u"Снизу вверх", u"Bottom up")),
                           ('rear', tr(u"Сзади снизу вверх", u"Rear bottom up"))]:
            sequence = u', '.join(role or '-' for role in variant[key])
            prompt = tr(u"{} · через запятую, дефис = 1U зазор, 0 = пусто",
                        u"{} · comma-separated, dash = 1U gap, 0 = empty").format(title)
            raw = forms.ask_for_string(default=sequence or '0', prompt=prompt)
            if not raw:
                return
            variant[key] = [] if raw.strip() == '0' else [
                None if part.strip() == '-' else part.strip() for part in raw.split(',')]
        cfg['profiles'].append(variant)
        if STORE.write(check_config(cfg)):
            forms.alert(tr(u"Сохранена компоновка {}", u"Layout saved: {}").format(variant['name']))


def run(uidoc, forms, configure=False):
    from lowlife.select_list import SelectFromList
    doc = uidoc.Document
    cfg = STORE.read(strict=not configure)
    if not cfg or configure or cfg.get('version') != 2:
        manage_profiles(forms, cfg)
        return
    check_config(cfg)
    types, cabinets = catalog(doc, cfg)
    if not cabinets:
        raise ValueError(tr(
            u"Для фасада нужны типы семейства «{}» из категории «Элементы узлов». "
            u"Проверьте загрузку семейства, размеры и количество юнитов в типе.",
            u"The elevation requires detail component types from ‘{}'. "
            u"Check the loaded family, dimensions and rack unit count.").format(cfg['rack_family']))
    selection = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    active, reserve, skipped = selected_ports(
        [e.Symbol.FamilyName if isinstance(e, DB.FamilyInstance) else None for e in selection], cfg)
    manual = tr(u"Ввести число портов", u"Enter port count")
    circuits = tr(u"Посчитать порты по цепям модели", u"Count ports from model circuits")
    choices = [manual, circuits]
    data = {}
    if active + reserve:
        label = tr(u"Выделение — {} портов, пропущено элементов {}",
                   u"Selection — {} ports, {} items skipped").format(active + reserve, skipped)
        choices.insert(0, label)
        data[label] = ('', active, reserve)
    choice = SelectFromList.show(choices, title=tr(
        u"Как определить число портов?", u"How should ports be counted?"), width=650)
    if choice == circuits:
        panels = []
        for (name, eid), (used, spare) in sorted(panel_ports(doc, cfg).items()):
            label = tr(u"{} [ID {}] — {} портов, из них резерв {}",
                       u"{} [ID {}] — {} ports including {} spare").format(name, eid, used + spare, spare)
            panels.append(label)
            data[label] = (name, used, spare)
        if not panels:
            forms.alert(tr(u"В модели нет подходящих цепей СКС.", u"No matching SCS circuits found."))
            return
        choice = SelectFromList.show(panels, width=710, title=tr(
            u"Оборудование модели для подсчёта портов · тип фасада выбирается далее",
            u"Model equipment for port count · choose the elevation type later"))
    if not choice:
        return
    if choice == manual:
        raw = forms.ask_for_string(default='48', prompt=tr(u"Число портов", u"Port count"))
        if not raw:
            return
        if not raw.strip().isdigit():
            raise ValueError(tr(u"Введите целое число портов.", u"Enter a whole number of ports."))
        name, ports = '', int(raw)
    else:
        name, used, spare = data[choice]
        ports = used + spare
        if spare and used:
            both = tr(u"С резервом — {}", u"With spares — {}").format(ports)
            only = tr(u"Без резерва — {}", u"Without spares — {}").format(used)
            mode = SelectFromList.show([both, only], title=tr(u"Учёт резерва", u"Spare ports"))
            if not mode:
                return
            ports = used if mode == only else ports
    # Compare each loaded type against this port count.
    profiles = {p['name']: p for p in cfg['profiles']}
    while True:
        key = SelectFromList.show(sorted(profiles), width=520, title=tr(
            u"Компоновка шкафа", u"Rack layout"))
        if not key:
            return
        profile = profiles[key]
        options = {}
        labels = []
        for cab in sorted(cabinets, key=lambda c: c[0]):
            units, width, height, depth, symbol = cab
            try:
                rows, free, roles = plan(cfg, types, cab, profile, ports)
                status = tr(u"свободно {}U спереди", u"{}U free at front").format(free)
            except ValueError as ex:
                status = u"× {}".format(ex)
            label = u"{}U  |  {} × {} × {}  |  {}  |  {}".format(
                units, int(width), int(depth), int(height), status, safe_element_name(symbol))
            labels.append(label)
            options[label] = cab
        back = tr(u"← Изменить компоновку", u"← Change layout")
        selected = SelectFromList.show(labels + [back], width=1040, title=tr(
            u"Фасад · Элементы узлов · {} · Ш × Г × В, мм",
            u"Elevation · Detail items · {} · W × D × H, mm").format(cfg['rack_family']))
        if not selected:
            return
        if selected == back:
            continue
        cabinet = options[selected]
        try:
            rows, free, roles = plan(cfg, types, cabinet, profile, ports)
            break
        except ValueError as ex:
            forms.alert(u"{}".format(ex))
    size = profile['ports']
    count = block_count(ports, size, cabinet[0])
    name = forms.ask_for_string(default=name, prompt=tr(
        u"Марка шкафа для нового фасада", u"Rack mark for the new elevation"))
    if not name or not name.strip():
        return
    name = name.strip()
    prompt = tr(u"Создать чертёжный вид для {}?\n{}\n{} · {}U\nПорты {} из {}. Блоков {}. "
                u"Свободно спереди {}U.\nПроверьте позиции и питание перед выпуском.",
                u"Create a drafting view for {}?\n{}\n{} · {}U\n{} of {} ports. {} blocks. "
                u"{}U free at front.\nReview positions and power before issue.")
    detail = u"{}\n{}\n{}".format(choice, cabinet[4].FamilyName, safe_element_name(cabinet[4]))
    if not forms.alert(prompt.format(name, detail, key, cabinet[0], ports, count * size, count, free),
                       yes=True, no=True, ok=False):
        return
    tx = DB.Transaction(doc, tr(u"Компоновка шкафа", u"Rack layout"))
    tx.Start()
    try:
        view = build(doc, cfg, profile, name, ports, cabinet, types)
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError(tr(u"Revit отменил создание фасада.", u"Revit cancelled the elevation."))
    except Exception:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        raise
    try:
        uidoc.ActiveView = view
    except Exception:
        forms.alert(tr(u"Создан вид {}", u"View created: {}").format(view.Name))
