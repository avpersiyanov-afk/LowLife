# -*- coding: utf-8 -*-
"""Accepted registry snapshot. Conditions come from column J, topics from S."""

from collections import OrderedDict
import re

from lowlife.documentation_check_core import CheckOption, contains, excluded
from lowlife.i18n import N_, tr
from lowlife.link_datums_core import loose_name


REGISTRY = (
    ("SKUD-013", N_(u"ПБ · СКУД и СДС"),
     N_(u"РМ в СПА для каждого контроллера и УРД в его цепи")),
    ("SPS-004", N_(u"ПБ · СПС"),
     N_(u"Резерв АЛС 30 % из 240 устройств, не более 168 занятых")),
    ("SPS-023", N_(u"ПБ · СПС"),
     N_(u"Обозначения устройств СПС в модели и на схемах")),
    ("SPA-003", N_(u"ПБ · СПА"),
     N_(u"Имена панелей ШУВ из ЭОМ и соответствие EF в модели")),
    ("SPA-004", N_(u"ПБ · СПА"),
     N_(u"Задания ОВ, АК и ЭОМ и подключение к нашему оборудованию")),
    ("SPA-005", N_(u"ПБ · СПА"),
     N_(u"Свободное пространство перед оборудованием на 200 мм и вниз, просмотр в 3D")),
    ("SPA-010", N_(u"ПБ · СПА"),
     N_(u"Наличие МС в СПА и подключение к ТШ")),
    ("SPA-011", N_(u"ПБ · СПА"),
     N_(u"ИВЭПР со словом «адресные» в имени типа")),
    ("SPA-012", N_(u"ПБ · СПА"),
     N_(u"ШПК из АР и ВК и местное устройство у каждого шкафа")),
    ("SPA-013", N_(u"ПБ · СПА"),
     N_(u"СПЖ из ПТ и местные устройства на тех же местах")),
    ("SPA-014", N_(u"ПБ · СПА"),
     N_(u"Задвижки из ПТ и местные устройства на тех же местах")),
    ("SPA-017", N_(u"ПБ · СПА"),
     N_(u"Задания клапанов ОВ, местные клапаны и их цепи адресных устройств АЛС")),
    ("SPA-018", N_(u"ПБ · СПА"),
     N_(u"Ворота и шторы из АР и соответствующие местные семейства")),
    ("SPA-019", N_(u"ПБ · СПА"),
     N_(u"СМК у дверей в помещения с ПБЗ в имени")),
    ("SPA-026", N_(u"ПБ · СПА"),
     N_(u"Устройства с УДП в имени типа на линиях АЛС")),
    ("SPA-030", N_(u"ПБ · СПА"),
     N_(u"Число лифтов АР и подключений ШУЛ в СПА")),
    ("SPA-031", N_(u"ПБ · СПА"),
     N_(u"Отобранные спринклеры ПТ и их подключения в СПА")),
    ("SPA-039", N_(u"ПБ · СПА"),
     N_(u"Марки с текстом АЛС на планах")),
    ("SPA-041", N_(u"ПБ · СПА"),
     N_(u"Обозначения оборудования комплекта СПА в модели и на схемах")),
    ("SOUE-003", N_(u"ПБ · СОУЭ"),
     N_(u"Звуковые оповещатели в помещениях на уровнях техпространств")),
    ("SOUE-004", N_(u"ПБ · СОУЭ"),
     N_(u"Звуковое устройство в цепи МПТ и семейство в том же помещении")),
    ("SOUE-006", N_(u"ПБ · СОУЭ"),
     N_(u"Более одного оповещателя в жилом лоте площадью свыше 150 м²")),
    ("SOUE-007", N_(u"ПБ · СОУЭ"),
     N_(u"Один оповещатель в прихожей каждого лота")),
    ("SOUE-014", N_(u"ПБ · СОУЭ"),
     N_(u"Семейства ССМГН в помещениях СУ МГН")),
    ("SOUE-020", N_(u"ПБ · СОУЭ"),
     N_(u"Токи ИВЭПР и приборов при 12/24 В, потери, резерв и 60 минут светового оповещения")),
    ("SOUE-022", N_(u"ПБ · СОУЭ"),
     N_(u"Мощности устройств СОУЭ, автономность ИБП и проводник цепи")),
    ("SOUE-025", N_(u"ПБ · СОУЭ"),
     N_(u"Таблица зон оповещения на схеме")),
    ("GEN-049", N_(u"Планы и привязки"),
     N_(u"Хотя бы один размер между осями")),
    ("GEN-012", N_(u"Маркировка и выноски"),
     N_(u"Наличие марки у каждого семейства оборудования на виде")),
    ("SKS-030", N_(u"Согласованность документации"),
     N_(u"Шкафы АК на видах СКС и имена панелей без отметки задания")),
    ("GEN-028", N_(u"Размещение и характеристики"),
     N_(u"СКУД для помещений с признаком технического помещения")),
    ("KNS-002", N_(u"Кабели и трассы"),
     N_(u"Пересечения лотков и соединительных деталей с элементами связей КР")),
    ("KNS-019", N_(u"Кабели и трассы"),
     N_(u"Лотки с ГЦ в имени типа на опорных уровнях с «кровля»")),
    ("SKS-018", N_(u"СКС"),
     N_(u"Розетки СКС в помещениях по параметру или имени")),
    ("SKS-025", N_(u"СКС"),
     N_(u"Подключение всех устройств на видах к электрическим цепям")),
    ("SOT-005", N_(u"СОТ"),
     N_(u"Видеокамеры в помещениях СС, серверных и кроссовых")),
    ("SOTS-001", N_(u"СОТС"),
     N_(u"СМК около шахт ЭОМ из связи на каждом этаже")),
)

