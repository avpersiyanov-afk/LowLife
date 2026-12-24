# -*- coding: utf-8 -*-
"""Starter models. These names describe LL assets, independent of user models."""
from collections import namedtuple
from lowlife.i18n import N_, tr

GROUPS = (
    ('SCS', N_(u'СКС')), ('SKUD', N_(u'СКУД')), ('SOT', N_(u'СОТ')),
    ('SPS', N_(u'СПС')), ('SOUE', N_(u'СОУЭ')), ('SPA', N_(u'СПА')),
    ('SS1', N_(u'СС1')), ('CALL', N_(u'Устройства вызова')),
    ('SEC', N_(u'Охранная сигнализация')), ('COMMON', N_(u'Общие элементы')),
)
# code, group, title, shape, category, system, ports, dimensions in mm
Item = namedtuple('Item', 'code group title shape category system count size')
CAMERA = dict(focal_length_param_name=u'LL_Фокус', sensor_format_param_name=u'LL_Матрица',
              camera_h_res_param_name=u'LL_Пиксели', distance_param_name=u'LL_Дальность',
              tilt_param_name=u'LL_Наклон', sensor_format=u'5.37x4.04')
SPEAKER = dict(spl_param_name=u'LL_SPL', power_param_name=u'LL_Отводы', kind_param_name=u'LL_Исполнение')
GEN = 'OST_GenericModel'
DATA = 'OST_DataDevices'
PANEL = 'OST_ElectricalEquipment'
FIRE = 'OST_FireAlarmDevices'
SEC = 'OST_SecurityDevices'
COMM = 'OST_CommunicationDevices'
DETAIL = 'OST_DetailComponents'
MODELS = (
    Item('switch','SCS',u'Шкаф СКС','rack',PANEL,'Data',1,(600,600,1800)),
    Item('outlet','SCS',u'Розетка RJ45','socket',DATA,'Data',1,(86,38,86)),
    Item('dual','SCS',u'Розетка 2 RJ45','socket',DATA,'Data',2,(148,38,86)),
    Item('wifi','SCS',u'Точка доступа','disk',DATA,'Data',1,(190,190,42)),
    Item('reserve','SCS',u'Резервный порт','socket',DATA,'Data',1,(50,30,50)),
    Item('control','SKUD',u'Контроллер СКУД','panel',PANEL,'Security',1,(300,95,300)),
    Item('reader','SKUD',u'Считыватель','reader',SEC,'Security',1,(80,24,125)),
    Item('lock','SKUD',u'Замок','lock',SEC,'Security',1,(240,45,46)),
    Item('exit','SKUD',u'Кнопка выхода','button',SEC,'Security',1,(86,25,86)),
    Item('door','SKUD',u'Датчик двери','contact',SEC,'Security',1,(66,14,18)),
    Item('nvr','SOT',u'Шкаф СОТ','rack',PANEL,'Data',1,(600,550,640)),
    Item('bullet','SOT',u'Камера цилиндрическая','camera',SEC,'Data',1,(85,190,85)),
    Item('dome','SOT',u'Камера купольная','dome',SEC,'Data',1,(130,130,95)),
    Item('monitor','SOT',u'АРМ оператора','monitor',DATA,'Data',1,(540,195,425)),
    Item('facp','SPS',u'Панель СПС','panel',PANEL,'FireAlarm',1,(380,100,310)),
    Item('smoke','SPS',u'Дымовой извещатель','disk',FIRE,'FireAlarm',1,(110,110,48)),
    Item('heat','SPS',u'Тепловой извещатель','disk',FIRE,'FireAlarm',1,(90,90,54)),
    Item('manual','SPS',u'Ручной извещатель','button',FIRE,'FireAlarm',1,(100,46,100)),
    Item('isolator','SPS',u'Изолятор','module',PANEL,'FireAlarm',1,(90,36,64)),
    Item('address','SPS',u'Адресный модуль АМ','module',FIRE,'FireAlarm',1,(100,32,70)),
    Item('voice','SOUE',u'Панель СОУЭ','panel',PANEL,'FireAlarm',1,(430,110,350)),
    Item('speaker','SOUE',u'Громкоговоритель','speaker',FIRE,'FireAlarm',1,(180,180,66)),
    Item('strobe','SOUE',u'Светозвуковой оповещатель','siren',FIRE,'FireAlarm',1,(100,72,134)),
    Item('sign','SOUE',u'Табло Выход','sign',FIRE,'FireAlarm',1,(300,34,120)),
    Item('auto','SPA',u'Панель СПА','panel',PANEL,'Controls',1,(400,140,365)),
    Item('relay','SPA',u'Релейный модуль РМ','module',FIRE,'Controls',1,(105,36,85)),
    Item('damper','SPA',u'Модуль управления МДУ','module',FIRE,'Controls',1,(146,48,105)),
    Item('actuator','SPA',u'Привод клапана','lock',FIRE,'Controls',1,(170,78,87)),
    Item('cross','SS1',u'Кросс СС1','panel',PANEL,'Data',1,(350,120,420)),
    Item('feed','SS1',u'Кабельный подвод','socket',DATA,'Data',1,(86,30,86)),
    Item('shaft','SS1',u'Шахта СС','shaft',GEN,None,0,(500,400,2700)),
    Item('callpanel','CALL',u'Панель вызова','panel',PANEL,'NurseCall',1,(280,75,170)),
    Item('call','CALL',u'Кнопка вызова','button',COMM,'NurseCall',1,(86,24,86)),
    Item('reset','CALL',u'Кнопка сброса','button',COMM,'NurseCall',1,(86,24,86)),
    Item('alarm','SEC',u'Панель ОС','panel',PANEL,'Security',1,(310,94,260)),
    Item('motion','SEC',u'Датчик движения','reader',SEC,'Security',1,(65,47,114)),
    Item('reed','SEC',u'Магнитный контакт','contact',SEC,'Security',1,(54,12,16)),
    Item('route','COMMON',u'Узел маршрута','node',GEN,None,0,(60,60,8)),
    Item('panelnode','COMMON',u'Узел панели','node',GEN,None,0,(76,76,8)),
    Item('riser','COMMON',u'Стояк','node',GEN,None,0,(80,80,8)),
    Item('box','COMMON',u'Бокс проходки','box',GEN,None,0,(400,250,160)),
)
SOURCES = {'SCS':'switch', 'SKUD':'control', 'SOT':'nvr', 'SPS':'facp',
           'SOUE':'voice', 'SPA':'auto', 'SS1':'cross', 'CALL':'callpanel', 'SEC':'alarm'}
