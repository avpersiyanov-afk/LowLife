# -*- coding: utf-8 -*-
"""Read-only checks on the mapped ACS equipment, Security circuits and linked views."""
from collections import defaultdict
from pyrevit import DB, script
from lowlife.circuit_builtins import circuit_notes
from lowlife.link_datums_core import natural_key
from lowlife.select_list import CommandSwitchWindow
from lowlife import skud_security as commands, skud_security_core as core
from lowlife import skud_security_drawing as drawing, skud_security_settings as ui
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.params import get_string_param
from lowlife.scs import safe_element_name
from lowlife.wire_catalog import key_name


def check_rules(doc, settings, rules, issues):
    missing = [k for k in ui.KEYS["diagnostics"] if k.endswith(("_param", "_param_name"))
               and not settings.get(k)]
    if missing:
        issues.append((None, tr(u"Укажите параметры через Shift+клик — {}",
                                u"Set parameters via Shift+click \u2014 {}").format(u", ".join(missing))))
    roles = {r.role for r in rules.values()}
    required = [core.CONTROLLER, core.BOX, core.TAG]
    if core.LOCK in roles:
        required.append(core.RELAY)
    if core.POWER_SUPPLY not in roles:
        required.append(core.SUPPLY_ICON)
    names = ui.role_names()
    for role in required:
        if role not in roles:
            issues.append((None, tr(u"Не назначена роль — {}", u"Missing role \u2014 {}").format(names[role])))
    symbols, tags = drawing.symbol_catalog(doc)
    wires = set()
    for rule in rules.values():
        catalog = tags if rule.role == core.TAG else symbols
        if (rule.detail_family, rule.detail_type) not in catalog:
            issues.append((None, tr(u"Проверьте УГО или марку — {} · {} · {}",
                                    u"Check symbol or tag \u2014 {} \xb7 {} \xb7 {}").format(
                rule.model_family or names[rule.role], rule.detail_family, rule.detail_type)))
        wires.update(w for w in rule[-2:] if w)
    if wires:
        try:
            catalog = ui.wire_schedule(doc, settings["security_schedule"])
            keys = [key_name(row) for row in catalog.rows]
            for wire in sorted(wires):
                if keys.count(wire) != 1:
                    issues.append((None, tr(u"Не найден однозначный проводник — {}",
                                            u"Missing or ambiguous conductor \u2014 {}").format(wire)))
        except ValueError as exc:
            issues.append((None, u"{}".format(exc)))


def check_marking(controller, settings, owners, issues):
    # Both numbering schemes are valid. Compare a whole controller in one mode.
    alternatives, errors = [], []
    for family in (True, False):
        try:
            edits = commands.marking(controller, settings, family, owners)
            alternatives.append([(el, tr(u"Проверьте маркировку — {} → {}",
                                         u"Check marking \u2014 {} \u2192 {}").format(old or u"\u2014", new))
                                 for el, old, new, _ in edits if old != new])
        except ValueError as exc:
            errors.append(u"{}".format(exc))
    if alternatives:
        issues.extend(min(alternatives, key=len))
    else:
        issues.append((controller, errors[0]))


def check_views(doc, items, settings, rules, issues):
    controllers = {c.UniqueId: (c, r) for c, r in items[core.CONTROLLER]}
    for view in drawing.sync.tracked_views(doc):
        try:
            data = drawing.sync.read(view)
        except Exception as exc:
            issues.append((view, u"{}".format(exc)))
            continue
        for uid in data["controllers"]:
            if uid not in controllers:
                issues.append((view, tr(u"Нет связанного контроллера или его роли — {}",
                                        u"Missing linked controller or mapping \u2014 {}").format(uid)))
                continue
            c, rule = controllers[uid]
            try:
                previous = data["controllers"][uid]["rooms"]
                layouts = drawing.layouts_for(c, rule, items[core.POWER_SUPPLY], settings, rules, previous)
                resources, missing = drawing.resources_for(doc, layouts, rules, settings)
                if missing:
                    issues.append((view, tr(u"Нет стилей — {}", u"Missing styles \u2014 {}").format(u", ".join(missing))))
                actions = drawing.sync.prepare(doc, view, c, layouts, settings, resources, data=data)[-1]
                for room, action in actions.items():
                    if action["op"] == "keep":
                        for warning in previous[room].get("warnings", []):
                            issues.append((view, tr(u"Проверьте адрес УГО — {}",
                                                    u"Check symbol address \u2014 {}").format(warning)))
                        continue
                    message = (tr(u"Рамка защищена, изменена или занята", u"Protected, modified or owned frame")
                               if action["op"] == "protect" else tr(u"Обновите схему", u"Refresh schematic"))
                    issues.append((view, u"{} \xb7 ID {} \xb7 {}".format(message, c.Id, room or u"\u2014")))
            except Exception as exc:
                issues.append((view, u"ID {} \xb7 {}".format(c.Id, exc)))