LOT_CHECKS = frozenset(("SOUE-006", "SOUE-007"))
TECH_CHECKS = frozenset(("GEN-028", "SKS-018"))
LINK_CHECKS = frozenset(("SPA-004", "SPA-012", "SPA-013", "SPA-014", "SPA-017", "SPA-019"))
CIRCUIT_CHECKS = frozenset(("SPS-004",))
SKIPPED = frozenset(("SPA-005", "SPA-010", "SPA-026"))
MODEL_CHECKS = (LOT_CHECKS | TECH_CHECKS | LINK_CHECKS | CIRCUIT_CHECKS |
                {"SPA-011", "SOUE-003", "SOUE-004", "SOUE-014", "SOT-005", "KNS-002", "KNS-019"})
PLAN_CHECKS = frozenset(("GEN-049", "SPA-039"))
DEVICE_CHECKS = frozenset(("GEN-012", "SKS-025"))
SCHEMES = {"SPS-023": u"СПС", "SPA-041": u"СПА"}
SCOPED = PLAN_CHECKS | DEVICE_CHECKS | {"SOUE-025"} | set(SCHEMES)
REGISTRY_IDS = frozenset(key for key, _, _ in REGISTRY)
PENDING = REGISTRY_IDS - MODEL_CHECKS - SCOPED - SKIPPED
REQUIRED = {
    "SPS-004": ("sheet_kit_param",),
    "SPA-004": ("sheet_kit_param", "audit_ss_assignment_param", "audit_spa_assignment_param", "audit_distance_mm"),
    "SPA-017": ("audit_ss_assignment_param", "audit_damper_token", "device_address_param", "audit_distance_mm"),
    "GEN-028": ("room_type_param_name", "audit_access_tokens"),
    "SKS-018": ("room_type_param_name", "audit_outlet_tokens"),
    "SPA-012": ("audit_cabinet_device_token", "audit_distance_mm"),
    "SPA-013": ("audit_flow_device_token", "audit_distance_mm"),
    "SPA-014": ("audit_valve_device_token", "audit_distance_mm"),
    "SPA-019": ("audit_distance_mm",),
}
for _key in LOT_CHECKS:
    REQUIRED[_key] = ("audit_lot_number_param", "room_type_param_name", "audit_function_param",
                      "audit_alarm_tokens")
for _key in SCHEMES:
    REQUIRED[_key] = ("audit_device_match_param", "designation_param")

_GROUPS = {key: topic for key, topic, title in REGISTRY}
_QUESTIONS = {
    "SKUD-013": N_(u"Как связать РМ с контроллером и определить УРД?"),
    "SPA-003": N_(u"Где хранится EF и как сравнивать его с именем панели?"),
    "SPA-018": N_(u"Как распознавать и сопоставлять наши семейства?"),
    "SPA-030": N_(u"Как распознать ШУЛ и считать подключения на лифт?"),
    "SPA-031": N_(u"Какой признак задания или фрагмент типа использовать, как сопоставлять?"),
    "SOUE-020": N_(u"Какие параметры, формулы, допустимые потери и запасы использовать?"),
    "SOUE-022": N_(u"Как учитывать проводник и ёмкость, какой минимум времени принять? В условии порога нет."),
    "SKS-030": N_(u"Проверять видимость экземпляра связи или местный аналог? Какой параметр флажка?"),
    "SOTS-001": N_(u"ЭОМ входит в имя параметра или его значение? По какому полю отбирать шахты?"),
}


