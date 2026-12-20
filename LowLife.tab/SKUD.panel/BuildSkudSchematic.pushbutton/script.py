# -*- coding: utf-8 -*-
from lowlife.element_ids import id_value
__title__ = u"Структурная\nсхема"
__doc__ = (
    u"Строит и обновляет структурную схему СКУД на отдельном чертёжном виде "
    u"(имя — из настроек). Схемное семейство контроллера ставится один раз "
    u"на контроллер; на каждую точку прохода подбирается группа деталей, "
    u"чей состав устройств совпадает с составом точки прохода. Повторный "
    u"запуск — инкрементальная синхронизация: неизменные точки прохода не "
    u"трогаются (ручная раскладка сохраняется), изменившиеся перерисовываются, "
    u"пропавшие удаляются. Состояние — JSON в служебном параметре вида."
)
__author__ = "Pipers"

import clr
from lowlife.i18n import tr

clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

from Autodesk.Revit.DB import *
from lowlife.dialogs import Forms
from pyrevit import revit, script as pyrevit_script, EXEC_PARAMS
forms = Forms()

from lowlife.geometry import get_element_level
from lowlife.params import get_string_param
from lowlife.scs import safe_element_name
from lowlife.scs_circuits import clean_text_value
from lowlife.skud import collect_controller_devices, parse_category_names
from lowlife.skud_schematic import (
    passage_points_of, signature_of, group_signature, match_group_name,
    category_of_from_type_map, invert_category_device_type_ids,
    invert_category_type_id_strings,
)
from lowlife.skud_schematic_sync import sync_schematic
from lowlife.skud_schematic_manifest import (
    find_schematic_view, load_manifest, save_manifest, empty_manifest,
)
from lowlife import skud_settings
from lowlife.skud_settings import (
    get_settings_interactive, get_settings_silent, get_schematic_category_symbols,
    get_schematic_category_device_type_ids,
    load_passage_point_group_ids, load_schematic_category_type_ids,
)

doc = revit.doc
output = pyrevit_script.get_output()

M_TO_FT = 1.0 / 0.3048
MM_TO_FT = M_TO_FT / 1000.0


