# -*- coding: utf-8 -*-
"""Read project circuits and prepare an atomic change inside Revit's API context."""
try:
    unicode
except NameError:
    unicode = str

from Autodesk.Revit.DB import (BuiltInParameter, FilteredElementCollector, StorageType,
                               Transaction, TransactionStatus)
from Autodesk.Revit.DB.Electrical import ElectricalSystem
from System import Array
from Autodesk.Revit.DB import ElementId

from lowlife import circuit_builtins as builtins, circuit_manager_core as core
from lowlife import electrical_circuits, generic_circuits, manual_circuits, select_list, wire_catalog
from lowlife.element_ids import id_value
from lowlife.generic_circuits_settings import SystemTypeOption
from lowlife.i18n import tr
from lowlife.json_snapshot_common import safe_name, category_name
from lowlife.link_datums_core import natural_key
from lowlife.loi_check import element_info, floor_text
from lowlife.params import param_to_text, set_param_text
from lowlife.route_preview import select_elements
from lowlife.scs import get_workset_name


def _member(el, name=None):
    if not name:
        typ, family, _ = element_info(el.Document, el)
        name = u" · ".join(s for s in (family, typ) if s) or safe_name(el)
    return core.Member(el.UniqueId, id_value(el.Id), name, category_name(el),
                       floor_text(el.Document, el, u""),
                       param_to_text(el.get_Parameter(BuiltInParameter.ALL_MODEL_MARK)),
                       get_workset_name(el) or u"")


def snapshot(doc, load_settings=None, panel_uid=None):
    load_cache = {}
    panels, devices, systems = {}, {}, {}
    keys = [ks.key_param_name for ks in wire_catalog.find_wire_catalogs(doc)
            if ks.is_circuit and ks.key_param_name]
    rows = []
    for c in FilteredElementCollector(doc).OfClass(ElectricalSystem):
        base = c.BaseEquipment
        if panel_uid and (base is None or base.UniqueId != panel_uid):
            continue
        panel = None
        if base is not None:
            if base.UniqueId not in panels:
                panels[base.UniqueId] = _member(base, builtins.panel_name(base) or
                                                builtins.circuit_panel_name(c))
            panel = panels[base.UniqueId]
        members = []
        for el in _devices(c):
            if el.UniqueId not in devices:
                devices[el.UniqueId] = _member(el)
            members.append(devices[el.UniqueId])
        kind = unicode(c.SystemType)
        if kind not in systems:
            systems[kind] = SystemTypeOption(kind).name
        wires = [param_to_text(c.LookupParameter(key)) for key in keys]
        rows.append(core.Circuit(c.UniqueId, id_value(c.Id), c.CircuitNumber or u"",
                                 builtins.circuit_load_name(c), systems[kind], panel,
                                 sorted(members, key=lambda m: natural_key(m.mark or m.name)),
                                 u" · ".join(w for w in wires if w and w != u"-1"), get_workset_name(c) or u""))
        if load_settings is not None:
            from lowlife.circuit_load import circuit_record
            rows[-1].load = circuit_record(c, load_settings, load_cache)
    return sorted(rows, key=lambda r: (natural_key(r.panel), natural_key(r.number), r.element_id))


def resolve_all(doc, uids):
    elements = [doc.GetElement(uid) for uid in uids]
    if any(el is None for el in elements):
        raise ValueError(tr(u"Элемент удалён. Обновите список цепей."))
    return elements


def locate(uidoc, uids, zoom):
    elements = resolve_all(uidoc.Document, set(uids))
    if not elements:
        raise ValueError(tr(u"Нет элементов для показа."))
    select_elements(uidoc, elements)
    if set(uidoc.Selection.GetElementIds()) != set(el.Id for el in elements):
        raise ValueError(tr(u"Revit не смог выделить все элементы.", u"Revit could not select all elements."))
    if zoom:
        uidoc.ShowElements(Array[ElementId]([el.Id for el in elements]))


def _devices(c):
    base = c.BaseEquipment
    return [e for e in c.Elements if base is None or e.Id != base.Id]


def _members(c):
    return set(e.UniqueId for e in _devices(c))


def _source(c):
    return c.BaseEquipment.UniqueId if c.BaseEquipment else None


def _free_types(devices):
    common = None
    for el in devices:
        types = set(unicode(t) for t in electrical_circuits.electrical_system_types(el, free_only=True))
        if not types:
            raise ValueError(tr(u"Нет свободного электрического разъёма у элемента ID {}.").format(
                id_value(el.Id)))
        common = types if common is None else common & types
    if not common:
        raise ValueError(tr(u"У выделенных устройств нет общего свободного типа цепи."))
    return sorted(common)


