# -*- coding: utf-8 -*-
"""Security circuit construction, device marking and generic-model notes."""
from collections import defaultdict
from contextlib import contextmanager

from pyrevit import DB, revit
from Autodesk.Revit.DB.Electrical import ElectricalSystem, ElectricalSystemType
from lowlife import circuit_builtins as builtin, skud_settings, skud_security_core as core
from lowlife import skud_security_settings as ui
from lowlife.dialogs import Forms
from lowlife.electrical_circuits import create_circuit, electrical_connectors
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.manual_circuits import pick_panel_and_devices
from lowlife.params import get_string_param, get_type_string_param, set_string_param
from lowlife.route_quantities import packages, read_text
from lowlife.scs import safe_element_name
from lowlife.scs_circuits import clean_text_value, make_load_name
from lowlife.select_list import CommandSwitchWindow
from lowlife.selection import pick_elements_by_categories
from lowlife.settings_core import TextSettings, TextField, ChoiceField
from lowlife.wire_catalog import key_name

forms = Forms()
SECURITY = ElectricalSystemType.Security


@contextmanager
def changes(doc, title):
    tx = DB.Transaction(doc, title)
    try:
        if tx.Start() != DB.TransactionStatus.Started:
            raise RuntimeError(tr(u"Revit не начал транзакцию.", u"Revit could not start the transaction."))
        yield
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise RuntimeError(tr(u"Revit не сохранил изменения.", u"Revit did not commit the changes."))
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        tx.Dispose()


def assigned(controller):
    if controller.MEPModel:
        for c in controller.MEPModel.GetAssignedElectricalSystems() or ():
            if c.SystemType == SECURITY and c.BaseEquipment and c.BaseEquipment.Id == controller.Id:
                yield c


def equipment(doc, rules, roles):
    """Filter by mapped family before querying instances. Include unplaced types."""
    from lowlife.skud_door_layout import normalize_family_name
    families = {key[0] for key, rule in rules.items() if rule.role in roles}
    result = defaultdict(list)
    for family in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        name = safe_element_name(family)
        if normalize_family_name(name) not in families:
            continue
        for sid in family.GetFamilySymbolIds():
            rule = core.find_rule(rules, name, safe_element_name(doc.GetElement(sid)))
            if rule and rule.role in roles:
                for element in DB.FilteredElementCollector(doc).WherePasses(DB.FamilyInstanceFilter(doc, sid)):
                    if not element.ViewSpecific:
                        result[rule.role].append((element, rule))
    return result


def connection_options():
    title = tr(u"Цепи Security", u"Security circuits")
    dialog = TextSettings(skud_settings.SETTINGS_FILE_NAME, title, title, title, [
        TextField("note", u"", tr(u"Примечание цепей (точка прохода)", u"Circuit note (access point)")),
        TextField("package", u"", tr(u"Комплект", u"Package")),
        ChoiceField("power", u"", tr(u"Питание кнопки выхода", u"Exit button power"),
                    [(False, tr(u"Нет", u"No")), (True, tr(u"Да", u"Yes"))]),
    ], intro=tr(u"Один запуск — одна точка прохода. Затем выберите контроллер и устройства.",
                u"One run per access point. Next, select the controller and devices."))
    return dialog.show_settings_form({}, allow_transfer=False)


def pair_releases(devices):
    locks = [d for d in devices if d.role == core.LOCK]
    available = [d for d in devices if d.role == core.RELEASE_BUTTON]
    if not locks:
        return {}
    if len(locks) == 1:
        return {locks[0].id: [release.id for release in available]}
    pairs = defaultdict(list)
    for lock in locks:
        if not available:
            break
        options = {u"{} \xb7 ID {}".format(d.family, d.id): d for d in available}
        options[tr(u"Без пары", u"No pair")] = None
        release = ui.choose(options, tr(u"Разблокировка для замка ID {}",
                                        u"Release for lock ID {}").format(lock.id))
        if release:
            pairs[lock.id].append(release.id)
            available.remove(release)
    for release in available:
        options = {u"{} \xb7 ID {}".format(d.family, d.id): d for d in locks}
        options[tr(u"Без пары", u"No pair")] = None
        lock = ui.choose(options, tr(u"Замок для разблокировки ID {}",
                                     u"Lock for release ID {}").format(release.id))
        if lock:
            pairs[lock.id].append(release.id)
    return pairs


def security_ports(device, free=False):
    return sorted((p for p in electrical_connectors(device, free) if p.ElectricalSystemType == SECURITY),
                  key=lambda p: p.Id)


