# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
__title__ = u"Маршрут\nцепи"
__doc__ = (
    u"Показывает маршрут выбранной цепи СКУД на модели — для визуальной "
    u"проверки, что маршрут выбран правильно. Выберите устройство, входящее "
    u"в интересующую цепь (если оно состоит в нескольких цепях — предложит "
    u"выбрать нужную из списка). Строит временную линию (Detail Line на "
    u"активном виде) через устройство, узлы/стояки маршрута (по данным "
    u"параметра «Маршрут цепи», записанного кнопкой «Длины и маркировка») и "
    u"контроллер, и выделяет все эти элементы в модели. Для устройств рядом "
    u"с контроллером (когда цепь посчитана по катетам, без узлов маршрута) "
    u"строит прямую линию устройство -> контроллер. Вид сам масштабируется, "
    u"чтобы весь маршрут поместился целиком. Линия временная: "
    u"удаляется сама через несколько секунд, а также при повторном запуске "
    u"кнопки (в т.ч. кнопки СКС/СПС с той же функцией) — прошлая линия "
    u"удаляется в любом случае."
)
__author__ = "Pipers"

import clr
from lowlife.i18n import tr

clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory, ElementId, ViewType

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()

from lowlife.geometry import get_point
from lowlife.circuit_builtins import circuit_panel_name
from lowlife.params import get_string_param
from lowlife.scs import is_excluded_device
from lowlife import skud_settings
from lowlife.skud_settings import get_settings_interactive, get_settings_silent
from lowlife.scs_circuits import norm, clean_text_value, parse_route_path
from lowlife.route_preview import pick_circuit, create_route_lines, select_elements, schedule_preview_cleanup, zoom_to_fit_points

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView


def _open_settings():
    edited = get_settings_interactive(doc, keys=[
        "route_type_id", "riser_type_id", "circuit_route_param",
        "addr_param_name", "excluded_device_keywords"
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


if view.ViewType == ViewType.ThreeD:
    forms.alert(
        tr(u"Временная линия маршрута — это Detail Line, она не поддерживается "
        u"на 3D-виде. Переключитесь на план (или другой 2D-вид) и запустите "
        u"кнопку заново."),
        exitscript=True
    )


# ------------------------------------------------------------
# НАСТРОЙКИ
# ------------------------------------------------------------

settings = get_settings_silent()

skud_settings.require(settings, [
    "route_type_id", "riser_type_id", "circuit_route_param"
])
# addr_param_name здесь не проверяется отдельно — её наличие/привязку в
# проекте проверяет и чинит кнопка «Параметры СКУД» (SetupParameters).

ADDR_PARAM = settings["addr_param_name"]
ROUTE_TYPE_ID = ElementId(int(settings["route_type_id"]))
RISER_TYPE_ID = ElementId(int(settings["riser_type_id"]))
CIRCUIT_ROUTE_PARAM = settings["circuit_route_param"]
EXCLUDED_DEVICE_KEYWORDS = settings["excluded_device_keywords"]


# ------------------------------------------------------------
# ВЫБОР ЦЕПИ
# ------------------------------------------------------------

picked, circuit = pick_circuit(
    uidoc, doc, tr(u"Выберите устройство, входящее в интересующую цепь СКУД")
)


# ------------------------------------------------------------
# ТОЧКИ МАРШРУТА: УСТРОЙСТВО -> УЗЛЫ/СТОЯКИ -> КОНТРОЛЛЕР
# ------------------------------------------------------------
# Пустой параметр «Маршрут цепи» — не ошибка, а штатный случай для
# устройств рядом с контроллером (CalcSkudLengths считает такие по
# катетам, без узлов маршрута, и пишет туда ""). Для них строим прямую
# линию устройство -> контроллер.

route_text = clean_text_value(get_string_param(circuit, CIRCUIT_ROUTE_PARAM))
route_addrs = parse_route_path(route_text) if route_text else []
is_near_controller = not route_addrs

panel_name = norm(circuit_panel_name(circuit))

panel_el = None
if panel_name:
    all_panels = FilteredElementCollector(doc) \
        .OfCategory(BuiltInCategory.OST_ElectricalEquipment) \
        .WhereElementIsNotElementType() \
        .ToElements()
    for p in all_panels:
        if norm(p.Name) == panel_name:
            panel_el = p
            break

try:
    raw_devs = [x for x in circuit.Elements if panel_el is None or x.Id != panel_el.Id]
except:
    raw_devs = []

normal_devs = [d for d in raw_devs if not is_excluded_device(d, EXCLUDED_DEVICE_KEYWORDS)]
dev_el = normal_devs[0] if normal_devs else picked

nodes_by_addr = {}
all_generic = FilteredElementCollector(doc) \
    .OfCategory(BuiltInCategory.OST_GenericModel) \
    .WhereElementIsNotElementType() \
    .ToElements()

for e in all_generic:
    if e.GetTypeId() not in (ROUTE_TYPE_ID, RISER_TYPE_ID):
        continue
    addr = clean_text_value(get_string_param(e, ADDR_PARAM))
    if addr:
        nodes_by_addr[addr] = e

route_elements = []
if dev_el is not None:
    route_elements.append(dev_el)

missing_addrs = []
for addr in route_addrs:
    el = nodes_by_addr.get(addr)
    if el is None:
        missing_addrs.append(addr)
        continue
    route_elements.append(el)

if panel_el is not None:
    route_elements.append(panel_el)

points = []
for el in route_elements:
    pt = get_point(el)
    if pt is not None:
        points.append(pt)

if len(points) < 2:
    forms.alert(
        tr(u"Недостаточно данных, чтобы построить маршрут (найдено точек: {}). "
        u"Сначала запустите кнопку «Длины и маркировка».").format(len(points)),
        exitscript=True
    )


# ------------------------------------------------------------
# ПОСТРОЕНИЕ ЛИНИИ + ВЫДЕЛЕНИЕ
# ------------------------------------------------------------

with revit.Transaction(tr(u"Показать маршрут цепи СКУД")):
    created_ids = create_route_lines(doc, view, points)

select_elements(uidoc, route_elements, created_ids)
zoom_to_fit_points(uidoc, view, points)
schedule_preview_cleanup(uidoc.Application, doc, created_ids)

forms.alert(
    tr(u"Готово.\n\n"
    u"Цепь: {}\n"
    u"{}"
    u"Элементов в маршруте: {}\n"
    u"Построено отрезков линии: {}\n"
    u"Не найдено узлов по адресу: {}\n\n"
    u"{}"
    u"Устройство, узлы и контроллер выделены в модели.").format(
        norm(circuit.Name) or id_value(circuit.Id),
        tr(u"Рядом с контроллером — прямая линия (без узлов маршрута)\n") if is_near_controller else u"",
        len(route_elements),
        len(created_ids),
        len(missing_addrs),
        (tr(u"Не найдены (удалены/на другом виде): {}\n\n").format(u", ".join(missing_addrs)) if missing_addrs else u"")
    )
)
