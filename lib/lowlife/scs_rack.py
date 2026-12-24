# -*- coding: utf-8 -*-
"""Create SCS drafting views from portable rack layouts."""
from System.Collections.Generic import List
from Autodesk.Revit import DB
from Autodesk.Revit import Exceptions as RevitExceptions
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
from lowlife.scs_rack_core import cabinet_choices, selected_ports, check_config, layout, infer_rows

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


def _dimensions(symbol, fields):
    units = symbol.LookupParameter(fields['units'])
    dims = [get_double_param(symbol, [fields[k]]) for k in ('width', 'height', 'depth')]
    if units and units.AsInteger() > 0 and all(dims):
        return [int(units.AsInteger())] + [round(float(feet_to_mm(x)), 2) for x in dims]


def catalog(doc, cfg, profile=None):
    """Match loaded family/type pairs, including types without placed instances."""
    symbols = list_symbols_by_categories(doc, [DB.BuiltInCategory.OST_DetailComponents,
                                               DB.BuiltInCategory.OST_DetailComponentTags])
    lookup = {(s.FamilyName, safe_element_name(s)): s for s in symbols}
    profile = profile or {}
    pairs = dict(cfg['catalog'])
    pairs.update(profile.get('items', {}))
    types = {k: lookup.get(tuple(pair)) for k, pair in pairs.items()}
    fields = cfg['fields']
    cabinets = []
    for symbol in symbols:
        if (symbol.Category.Id != DB.ElementId(DB.BuiltInCategory.OST_DetailComponents)
                or symbol.FamilyName != cfg['rack_family']):
            continue
        dims = _dimensions(symbol, fields)
        if dims:
            cabinets.append(tuple(dims) + (symbol,))
    sizes = list(cfg.get('outline_sizes', []))
    if profile.get('preferred'):
        sizes.insert(0, profile['preferred'])
    return types, cabinet_choices(cabinets, sizes)


