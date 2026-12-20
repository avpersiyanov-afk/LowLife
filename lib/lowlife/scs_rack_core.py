# -*- coding: utf-8 -*-
"""Plan front and rear rack rows without Revit or project identifiers."""
from lowlife.i18n import tr


def block_count(ports, size, limit):
    if any(type(n) is not int or n < 1 for n in (ports, size, limit)):
        raise ValueError(tr(u"Нужны целые положительные значения.", u"Use positive integers."))
    count = (ports + size - 1) // size
    if count > limit:
        raise ValueError(tr(u"Нужно блоков — {}. Предел {} ({} портов).",
                            u"{} blocks required. Limit {} ({} ports).").format(
                                count, limit, size * limit))
    return count


def selected_ports(families, cfg):
    weights = cfg['port_families']
    active = reserve = skipped = 0
    for family in families:
        if family not in weights:
            skipped += 1
        elif family == cfg['reserve_family']:
            reserve += weights[family]
        else:
            active += weights[family]
    return active, reserve, skipped


def cabinet_choices(loaded, sizes):
    """Keep actual Revit types. Only add an outline when that size is absent."""
    result = list(loaded)
    seen = set(row[:4] for row in result)
    for dims in sizes:
        key = tuple(dims)
        if key not in seen:
            result.append(key + (None,))
            seen.add(key)
    return result


def infer_rows(rows, sizes, units):
    """Split an observed rack into fixed banks and a resizable access section.

    Slots are zero-based from the bottom. Keep internal gaps in each bank.
    """
    front, rear = [None] * units, [None] * units
    for role, slot, back in rows:
        bank = rear if back else front
        end = slot + sizes.get(role, 1)
        if slot < 0 or end > units or any(bank[slot:end]):
            raise ValueError(tr(u"Наложение или выход за пределы шкафа в U{} ({})",
                                u"Overlap or out of rack at U{} ({})").format(slot + 1, role))
        bank[slot:end] = [role] + [True] * (end - slot - 1)

    def sequence(bank):
        return [r for r in bank if r is not True]

    front = sequence(front[::-1])
    # A multi-U row is represented by its lower edge, so skip continuations.
    active = [i for i, role in enumerate(front) if role in ('patch', 'access')]
    if 'patch' not in front:
        raise ValueError(tr(u"В образце нет патч-панели.", u"No patch panel in sample."))
    first, end = active[0], active[-1] + 1
    if first and front[first - 1] == 'guide':
        first -= 1
    if end < len(front) and front[end] == 'guide' and front[end + 1:end + 2] != ['dist']:
        end += 1
    observed = front[first:end]
    if any(r not in ('patch', 'access', 'guide', None) for r in observed):
        raise ValueError(tr(u"Между панелями и коммутаторами есть другое оборудование.",
                            u"Other equipment within the access section."))
    suffix = []
    while end < len(front) and front[end] in ('guide', 'dist'):
        suffix.append(front[end])
        end += 1
    while end < len(front) and front[end] is None:
        end += 1
    while rear and rear[-1] is None:
        rear.pop()
    devices = [r for r in observed if r in ('access', 'patch')]
    grouped = devices.count('patch') > 1 and devices[:2] == ['patch', 'patch']
    pair = any(a == b and a in ('patch', 'access') for a, b in zip(observed, observed[1:]))
    block = ['guide', 'patch'] if observed[0] == 'guide' else ['patch']
    if 'access' in observed:
        if observed[observed.index('access') - 1] == 'guide':
            block.append('guide')
        block.append('access')
    return dict(top=front[:first], bottom=front[end:][::-1], rear=sequence(rear),
                block=block, observed=observed, after_access=suffix,
                group_size=(2 if pair else 1) if grouped else 0,
                end_guide=observed[-1] == 'guide', rear_pdu=False)


def access_rows(profile, ports, units):
    """Repeat the panel and switch groups independently, retaining their organizers."""
    count = block_count(ports, profile['ports'], units)
    block = profile['block']
    switches = (block_count(ports, profile.get('switch_ports', profile['ports']), units)
                if 'access' in block else 0)
    sample = profile.get('observed', [])
    if sample.count('patch') == count and sample.count('access') == switches:
        return list(sample)
    group = profile.get('group_size', 0)
    tail = ['guide'] if profile.get('end_guide') else []
    if group:
        rows = []
        for role, total in [('patch', count), ('access', switches)]:
            for start in range(0, total, group):
                rows.append('guide')
                rows.extend([role] * min(group, total - start))
        return rows + tail
    if count == switches or not switches:
        return block * count + tail
    result = []
    for i in range(max(count, switches)):
        for index, role in enumerate(block):
            owner = role
            if role in ('guide', None):
                owner = next((k for k in block[index + 1:] if k in ('patch', 'access')), None)
            if (owner == 'patch' and i >= count) or (owner == 'access' and i >= switches):
                continue
            result.append(role)
    return result + tail


