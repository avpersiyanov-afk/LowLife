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


def layout(cfg, profile, units, ports):
    """Return (role, zero-based U, rear, height) rows and front clearance."""
    sizes = cfg['sizes']
    count = block_count(ports, profile['ports'], units)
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

    top = stack(profile['top'] + profile['block'] * count, units, down=True)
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
    for profile in cfg['profiles']:
        name = profile['name']
        if (not name or name in names or not profile.get('prefix')
                or profile['block'].count('patch') != 1 or profile['block'].count('access') > 1):
            raise ValueError(tr(u"Проверьте имя и блок компоновки {}", u"Check layout name and block {}").format(name))
        names.add(name)
        block_count(1, profile['ports'], 1)
        for part in ('top', 'bottom', 'block', 'rear'):
            for role in profile[part]:
                if role is None:
                    continue
                if (role not in profile['positions'] or role in ('sfp', 'vertical', 'outlet')
                        or (role == 'reserve' and not profile.get('reserve_label'))
                        or (role != 'reserve' and role not in cfg['catalog'])
                        or (part != 'block' and role in ('access', 'patch'))):
                    raise ValueError(tr(u"Неизвестная позиция {}", u"Unknown item {}").format(role))
    return cfg
