# -*- coding: utf-8 -*-
__title__ = u"Цепи\nизолятор-устройства СПС"
__doc__ = (
    u"Строит электрические цепи между изолятором и выбранными устройствами "
    u"пожарной сигнализации: выберите устройства и изолятор («Электрооборудование») "
    u"вместе одним выбором — среди выбранного должен быть ровно один изолятор. "
    u"После подтверждения (Enter/«Готово») цепи строятся сразу, и кнопка тут же "
    u"предлагает выбрать следующий набор — повторный запуск кнопки не нужен, "
    u"выбор заканчивается по Esc. "
    u"Все выбранные устройства ручного пуска (с «ручной» в имени типа — ИПР) "
    u"объединяются в одну общую цепь (в одной цепи может быть несколько ИПР), "
    u"остальные выбранные устройства — во вторую общую цепь. У изолятора "
    u"максимум 2 цепи — «ручная» и «автоматическая»."
)
__author__ = "Pipers"

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr

from lowlife import fire_alarm_settings
from lowlife.fire_alarm_isolator_circuits import (
    pick_devices_and_isolator, build_isolator_device_circuits
)

fire_alarm_settings.set_system("SPS")

doc = revit.doc
uidoc = revit.uidoc


def _open_settings():
    edited = fire_alarm_settings.get_settings_interactive(doc, keys=[
        "designation_param", "device_address_param",
        "circuit_system_type",
        "wire_length_param", "length_coef",
        "route_method_param", "route_label_pipe_format",
        "wire_mark_param", "wire_line_family_filter",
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
    "designation_param", "device_address_param",
    "circuit_system_type",
])

all_created = []
all_errors = []

device_els, isolator_el = pick_devices_and_isolator(uidoc, doc)

while device_els is not None:
    created, error = build_isolator_device_circuits(doc, device_els, isolator_el, settings)
    all_created.extend(created)
    if error:
        all_errors.append(error)

    device_els, isolator_el = pick_devices_and_isolator(uidoc, doc)

if not all_created and not all_errors:
    forms.alert(tr(u"Операция отменена. Цепи не созданы."))
elif all_errors and not all_created:
    forms.alert(u"\n\n".join(all_errors), exitscript=True)
elif all_errors:
    forms.alert(tr(u"Создано цепей: {}. Есть ошибки:\n\n{}").format(len(all_created), u"\n\n".join(all_errors)))
else:
    forms.alert(tr(u"Готово. Создано цепей: {}.").format(len(all_created)))
