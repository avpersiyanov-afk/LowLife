# -*- coding: utf-8 -*-
__title__ = u"Цепь\n(общее)"
__doc__ = (
    u"Строит произвольные электрические цепи «панель → устройства» по "
    u"настройкам. Сначала выберите панель на плане или найдите её по имени "
    u"в списке. Затем выберите устройства рамкой и уточните выбор кликами. "
    u"Выбор отфильтрован — нельзя случайно захватить аннотации, связанные "
    u"файлы, оси, уровни, текст, линии детализации и обобщённые модели.\n\n"
    u"Тип цепи берётся из настроек (а если там пусто — по коннектору "
    u"устройства, запасной вариант Data). Кабель (строка справочника) "
    u"проставляется в параметр цепи из настроек, если он там выбран "
    u"(необязательно). Параметру цепи «Имя нагрузки» присваивается значение, "
    u"собранное из параметров подключаемого устройства по списку имён через "
    u"разделитель (один параметр в списке = одиночный источник; для каждого "
    u"имени сначала берётся параметр экземпляра, затем — типа).\n\n"
    u"Режим — в настройках: либо отдельная цепь на каждое устройство (у "
    u"каждой своё имя нагрузки), либо все устройства в одну общую цепь (имя "
    u"нагрузки при этом не заполняется).\n\n"
    u"Shift+клик — настройки этой кнопки."
)
__author__ = "Pipers"

from lowlife.dialogs import Forms
from pyrevit import revit, script as pyrevit_script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr

from lowlife.manual_circuits import choose_panel_and_devices
from lowlife import generic_circuits_settings
from lowlife.generic_circuits_settings import get_settings_silent, get_settings_interactive
from lowlife.generic_circuits import get_conductor_id, build_generic_circuits

doc = revit.doc
uidoc = revit.uidoc


def _open_settings():
    edited = get_settings_interactive(doc)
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
    pyrevit_script.exit()


settings = get_settings_silent()

generic_circuits_settings.require(settings, [
    "circuit_system_type"
])

conductor_id = get_conductor_id(doc, settings)

panel_el, device_els = choose_panel_and_devices(uidoc, doc, strict=True)
if not device_els:
    pyrevit_script.exit()

created, errors = build_generic_circuits(doc, panel_el, device_els, conductor_id, settings)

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
