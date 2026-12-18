# -*- coding: utf-8 -*-
"""Panel schedule edits. A rollback pass obtains the actual Revit numbers for review."""
from Autodesk.Revit.DB import FilteredElementCollector
from Autodesk.Revit.DB.Electrical import PanelScheduleView

from lowlife import circuit_builtins as builtins, circuit_manager as manager
from lowlife.circuit_manager_core import PanelData, slot_moves
from lowlife.element_ids import id_value
from lowlife.i18n import tr
from lowlife.params import param_to_text, set_param_text


def _slot_cell(view, slot, expected_uid):
    if slot > view.GetTableData().NumberOfSlots:
        raise ValueError(tr(u"Позиция {} за пределами схемы.").format(slot))
    rows, cols = view.GetCellsBySlotNumber(slot)
    if not len(rows) or not len(cols):
        raise ValueError(tr(u"В схеме нет позиции {}.").format(slot))
    row, col = rows[0], cols[0]
    if (view.IsSlotLocked(row, col) or view.IsSlotGrouped(row, col)
            or view.IsSpare(row, col) or view.IsSpace(row, col)):
        raise ValueError(tr(u"Позиция {} заблокирована, сгруппирована или зарезервирована.").format(slot))
    item = view.GetCircuitByCell(row, col)
    if (item.UniqueId if item else None) != expected_uid:
        raise ValueError(tr(u"Позиция {} не совпадает с началом цепи.").format(slot))
    return row, col


def _move_slots(doc, panel, moves):
    view = next((v for v in FilteredElementCollector(doc).OfClass(PanelScheduleView)
                 if not v.IsPanelScheduleTemplate() and v.GetPanel() == panel.Id), None)
    temporary = view is None
    if temporary:
        view = PanelScheduleView.CreateInstanceView(doc, panel.Id)
        doc.Regenerate()
        dependents = set(view.GetDependentElements(None)) | {view.Id}
    for uid, src, dst, other in moves:
        args = _slot_cell(view, src, uid) + _slot_cell(view, dst, other)
        if not view.CanMoveSlotTo(*args):
            raise ValueError(tr(u"Revit не разрешает перенос с позиции {} на {}.").format(src, dst))
        view.MoveSlotTo(*args)
        doc.Regenerate()
    if temporary:
        # A generated view can have its own dependent records. Never remove other objects.
        if set(doc.Delete(view.Id)) - dependents:
            raise ValueError(tr(u"Не удалось безопасно убрать временную схему щита."))
        doc.Regenerate()


class PanelChange(manager.Change):
    def __init__(self, doc, panel_uid):
        rows = manager.snapshot(doc, panel_uid=panel_uid)
        if not rows:
            raise ValueError(tr(u"У щита нет цепей. Нажмите F5."))
        manager.Change.__init__(self, doc, "sheet", rows)
        self.panel_uid = panel_uid
        self.original = {c.UniqueId: c.StartSlot for c in self.circuits}
        self.fields = manager._parameters(self.circuits)
        self.panel_fields = manager._parameters([doc.GetElement(panel_uid)])
        self.before = {r.uid: r.number for r in rows}
        self.expected_numbers = None
        self.changed = set()

    def detached(self):
        fields = {key: {r.uid: param_to_text(p) for r, p in zip(self.rows, params)}
                  for key, params in self.fields.items()}
        panel = {key: param_to_text(ps[0]) for key, ps in self.panel_fields.items()}
        return PanelData(self.rows, self.original, fields, panel)

    def prepare_sheet(self, requests, names, values, panel_values, baseline=None):
        """Freeze only changed values. Keys are independent of grid sort order."""
        if self.doc.IsReadOnly:
            raise ValueError(tr(u"Проект доступен только для чтения."))
        if baseline is not None:
            baseline.check_current(self.detached(), values, panel_values)
        self.lines = []
        self.changed = set()
        self.expected_numbers = None
        self.edits = []
        self.names = {}
        self.moves, self.targets = (slot_moves(self.original, requests) if any(requests.values())
                                    else ([], self.original))
        for i, row in enumerate(self.rows):
            if row.uid in names and names[row.uid] != row.name:
                name = names[row.uid].strip()
                if not name:
                    raise ValueError(tr(u"Введите непустое значение."))
                self.names[row.uid] = name
                self.changed.add(row.uid)
                self._line(row, row.name, name)
            for key, text in values.get(row.uid, {}).items():
                self._edit(row.uid, key, self.fields[key][i], text, row.number)
        for key, text in panel_values.items():
            self._edit(self.panel_uid, key, self.panel_fields[key][0], text, self.rows[0].panel)
        if not self.lines and not self.moves:
            raise ValueError(tr(u"Изменений нет."))

    def _edit(self, uid, key, param, value, label):
        before = param_to_text(param)
        if before == value:
            return
        if not value.strip():
            raise ValueError(tr(u"Введите непустое значение."))
        self.lines.append(u"{}   ·   {}   {} → {}".format(label, key, before or u"—", value))
        self.edits.append((uid, id_value(param.Id), value))
        if uid != self.panel_uid:
            self.changed.add(uid)

    def _write(self):
        doc = self.doc
        panel = doc.GetElement(self.panel_uid)
        if self.moves:
            _move_slots(doc, panel, self.moves)
        for uid, name in self.names.items():
            if not builtins.set_circuit_load_name(doc.GetElement(uid), name):
                raise ValueError(tr(u"Не удалось записать имя нагрузки."))
        for uid, pid, value in self.edits:
            el = doc.GetElement(uid)
            p = next((p for p in el.Parameters if id_value(p.Id) == pid), None)
            if p is None or p.IsReadOnly or not set_param_text(p, value, project_units_only=True):
                raise ValueError(tr(u"Не удалось записать параметр ID {} элемента ID {}.").format(
                    pid, id_value(el.Id)))
        doc.Regenerate()
        numbers = {}
        for row in self.rows:
            c = doc.GetElement(row.uid)
            if (not c or manager._source(c) != self.panel_uid or c.StartSlot != self.targets[row.uid]
                    or manager._members(c) != set(m.uid for m in row.members)
                    or (row.uid in self.names and builtins.circuit_load_name(c) != self.names[row.uid])):
                raise ValueError(tr(u"Revit не подтвердил изменения цепи ID {}.").format(row.element_id))
            numbers[row.uid] = c.CircuitNumber or u""
        if self.expected_numbers is not None:
            if numbers != self.expected_numbers:
                raise ValueError(tr(u"Номера после записи отличаются от предпросмотра."))
            return
        for row in self.rows:
            uid = row.uid
            a, b = self.original[uid], self.targets[uid]
            if a != b or numbers[uid] != self.before[uid]:
                self.lines.append(tr(u"Позиция {} → {}   ·   № {} → {}   ·   {} [ID {}]").format(
                    a, b, self.before[uid], numbers[uid], row.name, row.element_id))
                self.changed.add(uid)
        self.expected_numbers = numbers