def read_sample(doc, cfg, rack, name):
    """Extract one cabinet's unit rows, excluding neighbors and nested parts."""
    fields = cfg['fields']
    dims = _dimensions(rack.Symbol, fields)
    if not dims:
        raise ValueError(tr(u"Не определены размеры образца.", u"Missing sample dimensions."))
    units, width, height, depth = dims
    origin = rack.Location.Point
    base = (height - units * 44.45) / 2.0
    gap = get_double_param(rack, [fields['gap']])
    offset = width + (feet_to_mm(gap) if gap is not None else 100)
    rear = rack.LookupParameter(fields['rear'])
    has_rear = bool(rear and rear.AsInteger())
    by_family = {}
    for role, pair in sorted(cfg['catalog'].items()):
        by_family.setdefault(pair[0], role)
    by_type = {tuple(pair): role for role, pair in cfg['catalog'].items()}
    items, rows, sizes, numbers = {}, [], {}, {}
    nested = {}
    option_keys = set()
    for template in cfg['profiles']:
        option_keys.update(template.get('rack_options', {}))
    for options in cfg['nested'].values():
        option_keys.update(options)
    def capture_options(e, role):
        for param in e.Parameters:
            if (param.StorageType != DB.StorageType.ElementId or param.IsReadOnly
                    or param.Definition.Name not in option_keys):
                continue
            child = doc.GetElement(param.AsElementId())
            if child is None or not hasattr(child, 'FamilyName'):
                continue
            pair = [child.FamilyName, safe_element_name(child)]
            expected = cfg['nested'].get(role, {}).get(param.Definition.Name)
            kind = by_type.get(tuple(pair), by_family.get(pair[0]))
            if expected and cfg['catalog'][expected][0] == pair[0]:
                kind = expected
            if kind and kind not in ('empty', 'blank'):
                nested.setdefault(role, {})[param.Definition.Name] = kind
                items[kind] = pair
        for child_id in e.GetSubComponentIds():
            child = doc.GetElement(child_id)
            pair = [child.Symbol.FamilyName, safe_element_name(child.Symbol)]
            kind = next((k for k in nested.get(role, {}).values() if items[k] == pair), None)
            value = get_string_param(child, fields['position'])
            if kind and value:
                numbers[kind] = value
    capture_options(rack, 'rack')
    candidates = []
    view = doc.GetElement(rack.OwnerViewId)
    for e in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.FamilyInstance):
        if e.OwnerViewId != view.Id or e.SuperComponent or not hasattr(e.Location, 'Point'):
            continue
        if e.Symbol.FamilyName not in by_family:
            continue
        delta = e.Location.Point - origin
        x, y = feet_to_mm(delta.X), feet_to_mm(delta.Y)
        back = has_rear and offset - 1 <= x <= offset + width + 1
        if (back or -1 <= x <= width + 1) and -1 <= y <= height + 1:
            candidates.append((y, id_value(e.Id), back, e))
    for y, unused, back, e in sorted(candidates):
        pair = [e.Symbol.FamilyName, safe_element_name(e.Symbol)]
        role = by_type.get(tuple(pair), by_family[pair[0]])
        if role in items and items[role] != pair:
            alternative = {'ups': 'ups_big', 'ups_big': 'ups',
                           'server1': 'server2', 'server2': 'server1'}.get(role)
            if not alternative or (alternative in items and items[alternative] != pair):
                raise ValueError(tr(u"Разные типы одной позиции — {}", u"Mixed types for {}").format(role))
            role = alternative
        items[role] = pair
        if role in cfg['nested']:
            capture_options(e, role)
        value = get_string_param(e, fields['position'])
        if value:
            numbers[role] = value
        if role in ('sfp', 'vertical', 'outlet'):
            continue
        h = get_double_param(e.Symbol, [fields['height']])
        if h and role not in ('earth', 'guide'):
            sizes[role] = max(1, int(round(feet_to_mm(h) / 44.45)))
        rows.append((role, int(round((y - base) / 44.45)), back))
    header = False
    for area in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.FilledRegion):
        style = safe_element_name(doc.GetElement(area.GetTypeId()))
        if style not in (cfg.get('reserve_type'), cfg.get('header_type')):
            continue
        box = area.get_BoundingBox(view)
        if not box:
            continue
        xy = box.Min - origin
        if style == cfg.get('header_type'):
            if abs(feet_to_mm(xy.X)) < 5 and abs(feet_to_mm(xy.Y) - height + base) < 5:
                header = True
            continue
        slot = int(round((feet_to_mm(xy.Y) - base) / 44.45))
        if 0 <= feet_to_mm(xy.X) <= width and 0 <= slot < units:
            rows.append(('reserve', slot, False))
            sizes['reserve'] = max(1, int(round(feet_to_mm(box.Max.Y - box.Min.Y) / 44.45)))
    dimensions = dict(cfg['sizes'])
    dimensions.update(sizes)
    result = infer_rows(rows, dimensions, units)
    rack_number = get_string_param(rack, fields['position']) or ''
    if rack_number:
        numbers['rack'] = rack_number
    order = ['rack']
    for role in (result['top'] + result['observed'] + result['after_access']
                 + result['bottom'][::-1] + result['rear'] + sorted(set(cfg['catalog']) | {'reserve'})):
        if role and role not in order:
            order.append(role)
    prefix = rack_number.rsplit('.', 1)[0] or '1'
    # Unnumbered equipment must not reuse a number already present on the source.
    occupied = set(numbers.values())
    index = 1
    for role in order:
        if role in numbers:
            continue
        while u'{}.{}'.format(prefix, index) in occupied:
            index += 1
        numbers[role] = u'{}.{}'.format(prefix, index)
        index += 1
    result.update(name=name, prefix=prefix, positions=order, numbers=numbers,
                  preferred=dims, rack_type=safe_element_name(rack.Symbol),
                  items=items, heights=sizes, ports=48, switch_ports=48, nested=nested,
                  show_rear=has_rear, vertical='vertical' in items, header=header,
                  sfp='sfp' in items, outlet='outlet' in items,
                  reserve_label=u"Резерв {}U".format(dimensions.get('reserve', 3)))
    return result


