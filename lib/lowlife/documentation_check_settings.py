# -*- coding: utf-8 -*-
"""Local settings for the documentation check."""

import os
import re
from copy import copy
from lowlife.settings_core import JsonStore
from lowlife import documentation_check_core as core
from lowlife.i18n import N_, tr
from lowlife.param_autocomplete import SINGLE
from lowlife.settings_core import ChoiceField, NumberField, TextField, TextSettings


SETTINGS_FILE = "LowLifeDocumentationCheck_settings.json"
SETTINGS = TextSettings(
    SETTINGS_FILE, N_(u"Проверка документации"),
    N_(u"Проверка документации"), N_(u"Проверка документации"),
    [
        TextField("sheet_kit_param", N_(u"Листы"), N_(u"Параметр комплекта листа"),
                  hint=N_(u"При сопоставлении устройств одноимённый параметр используется также на устройствах и узлах схемы."),
                  required=True),
        TextField("sheet_sequence_param", N_(u"Листы"), N_(u"Параметр номера листа"),
                  required=True),
        TextField("kit_filter", N_(u"Листы"), N_(u"Фрагмент шифра комплекта"),
                  hint=N_(u"Пустое поле включает все комплекты с заполненным шифром.")),
        TextField("release_kit_prefixes", N_(u"Листы"), N_(u"Префиксы выпускаемых комплектов через точку с запятой")),
        TextField("kr_exclusions", N_(u"Реестр проверок"), N_(u"КР — исключаемые фрагменты имён семейств и типов через запятую")),
        TextField("titleblock_token", N_(u"Листы"), N_(u"Фрагмент имени семейства рамки"),
                  default=u"Основная надпись", required=True),
        NumberField("overlap_tolerance_mm", N_(u"Листы"), N_(u"Допуск наложения на листе, мм"),
                    default=2.0, minimum=0.0),
        TextField("view_prefix", N_(u"Листы"), N_(u"Префикс обязательного вида"),
                  default=u"60_", required=True),
        TextField("legend_token", N_(u"Листы"), N_(u"Фрагмент имени легенды"), required=True),
        TextField("explication_token", N_(u"Листы"), N_(u"Фрагмент имени экспликации"),
                  default=u"Экспликация", required=True),
        TextField("room_tag_token", N_(u"Листы"), N_(u"Фрагмент имени марки помещения"),
                  required=True),
        TextField("skip_sheet_names", N_(u"Листы"), N_(u"Исключаемые имена листов"),
                  hint=N_(u"Укажите фрагменты имён через запятую."),
                  default=u"Обложка, Титульный лист"),
        TextField("explication_floor_param", N_(u"Экспликация"), N_(u"Параметр номера этажа"),
                  hint=N_(u"Параметр плана или уровня. Пустое поле включает поиск номера в имени уровня, плана или листа.")),
        NumberField("explication_area_tolerance", N_(u"Экспликация"), N_(u"Допуск площади помещения, м²"),
                    default=0.01, minimum=0.0),
        TextField("explication_source_filter", N_(u"Экспликация"), N_(u"Фрагменты имён источников помещений"),
                  hint=N_(u"Укажите через запятую. Пустое поле включает все доступные источники по плану.")),
        TextField("audit_device_match_param", N_(u"Схема"), N_(u"Параметр сопоставления устройств"),
                  hint=N_(u"У узла и устройства должны совпасть комплект и выбранный параметр. Если задан параметр обозначения оборудования, его значение тоже должно совпасть.")),
        TextField("audit_node_family_token", N_(u"Схема"), N_(u"Фрагмент имени семейства узла"),
                  hint=N_(u"Без маски проверяются видовые семейства с параметром сопоставления. Маска также позволяет заметить отсутствие параметра у нужного семейства.")),
        TextField("audit_comparison_params", N_(u"Схема"), N_(u"Сравниваемые параметры"),
                  hint=N_(u"Необязательные параметры через запятую для сверки однозначно сопоставленных пар.")),
        TextField("designation_param", N_(u"Реестр проверок"), N_(u"Параметр обозначения оборудования")),
        TextField("room_type_param_name", N_(u"Реестр проверок"), N_(u"Параметр назначения помещения")),
        TextField("audit_lot_number_param", N_(u"Реестр проверок"), N_(u"Параметр номера лота")),
        TextField("audit_function_param", N_(u"Реестр проверок"), N_(u"Функциональное назначение помещения")),
        TextField("audit_alarm_tokens", N_(u"Реестр проверок"), N_(u"Оповещатели лота, фрагменты имени семейства")),
        TextField("audit_access_tokens", N_(u"Реестр проверок"), N_(u"СКУД, фрагменты имени семейства")),
        TextField("audit_outlet_tokens", N_(u"Реестр проверок"), N_(u"Розетки СКС, фрагменты имени семейства")),
        TextField("audit_cabinet_device_token", N_(u"Реестр проверок"), N_(u"Фрагмент имени типа устройства у ШПК")),
        TextField("audit_flow_device_token", N_(u"Реестр проверок"), N_(u"Фрагмент имени типа устройства у СПЖ")),
        TextField("audit_valve_device_token", N_(u"Реестр проверок"), N_(u"Фрагмент имени типа устройства у задвижки")),
        TextField("audit_ss_assignment_param", N_(u"Реестр проверок"), N_(u"Флажок задания для СС")),
        TextField("audit_spa_assignment_param", N_(u"Реестр проверок"), N_(u"Флажок задания для СПА")),
        TextField("audit_damper_token", N_(u"Реестр проверок"), N_(u"Фрагмент имени типа клапана ОВ")),
        TextField("device_address_param", N_(u"Реестр проверок"), N_(u"Параметр адреса устройства")),
        NumberField("audit_distance_mm", N_(u"Реестр проверок"), N_(u"Допуск в плане на одном этаже, мм"), default=500.0, minimum=0.01),
    ], width=760, height=680,
)