def plan_connections(elements, rules, power):
    devices, ports, available = [], {}, set()
    for did, element in sorted(elements.items()):
        connectors = security_ports(element)
        family = element.Symbol.FamilyName
        rule = core.find_rule(rules, family, safe_element_name(element.Symbol))
        if rule and rule.role not in core.ORDER:
            raise ValueError(tr(u"Проверьте выбор оборудования ID {}.",
                                u"Check equipment selection ID {}.").format(did))
        if not connectors and not rule:
            continue
        devices.append(core.Device(did, family, rule.role if rule else None, len(connectors),
                                   rule.wire1 if rule else u"", rule.wire2 if rule else u""))
        free = {p.Id for p in security_ports(element, True)}
        for number, connector in enumerate(connectors, 1):
            ports[did, number] = connector
            if connector.Id in free:
                available.add((did, number))
    plans = core.connection_plan(devices, pair_releases(devices), power)
    if not plans:
        raise ValueError(tr(u"Нет устройств Security.", u"No Security devices."))
    for plan in plans:
        for port in plan.ports:
            if port not in available:
                raise ValueError(tr(u"ID {} · коннектор Security №{} отсутствует или занят.",
                                    u"ID {} \xb7 Security connector #{} missing or occupied.").format(*port))
            available.remove(port)
    return plans, ports


def resolve_wires(doc, plans, settings):
    keys = {p.wire for p in plans if p.wire}
    if not keys:
        return {}, u""
    catalog = ui.wire_schedule(doc, settings["security_schedule"])
    matches = defaultdict(list)
    for row in catalog.rows:
        matches[key_name(row)].append(row.Id)
    bad = [key for key in keys if len(matches[key]) != 1]
    if bad:
        raise ValueError(tr(u"Не найден однозначный ключ проводника в «{}».\n{}",
                            u"Missing or ambiguous wire in '{}'.\n{}").format(catalog.name, u"\n".join(bad)))
    return {key: matches[key][0] for key in keys}, catalog.key_param_name


def connect(doc, panel, elements, plans, ports, wires, key, settings, options):
    previous, connected = {}, []
    for plan in plans:
        members = [elements[did] for did, _ in plan.ports]
        system, error = create_circuit(doc, panel, members, SECURITY, ports=[ports[k] for k in plan.ports])
        if error or system is None:
            raise ValueError(error)
        if options["note"] and not builtin.set_circuit_notes(system, options["note"]):
            raise ValueError(tr(u"Не записано примечание цепи.", u"Could not write circuit note."))
        if options["package"] and not set_string_param(system, settings["package_param"], options["package"]):
            raise ValueError(tr(u"Не записан комплект цепи.", u"Could not write circuit package."))
        if plan.wire and (not builtin.set_circuit_wire_type(doc, system, wires[plan.wire], key)
                          or system.LookupParameter(key).AsElementId() != wires[plan.wire]):
            raise ValueError(tr(u"Не записан проводник «{}».", u"Could not set conductor '{}'.").format(plan.wire))
        doc.Regenerate()
        if not system.BaseEquipment or system.BaseEquipment.Id != panel.Id:
            raise ValueError(tr(u"Не подтверждено подключение к панели.", u"Panel connection not confirmed."))
        connected.append((system, plan))
        if plan.pair is not None:
            if plan.pair in previous and not core.adjacent(previous[plan.pair], system.CircuitNumber):
                raise ValueError(tr(u"Номера парных цепей ID {} не соседние.",
                                    u"Nonconsecutive circuit numbers for ID {}.").format(plan.pair))
            previous[plan.pair] = system.CircuitNumber
    # Later additions can move a connector away from an earlier circuit.
    for system, plan in connected:
        for did, number in plan.ports:
            port = security_ports(elements[did])[number-1]
            if not ((port.MEPSystem and port.MEPSystem.Id == system.Id)
                    or any(ref.Owner.Id == system.Id for ref in port.AllRefs)):
                raise ValueError(tr(u"Revit не подтвердил коннектор №{} устройства ID {}.",
                                    u"Revit did not confirm connector #{} of device ID {}.").format(number, did))


def with_refresh(summary, doc, controllers, settings, rules):
    if not controllers:
        return summary
    try:
        from lowlife.skud_security_drawing import refresh_existing
        messages = refresh_existing(doc, controllers, settings, rules)
    except Exception as exc:
        messages = [tr(u"Схема не обновлена — {}", u"Schematic update failed \u2014 {}").format(exc)]
    return u"\n".join([summary] + messages)