def plan(cfg, types, cabinet, profile, ports):
    units, width, height, depth, symbol = cabinet
    rows, free = layout(cfg, profile, units, ports)
    roles = set(row[0] for row in rows)
    roles.add('tag')
    if 'din' in roles and profile.get('outlet', True):
        roles.add('outlet')
    if ('access' in roles or 'dist' in roles) and profile.get('sfp', True):
        roles.add('sfp')
    if roles.intersection(('server1', 'server2', 'nvr')):
        roles.add('address_tag')
    if profile.get('vertical') and width >= 800 and units == profile.get('preferred', [42])[0]:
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
    show_rear = bool(profile.get('show_rear', True) or any(row[2] for row in rows))
    rear = width + 100 if show_rear else 0
    positions = {key: u"{}.{}".format(profile['prefix'], i + 1)
                 for i, key in enumerate(profile['positions'])}
    positions.update(profile.get('numbers', {}))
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
        owner = name
        if role == 'battery' and roles.intersection(('ups', 'ups_big')):
            owner = name + '-UPS-' + str(counters.get('UPS', 0) + 1)
        put(e, 'owner', owner)
        put(e, 'group', group or name)
        suffix = {'ups': 'UPS', 'ups_big': 'UPS', 'access': 'SWA', 'dist': 'SWC'}.get(role)
        if suffix:
            if suffix == 'UPS':
                number = counters['UPS'] = counters.get('UPS', 0) + 1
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
        if 'nested' in profile:
            options = profile['nested'].get(role, {})
        for key, choice in options.items():
            if role == 'dist' and number > 1 and choice == 'dac':
                choice = 'empty'
            target = types.get(choice)
            if target is None:
                # Non-shared nested choices exist only in the parent family.
                param = e.LookupParameter(key)
                if param and param.StorageType == DB.StorageType.ElementId:
                    try:
                        candidates = symbol.Family.GetFamilyTypeParameterValues(param.Id)
                    except (RevitExceptions.InvalidOperationException, RevitExceptions.ArgumentException):
                        candidates = []
                    target = next((doc.GetElement(i) for i in candidates if
                                   [doc.GetElement(i).FamilyName, safe_element_name(doc.GetElement(i))]
                                   == profile.get('items', {}).get(choice, cfg['catalog'][choice])), None)
            if not target or not set_element_id_param(e, key, target.Id):
                warnings.add(tr(u"Проверить вложенный компонент {}", u"Check nested item {}").format(key))
        if options:
            children.append(e)
        return e

    if rack:
        frame = place('rack', 0, 0)
        for field, value in [('rear', int(show_rear)), ('side', 0), ('bottom', 0), ('gap', mm_to_ft(100))]:
            p = frame.LookupParameter(fields[field])
            if not p or not p.Set(value):
                raise ValueError(fields[field])
        tags.append((frame, -132, height - 35, True))
    else:
        for offset in ((0, rear) if show_rear else (0,)):
            _draw_outline(doc, view, point(offset, 0), mm_to_ft(width), mm_to_ft(height))
            caption(offset + width / 2.0, height - base / 2.0,
                    tr(u"Условный шкаф {}U", u"Rack outline {}U").format(units))
        warnings.add(tr(u"Нет семейства шкафа", u"Rack family missing"))
    if rack and cfg.get('header_type') and ('observed' not in profile or profile.get('header')):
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
            if role == 'din' and 'outlet' in roles:
                caption(x + 222.5, cy - pitch, labels.get('outlet', 'outlet'))
            if role in ('access', 'dist') and 'sfp' in roles:
                caption(width + 50, cy, u"{}×SFP".format(4 if role == 'dist' else 2))
            continue
        tags.append((e, rear + width + 132 if back else -132, cy, True))
        if role == 'din' and 'outlet' in roles and not types.get('outlet'):
            caption(x + 138, cy, labels.get('outlet', 'outlet'))
            warnings.add(labels.get('outlet', 'outlet'))
        elif role == 'din' and 'outlet' in roles:
            tags.append((place('outlet', x + 98, y + 1.5 * pitch), rear + width + 132, cy - 44, True))
        if role in ('server1', 'server2', 'nvr'):
            if role != 'nvr':
                counters['servers'] = counters.get('servers', 0) + 1
            label = (u'NVR ' + str(counters[role]) if role == 'nvr'
                     else u'Сервер ' + (str(counters['servers']) if 'observed' in profile else role[-1]))
            put(e, 'address', label)
            tags.append((e, x + 222.5, cy, False))
        if role in ('access', 'dist') and 'sfp' in roles:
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
    sides = [(0, u'Вид спереди')]
    if show_rear:
        sides.append((rear, u'Вид сзади'))
    for offset, side in sides:
        caption(offset + width / 2.0, height + 82, u"Шкаф {} ({})".format(name, side))
    if warnings:
        caption((rear + width) / 2.0, -160, tr(
            u"Проверить перед выпуском · условные позиции не входят в спецификацию",
            u"Review before issue · placeholders are excluded from schedules"))
        for i, warning in enumerate(sorted(warnings)):
            caption((rear + width) / 2.0, -215 - i * 50, warning)
    doc.Regenerate()
    return view


