# -*- coding: utf-8 -*-
"""Create SCS drafting views from portable rack layouts."""
from System.Collections.Generic import List
from Autodesk.Revit import DB
from lowlife import dwg_transfer, equipment_tags, slab_marks
from lowlife.circuit_builtins import circuit_panel_name
from lowlife.element_ids import id_value
from lowlife.family_section import mm_to_ft
from lowlife.tray_section import feet_to_mm, _draw_outline
from lowlife.i18n import tr
from lowlife.params import get_string_param, set_string_param, get_double_param, set_element_id_param
from lowlife.scs import safe_element_name
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.settings_core import JsonStore, TextField, TextSettings
from lowlife.scs_rack_core import cabinet_choices, selected_ports, check_config, layout

SETTINGS_FILE_NAME = 'LowLifeRack_settings.json'
STORE = JsonStore(SETTINGS_FILE_NAME, share=False)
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
    return types, cabinet_choices(cabinets, cfg.get('outline_sizes', []))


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
            continue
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
    title = u'СКС - ' + name
    duplicate = any(v.Name.lower() == dwg_transfer.clean_name(title).lower()
                    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting))
    if not name or duplicate or any(e.Symbol.FamilyName == cfg['rack_family'] and
                       (get_string_param(e, fields['rack']) or '').strip().lower() == name.lower()
                       for e in racks):
        raise ValueError(tr(u"Укажите уникальную марку шкафа.", u"Enter a unique rack mark."))
    view = dwg_transfer.create_drafting_view(doc, title, 10)
    pitch = 44.45
    base = (height - units * pitch) / 2.0
    front = (width - 445) / 2.0
    rear = width + 100
    positions = {key: u"{}.{}".format(profile['prefix'], i + 1)
                 for i, key in enumerate(profile['positions'])}
    children = []
    tags = []
    counters = {}
    labels = cfg.get('labels', {})
    warnings = set()
    note = dwg_transfer.find_text_type(doc, cfg.get('text_type')) or dwg_transfer.default_text_type(doc)
    options = DB.TextNoteOptions(note.Id)
    options.HorizontalAlignment = DB.HorizontalTextAlignment.Center
    options.VerticalAlignment = DB.VerticalTextAlignment.Middle

    def point(x, y):
        return DB.XYZ(mm_to_ft(x), mm_to_ft(y), 0.0)

    def caption(x, y, text):
        DB.TextNote.Create(doc, view.Id, point(x, y), text, options)

    def placeholder(role, x, y, size):
        # A small inset prevents duplicate edges between adjacent 1U positions.
        _draw_outline(doc, view, point(x, y + 2), mm_to_ft(445), mm_to_ft(size * pitch - 4))
        label = labels.get(role, role)
        if role in ('patch', 'access'):
            capacity = profile.get('switch_ports', profile['ports']) if role == 'access' else profile['ports']
            label = u"{} × {}".format(label, capacity)
        caption(x + 222.5, y + size * pitch / 2.0, u"{} · {}".format(positions[role], label))
        warnings.add(tr(u"Контур вместо семейства", u"Outline in place of family"))

    def put(e, field, value):
        if not set_string_param(e, fields[field], value):
            warnings.add(tr(u"Не заполнено поле {}", u"Field not set: {}").format(fields[field]))

    def region(key, x, y, w, h, position, description):
        style = slab_marks.region_type(doc, cfg[key])
        if not style or safe_element_name(style) != cfg[key]:
            warnings.add(tr(u"Нет заливки {}", u"Missing fill {}").format(cfg[key]))
            return None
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
                if param and param.StorageType == DB.StorageType.ElementId:
                    candidates = symbol.Family.GetFamilyTypeParameterValues(param.Id)
                    target = next((doc.GetElement(i) for i in candidates if
                                   [doc.GetElement(i).FamilyName, safe_element_name(doc.GetElement(i))]
                                   == cfg['catalog'][choice]), None)
            if not target or not set_element_id_param(e, key, target.Id):
                warnings.add(tr(u"Проверить вложенный компонент {}", u"Check nested item {}").format(key))
        if options:
            children.append(e)
        return e

    if rack:
        frame = place('rack', 0, 0)
        for field, value in [('rear', 1), ('side', 0), ('bottom', 0), ('gap', mm_to_ft(100))]:
            p = frame.LookupParameter(fields[field])
            if not p or not p.Set(value):
                raise ValueError(fields[field])
        tags.append((frame, -132, height - 35, True))
    else:
        for offset in (0, rear):
            _draw_outline(doc, view, point(offset, 0), mm_to_ft(width), mm_to_ft(height))
            caption(offset + width / 2.0, height - base / 2.0,
                    tr(u"Условный шкаф {}U", u"Rack outline {}U").format(units))
        warnings.add(tr(u"Нет семейства шкафа", u"Rack family missing"))
    if rack and cfg.get('header_type'):
        header = region('header_type', 0, height - base, width, base, profile['prefix'],
                        u"Шкаф {} в составе:".format(name))
        if header:
            put(header, 'unit', u'компл.')
            put(header, 'grouping', u'Оборудование')
    for role, slot, back, size in rows:
        x = front + (rear if back else 0)
        y = base + slot * pitch
        if role == 'reserve':
            e = region('reserve_type', x - 20, y, 485, size * pitch,
                       positions[role], profile['reserve_label'])
        elif types.get(role):
            e = place(role, x, y + (12.1 if role == 'earth' else 0))
        else:
            e = None
        cy = y + size * pitch / 2.0
        if e is None:
            placeholder(role, x, y, size)
            if role == 'din':
                caption(x + 222.5, cy - pitch, labels.get('outlet', 'outlet'))
            if role in ('access', 'dist'):
                caption(width + 50, cy, u"{}×SFP".format(4 if role == 'dist' else 2))
            continue
        tags.append((e, rear + width + 132 if back else -132, cy, True))
        if role == 'din' and not types.get('outlet'):
            caption(x + 138, cy, labels.get('outlet', 'outlet'))
            warnings.add(labels.get('outlet', 'outlet'))
        elif role == 'din':
            tags.append((place('outlet', x + 98, y + 1.5 * pitch), rear + width + 132, cy - 44, True))
        if role in ('server1', 'server2', 'nvr'):
            label = (u'NVR ' + str(counters[role]) if role == 'nvr'
                     else u'Сервер ' + role[-1])
            put(e, 'address', label)
            tags.append((e, x + 222.5, cy, False))
        if role in ('access', 'dist'):
            if not types.get('sfp'):
                caption(width + 50, cy, u"{}×SFP".format(4 if role == 'dist' else 2))
                warnings.add(u'SFP')
                continue
            mark = e.get_Parameter(MARK).AsString()
            for n in range(4 if role == 'dist' else 2):
                module = place('sfp', x + 378 + 15 * (n % 2), cy - 12 * (n // 2),
                               mark, 'sfp')
                if n == 0:
                    tags.append((module, width - 58 if width >= 800 else width + 25, cy, True))
    if 'vertical' in roles and types.get('vertical'):
        right = place('vertical', front + 465, base)
        left = place('vertical', front - 20, base)
        plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisX, left.Location.Point)
        DB.ElementTransformUtils.MirrorElements(doc, List[DB.ElementId]([left.Id]), plane, False)
        tags.append((right, width + 25, base + 3 * pitch, True))
    elif 'vertical' in roles:
        for x in (front - 110, front + 465):
            _draw_outline(doc, view, point(x, base), mm_to_ft(90), mm_to_ft(units * pitch))
            caption(x + 45, height / 2.0, positions['vertical'])
        warnings.add(labels.get('vertical', 'vertical'))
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
        if not sym:
            field = 'position' if leader else 'address'
            caption(x, y, get_string_param(e, fields[field]) or u'?')
            warnings.add(tr(u"Текст вместо марки", u"Labels instead of tags"))
            continue
        tag = equipment_tags._create_tag(doc, view, e, sym.Id, point(x, y))
        if leader:
            tag.HasLeader = True
            tag.TagHeadPosition = point(x, y)
    for offset, side in [(0, u'Вид спереди'), (rear, u'Вид сзади')]:
        caption(offset + width / 2.0, height + 82, u"Шкаф {} ({})".format(name, side))
    if warnings:
        caption((rear + width) / 2.0, -160, tr(
            u"Проверить перед выпуском · условные позиции не входят в спецификацию",
            u"Review before issue · placeholders are excluded from schedules"))
        for i, warning in enumerate(sorted(warnings)):
            caption((rear + width) / 2.0, -215 - i * 50, warning)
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
    action = (SelectFromList.show([clone, save, load], title=title, settings_window=True)
              if cfg.get('version') == 2 else load)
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
        source = SelectFromList.show(sorted(profiles), title=title, settings_window=True)
        if not source:
            return
        variant = dict(profiles[source])
        fields = [
            TextField('name', u'', tr(u"Новое имя компоновки", u"New layout name"), required=True),
            TextField('prefix', u'', tr(u"Префикс позиций оборудования", u"Item number prefix"),
                      required=True),
        ]
        values = {'prefix': variant['prefix']}
        for key, label in [('top', tr(u"Сверху вниз", u"Top down")),
                           ('block', tr(u"Повторяемый блок", u"Repeating block")),
                           ('bottom', tr(u"Снизу вверх", u"Bottom up")),
                           ('rear', tr(u"Сзади снизу вверх", u"Rear bottom up"))]:
            fields.append(TextField(key, u'', label, required=True))
            values[key] = u', '.join(role or '-' for role in variant[key]) or '0'
        editor = TextSettings(SETTINGS_FILE_NAME, title, clone, title, fields,
                              intro=tr(u"Позиции через запятую. Дефис означает зазор 1U, 0 — пустой раздел.",
                                       u"Separate items with commas. A dash means a 1U gap, 0 an empty section."))
        while True:
            values = editor.show_settings_form(values, allow_transfer=False)
            if values is None:
                return
            missing = editor.missing(values, [field.key for field in fields])
            if not missing:
                break
            forms.alert(tr(u"Заполните:\n\n") + u"\n".join(missing))
        variant.update(name=values['name'].strip(), prefix=values['prefix'].strip())
        for key in ('top', 'block', 'bottom', 'rear'):
            raw = values[key]
            variant[key] = [] if raw.strip() == '0' else [
                None if part.strip() == '-' else part.strip() for part in raw.split(',')]
        cfg['profiles'].append(variant)
        if STORE.write(check_config(cfg)):
            forms.alert(tr(u"Сохранена компоновка {}", u"Layout saved: {}").format(variant['name']))


