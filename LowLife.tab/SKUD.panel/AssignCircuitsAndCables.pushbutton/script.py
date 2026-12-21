# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
__title__ = u"Цепи\nи кабели"
__doc__ = (
    u"Находит контроллеры СКУД и их цепи, назначает подключённым устройствам "
    u"адрес по маске \"адрес контроллера.N\", выбирает тип проводника по "
    u"категории устройства (из настроек СКУД), пишет имя нагрузки и "
    u"маркирует контроллеры."
)
__author__ = "Pipers"

import clr
from lowlife.i18n import tr

clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

from Autodesk.Revit.DB import *
from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()

from lowlife.params import get_string_param, set_param_any, set_element_id_param
from lowlife.circuit_builtins import circuit_panel_name, set_circuit_load_name, set_circuit_wire_type
from lowlife.scs import is_excluded_device
from lowlife.scs_circuits import norm, clean_text_value, make_load_name
from lowlife.skud import is_controller, category_by_type_id
from lowlife import skud_settings
from lowlife.skud_settings import (
    get_settings_interactive, get_settings_silent, get_schematic_category_device_type_ids,
    get_schematic_category_wire_type_elem_ids
)

doc = revit.doc


def _open_settings():
    edited = get_settings_interactive(doc, keys=[
        "controller_workset_keyword", "controller_type_keyword",
        "excluded_device_keywords", "device_address_param",
        "designation_param", "controller_marking_param",
        "schematic_device_categories_text", "wire_catalog_marker_param"
    ])
    forms.alert(
        tr(u"Отменено, настройки не изменены.") if edited is None
        else tr(u"Настройки сохранены.")
    )


try:
    config_mode = bool(EXEC_PARAMS.config_mode)
except Exception:
    config_mode = False

if config_mode:
    _open_settings()
    script.exit()


# ------------------------------------------------------------
# НАСТРОЙКИ
# ------------------------------------------------------------

settings = get_settings_silent()

skud_settings.require(settings, [
    "controller_workset_keyword", "controller_type_keyword",
    "device_address_param", "designation_param",
    "controller_marking_param", "schematic_device_categories_text"
])

CONTROLLER_WORKSET_KEYWORD = settings["controller_workset_keyword"]
CONTROLLER_TYPE_KEYWORD = settings["controller_type_keyword"]
EXCLUDED_DEVICE_KEYWORDS = settings["excluded_device_keywords"]

DEVICE_ADDRESS_PARAM = settings["device_address_param"]
TYPE_CODE_PARAM = settings["designation_param"]
CONTROLLER_MARKING_PARAM = settings["controller_marking_param"]

CATEGORY_DEVICE_TYPE_IDS = get_schematic_category_device_type_ids(settings)
CATEGORY_WIRE_TYPE_IDS = get_schematic_category_wire_type_elem_ids(doc, settings)

from lowlife.engineering_revit import cable_selector
select_cable = cable_selector(doc)
if select_cable is None and (not CATEGORY_DEVICE_TYPE_IDS or not CATEGORY_WIRE_TYPE_IDS):
    forms.alert(
        tr(u"Не заданы категории устройств с типом проводника.\n\n"
        u"В настройках СКУД, в разделе «Категории устройств схемы», для "
        u"каждой категории выберите реальные типы устройств и тип "
        u"проводника."),
        exitscript=True
    )


# ------------------------------------------------------------
# КОНТРОЛЛЕРЫ
# ------------------------------------------------------------

all_equipment = FilteredElementCollector(doc) \
    .OfCategory(BuiltInCategory.OST_ElectricalEquipment) \
    .WhereElementIsNotElementType() \
    .ToElements()

controllers = [
    e for e in all_equipment
    if is_controller(e, CONTROLLER_WORKSET_KEYWORD, CONTROLLER_TYPE_KEYWORD)
]

if not controllers:
    forms.alert(
        tr(u"Не найдено ни одного контроллера (рабочий набор содержит «{}», "
        u"имя типа содержит «{}»).").format(CONTROLLER_WORKSET_KEYWORD, CONTROLLER_TYPE_KEYWORD),
        exitscript=True
    )

all_circuits = FilteredElementCollector(doc) \
    .OfCategory(BuiltInCategory.OST_ElectricalCircuit) \
    .WhereElementIsNotElementType() \
    .ToElements()

