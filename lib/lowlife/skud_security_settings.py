# -*- coding: utf-8 -*-
"""One portable set of role, symbol and wire assignments for the Security commands."""
from pyrevit import DB
from lowlife import skud_security_core as core, skud_settings, wire_catalog
from lowlife.dialogs import Forms
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.scs import safe_element_name
from lowlife.scs_settings import list_symbols_by_categories
from lowlife.settings_core import JsonStore
from lowlife import select_list
from lowlife.skud_door_placement_settings import list_model_families, list_family_type_names

KEYS = {
    "circuits": ["package_param", "security_schedule"],
    "notes": ["package_param", "segment_loads_param"],
    "mark": ["device_address_param", "designation_param"],
    "drawing": ["device_address_param", "room_param_name", "schematic_address_param",
                "security_text", "security_frame", "security_power", "security_monitor",
                "security_control", "security_data"],
}
KEYS["diagnostics"] = KEYS["drawing"] + ["designation_param"] + KEYS["circuits"] + ["segment_loads_param"]


def role_names():
    return {
        core.CONTROLLER: tr(u"Контроллер", u"Controller"),
        core.READER: tr(u"Считыватель", u"Reader"),
        core.LONG_READER: tr(u"Дальний считыватель", u"Long-range reader"),
        core.INTERCOM: tr(u"Домофон / стойка", u"Intercom / post"),
        core.EXIT_BUTTON: tr(u"Кнопка выхода", u"Exit button"),
        core.DETECTOR: tr(u"Извещатель", u"Detector"),
        core.LOCK: tr(u"Замок", u"Lock"),
        core.RELEASE_BUTTON: tr(u"Разблокировка", u"Door release"),
        core.POWER_SUPPLY: tr(u"Источник питания в модели", u"Model power supply"),
        core.SUPPLY_ICON: tr(u"Источник питания без модели", u"Power supply symbol only"),
        core.BOX: tr(u"Коробка", u"Junction box"),
        core.RELAY: tr(u"Реле", u"Relay"),
        core.TAG: tr(u"Марка УГО", u"Symbol tag"),
    }


def load_rules():
    return core.index_rules(skud_settings._read_all().get("security_rules", []))


def wire_schedule(doc, name):
    choices = [item for item in wire_catalog.list_key_schedules(doc)
               if item.is_circuit and (not name or item.name == name)]
    if len(choices) != 1 or not choices[0].key_param_name:
        raise ValueError(tr(u"Укажите одну ключевую спецификацию цепей (Shift+клик).",
                            u"Specify one circuit key schedule (Shift+click)."))
    return choices[0]


def choose(options, title):
    if not options:
        raise ValueError(tr(u"Нет вариантов для выбора «{}».", u"No options for '{}'.").format(title))
    return select_list.choose(options, title, sort_key=natural_key, cancel_exits=True)


def edit_rule(doc, rule):
    if rule is None:
        role = choose({v: k for k, v in role_names().items()}, tr(u"Роль СКУД", u"ACS role"))
        family, name = u"", u""
        if role in core.MODEL:
            family = choose({f: f for f, _ in list_model_families(doc)},
                            tr(u"Семейство в модели", u"Model family"))
            types = {t: t for _, t in list_family_type_names(doc, [family])}
            types[tr(u"* Все типы", u"* All types")] = u""
            name = choose(types, family)
        rule = core.Rule(role, family, name, u"", u"", u"", u"")
    icon = tr(u"Выбрать УГО или марку", u"Select symbol or tag")
    wires = tr(u"Выбрать проводники", u"Select conductors")
    remove = tr(u"Удалить соответствие", u"Remove mapping")
    actions = [icon, remove]
    if rule.role in core.ORDER:
        actions.append(wires)
    if rule.role in core.MODEL:
        actions.append(tr(u"Только сохранить роль", u"Save role only"))
    action = choose({a: a for a in actions}, role_names()[rule.role])
    if action == remove:
        return rule, None
    if action == icon:
        tag = rule.role == core.TAG
        bic = DB.BuiltInCategory.OST_DetailComponentTags if tag else DB.BuiltInCategory.OST_DetailComponents
        options = {}
        for symbol in list_symbols_by_categories(doc, [bic]):
            if tag or symbol.Family.FamilyPlacementType == DB.FamilyPlacementType.ViewBased:
                pair = safe_element_name(symbol.Family), safe_element_name(symbol)
                options[u" : ".join(pair)] = pair
        family, name = choose(options, icon)
        return rule, rule._replace(detail_family=family, detail_type=name)
    if action == wires:
        schedule = wire_schedule(doc, skud_settings.get_settings_silent()["security_schedule"])
        options = {wire_catalog.key_name(r): wire_catalog.key_name(r) for r in schedule.rows
                   if wire_catalog.key_name(r)}
        options[tr(u"— Не назначать", u"\u2014 Unassigned")] = u""
        values = [u"", u""]
        for number in (1, 2):
            if number == 1 and rule.role == core.RELEASE_BUTTON:
                continue
            if number == 2 and rule.role not in (core.LONG_READER, core.INTERCOM,
                                                 core.EXIT_BUTTON, core.RELEASE_BUTTON):
                continue
            values[number-1] = choose(options, tr(u"Проводник №{}", u"Conductor #{}").format(number))
        return rule, rule._replace(wire1=values[0], wire2=values[1])
    return rule, rule


def configure(doc, command):
    keys = KEYS[command]
    if command == "notes":
        return skud_settings.get_settings_interactive(doc, keys=keys, save_only=True)
    params = tr(u"1. Параметры и импорт JSON", u"1. Parameters and JSON import")
    add = tr(u"2. Добавить соответствие", u"2. Add mapping")
    finish = tr(u"3. Закрыть настройки", u"3. Close settings")
    legacy = JsonStore("LowLifeSkudGroupMapping_settings.json", share=False).read().get(doc.ProjectInformation.UniqueId)
    migrate = tr(u"Импортировать прежние УГО проекта", u"Import legacy project mappings")
    while True:
        rules = load_rules()
        options = {params: params, add: None, finish: finish}
        if legacy:
            options[migrate] = migrate
        roles = role_names()
        for rule in rules.values():
            label = u" \u2014 ".join(v for v in [roles[rule.role]] + list(rule[1:]) if v)
            options[label] = rule
        choice = choose(options, tr(u"СКУД · параметры, роли, УГО и проводники",
                                    u"ACS \xb7 parameters, roles, symbols and conductors"))
        if choice == finish:
            return
        if choice == params:
            skud_settings.get_settings_interactive(doc, keys=keys, save_only=True)
            continue
        if choice == migrate:
            merged = core.merge_group_mapping(rules, legacy)
            if Forms().alert(tr(u"Объединить прежние соответствия с общими настройками СКУД? Совпадающие УГО будут заменены.",
                                u"Merge legacy mappings into shared ACS settings? Matching symbols will be replaced."),
                             yes=True, no=True):
                skud_settings.save_values({"security_rules": [list(r) for r in merged.values()]})
            continue
        old, edited = edit_rule(doc, choice)
        key = core.rule_key(*old[:3])
        if choice is None and key in rules:
            raise ValueError(tr(u"Соответствие уже есть. Выберите его в списке.",
                                u"Mapping already exists. Select it from the list."))
        if edited is None:
            if not Forms().alert(tr(u"Удалить соответствие?", u"Remove mapping?"), yes=True, no=True):
                continue
            rules.pop(key, None)
        else:
            rules[key] = edited
        skud_settings.save_values({"security_rules": [list(r) for r in rules.values()]})
