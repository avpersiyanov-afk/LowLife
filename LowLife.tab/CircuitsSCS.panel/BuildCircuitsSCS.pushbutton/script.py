# -*- coding: utf-8 -*-
__title__ = u"Цепи\nСКС"
__doc__ = (
    u"Строит электрические цепи СКС между панелью и устройствами. Сначала "
    u"выберите панель на плане или найдите её по имени в списке. Затем "
    u"выберите устройства рамкой и уточните выбор кликами. "
    u"На каждый электрический коннектор устройства создаётся отдельная "
    u"электрическая цепь, подключённая напрямую к панели («домашний прогон», "
    u"без промежуточных узлов и адресации) — у обычных устройств коннектор "
    u"один, у устройств с несколькими (например розетка с двумя гнёздами "
    u"RJ-45 в одном экземпляре) создаётся по цепи на каждый. Тип цепи "
    u"определяется автоматически по электрическому коннектору устройства "
    u"(как при ручном создании цепи в Revit), Data — только запасной "
    u"вариант, если определить не удалось. Проводнику каждой цепи "
    u"проставляется значение, выбранное заранее в настройках («Параметры "
    u"СКС», раздел «Проводник для цепей СКС»), а параметру «Имя нагрузки» — "
    u"«Обозначение» типа устройства + «Адрес устройства» (для устройств с "
    u"несколькими коннекторами — с суффиксом -1/-2 по номеру цепи).\n\n"
    u"Shift+клик — настройки этой кнопки."
)
__author__ = "Pipers"

from lowlife.dialogs import Forms
from pyrevit import revit, script as pyrevit_script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr

from lowlife.manual_circuits import choose_panel_and_devices
from lowlife.scs_manual_circuits import get_conductor_id, build_scs_manual_circuits
from lowlife import scs_settings
from lowlife.scs_settings import get_settings_silent

doc = revit.doc
uidoc = revit.uidoc


def _open_settings():
    edited = scs_settings.get_settings_interactive(doc, keys=[
        "conductor_type_id", "designation_param", "device_address_param",
        "wire_catalog_marker_param"
    ])
    forms.alert(
        tr(u"Отменено, настройки не изменены.") if edited is None
        else tr(u"Настройки сохранены.")
    )


# --- Shift+клик -> настройки ------------------------------------------
try:
    config_mode = bool(EXEC_PARAMS.config_mode)
except Exception:
    config_mode = False

if config_mode:
    _open_settings()
    pyrevit_script.exit()


settings = get_settings_silent()

scs_settings.require(settings, [
    "conductor_type_id", "designation_param", "device_address_param"
])

conductor_id = get_conductor_id(doc, settings)

panel_el, device_els = choose_panel_and_devices(uidoc, doc)
if not device_els:
    pyrevit_script.exit()

created, errors = build_scs_manual_circuits(doc, panel_el, device_els, conductor_id, settings)

if errors:
    output = pyrevit_script.get_output()
    output.print_md(tr(u"### Ошибки ({})").format(len(errors)))
    for line in errors[:200]:
        output.print_md(u"- {}".format(line))

forms.alert(
    tr(u"Готово.\n\nУстройств выбрано: {}\nЦепей создано: {}\nОшибок: {}\n\n{}").format(
        len(device_els), created, len(errors),
        tr(u"Подробности — в окне вывода pyRevit.") if errors else u""
    )
)