def clarification(key):
    return tr(u"Автопроверка не выполнена. {}", u"Automatic check not run. {}").format(tr(_QUESTIONS[key]))


def options():
    for key, _, title in REGISTRY:
        if key in SKIPPED:
            continue
        label = u"{} · {}".format(key, tr(title))
        if key in PENDING:
            label = tr(u"{} [нужно уточнение]", u"{} [clarification needed]").format(label)
        yield CheckOption(key, label, REQUIRED.get(key, ()))


def group_name(key):
    if key.startswith("CAB-"):
        return tr(u"Кабели и цепи", u"Cables and circuits")
    if key in _GROUPS:
        return tr(_GROUPS[key])
    if key.startswith("custom:"):
        return tr(u"Пользовательские проверки", u"Custom checks")
    if key in ("room_tags", "explication", "explication_content"):
        return tr(u"Помещения и экспликации", u"Rooms and schedules")
    if key == "schematic" or key.startswith("SCH-"):
        return tr(u"Схемы", u"Diagrams")
    return tr(u"Листы и оформление", u"Sheets and layout")


def grouped(items):
    """Reuse the same item objects in All and in each topic to preserve checkboxes."""
    groups = OrderedDict()
    all_items = list(items)
    groups[tr(u"Все проверки", u"All checks")] = all_items
    for item in all_items:
        groups.setdefault(group_name(item.key), []).append(item)
    return groups


def needs_sheets(keys):
    from lowlife.documentation_check_core import CAB_IDS
    return bool(set(keys) - CAB_IDS - MODEL_CHECKS - PENDING - SKIPPED)


def loop_size(members, branches):
    seen = set(members)
    pending = list(seen)
    while pending:
        for device in branches.get(pending.pop(), ()):
            if device not in seen:
                seen.add(device)
                pending.append(device)
    return len(seen)


def residential(use, function):
    return loose_name(use) == u"квартира" and loose_name(function) == u"жилое"


def overloaded_loop(device_count):
    return device_count * 100 > 240 * (100 - 30)


def lot_issues(area, alarm_count, hall_counts):
    issues = set()
    if area > 150.0 and alarm_count < 2:
        issues.add("SOUE-006")
    if not hall_counts or any(count != 1 for count in hall_counts):
        issues.add("SOUE-007")
    return issues


def technical_room(value):
    return loose_name(value).replace(u". ", u".") in (
        u"тех.помещение", u"тех.помещения", u"техническое помещение", u"технические помещения")


def control_panel(family, type_name):
    text = re.sub(u"[^а-яa-z]", u"", (family + type_name).lower().replace(u"ё", u"е"))
    return u"приемноконтрольн" in text or u"ппкп" in text


def roof_tray_problem(level, type_name):
    return contains(level, u"кровля") and not contains(type_name, u"ГЦ")


def non_addressable(type_name):
    return not re.search(u"(?<![^\\W_])адресные(?![^\\W_])", type_name, re.I | re.U)


def room_checks(name, level):
    name = loose_name(name)
    level = loose_name(level)
    result = set()
    if excluded(level, (u"тех.пространство", u"тех. пространство", u"техническое пространство")):
        result.add("SOUE-003")
    if re.search(u"(?<![^\\W_])су\\s+мгн(?![^\\W_])", name, re.U):
        result.add("SOUE-014")
    if (re.search(u"(?<![^\\W_])сс(?![^\\W_])", name, re.U)
            or excluded(name, (u"серверная", u"кроссовая"))):
        result.add("SOT-005")
    return result


def room_devices(family, type_name):
    result = set()
    if contains(type_name, u"видеокамера"):
        result.add("SOT-005")
    if contains(family, u"ССМГН"):
        result.add("SOUE-014")
    text = loose_name(family + u" " + type_name)
    if u"оповещател" in text and u"звуковой" in text:
        result.add("SOUE-003")
    return result