def select_sample(doc, cfg):
    """Choose one placed rack, keeping separate racks on the same view distinct."""
    from lowlife.select_list import SelectFromList
    racks = {}
    frames, panels = [], {}
    for e in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance).OfCategory(
            DB.BuiltInCategory.OST_DetailComponents):
        if not e.ViewSpecific or e.SuperComponent or not hasattr(e.Location, 'Point'):
            continue
        if e.Symbol.FamilyName == cfg['catalog']['patch'][0]:
            panels.setdefault(id_value(e.OwnerViewId), []).append(e.Location.Point)
        elif e.Symbol.FamilyName == cfg['rack_family']:
            frames.append(e)
    for e in frames:
        dims = _dimensions(e.Symbol, cfg['fields'])
        if not dims:
            continue
        offsets = (pt - e.Location.Point for pt in panels.get(id_value(e.OwnerViewId), []))
        if not any(-1 <= feet_to_mm(d.X) <= dims[1] + 1 and
                   -1 <= feet_to_mm(d.Y) <= dims[2] + 1 for d in offsets):
            continue
        view = doc.GetElement(e.OwnerViewId)
        mark = get_string_param(e, cfg['fields']['rack']) or ''
        label = u"{}U · {} · {} [ID {}]".format(dims[0], mark, view.Name, id_value(e.Id))
        racks[label] = e
    if not racks:
        raise ValueError(tr(u"Нет размещённых фасадов. Выберите сохранённый шаблон.",
                            u"No placed elevations. Choose a saved template."))
    key = SelectFromList.show(sorted(racks), width=960, title=tr(
        u"Шкаф с патч-панелями на готовом фасаде", u"Rack with patch panels on an existing view"))
    if key:
        return read_sample(doc, cfg, racks[key], key)