BY_CODE = {m.code: m for m in MODELS}
ROUTES = {'SCS':'data', 'SKUD':'security', 'SOT':'data', 'SPS':'fire', 'SOUE':'fire',
          'SPA':'control', 'SS1':'data', 'CALL':'call', 'SEC':'security'}


def asset_name(item, schematic=False):
    return (u'LL_УГО_' if schematic else u'LL_') + item.title


def type_name(item, system='SCS'):
    if item.shape == 'node':
        return item.title + u' ' + GROUP_LABEL[system]
    return u'Временный' if item.code == 'box' else item.title


def assets(groups, symbols=True):
    selected = set(groups)
    for item in MODELS:
        if item.group in selected or (selected and item.group == 'COMMON'):
            yield item, False
            if symbols and item.system:
                yield item, True

# Stable family codes tie automatic filters to these particular LL models.
MODEL_GROUP = {asset_name(m): m.group for m in MODELS}
GROUP_LABEL = dict(GROUPS)


BOX_FILTER = u'LL_Конструкция'
INSIDE_FLAG = u'LL_Элемент в ОКК'
ENCLOSURE = u'LL_Огнезащитный короб'


def rack_layout():
    # The built-in rack is model equipment. Its elevation uses scs_rack's outline mode.
    rack = BY_CODE['switch']
    ports = {asset_name(BY_CODE[k]):BY_CODE[k].count for k in ('outlet','dual','reserve','wifi')}
    w,d,h = rack.size
    block = ['patch','access']
    profile = dict(name=tr(u'LL · Условный фасад',u'LL · Rack outline'), prefix='1',
                   positions=block, block=block, top=[], bottom=[], rear=[], ports=24,
                   show_rear=False, sfp=False)
    return dict(profiles=[profile], port_families=ports, reserve_family=asset_name(BY_CODE['reserve']),
                rack_family=asset_name(rack), fields={}, catalog={}, nested={},
                sizes={'patch':1,'access':1}, outline_sizes=[[36,w,h,d]],
                labels=dict(patch=tr(u'Патч-панель',u'Patch panel'), access=tr(u'Коммутатор',u'Switch')))


def parameter_rows(groups, complete=False):
    from lowlife import fop_catalog as fc
    systems = set(groups).intersection(fc.SYSTEM_IDS)
    if set(groups).intersection(SOURCES):
        systems.add('SERVICE')
    if 'SOUE' in systems:
        systems.add('SOUE_FLOOR')
    if systems.intersection(fc.FIRE):
        systems.add('COMPANION')
    if complete:
        systems.update(('FLOOR', 'ROOM_INFO'))
    rows = fc.build_rows([s for s in fc.SYSTEM_IDS if s in systems])
    for row in rows:
        if row.key == 'floor_param_name':
            row.categories = fc.LV_AND_PANELS + [fc.FIRE_DEVICES, fc.GENERIC]
    if complete:
        label = u'Конструкция проходки'
        spec = fc.ParamSpec('box_host_filter_param', label, label, fc.TEXT, fc.INSTANCE, {})
        rows.append(fc.Row(spec, [], [fc.GENERIC], label, BOX_FILTER, fc.SOURCE_EXAMPLE))
        label = u'Элемент в ОКК'
        spec = fc.ParamSpec('inside_flag_param', label, label, fc.YESNO, fc.INSTANCE, {})
        rows.append(fc.Row(spec, [], ['OST_CableTray', 'OST_CableTrayFitting'],
                           label, INSIDE_FLAG, fc.SOURCE_EXAMPLE))
    return [r for r in rows if r.categories]