SHEET_SCOPE_FIELDS = ("sheet_kit_param",)
CUSTOM_CHECKS = "custom_checks"


class RuleEditor(TextSettings):
    def parse_form(self, texts):
        values, errors = super(RuleEditor, self).parse_form(texts)
        if errors:
            return values, errors
        if not values["name"].strip():
            errors.append(tr(u"Введите название проверки.", u"Enter a check name."))
        if values["operation"] != "filled" and not values["expected"].strip():
            errors.append(tr(u"Введите ожидаемое значение.", u"Enter the expected value."))
        return values, errors


_parameter_field = TextField("parameter", N_(u"Условие"), N_(u"Параметр для проверки"),
                             hint=N_(u"Оставьте поле пустым, чтобы проверить имя листа или вида."))
_parameter_field.param_spec = SINGLE

RULE_EDITOR = RuleEditor(
    SETTINGS_FILE, N_(u"Правило проверки"),
    N_(u"Правило проверки"), N_(u"Правило проверки"),
    [
        TextField("name", N_(u"Правило"), N_(u"Название проверки"), required=True),
        ChoiceField("scope", u"", N_(u"Что проверять"), core.RULE_SCOPE_LABELS),
        TextField("sheet_filter", u"", N_(u"Фрагмент имени листа"),
                  hint=N_(u"Оставьте поле пустым, чтобы проверять все листы в выбранных комплектах.")),
        _parameter_field,
        ChoiceField("operation", u"", N_(u"Условие правила"), core.RULE_OPERATION_LABELS),
        TextField("expected", u"", N_(u"Ожидаемое значение"),
                  hint=N_(u"Для условия «Заполнено» ожидаемое значение не требуется.")),
    ], width=740, height=620,
)


def project_names(title):
    """Prefer a model-specific profile, then a leading project number."""
    names = [os.path.basename(title)]
    match = re.match(r"^(\d+)(?:[-_ .]|$)", title)
    if match:
        names.append(match.group(1))
    return names


def project_settings(title):
    for name in project_names(title):
        store = JsonStore(u"LowLifeDocumentationCheck_{}.json".format(name), share=False)
        if os.path.isfile(store.path()):
            store.read(strict=True)
            profile = copy(SETTINGS)
            profile.store = store
            return profile
    return SETTINGS


def custom_rules(profile=SETTINGS):
    raw = profile.store.read().get(CUSTOM_CHECKS, [])
    if not isinstance(raw, list):
        return []
    rules = {}
    for values in raw:
        rule = core.parameter_rule(values)
        if rule is not None:
            rules[core.custom_check_key(rule.name)] = rule
    return sorted(rules.values(), key=lambda rule: rule.name.lower())


def edit_rules(profile=SETTINGS):
    from lowlife.dialogs import Forms
    forms = Forms()
    from lowlife.select_list import CommandSwitchWindow, SelectFromList

    rules = custom_rules(profile)
    add = tr(u"Добавить проверку", u"Add check")
    edit = tr(u"Изменить проверку", u"Edit check")
    remove = tr(u"Удалить проверку", u"Remove check")
    action = CommandSwitchWindow.show(
        [add, edit, remove] if rules else [add],
        message=tr(u"Пользовательские проверки", u"Custom checks"))
    if not action:
        return

    current = None
    if action != add:
        current = SelectFromList.show(rules, name_attr="name",
                                      title=tr(u"Пользовательские проверки", u"Custom checks"))
        if current is None:
            return
    remaining = [rule for rule in rules if rule != current]
    if action == remove:
        if not forms.alert(tr(u"Удалить проверку «{}»?", u"Remove the check “{}”?").format(current.name),
                           ok=False, yes=True, no=True):
            return
    else:
        values = current._asdict() if current is not None else {}
        while True:
            values = RULE_EDITOR.show_settings_form(values, allow_transfer=False)
            if values is None:
                return
            rule = core.parameter_rule(values)
            if not any(core.custom_check_key(item.name) == core.custom_check_key(rule.name)
                       for item in remaining):
                remaining.append(rule)
                break
            forms.alert(tr(u"Проверка с таким названием уже существует.",
                           u"A check with this name already exists."))
    profile.save_values({CUSTOM_CHECKS: [dict(rule._asdict()) for rule in remaining]})