def manage_profiles(forms, cfg, doc):
    """Keep layouts local to the user, never tied to a document or ElementId."""
    from lowlife.select_list import SelectFromList
    from lowlife.settings_transfer import _export
    load = tr(u"Загрузить JSON", u"Load JSON")
    save = tr(u"Экспортировать JSON", u"Export JSON")
    clone = tr(u"Сохранить новую компоновку на основе существующей", u"Save a layout variant")
    title = tr(u"Компоновки шкафов", u"Rack layouts")
    capture = tr(u"Сохранить шаблон с фасада модели", u"Save a template from a rack elevation")
    action = (SelectFromList.show([capture, clone, save, load], title=title, settings_window=True)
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
    elif action in (clone, capture):
        profiles = {p['name']: p for p in check_config(cfg)['profiles']}
        if action == capture:
            variant = select_sample(doc, cfg)
        else:
            source = SelectFromList.show(sorted(profiles), title=title, settings_window=True)
            variant = dict(profiles[source]) if source else None
        if not variant:
            return
        fields = [
            TextField('name', u'', tr(u"Новое имя компоновки", u"New layout name"), required=True),
            TextField('prefix', u'', tr(u"Префикс позиций оборудования", u"Item number prefix"),
                      required=True),
        ]
        values = {'prefix': variant['prefix']}
        for field, label in [('ports', tr(u"Портов на панели", u"Ports per panel")),
                             ('switch_ports', tr(u"Портов на коммутаторе", u"Ports per switch"))]:
            fields.append(TextField(field, u'', label, required=True))
            values[field] = str(variant.get(field, variant['ports']))
        for key, label in [('top', tr(u"Сверху вниз", u"Top down")),
                           ('block', tr(u"Повторяемый блок", u"Repeating block")),
                           ('bottom', tr(u"Снизу вверх", u"Bottom up")),
                           ('rear', tr(u"Сзади снизу вверх", u"Rear bottom up"))]:
            fields.append(TextField(key, u'', label, required=True))
            values[key] = u', '.join(role or '-' for role in variant[key]) or '0'
        editor = TextSettings(SETTINGS_FILE_NAME, title, action, title, fields,
                              intro=tr(u"Позиции через запятую. Дефис означает зазор 1U, 0 — пустой раздел.",
                                       u"Separate items with commas. A dash means a 1U gap, 0 an empty section."))
        while True:
            values = editor.show_settings_form(values, allow_transfer=False)
            if values is None:
                return
            missing = editor.missing(values, [field.key for field in fields])
            if not missing and not all(values[k].strip().isdigit() and int(values[k]) > 0
                                       for k in ('ports', 'switch_ports')):
                forms.alert(tr(u"Введите положительное целое число портов.",
                               u"Enter a positive integer port count."))
                continue
            if not missing:
                break
            forms.alert(tr(u"Заполните:\n\n") + u"\n".join(missing))
        if variant['prefix'] != values['prefix'].strip():
            variant.pop('numbers', None)
        variant.update(name=values['name'].strip(), prefix=values['prefix'].strip(),
                       ports=int(values['ports']), switch_ports=int(values['switch_ports']))
        previous = variant['block']
        for key in ('top', 'block', 'bottom', 'rear'):
            raw = values[key]
            variant[key] = [] if raw.strip() == '0' else [
                None if part.strip() == '-' else part.strip() for part in raw.split(',')]
        if previous != variant['block']:
            for key in ('observed', 'group_size', 'end_guide'):
                variant.pop(key, None)
        cfg['profiles'].append(variant)
        if STORE.write(check_config(cfg)):
            forms.alert(tr(u"Сохранена компоновка {}", u"Layout saved: {}").format(variant['name']))


def run(uidoc, forms, configure=False):
    from lowlife import select_list
    from lowlife.select_list import SelectFromList
    doc = uidoc.Document
    cfg = STORE.read(strict=not configure)
    if not cfg and not configure:
        from lowlife import starter_library, starter_catalog
        if starter_library.profile(doc).get('complete'):
            cfg = starter_catalog.rack_layout()
        else:
            manage_profiles(forms, cfg, doc)
            return
    elif configure or cfg.get('version') != 2:
        manage_profiles(forms, cfg, doc)
        return
    else:
        check_config(cfg)
    profiles = {p['name']: p for p in cfg['profiles']}
    names = [p['name'] for p in cfg['profiles']]
    title = tr(u"Шаблон компоновки шкафа", u"Rack layout template")
    sample = tr(u"По образцу из модели…", u"Use a rack elevation in this project…")
    if cfg.get('version') == 2:
        names.insert(0, sample)
        key = SelectFromList.show(names, width=650, title=title)
    else:
        key = names[0]
    if not key:
        return
    if key == sample:
        profiles[key] = select_sample(doc, cfg)
        if not profiles[key]:
            return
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
        types, cabinets = catalog(doc, cfg, profile)
        if not cabinets:
            raise ValueError(tr(u"Нет размеров шкафа или семейства «{}».",
                                u"No rack dimensions or family ‘{}’.").format(cfg['rack_family']))
        options = {}
        ranked = []
        for cab in sorted(cabinets, key=lambda c: c[0]):
            units, width, height, depth, symbol = cab
            try:
                rows, free, roles = plan(cfg, types, cab, profile, ports)
                status = tr(u"свободно {}U спереди", u"{}U free at front").format(free)
                preferred = list(cab[:4]) == profile.get('preferred')
                exact = symbol and safe_element_name(symbol) == profile.get('rack_type')
                rank = 0 if exact else (1 if preferred else (2 if symbol else 3))
            except ValueError as ex:
                status = u"× {}".format(ex)
                rank = 4
            kind = safe_element_name(symbol) if symbol else tr(u"Условный контур", u"Outline only")
            label = u"{}U  |  {} × {} × {}  |  {}  |  {}".format(
                units, int(width), int(depth), int(height), status, kind)
            ranked.append((rank, units, depth, label))
            options[label] = cab
        labels = [entry[-1] for entry in sorted(ranked)]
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
            if key == sample:
                profiles[key] = select_sample(doc, cfg)
                if not profiles[key]:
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
    detail += tr(u"\nЁмкость панели и коммутатора — {} / {} портов",
                 u"\nPanel and switch capacities — {} / {} ports").format(
                     profile['ports'], profile.get('switch_ports', profile['ports']))
    if not forms.alert(prompt.format(name, detail, profile['name'], cabinet[0], ports, patches, switches, free),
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