def circuits(doc, uidoc, settings, rules):
    options = connection_options()
    if not options:
        return
    options["package"] = options["package"].strip()
    options["note"] = options["note"].strip()
    panel, picked = pick_panel_and_devices(uidoc, doc, tr(
        u"Выберите контроллер и устройства одной точки прохода.",
        u"Select the controller and devices of one access point."), strict=True)
    if not panel:
        return
    rule = core.find_rule(rules, panel.Symbol.FamilyName, safe_element_name(panel.Symbol))
    if not rule or rule.role != core.CONTROLLER:
        raise ValueError(tr(u"Назначьте роль контроллера через Shift+клик.",
                            u"Assign the controller role via Shift+click."))
    elements = {id_value(e.Id): e for e in picked if isinstance(e, DB.FamilyInstance)}
    plans, ports = plan_connections(elements, rules, options["power"])
    wires, key = resolve_wires(doc, plans, settings)
    preview = [u"{} \u2192 {}".format(u" + ".join(u"{} #{}".format(*port) for port in plan.ports),
                                  plan.wire or u"\u2014") for plan in plans]
    title = tr(u"Создать цепи Security", u"Create Security circuits")
    summary = tr(u"Контроллер ID {}. Создать цепей — {}?\nID #порт → проводник",
                 u"Controller ID {}. Create {} circuits?\nID #port \u2192 conductor").format(panel.Id, len(plans))
    if options["note"] and any(builtin.circuit_notes(c).strip() == options["note"] for c in assigned(panel)):
        summary += tr(u"\nПримечание уже есть. В режиме «По точкам прохода» устройства получат общий номер.",
                      u"\nThis note already exists. Access point marking will assign one shared number.")
    if forms.alert(summary, expanded=u"\n".join(preview), yes=True, no=True):
        with changes(doc, title):
            connect(doc, panel, elements, plans, ports, wires, key, settings, options)
        summary = tr(u"Создано цепей — {}", u"Circuits created \u2014 {}").format(len(plans))
        forms.alert(with_refresh(summary, doc, [panel], settings, rules))


def notes(doc, uidoc, settings, rules):
    systems = list(DB.FilteredElementCollector(doc).OfClass(ElectricalSystem))
    key = settings["package_param"]
    package = ui.choose({k: k for k in packages(systems, key)}, tr(u"Комплект", u"Package"))
    counts = defaultdict(int)
    for system in systems:
        if read_text(system, key) == package:
            note = builtin.circuit_notes(system).strip()
            if note:
                counts[note] += 1
    selected = ui.choose({u"{}  (\xd7{})".format(n, count): n for n, count in counts.items()},
                         tr(u"Примечание цепей", u"Circuit note"))
    remove = ui.choose({tr(u"Добавить", u"Add"): False, tr(u"Удалить", u"Remove"): True}, selected)
    picked = pick_elements_by_categories(uidoc, doc, [int(DB.BuiltInCategory.OST_GenericModel)],
        prompt=tr(u"Выберите обобщённые модели.", u"Select Generic Models."), diagnostics=False)
    target = settings["segment_loads_param"]
    updates = []
    for element in picked:
        current = get_string_param(element, target) or u""
        value = core.note_lines(current, selected, remove)
        if current != value:
            updates.append((element, value))
    if updates:
        with changes(doc, tr(u"Примечания цепей", u"Circuit notes")):
            for element, value in updates:
                if not set_string_param(element, target, value):
                    raise ValueError(tr(u"Не удалось записать «{}» на ID {}.",
                                        u"Could not write '{}' on ID {}.").format(target, element.Id))
    forms.alert(tr(u"Изменено элементов — {}", u"Elements changed \u2014 {}").format(len(updates)))


def device_owners(controllers):
    owners = defaultdict(set)
    for controller in controllers:
        for circuit in assigned(controller):
            for member in circuit.Elements:
                if isinstance(member, DB.FamilyInstance) and member.Id != controller.Id:
                    owners[id_value(member.Id)].add(id_value(controller.Id))
    return owners


def marking(controller, settings, by_family=False, owners=None):
    address_key = settings["device_address_param"]
    code_key = settings["designation_param"]
    base = clean_text_value(get_string_param(controller, address_key))
    if not base:
        raise ValueError(tr(u"Нет адреса контроллера.", u"Missing controller address."))
    doc = controller.Document
    designation = clean_text_value(get_type_string_param(doc, controller, code_key))
    if not designation:
        raise ValueError(tr(u"Нет обозначения контроллера.", u"Missing controller designation."))
    panel = make_load_name(designation, base)
    edits = [(controller, builtin.panel_name(controller), panel, builtin.set_panel_name)]
    rows, members, circuits_by_id = [], {}, {}
    for c in sorted(assigned(controller), key=lambda x: natural_key(x.CircuitNumber)):
        cid = id_value(c.Id)
        circuits_by_id[cid] = c
        devices = []
        for element in c.Elements:
            if element.Id == controller.Id or not isinstance(element, DB.FamilyInstance):
                continue
            did = id_value(element.Id)
            if owners and len(owners.get(did, ())) > 1:
                raise ValueError(tr(u"ID {} подключён к нескольким контроллерам.",
                                    u"ID {} belongs to multiple controllers.").format(did))
            members[did] = element
            code = clean_text_value(get_type_string_param(doc, element, code_key))
            if not code:
                raise ValueError(tr(u"Нет обозначения типа ID {}.", u"Missing type designation on ID {}.").format(did))
            devices.append((did, code))
        if devices:
            rows.append((cid, builtin.circuit_notes(c).strip(), devices))
    families = {did: e.Symbol.FamilyName for did, e in members.items()} if by_family else None
    addresses, loads = core.address_plan(base, rows, families)
    for did, address in sorted(addresses.items()):
        member = members[did]
        edits.append((member, get_string_param(member, address_key) or u"", address,
                      lambda el, value: set_string_param(el, address_key, value)))
    for cid, name in sorted(loads.items()):
        c = circuits_by_id[cid]
        edits.append((c, builtin.circuit_load_name(c), name, builtin.set_circuit_load_name))
    return edits