def _parameters(circuits):
    # Use definition IDs: a shared parameter and a project parameter may have the same name.
    common = None
    for c in circuits:
        params = {id_value(p.Id): p for p in c.Parameters
                  if not p.IsReadOnly and p.StorageType in
                  (StorageType.String, StorageType.Integer, StorageType.Double)
                  and id_value(p.Id) not in (int(BuiltInParameter.RBS_ELEC_CIRCUIT_NAME),
                                             int(BuiltInParameter.RBS_ELEC_CIRCUIT_NUMBER))}
        if common is None:
            common = {key: [p] for key, p in params.items()}
        else:
            for key in list(common):
                if key not in params or params[key].StorageType != common[key][0].StorageType:
                    del common[key]
                else:
                    common[key].append(params[key])
    return {u"{} [ID {}]".format(ps[0].Definition.Name, key): ps
            for key, ps in (common or {}).items()}


class Change(object):
    """Short-lived plan. Prepare, review and write within one ExternalEvent."""
    def __init__(self, doc, action, rows):
        self.doc, self.action, self.rows = doc, action, rows
        if action in ("add", "remove") and len(rows) != 1:
            raise ValueError(tr(u"Выберите одну цепь.", u"Select one circuit."))
        if action not in ("single", "per_device", "add", "remove", "panel", "wire", "name", "param", "sheet"):
            raise ValueError(action)
        self.circuits = resolve_all(doc, [row.uid for row in rows])
        self.lines = []
        self.values = []
        self.expected = {}
        for row, c in zip(rows, self.circuits):
            if (_source(c) != row.panel_uid or _members(c) != set(m.uid for m in row.members)
                    or builtins.circuit_load_name(c) != row.name or (c.CircuitNumber or u"") != row.number):
                raise ValueError(tr(u"Цепь ID {} изменилась. Обновите список.").format(row.element_id))

    def _line(self, row, before, after):
        self.lines.append(u"{}   {}   [ID {}]    {}   →   {}".format(
            row.panel or u"—", row.number, row.element_id, before or u"—", after or u"—"))

    def prepare(self, uidoc, member_uids):
        action, doc = self.action, self.doc
        if doc.IsReadOnly:
            raise ValueError(tr(u"Проект доступен только для чтения."))
        if action in ("single", "per_device", "add", "remove"):
            self.devices = (resolve_all(doc, member_uids) if action == "remove" else
                            [doc.GetElement(eid) for eid in uidoc.Selection.GetElementIds()])
            if not self.devices:
                raise ValueError(tr(u"Сначала выделите устройства в модели Revit."))
            targets = set(el.UniqueId for el in self.devices)
            if action != "remove":
                types = _free_types(self.devices)
            if action in ("single", "per_device"):
                choices = {SystemTypeOption(t).name: t for t in types}
                self.kind = types[0] if len(types) == 1 else choices.get(select_list.show_dropdown(
                    sorted(choices), tr(u"Тип новой цепи")))
                if not self.kind:
                    return
                self.panel = manual_circuits.choose_panel(uidoc, doc)
                if self.panel is None:
                    return
                if self.panel.UniqueId in targets:
                    raise ValueError(tr(u"Панель не может быть нагрузкой своей цепи."))
                count = 1 if action == "single" else len(targets)
                self.lines.append(tr(u"Создать цепей: {} · {} · {} [ID {}]").format(
                    count, self.kind, builtins.panel_name(self.panel) or safe_name(self.panel),
                    id_value(self.panel.Id)))
            else:
                c = self.circuits[0]
                if action == "add" and unicode(c.SystemType) not in types:
                    raise ValueError(tr(u"Устройствам нужен свободный разъём типа {}.").format(c.SystemType))
                expected = core.edit_members(_members(c), targets, _source(c), action == "remove")
                self.expected[c.UniqueId] = (_source(c), expected)
                self._line(self.rows[0], str(self.rows[0].count), str(len(expected)))
            self.lines.extend(u"{}   [ID {}]".format(safe_name(e), id_value(e.Id)) for e in self.devices)
            return
        if action == "panel":
            self.panel = manual_circuits.choose_panel(uidoc, doc)
            if self.panel is None:
                return
            for row, c in zip(self.rows, self.circuits):
                if self.panel.UniqueId in _members(c):
                    raise ValueError(tr(u"Панель не может быть нагрузкой своей цепи."))
                self.expected[c.UniqueId] = (self.panel.UniqueId, _members(c))
                if row.panel_uid != self.panel.UniqueId:
                    self._line(row, row.panel, u"{} [ID {}]".format(
                        builtins.panel_name(self.panel) or safe_name(self.panel), id_value(self.panel.Id)))
            if not self.lines:
                raise ValueError(tr(u"Выбранная панель уже назначена."))
        elif action == "wire":
            options = {u"{} [ID {}]".format(wire_catalog.key_name(w), id_value(w.Id)): w
                       for w in wire_catalog.list_wire_catalog_rows(doc)}
            if not options:
                raise ValueError(tr(u"В проекте нет строк справочника кабелей."))
            self.wire = options.get(select_list.show_dropdown(sorted(options, key=natural_key),
                                                             tr(u"Кабель из справочника")))
            if self.wire is None:
                return
            key = builtins.wire_type_param_name(doc, self.wire.Id)
            self.params = [c.LookupParameter(key) for c in self.circuits]
            for row, p in zip(self.rows, self.params):
                if not p or p.IsReadOnly or p.StorageType != StorageType.ElementId:
                    raise ValueError(tr(u"Проводник недоступен для записи в цепи ID {}.").format(row.element_id))
                self._line(row, param_to_text(p), wire_catalog.key_name(self.wire))
        elif action in ("name", "param"):
            if action == "param":
                options = _parameters(self.circuits)
                if not options:
                    raise ValueError(tr(u"У цепей нет общих редактируемых параметров."))
                key = select_list.show_dropdown(sorted(options, key=natural_key), tr(u"Параметр цепей"))
                if not key:
                    return
                self.params = options[key]
                old = [param_to_text(p) for p in self.params]
                prompt = tr(u"{} · Значение в единицах проекта").format(key)
            else:
                old = [row.name for row in self.rows]
                prompt = tr(u"Имя нагрузки. Можно использовать {1} — старое имя, {2} — номер цепи.")
            text = select_list.show_dropdown(None, tr(u"Правка цепей"), prompt=prompt,
                                             default=old[0] if len(set(old)) == 1 else u"")
            if text is None:
                return
            if not text.strip():
                raise ValueError(tr(u"Введите непустое значение."))
            self.lines.append(prompt)
            for row, before in zip(self.rows, old):
                after = core.load_name(text, before, row.number) if action == "name" else text
                self.values.append(after)
                self._line(row, before, after)

    def _write(self):
        action = self.action
        if action in ("single", "per_device"):
            for group, c, error in generic_circuits.create_groups(
                    self.doc, self.panel, self.devices, self.kind, action):
                if error or c is None:
                    raise ValueError(error or tr(u"Revit не создал цепь"))
                self.circuits.append(c)
                self.expected[c.UniqueId] = (self.panel.UniqueId, set(el.UniqueId for el in group))
        elif action in ("add", "remove"):
            if not electrical_circuits.change_members(self.circuits[0], self.devices, action == "remove"):
                raise ValueError(tr(u"Revit отклонил изменение состава цепи."))
        else:
            for i, c in enumerate(self.circuits):
                if action == "panel":
                    if _source(c) != self.panel.UniqueId:
                        c.SelectPanel(self.panel)
                    continue
                if action == "name":
                    ok = builtins.set_circuit_load_name(c, self.values[i])
                elif action == "wire":
                    ok = builtins.set_circuit_wire_type(self.doc, c, self.wire.Id)
                elif action == "param":
                    ok = set_param_text(self.params[i], self.values[i], project_units_only=True)
                if not ok:
                    raise ValueError(tr(u"Не удалось записать значение в цепь ID {}.").format(id_value(c.Id)))
        self.doc.Regenerate()
        for i, c in enumerate(self.circuits):
            if ((c.UniqueId in self.expected and self.expected[c.UniqueId] != (_source(c), _members(c)))
                    or (action == "wire" and self.params[i].AsElementId() != self.wire.Id)
                    or (action == "name" and builtins.circuit_load_name(c) != self.values[i])):
                raise ValueError(tr(u"Revit не подтвердил изменения цепи ID {}.").format(id_value(c.Id)))

    def apply(self, title, preview=False):
        if not self.lines and not preview:
            raise ValueError(tr(u"Изменений нет."))
        transaction = Transaction(self.doc, title)
        transaction.Start()
        try:
            self._write()
            if preview:
                transaction.RollBack()
                return
            if transaction.Commit() != TransactionStatus.Committed:
                raise ValueError(tr(u"Revit не подтвердил транзакцию."))
        except Exception:
            if transaction.GetStatus() == TransactionStatus.Started:
                transaction.RollBack()
            raise
        return set(c.UniqueId for c in self.circuits)
