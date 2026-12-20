# -*- coding: utf-8 -*-

from lowlife.element_ids import id_value
__title__ = u"Зоны\nобзора"
__doc__ = (
    u"Строит зону обзора выбранных видеокамер на активном виде "
    u"(область заливки), обрезая её по границе помещения из связанной "
    u"модели.\n\n"
    u"Порядок: сначала кнопка, потом выбор камер — фильтр выбора "
    u"пропускает только «Охранную сигнализацию». Горизонтальный и "
    u"вертикальный угол обзора — ВСЕГДА расчётные, из фокусного "
    u"расстояния объектива и формата матрицы (не вписываются вручную); "
    u"дальность, высота установки и наклон берутся из параметров камеры "
    u"(имена — в настройках). Повторный запуск перерисовывает зоны тех же "
    u"камер, не плодя дубли.\n\n"
    u"Shift+клик — настройки (имена параметров, учёт высоты установки, "
    u"обрезка по помещению, зоны DORI)."
)
__author__ = "Pipers"

from lowlife.dialogs import Forms
from pyrevit import revit, script, EXEC_PARAMS
forms = Forms()
from lowlife.i18n import tr

from Autodesk.Revit.DB import (
    ViewPlan, ViewDrafting, BuiltInCategory, BuiltInParameter, Element
)
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

from lowlife import sot_fov

doc = revit.doc
uidoc = revit.uidoc


def _open_settings():
    edited = sot_fov.get_settings_interactive()
    forms.alert(
        tr(u"Отменено, настройки не изменены.") if edited is None
        else tr(u"Настройки зон обзора сохранены.")
    )


_OK_STATUSES = (u"ok", u"ok_no_room", u"ok_clip_failed")

_STATUS_RU = {
    u"ok": tr(u"построена"),
    u"ok_no_room": tr(u"построена (без обрезки — помещение не найдено)"),
    u"ok_clip_failed": tr(u"построена (без обрезки — обрезка дала пустой контур)"),
    u"no_location": tr(u"нет точки вставки (LocationPoint)"),
    u"no_optics": tr(u"нельзя посчитать угол обзора (фокусное/матрица)"),
    u"no_distance_param": tr(u"нет параметра дальности"),
    u"bad_geometry": tr(u"вырожденная геометрия"),
    u"create_failed": tr(u"ошибка создания области заливки"),
    u"no_fill_type": tr(u"в проекте нет типа области заливки"),
}


def _cam_label(cam):
    if cam is None:
        return u""
    parts = []
    try:
        parts.append(Element.Name.GetValue(cam))
    except Exception:
        pass
    try:
        mp = cam.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)
        mv = mp.AsString() if mp is not None else None
        if mv and mv.strip():
            parts.append(tr(u"марка {}").format(mv.strip()))
    except Exception:
        pass
    return u" · ".join(p for p in parts if p)


def _report(results):
    output = script.get_output()
    output.print_md(tr(u"# Зоны обзора — отчёт ({} камер)").format(len(results)))

    ok_n = 0
    bad_n = 0
    for cam, status, detail in results:
        is_ok = status in _OK_STATUSES
        ok_n += 1 if is_ok else 0
        bad_n += 0 if is_ok else 1

        try:
            link = output.linkify(cam.Id) if cam is not None else u"—"
        except Exception:
            link = u"[{}]".format(id_value(cam.Id) if cam is not None else u"—")

        marker = u"OK  " if status == u"ok" else (u"~   " if is_ok else u"FAIL")
        print(u"{}  {}  {}  —  {}: {}".format(
            marker, link, _cam_label(cam),
            _STATUS_RU.get(status, status), detail or u""
        ))

    output.print_md(u"---")
    output.print_md(tr(u"**Построено: {}  ·  Не построено: {}**").format(ok_n, bad_n))
    if bad_n:
        output.print_md(tr(u"_Клик по ссылке в строке — выделить камеру в модели._"))


# --- Shift+клик -> настройки ------------------------------------------
try:
    config_mode = bool(EXEC_PARAMS.config_mode)
except Exception:
    config_mode = False

if config_mode:
    _open_settings()
    script.exit()


# --- обычный запуск --------------------------------------------------
settings = sot_fov.get_settings_silent()
sot_fov.require(settings, ["distance_param_name", "focal_length_param_name", "zone_tag"])

_has_sensor = bool((settings.get("sensor_format") or u"").strip()
                   or (settings.get("sensor_format_param_name") or u"").strip())
if not _has_sensor:
    forms.alert(
        tr(u"В настройках не задан формат матрицы — он нужен вместе с "
        u"фокусным расстоянием, чтобы посчитать угол обзора: заполните "
        u"«Формат матрицы» (общий на все камеры) или «Параметр формата "
        u"матрицы» (на самой камере).\n\n"
        u"Откройте настройки: Shift+клик по кнопке «Зоны обзора»."),
        exitscript=True
    )

view = doc.ActiveView
if not isinstance(view, (ViewPlan, ViewDrafting)):
    forms.alert(
        tr(u"Активируйте план (этажа или потолка) либо чертёжный вид.\n"
        u"На 3D-виде, разрезе, фасаде и листе зона обзора не строится."),
        exitscript=True
    )

cat_ids = sot_fov.resolve_category_ids(
    doc, settings.get("camera_categories") or u"OST_SecurityDevices"
)
if not cat_ids:
    cat_ids = {int(BuiltInCategory.OST_SecurityDevices)}

try:
    refs = uidoc.Selection.PickObjects(
        ObjectType.Element,
        sot_fov.CategorySelectionFilter(cat_ids),
        tr(u"Выберите видеокамеры, затем Enter (фильтр — категории из настроек)")
    )
except OperationCanceledException:
    forms.alert(tr(u"Выбор отменён, ничего не построено."), exitscript=True)

cameras = [doc.GetElement(r) for r in refs]
cameras = [c for c in cameras if c is not None]

if not cameras:
    forms.alert(
        tr(u"Не выбрано ни одной камеры.\n\n"
        u"Если камеры не выделялись вовсе — они не в тех категориях, что "
        u"заданы в настройках («Категории камер для фильтра выбора»). "
        u"Посмотрите категорию семейства камеры в свойствах и впишите её "
        u"в настройки (Shift+клик)."),
        exitscript=True
    )

with revit.Transaction(tr(u"СОТ: зоны обзора камер")):
    results = sot_fov.build_fov_zones(doc, cameras, view, settings)

_report(results)