circuits_by_controller_name = {}
for c in all_circuits:
    panel_name = norm(circuit_panel_name(c))
    if panel_name:
        circuits_by_controller_name.setdefault(panel_name, []).append(c)


# ------------------------------------------------------------
# ОСНОВНОЙ ПРОХОД
# ------------------------------------------------------------

processed_controllers = 0
processed_circuits = 0
no_device = 0
no_controller_addr = 0
addresses_written = 0
load_names_written = 0
cables_written = 0
markings_written = 0
no_cable_match = []

with revit.Transaction("Assign SKUD Circuits And Cables"):

    for controller in sorted(controllers, key=lambda x: (norm(x.Name) or u"", id_value(x.Id))):
        controller_name = norm(controller.Name)

        controller_addr = clean_text_value(get_string_param(controller, DEVICE_ADDRESS_PARAM))
        if not controller_addr:
            no_controller_addr += 1
            continue

        if set_param_any(controller, CONTROLLER_MARKING_PARAM, controller_addr):
            markings_written += 1

        processed_controllers += 1

        controller_circuits = circuits_by_controller_name.get(controller_name, [])
        controller_circuits.sort(key=lambda x: (norm(x.Name) or u"", id_value(x.Id)))

        device_index = 1

        for c in controller_circuits:
            try:
                raw_devs = [x for x in c.Elements if x.Id != controller.Id]
            except:
                continue

            normal_devs = [d for d in raw_devs if not is_excluded_device(d, EXCLUDED_DEVICE_KEYWORDS)]

            if not normal_devs:
                no_device += 1
                continue

            dev = normal_devs[0]
            processed_circuits += 1

            device_addr = u"{}.{}".format(controller_addr, device_index)
            device_index += 1

            if set_param_any(dev, DEVICE_ADDRESS_PARAM, device_addr):
                addresses_written += 1

            type_el = None
            try:
                type_el = doc.GetElement(dev.GetTypeId())
            except:
                pass

            type_code = clean_text_value(get_string_param(type_el, TYPE_CODE_PARAM)) if type_el else None
            load_name = make_load_name(type_code, device_addr)

            if load_name and set_circuit_load_name(c, load_name):
                load_names_written += 1

            device_category = category_by_type_id(dev, CATEGORY_DEVICE_TYPE_IDS)
            wire_type_id = CATEGORY_WIRE_TYPE_IDS.get(device_category) if device_category else None

            if select_cable is not None:
                wire_type_id = select_cable(dev, wire_type_id, len(normal_devs)==1, circuit=c)
            if wire_type_id is not None:
                if set_circuit_wire_type(doc, c, wire_type_id):
                    cables_written += 1
            else:
                no_cable_match.append(
                    tr(u"Цепь «{}» (контроллер {}, устройство ID {}) — не найдена категория/тип проводника.").format(
                        norm(c.Name) or id_value(c.Id), controller_name, id_value(dev.Id)
                    )
                )


# ------------------------------------------------------------
# ОТЧЁТ
# ------------------------------------------------------------

if no_cable_match:
    from pyrevit import script as pyrevit_script
    output = pyrevit_script.get_output()
    output.print_md(tr(u"### Цепи без найденной категории/типа проводника ({})").format(len(no_cable_match)))
    for line in no_cable_match:
        output.print_md(u"- {}".format(line))

forms.alert(
    tr(u"Готово.\n\n"
    u"Контроллеров найдено: {}\n"
    u"Обработано контроллеров (есть адрес): {}\n"
    u"Нет адреса у контроллера: {}\n\n"
    u"Обработано цепей: {}\n"
    u"Нет устройства в цепи: {}\n\n"
    u"Адресов устройств записано: {}\n"
    u"Имён нагрузки записано: {}\n"
    u"Типов кабеля записано: {}\n"
    u"Маркировок контроллеров записано: {}\n"
    u"Не найдена категория/тип проводника: {}\n\n"
    u"{}").format(
        len(controllers),
        processed_controllers,
        no_controller_addr,
        processed_circuits,
        no_device,
        addresses_written,
        load_names_written,
        cables_written,
        markings_written,
        len(no_cable_match),
        tr(u"Подробности — в окне вывода pyRevit.") if no_cable_match else u""
    )
)