def defaults(system, ids, fields):
    """Derive only known keys locally. The model never supplies arbitrary settings."""
    from lowlife import fop_catalog as fc
    rows = [r for r in fc.build_rows([system]) if r.key in fields]
    result = fc.settings_updates(rows).get(system, {})
    if system in ('SS1', 'SOUE_FLOOR'):
        result.setdefault('lot_param_name', u'LL_Лот')
    if system not in SOURCES:
        return result
    label = GROUP_LABEL[system]
    source = BY_CODE[SOURCES[system]]
    result.update(circuit_system_type=source.system, workset_filter_key=label)
    if system == 'SS1':
        result.update(shaft_family_name=asset_name(BY_CODE['shaft']), shaft_param=u'СС')
        for role in ('cross','feed'):
            result[role+'_family'] = asset_name(BY_CODE[role])
            result[role+'_type'] = type_name(BY_CODE[role])
        return result
    if system == 'SCS':
        result['excluded_device_keywords'] = BY_CODE['reserve'].title
    if system in ('SCS','SKUD'):
        result.update(route_param_value=label, route_param_value_riser=label+u' · стояк',
                      device_cable_type_value=u'Труба', panel_keywords=source.title + u', ' + type_name(BY_CODE['panelnode'], system),
                      riser_keywords=BY_CODE['riser'].title,
                      route_label_pipe_format=tr(u'Труба {} м', u'Conduit {} m'),
                      route_label_tray_format=tr(u'Лоток {} м', u'Tray {} m'),
                      route_label_box_format=tr(u'Короб {} м', u'Trunking {} m'),
                      route_label_pipe_open_format=tr(u'Труба откр. {} м', u'Exposed conduit {} m'),
                      controller_workset_keyword=label, controller_type_keyword=source.title)
        for key, code in (('panel','panelnode'),('route','route'),('riser','riser')):
            if code in ids:
                result[key+'_type_id'] = ids[code]
    if system in fc.FIRE:
        result['panel_designation_key'] = source.code.upper()
        # The circuit number is the lookup key across all three disciplines.
        result['circuit_number_format'] = label + u'-{}'
    items = [m for m in MODELS if m.group == system and m.code in ids and 's_'+m.code in ids]
    if items:
        # BuildSkudSchematic resolves this role by its canonical category name.
        names = {m.code: u'Контроллер' if m.code == 'control' else m.title for m in items}
        result.update(schematic_device_categories_text=u'\n'.join(names[m.code] for m in items),
                      schematic_category_type_ids={names[m.code]:ids['s_'+m.code] for m in items},
                      schematic_category_device_type_ids={names[m.code]:[ids[m.code]] for m in items},
                      cabinet_category_name=source.title)
    return result

# Family names are stable across project languages.
TAGS = (
    ('OST_ElectricalEquipmentTags', u'LL_Марка оборудования'),
    ('OST_DataDeviceTags', u'LL_Марка данных'),
    ('OST_SecurityDeviceTags', u'LL_Марка охраны'),
    ('OST_FireAlarmDeviceTags', u'LL_Марка сигнализации'),
    ('OST_CommunicationDeviceTags', u'LL_Марка связи'),
    ('OST_DetailComponentTags', u'LL_Марка схемы'),
    ('OST_GenericModelTags', u'LL_Марка узла'),
    ('OST_CableTrayTags', u'LL_Размер лотка'),
    ('OST_RoomTags', u'LL_Марка помещения'),
)


def door_layout():
    from lowlife import skud_door_layout as layout
    slots, composition = {}, {}
    for side, role, code in (('outer','reader','reader'), ('outer','lock','lock'),
                             ('inner','exit','exit'), ('outer','reed','door')):
        item = BY_CODE[code]
        key = layout.slot_key(side, role)
        slots[key] = dict(layout.default_slot(side, role), families=[asset_name(item)])
        composition[key] = dict(family=asset_name(item), type=type_name(item))
    return dict(slots=slots, access_types=[dict(name=u'LL · СКУД', composition=composition)])


def companion_pairs(ids):
    pairs = {}
    for source, target in (('actuator','damper'), ('manual','address'), ('control','relay')):
        if ids.get(source) and ids.get(target):
            pairs[BY_CODE[target].title] = dict(base_symbol_ids=[ids[source]],
                                               companion_symbol_id=ids[target], offset_side_mm=u'250')
    return dict(pair_names_text=u', '.join(sorted(pairs)), pairs=pairs)