def layout(cfg, profile, units, ports):
    """Return (role, zero-based U, rear, height) rows and front clearance."""
    sizes = dict(cfg['sizes'])
    sizes.update(profile.get('heights', {}))
    block_rows = access_rows(profile, ports, units)
    rows = []

    def stack(roles, start, down=False, rear=False):
        for role in roles:
            height = sizes.get(role, 1)
            if down:
                start -= height
            if role:
                rows.append((role, start, rear, height))
            if not down:
                start += height
        return start

    top = stack(profile['top'] + block_rows + profile.get('after_access', []), units, down=True)
    bottom = stack(profile['bottom'], 0)
    rear = stack(profile['rear'], 0, rear=True)
    required = max(units - top + bottom, rear)
    if profile.get('rear_pdu'):
        required = max(required, units - top + 1 + rear)
        rows.append(('pdu', top - 1, True, 1))
    if required > units:
        raise ValueError(tr(u"Нужно минимум {}U, выбран шкаф {}U.",
                            u"At least {}U required, selected {}U.").format(required, units))
    return rows, top - bottom


def check_config(cfg):
    if cfg.get('version') != 2:
        raise ValueError(tr(u"Выберите JSON компоновок версии 2.",
                            u"Select a version 2 rack layout file."))
    for key in ('profiles', 'port_families', 'reserve_family', 'rack_family',
                'fields', 'catalog', 'nested', 'sizes'):
        if not cfg.get(key):
            raise ValueError(tr(u"В JSON отсутствует поле {}", u"Missing JSON field {}").format(key))
    for value in list(cfg['port_families'].values()) + list(cfg['sizes'].values()):
        block_count(value, value, 1)
    if cfg['reserve_family'] not in cfg['port_families']:
        raise ValueError(tr(u"Не задан вес резервного порта.", u"Missing spare port weight."))
    for pair in cfg['catalog'].values():
        if not isinstance(pair, list) or len(pair) != 2 or not all(pair):
            raise ValueError(tr(u"В каталоге нужны пары «семейство, тип».",
                                u"Catalog entries must be family/type pairs."))
    names = set()
    for dims in cfg.get('outline_sizes', []):
        if len(dims) != 4 or any(type(n) is not int or n <= 0 for n in dims):
            raise ValueError(tr(u"Проверьте размеры условного шкафа.", u"Check outline rack sizes."))
    for profile in cfg['profiles']:
        name = profile['name']
        if (not name or name in names or not profile.get('prefix')
                or profile['block'].count('patch') != 1 or profile['block'].count('access') > 1):
            raise ValueError(tr(u"Проверьте имя и блок компоновки {}", u"Check layout name and block {}").format(name))
        names.add(name)
        dims = profile.get('preferred')
        if dims is not None and (not isinstance(dims, list) or len(dims) != 4
                                 or type(dims[0]) is not int
                                 or any(type(n) not in (int, float) or n <= 0 for n in dims)):
            raise ValueError(tr(u"Проверьте размеры образца.", u"Check sample dimensions."))
        for height in profile.get('heights', {}).values():
            block_count(height, height, 1)
        for role, pair in profile.get('items', {}).items():
            if role not in cfg['catalog'] or not isinstance(pair, list) or len(pair) != 2 or not all(pair):
                raise ValueError(tr(u"Проверьте тип оборудования образца {}.",
                                    u"Check sample equipment type {}.").format(role))
        block_count(1, profile['ports'], 1)
        block_count(1, profile.get('switch_ports', profile['ports']), 1)
        if profile.get('group_size', 0) not in (0, 1, 2):
            raise ValueError(tr(u"Допустимые размеры группы — 0, 1, 2.", u"Use a group size of 0, 1 or 2."))
        for part in ('top', 'bottom', 'block', 'rear', 'after_access', 'observed'):
            for role in profile.get(part, []):
                if role is None:
                    continue
                if (role not in profile['positions'] or role in ('sfp', 'vertical', 'outlet')
                        or (role == 'reserve' and not profile.get('reserve_label'))
                        or (role != 'reserve' and role not in cfg['catalog'])
                        or (part not in ('block', 'observed') and role in ('access', 'patch'))):
                    raise ValueError(tr(u"Неизвестная позиция {}", u"Unknown item {}").format(role))
    return cfg