def run(uidoc, forms, configure=False):
    from lowlife import select_list
    from lowlife.select_list import SelectFromList
    doc = uidoc.Document
    cfg = STORE.read(strict=not configure)
    if not cfg or configure or cfg.get('version') != 2:
        manage_profiles(forms, cfg)
        return
    check_config(cfg)
    profiles = {p['name']: p for p in cfg['profiles']}
    names = [p['name'] for p in cfg['profiles']]
    title = tr(u"Шаблон компоновки шкафа", u"Rack layout template")
    key = SelectFromList.show(names, width=520, title=title)
    if not key:
        return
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
        raw = select_list.show_dropdown(None, default='48', prompt=tr(u"Число портов", u"Port count"))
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
    while True:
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
            kind = safe_element_name(symbol) if symbol else tr(u"Условный контур", u"Outline only")
            label = u"{}U  |  {} × {} × {}  |  {}  |  {}".format(
                units, int(width), int(depth), int(height), status, kind)
            labels.append(label)
            options[label] = cab
        back = tr(u"← Изменить компоновку", u"← Change layout")
        selected = SelectFromList.show(labels + [back], width=1040, title=tr(
            u"Фасад · Элементы узлов · {} · Ш × Г × В, мм",
            u"Elevation · Detail items · {} · W × D × H, mm").format(cfg['rack_family']))
        if not selected:
            return
        if selected == back:
            key = SelectFromList.show(names, width=520, title=title)
            if not key:
                return
            continue
        cabinet = options[selected]
        try:
            rows, free, roles = plan(cfg, types, cabinet, profile, ports)
            break
        except ValueError as ex:
            forms.alert(u"{}".format(ex))
    patches = sum(1 for row in rows if row[0] == 'patch')
    switches = sum(1 for row in rows if row[0] == 'access')
    name = select_list.show_dropdown(None, default=name, prompt=tr(
        u"Марка шкафа для нового фасада", u"Rack mark for the new elevation"))
    if not name or not name.strip():
        return
    name = name.strip()
    prompt = tr(u"Создать чертёжный вид для {}?\n{}\n{} · {}U\nПортов {}. Патч-панелей {}. "
                u"Коммутаторов доступа {}. Свободно спереди {}U.",
                u"Create a drafting view for {}?\n{}\n{} · {}U\n{} ports. {} patch panels. "
                u"{} access switches. {}U free at front.")
    detail = u"{}\n{}".format(choice, selected)
    if cabinet[4]:
        detail += u"\n" + cabinet[4].FamilyName
    missing = [cfg.get('labels', {}).get(k, k) for k in sorted(roles - {'reserve'}) if not types.get(k)]
    if missing or not cabinet[4]:
        if not cabinet[4]:
            missing.insert(0, tr(u"Шкаф", u"Rack"))
        detail += tr(u"\nУсловно, без элементов спецификации — {}",
                     u"\nPlaceholders, excluded from schedules — {}").format(u', '.join(missing))
    if not forms.alert(prompt.format(name, detail, key, cabinet[0], ports, patches, switches, free),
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
