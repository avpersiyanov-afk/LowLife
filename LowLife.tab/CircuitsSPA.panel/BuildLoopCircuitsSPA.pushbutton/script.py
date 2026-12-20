# -*- coding: utf-8 -*-
__title__ = u"Цепи\nшлейфов СПА"
__doc__ = (
    u"Создаёт по одной электрической цепи на каждый шлейф СПА и подключает "
    u"её к своей панели. Шлейф определяется по адресу устройства вида "
    u"\"панель.шлейф.номер\" (например 3.1.2) — та же логика, что у кнопки "
    u"«Цепи шлейфов СПС», но ищет панели и устройства в рабочем наборе с "
    u"ключевым словом «СПА» (у СПС — «СПС»), настройки у систем раздельные. "
    u"Сопутствующие устройства категории «Электроприборы» (РМ/АМ/МДУ, "
    u"подключённые рядом с устройствами СПА) в сборе устройств не участвуют "
    u"— это не адресные устройства шлейфа. Каждой созданной цепи сразу "
    u"проставляется режим траектории «Все устройства» и, по получившейся "
    u"длине (Revit Length x коэффициент запаса, округление до целого), "
    u"«Длина проводника» и «Способ прокладки»."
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

from lowlife import fire_alarm_settings
from lowlife.fire_alarm_buttons import build_loop_circuits

fire_alarm_settings.set_system("SPA")

doc = revit.doc


def _open_settings():
    edited = fire_alarm_settings.get_settings_interactive(doc, keys=[
        "workset_filter_key",
        "designation_param", "device_address_param", "panel_designation_key",
        "excluded_device_keywords", "isolator_keyword",
        "circuit_number_param", "circuit_number_format",
        "circuit_system_type",
        "wire_length_param", "length_coef",
        "route_method_param", "route_label_pipe_format",
        "wire_catalog_marker_param", "category_wire_type_ids",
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


settings = fire_alarm_settings.get_settings_silent()

fire_alarm_settings.require(settings, [
    "workset_filter_key",
    "designation_param", "device_address_param", "panel_designation_key",
    "circuit_number_param", "circuit_number_format",
    "circuit_system_type",
])

build_loop_circuits(doc, settings)