def mark(doc, uidoc, settings, rules):
    selected = tr(u"Выбранные контроллеры", u"Selected controllers")
    all_mode = tr(u"Все контроллеры", u"All controllers")
    mode = CommandSwitchWindow.show([selected, all_mode], message=tr(u"Маркировка СКУД", u"ACS marking"))
    if not mode:
        return
    controllers = [c for c, _ in equipment(doc, rules, (core.CONTROLLER,))[core.CONTROLLER]]
    owners = device_owners(controllers)
    if mode == selected:
        ids = set(uidoc.Selection.GetElementIds())
        if not any(c.Id in ids for c in controllers):
            ids = {e.Id for e in pick_elements_by_categories(
                uidoc, doc, [int(DB.BuiltInCategory.OST_ElectricalEquipment)],
                prompt=tr(u"Выберите контроллеры.", u"Select controllers."), diagnostics=False)}
        controllers = [c for c in controllers if c.Id in ids]
    if not controllers:
        raise ValueError(tr(u"Нет контроллеров из настроек СКУД.", u"No mapped controllers found."))
    family = tr(u"По семействам · первая нагрузка", u"By family \xb7 first load")
    passage = tr(u"По точкам прохода · все нагрузки", u"By access point \xb7 all loads")
    method = CommandSwitchWindow.show([family, passage], message=tr(u"Правило адресации", u"Addressing rule"))
    if not method:
        return
    edits, skipped, processed = [], [], []
    for controller in controllers:
        try:
            batch = marking(controller, settings, method == family, owners)
            processed.append(controller)
        except ValueError as exc:
            skipped.append(u"ID {} \xb7 {}".format(controller.Id, exc))
            continue
        for element, old, new, setter in batch:
            if old != new:
                edits.append((element, old, new, setter))
    title = tr(u"Маркировка СКУД", u"ACS marking")
    preview = skipped + [u"ID {} \xb7 {} \u2192 {}".format(el.Id, old, new) for el, old, new, _ in edits]
    summary = tr(u"Изменений — {}. Пропущено контроллеров — {}.",
                 u"Changes \u2014 {}. Controllers skipped \u2014 {}.").format(len(edits), len(skipped))
    if not edits:
        forms.alert(with_refresh(summary, doc, processed, settings, rules), expanded=u"\n".join(preview))
        return
    if forms.alert(summary + tr(u" Применить?", u" Apply?"), title=title,
                   expanded=u"\n".join(preview), yes=True, no=True):
        with changes(doc, title):
            for element, _, value, setter in edits:
                if not setter(element, value):
                    raise ValueError(tr(u"Ошибка записи ID {}.", u"Write failed on ID {}.").format(element.Id))
        forms.alert(with_refresh(summary, doc, processed, settings, rules), title=title)


def run(command, configure=False):
    doc, uidoc = revit.doc, revit.uidoc
    if not doc or doc.IsFamilyDocument:
        forms.alert(tr(u"Откройте модель Revit", u"Open a Revit project"))
        return
    try:
        if configure:
            return ui.configure(doc, command)
        settings = skud_settings.get_settings_silent()
        if command == "diagnostics":
            from lowlife.skud_security_diagnostics import report
            return report(doc, settings, ui.load_rules())
        skud_settings.require(settings, [k for k in ui.KEYS[command] if k.endswith(("_param", "_param_name"))])
        rules = ui.load_rules() if command != "notes" else {}
        if command != "notes" and not any(r.role == core.CONTROLLER for r in rules.values()):
            raise ValueError(tr(u"Назначьте роль контроллера через Shift+клик.",
                                u"Assign the controller role via Shift+click."))
        if command == "drawing":
            from lowlife.skud_security_drawing import draw
            return draw(doc, uidoc, settings, rules)
        return {"mark": mark, "circuits": circuits, "notes": notes}[command](doc, uidoc, settings, rules)
    except Exception as error:
        forms.alert(tr(u"СКУД · {}", u"ACS \xb7 {}").format(error))