def inspect(doc, settings, rules, connected_only=False):
    issues = []
    check_rules(doc, settings, rules, issues)
    items = commands.equipment(doc, rules, core.MODEL)
    controllers = [c for c, _ in items[core.CONTROLLER]]
    if not controllers:
        issues.append((None, tr(u"В модели не найдены настроенные контроллеры.",
                                u"No mapped controllers found in this model.")))
    owners = commands.device_owners(controllers)
    addresses, connections = defaultdict(list), defaultdict(list)
    checked = []
    count = 0
    for controller in controllers:
        circuits = list(commands.assigned(controller))
        if connected_only and not circuits:
            continue
        address = (get_string_param(controller, settings["device_address_param"]) or u"").strip()
        if address:
            addresses[address.lower()].append(controller)
        checked.append(controller.Id)
        count += len(circuits)
        if not circuits:
            issues.append((controller, tr(u"Нет цепей Security.", u"No Security circuits.")))
            continue
        for circuit in circuits:
            if not circuit_notes(circuit).strip():
                issues.append((circuit, tr(u"Не указана точка прохода.", u"Missing access point note.")))
            for el in circuit.Elements:
                if isinstance(el, DB.FamilyInstance) and el.Id != controller.Id:
                    connections[id_value(el.Id)].append(circuit)
                    if not core.find_rule(rules, el.Symbol.FamilyName, safe_element_name(el.Symbol)):
                        issues.append((el, tr(u"Нет соответствия для устройства.", u"Unmapped device.")))
        if settings["device_address_param"] and settings["designation_param"]:
            check_marking(controller, settings, owners, issues)
    if controllers and not checked:
        issues.append((None, tr(u"Нет подключённых цепей Security. Проверьте всю модель.",
                                u"No connected Security circuits. Check the whole model.")))
    for group in addresses.values():
        if len(group) > 1:
            issues.extend((c, tr(u"Повтор адреса контроллера.", u"Duplicate controller address.")) for c in group)
    for role in core.MODEL:
        for el, _ in items[role]:
            did = id_value(el.Id)
            if connected_only and role == core.CONTROLLER and el.Id not in checked:
                continue
            if connected_only and role == core.POWER_SUPPLY:
                continue
            if role in core.ORDER:
                if did not in owners:
                    if connected_only:
                        continue
                    issues.append((el, tr(u"Нет связи с контроллером СКУД.", u"No mapped ACS controller.")))
                    continue
                if len(owners[did]) > 1:
                    issues.append((el, tr(u"Несколько контроллеров у устройства.", u"Multiple controllers on device.")))
                if role in (core.LONG_READER, core.INTERCOM):
                    nums = sorted([c.CircuitNumber for c in connections[did]], key=natural_key)
                    if len(nums) != 2 or not core.adjacent(*nums):
                        issues.append((el, tr(u"Проверьте две соседние цепи.", u"Check two consecutive circuits.")))
            key = settings["room_param_name"]
            if key and not (get_string_param(el, key) or u"").strip():
                issues.append((el, tr(u"Не заполнено помещение.", u"Missing room.")))
    check_views(doc, items, settings, rules, issues)
    return len(checked), count, issues


def report(doc, settings, rules):
    connected = tr(u"Подключённые цепи и схемы", u"Connected circuits and schematics")
    everything = tr(u"Вся модель, включая неподключённые устройства", u"Whole model, including unconnected devices")
    scope = CommandSwitchWindow.show([connected, everything],
                                               message=tr(u"Диагностика СКУД", u"ACS diagnostics"))
    if not scope:
        return
    controllers, circuits, issues = inspect(doc, settings, rules, scope == connected)
    out = script.get_output()
    out.print_md(tr(u"## СКУД · контроллеров — {} · цепей — {} · замечаний — {}",
                    u"## ACS \xb7 controllers \u2014 {} \xb7 circuits \u2014 {} \xb7 findings \u2014 {}").format(
                        controllers, circuits, len(issues)))
    if issues:
        def cell(value):
            return (u" ".join((value or u"\u2014").splitlines()).replace(u"|", u"/")
                    .replace(u"<", u"&lt;").replace(u">", u"&gt;"))

        rows = [[out.linkify(el.Id) if el else u"\u2014", cell(safe_element_name(el)) if el else u"\u2014",
                 cell(message)] for el, message in issues]
        out.print_table(table_data=rows, columns=["ID", tr(u"Элемент", u"Element"),
                                                  tr(u"Что проверить", u"What to check")])