def _open_settings():
    edited = get_settings_interactive(doc, keys=[
        "controller_workset_keyword", "controller_type_keyword",
        "excluded_device_keywords", "device_address_param",
        "passage_point_param", "device_marking_param", "schematic_address_param",
        "schematic_layout_gap_m", "schematic_layout_step_mm",
        "schematic_device_categories_text", "schematic_view_name", "layout_param_name",
        "device_uid_param_name", "passage_point_group_ids"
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
    pyrevit_script.exit()


# ------------------------------------------------------------
# НАСТРОЙКИ
# ------------------------------------------------------------

from lowlife.engineering_revit import parameter_settings
settings = parameter_settings(doc, 'SKUD', get_settings_silent())

skud_settings.require(settings, [
    "controller_workset_keyword", "controller_type_keyword",
    "device_address_param",
    "schematic_address_param", "schematic_layout_gap_m", "schematic_layout_step_mm",
    "schematic_device_categories_text",
    "schematic_view_name", "layout_param_name", "device_uid_param_name",
])

CONTROLLER_WORKSET_KEYWORD = settings["controller_workset_keyword"]
CONTROLLER_TYPE_KEYWORD = settings["controller_type_keyword"]
EXCLUDED_DEVICE_KEYWORDS = settings["excluded_device_keywords"]
DEVICE_ADDRESS_PARAM = settings["device_address_param"]
PASSAGE_POINT_PARAM = settings.get("passage_point_param") or u""
DEVICE_MARKING_PARAM = settings.get("device_marking_param") or u""
SCHEMATIC_ADDRESS_PARAM = settings["schematic_address_param"]
SCHEMATIC_SOURCE_UID_PARAM = settings["device_uid_param_name"]
SCHEMATIC_VIEW_NAME = settings["schematic_view_name"]
MANIFEST_PARAM_NAME = settings["layout_param_name"]

LAYOUT_GAP_FT = float(settings["schematic_layout_gap_m"]) * M_TO_FT
FALLBACK_STEP_FT = float(settings["schematic_layout_step_mm"]) * MM_TO_FT   # для no-match

DEVICE_CATEGORY_NAMES = parse_category_names(settings["schematic_device_categories_text"])
if not DEVICE_CATEGORY_NAMES:
    forms.alert(
        tr(u"Не заданы категории устройств схемы (поле «Категории устройств схемы»)."),
        exitscript=True
    )
CONTROLLER_CATEGORY_NAME = next(
    (n for n in DEVICE_CATEGORY_NAMES if n.lower() == u"контроллер"), None
)

from lowlife.engineering_revit import scheme
CATEGORY_SYMBOLS, device_ids = scheme(
    doc, 'SKUD', get_schematic_category_symbols(doc, settings),
    get_schematic_category_device_type_ids(settings), settings.get('designation_param'))
category_of_real = category_of_from_type_map(invert_category_device_type_ids(device_ids))
schematic_ids = load_schematic_category_type_ids()
from lowlife.element_ids import id_value
for category, symbol in CATEGORY_SYMBOLS.items():
    schematic_ids[category] = str(id_value(symbol.Id))
category_of_schematic = category_of_from_type_map(invert_category_type_id_strings(schematic_ids))
# {категория: схемное семейство} — контроллер тоже берётся отсюда, по
# категории «контроллер»; для точек прохода эти семейства нужны только
# в резервной раскладке (когда нет подходящей группы).
# CATEGORY_SYMBOLS resolved together with device_ids above.

if not CONTROLLER_CATEGORY_NAME or CONTROLLER_CATEGORY_NAME not in CATEGORY_SYMBOLS:
    forms.alert(
        tr(u"Не выбрано схемное семейство для категории «контроллер».\n\n"
        u"«Параметры СКУД» → категории устройств схемы → строка «контроллер»."),
        exitscript=True
    )
CONTROLLER_SYMBOL = CATEGORY_SYMBOLS[CONTROLLER_CATEGORY_NAME]

# Категории без выбранного схемного семейства: их устройства не попадут ни
# в чтение состава групп (сигнатура группы соберётся неполной → матча не
# будет), ни в резервную раскладку. Не фатально — но почти наверняка не то,
# что нужно, поэтому в отчёт.
categories_without_symbol = [
    n for n in DEVICE_CATEGORY_NAMES if n not in CATEGORY_SYMBOLS
]

PASSAGE_POINT_GROUP_IDS = load_passage_point_group_ids()
if not PASSAGE_POINT_GROUP_IDS:
    forms.alert(
        tr(u"Не выбраны типовые группы точек прохода.\n\n"
        u"«Параметры СКУД» → «Типовые группы точек прохода»."),
        exitscript=True
    )


# ------------------------------------------------------------
# СИГНАТУРЫ ТИПОВЫХ ГРУПП ТОЧЕК ПРОХОДА
# ------------------------------------------------------------

pp_group_signatures = {}
pp_group_type_by_name = {}
group_read_errors = []

for id_str in PASSAGE_POINT_GROUP_IDS:
    try:
        gt = doc.GetElement(ElementId(int(id_str)))
    except:
        gt = None
    if gt is None:
        continue
    gt_name = safe_element_name(gt) or id_str
    sig, _by = group_signature(doc, gt, category_of_schematic)
    if sig is None:
        group_read_errors.append(gt_name)
        continue
    pp_group_signatures[gt_name] = sig
    pp_group_type_by_name[gt_name] = gt


# ------------------------------------------------------------
# ЖЕЛАЕМОЕ СОСТОЯНИЕ ПО МОДЕЛИ
# ------------------------------------------------------------

def _dev_record(d):
    return {
        "uid": d.UniqueId,
        "id": id_value(d.Id),
        "category": category_of_real(d) or u"",
        "address": clean_text_value(get_string_param(d, DEVICE_ADDRESS_PARAM)) or u"",
    }


controllers_without_address = []
desired_controllers = []

for controller, devices in collect_controller_devices(
    doc, CONTROLLER_WORKSET_KEYWORD, CONTROLLER_TYPE_KEYWORD,
    EXCLUDED_DEVICE_KEYWORDS
):
    addr = clean_text_value(get_string_param(controller, DEVICE_ADDRESS_PARAM))
    if not addr:
        controllers_without_address.append(controller.Name)
        continue
    if not devices:
        continue

    pps = []
    for key, pp_devices in passage_points_of(
        devices, PASSAGE_POINT_PARAM, DEVICE_ADDRESS_PARAM
    ).items():
        sig, uncategorized = signature_of(pp_devices, category_of_real)
        pps.append({
            "key": key,
            "signature": [[c, n] for c, n in sig],
            "uncategorized": uncategorized,
            "matched_group": match_group_name(sig, pp_group_signatures),
            "devices": [_dev_record(d) for d in pp_devices],
        })

    level = get_element_level(doc, controller)
    elevation = level.Elevation if level is not None else 0.0

    desired_controllers.append({
        "uid": controller.UniqueId,
        "id": id_value(controller.Id),
        "address": addr,
        "elevation": elevation,
        "passage_points": pps,
    })

if not desired_controllers:
    forms.alert(tr(u"Не найдено ни одного контроллера с адресом и подключёнными устройствами."),
                exitscript=True)

desired_controllers.sort(key=lambda c: (c["elevation"], c["address"]))


# ------------------------------------------------------------
# ЧЕРТЁЖНЫЙ ВИД + ПРЕДЫДУЩЕЕ СОСТОЯНИЕ
# ------------------------------------------------------------

view, previous_state, name_conflict = find_schematic_view(
    doc, SCHEMATIC_VIEW_NAME, MANIFEST_PARAM_NAME
)

if name_conflict:
    forms.alert(
        tr(u"В проекте есть вид с именем «{}», но это не чертёжный вид. "
        u"Переименуйте его или измените имя в «Параметры СКУД».").format(SCHEMATIC_VIEW_NAME),
        exitscript=True
    )

is_new_view = view is None
drafting_type_id = None

if is_new_view:
    previous_state = empty_manifest()
    for vft in FilteredElementCollector(doc).OfClass(ViewFamilyType).ToElements():
        try:
            if vft.ViewFamily == ViewFamily.Drafting:
                drafting_type_id = vft.Id
                break
        except:
            continue
    if drafting_type_id is None:
        forms.alert(tr(u"В проекте не найден ViewFamilyType для чертёжных видов (Drafting)."),
                    exitscript=True)
else:
    # Несовместимый/битый манифест load_manifest вернёт как empty_manifest()
    # — тогда схема соберётся заново (нерезолвящихся ссылок нет по определению).
    previous_state = load_manifest(view, MANIFEST_PARAM_NAME)


# ------------------------------------------------------------
# СИНХРОНИЗАЦИЯ
# ------------------------------------------------------------

cfg = {
    "category_of_schematic": category_of_schematic,
    "schematic_address_param": SCHEMATIC_ADDRESS_PARAM,
    "device_marking_param": DEVICE_MARKING_PARAM,
    "source_uid_param": SCHEMATIC_SOURCE_UID_PARAM,
    "controller_symbol": CONTROLLER_SYMBOL,
    "pp_group_types_by_name": pp_group_type_by_name,
    "category_symbols": CATEGORY_SYMBOLS,
    "fallback_step_ft": FALLBACK_STEP_FT,
    "layout_gap_ft": LAYOUT_GAP_FT,
}

with revit.Transaction("Sync SKUD Schematic"):
    if is_new_view:
        view = ViewDrafting.Create(doc, drafting_type_id)
        view.Name = SCHEMATIC_VIEW_NAME
        view.Scale = 1

    new_state, report = sync_schematic(doc, view, desired_controllers, previous_state, cfg)
    manifest_saved, manifest_save_error = save_manifest(view, MANIFEST_PARAM_NAME, new_state)
    view_name = view.Name


# ------------------------------------------------------------
# ОТЧЁТ
# ------------------------------------------------------------

if controllers_without_address:
    output.print_md(tr(u"### Контроллеры без адреса, пропущены ({})").format(len(controllers_without_address)))
    for name in controllers_without_address:
        output.print_md(u"- {}".format(name))

if categories_without_symbol:
    output.print_md(tr(u"### Категории без схемного семейства ({})").format(len(categories_without_symbol)))
    output.print_md(
        tr(u"Для этих категорий не выбрано «Схемное семейство» в «Параметры СКУД» — их "
        u"устройства не попадут ни в подбор групп (сигнатура группы соберётся неполной), "
        u"ни в резервную раскладку:")
    )
    for name in categories_without_symbol:
        output.print_md(u"- {}".format(name))

if group_read_errors:
    output.print_md(tr(u"### Не удалось прочитать состав групп ({})").format(len(group_read_errors)))
    output.print_md(tr(u"У этих типов групп нет ни одного размещённого экземпляра — вставьте группу один раз:"))
    for name in group_read_errors:
        output.print_md(u"- {}".format(name))

if report["no_match"]:
    output.print_md(tr(u"### Точки прохода без типовой группы ({})").format(len(report["no_match"])))
    for line in report["no_match"]:
        output.print_md(u"- {}".format(line))

if not manifest_saved:
    output.print_md(
        tr(u"### ⚠ Манифест НЕ сохранён в параметр вида «{}»\n\nПричина: {}.\n\n"
        u"Без него следующий запуск не найдёт эту схему и нарисует всё заново.").format(
            MANIFEST_PARAM_NAME, manifest_save_error)
    )

warn = u"" if manifest_saved else tr(u"\n\nВНИМАНИЕ: манифест не сохранён — см. окно вывода.")

forms.alert(
    tr(u"Готово. Вид: {}\n\n"
    u"Точек прохода: не изменилось {} / перерисовано {} / добавлено {} / удалено {}\n"
    u"Контроллеров: добавлено {} / удалено {}\n"
    u"Нерезолвившихся ссылок на схемные элементы: {}\n"
    u"Точек прохода без типовой группы: {}\n"
    u"Категорий без схемного семейства: {}\n"
    u"Контроллеров без адреса (пропущено): {}{}").format(
        view_name,
        report["pp_unchanged"], report["pp_redrawn"], report["pp_created"], report["pp_removed"],
        report["controllers_created"], report["controllers_removed"],
        report["stale_refs"],
        len(report["no_match"]),
        len(categories_without_symbol),
        len(controllers_without_address),
        warn,
    )
)
