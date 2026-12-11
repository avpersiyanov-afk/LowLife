# -*- coding: utf-8 -*-
"""Local settings for the documentation check."""

from lowlife import documentation_check_core as core
from lowlife.i18n import N_, tr
from lowlife.param_autocomplete import SINGLE
from lowlife.settings_core import ChoiceField, TextField, TextSettings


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
        TextField("titleblock_token", N_(u"Листы"), N_(u"Фрагмент имени семейства рамки"),
                  default=u"Основная надпись", required=True),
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
        TextField("audit_device_match_param", N_(u"Схема"), N_(u"Параметр сопоставления устройств"),
                  hint=N_(u"Выберите общий параметр моделируемого устройства и узла схемы. Совпасть должны его значение и значение параметра комплекта.")),
        TextField("audit_node_family_token", N_(u"Схема"), N_(u"Фрагмент имени семейства узла"),
                  hint=N_(u"Без маски проверяются видовые семейства с параметром сопоставления. Маска также позволяет заметить отсутствие параметра у нужного семейства.")),
        TextField("audit_comparison_params", N_(u"Схема"), N_(u"Сравниваемые параметры"),
                  hint=N_(u"Необязательные параметры через запятую для сверки однозначно сопоставленных пар.")),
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


def custom_rules():
    raw = SETTINGS.store.read().get(CUSTOM_CHECKS, [])
    if not isinstance(raw, list):
        return []
    rules = {}
    for values in raw:
        rule = core.parameter_rule(values)
        if rule is not None:
            rules[core.custom_check_key(rule.name)] = rule
    return sorted(rules.values(), key=lambda rule: rule.name.lower())


def edit_rules():
    from pyrevit import forms
    from lowlife.select_list import CommandSwitchWindow, SelectFromList

    rules = custom_rules()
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
    SETTINGS.save_values({CUSTOM_CHECKS: [dict(rule._asdict()) for rule in remaining]})
