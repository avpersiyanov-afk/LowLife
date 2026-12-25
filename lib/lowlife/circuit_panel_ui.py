# -*- coding: utf-8 -*-
"""Inline panel editing. WPF keeps detached values only, including during preview."""
from System import String
from System.Windows import Visibility, GridLength
from System.Windows.Controls import (DataGridLength, DataGridLengthUnitType, DataGridCellInfo,
                                     DataGridEditAction)

from lowlife import select_list, text_search, ui_theme
from lowlife.circuit_manager_core import shift_slots, slot_moves
from lowlife.circuit_panel import PanelChange
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.list_drag import ListDragDrop
from lowlife.wire_catalog_ui import _cell, add_text_column


def _rows(table):
    # DataRowCollection's enumerator can fail to unbox under IronPython.
    # Use the full table, including hidden rows, even while Order is changing.
    return (table.Rows[i] for i in range(table.Rows.Count))


class _FieldDrag(ListDragDrop):
    FORMAT = u"LowLifeCircuitField"

    def __init__(self, editor):
        ListDragDrop.__init__(self)
        self.editor = editor
        self._source(editor.host.fieldChoice, u"field")
        self._target(editor.lines)

    def _action(self, target, event):
        editor = self.editor
        if self.source and editor.data and not editor.approval:
            items = editor.host.fieldChoice.Items
            index = self.source[1]
            if 0 <= index < items.Count:
                return editor._add_field, (items[index],)


class PanelEditor(object):
    def __init__(self, manager):
        self.host = w = manager
        self.lines = w.circuits
        self.data = self.approval = self.edit_key = None
        self.batch = {}
        self.drag = _FieldDrag(self)
        self.lines.BeginningEdit += self._begin_cell
        self.lines.CellEditEnding += self._end_cell
        self.lines.RowEditEnding += self._end_row
        w.up.Click += self._move
        w.down.Click += self._move
        w.resetOrder.Click += self._move
        w.addField.Click += lambda *_: self._add_field(w.fieldChoice.SelectedItem)
        w.fieldChoice.SelectionChanged += self._choice_changed
        w.columnSearch.TextChanged += self._filter_columns
        w.fieldSearch.TextChanged += self._filter_fields
        w.backSheet.Click += self._back
        w.cancelSheet.Click += self.cancel

    def _mode(self, editing):
        w = self.host
        on, off = Visibility.Visible, Visibility.Collapsed
        if not editing:
            on, off = off, on
        for control in (w.browseTools, w.browseFilters, w.panelPane, w.editActions,
                        w.createActions, w.removeMember):
            control.Visibility = off
        for control in (w.sheetActions, w.sheetFields, w.sheetTools):
            control.Visibility = on
        self.lines.AllowDrop = editing

    def start(self, doc, uid, focus_uid, edit_key=None):
        data = PanelChange(doc, uid).detached()
        w, grid = self.host, self.lines
        selected = {r.uid for r in w._selected()}
        self.old = (w.index, w.summary.Text, w.windowHeading.Text, list(grid.Columns),
                    [col.DisplayIndex for col in grid.Columns], selected,
                    w.workspaceGrid.ColumnDefinitions[0].Width)
        self.data = data
        self.extra = {}
        self.edit_key = edit_key
        w.ready = False
        try:
            self._mode(True)
            w.workspaceGrid.ColumnDefinitions[0].Width = GridLength(278.0)
            w.windowHeading.Text = tr(u"Щит · {} [ID {}]").format(data.rows[0].panel, data.rows[0].panel_id)
            w.summary.Text = tr(u"Всего цепей: {}").format(len(data.rows))
            w.index = {r.uid: r for r in data.rows}
            grid.ItemsSource = None
            grid.FrozenColumnCount = 0
            grid.Columns.Clear()
            grid.IsReadOnly = grid.CanUserSortColumns = False
            self.table = ui_theme.set_rows(
                grid, ("Uid", "Number", "Slot", "Target", "Load", "System", "Id", "Order"),
                ((r.uid, r.number, str(data.original[r.uid]), u"", r.name, r.system, str(r.element_id),
                  str(data.original[r.uid])) for r in data.rows), ("Order",))
            self.table.DefaultView.Sort = "Order ASC"
            star = DataGridLength(1.0, DataGridLengthUnitType.Star)
            for key, title, size in (("Number", tr(u"Номер Revit"), 134), ("Slot", tr(u"Позиция"), 80),
                                     ("Target", tr(u"На позицию"), 110), ("Load", tr(u"Имя нагрузки"), None),
                                     ("System", tr(u"Система"), 150), ("Id", u"ID", 94)):
                width = DataGridLength(float(size)) if size else star
                column = add_text_column(grid, key, title, width, key not in ("Target", "Load"))
                column.ElementStyle = w.window.Resources["Cell"]
                if key == "Load":
                    column.MinWidth = 162.0
            grid.FrozenColumnCount = 1
            self.fields = ui_theme.set_rows(
                w.properties, ("Field", "Value", "Seq"),
                ((key, data.panel_fields[key], str(i))
                 for i, key in enumerate(sorted(data.panel_fields, key=natural_key))), ("Seq",))
            col = add_text_column(w.properties, "Field", tr(u"Параметр"), star, True)
            col.ElementStyle = w.window.Resources["Cell"]
            col.MinWidth = 128.0
            value_col = add_text_column(w.properties, "Value", tr(u"Значение"), star)
            value_col.MinWidth = 84.0
            value_col.ElementStyle = w.window.Resources["Cell"]
            w.fieldSearch.Text = w.columnSearch.Text = u""
            self._filter_columns()
            self._back()
            w.ready = True
            if len(selected) > 1 and not edit_key:
                w._select_rows(selected)
            else:
                self._focus(focus_uid)
        except Exception:
            self.cancel()
            raise

    def _begin_cell(self, grid, args):
        if not self.data or grid.SelectedItems.Count < 2:
            return
        field = args.Column.Binding.Path.Path
        if field == "Load" or field in self.extra.values():
            row = args.Row.Item
            if row in grid.SelectedItems and field not in self.batch:
                others = [item.Row for item in grid.SelectedItems if item != row]
                self.batch[field] = (_cell(row[field]), others, None)

    def _end_cell(self, grid, args):
        # With LostFocus binding the DataRowView may still contain the original text.
        if self.batch and args.EditAction == DataGridEditAction.Commit:
            field = args.Column.Binding.Path.Path
            if field in self.batch:
                before, others, _ = self.batch[field]
                self.batch[field] = (before, others, args.EditingElement.Text)

    def _end_row(self, grid, args):
        batch, self.batch = self.batch, {}
        if not self.data or args.EditAction != DataGridEditAction.Commit:
            return
        for field, (before, others, value) in batch.items():
            if value is not None and value != before:
                for row in others:
                    row[field] = value

    def begin_edit(self):
        key, self.edit_key = self.edit_key, None
        if key and self.lines.SelectedItem is not None:
            col = self.lines.Columns[2 if key == "Target" else 3]
            self.lines.CurrentCell = DataGridCellInfo(self.lines.SelectedItem, col)
            self.lines.Focus()
            self.lines.BeginEdit()

    def cancel(self, *args):
        w, grid = self.host, self.lines
        if not self.data:
            return
        w.ready = False
        self.data = self.approval = self.edit_key = None
        self.batch = {}
        self._mode(False)
        self._back()
        w.properties.ItemsSource = None
        w.properties.Columns.Clear()
        grid.ItemsSource = None
        grid.FrozenColumnCount = 0
        grid.Columns.Clear()
        w.index, w.summary.Text, w.windowHeading.Text, columns, order, selected, width = self.old
        w.workspaceGrid.ColumnDefinitions[0].Width = width
        grid.IsReadOnly = grid.CanUserSortColumns = True
        for col in columns:
            grid.Columns.Add(col)
        for i in sorted(range(len(order)), key=lambda index: order[index]):
            columns[i].DisplayIndex = order[i]
        grid.FrozenColumnCount = 1
        self.table = self.fields = self.old = None
        w.ready = True
        w._panel_changed()
        w._select_rows(selected)
        w.feedback.Text = w.hint

    def _filter_fields(self, *args):
        if not self.data:
            return
        query = self.host.fieldSearch.Text.strip()
        if not query:
            self.fields.DefaultView.RowFilter = ""
            return
        ids = [str(row["Seq"]) for row in _rows(self.fields) if text_search.matches(row["Field"], query)]
        self.fields.DefaultView.RowFilter = "Seq IN (" + (",".join(ids) or "-1") + ")"

    def _filter_columns(self, *args):
        if self.data:
            keys = sorted(set(self.data.fields) - set(self.extra), key=natural_key)
            select_list.filter_dropdown(self.host.fieldChoice, keys, self.host.columnSearch.Text)
            self._choice_changed()

    def _choice_changed(self, *args):
        self.host.addField.IsEnabled = self.host.fieldChoice.SelectedIndex >= 0

    def _focus(self, uid):
        self.lines.SelectedIndex = -1
        for item in self.lines.Items:
            if not uid or item["Uid"] == uid:
                self.lines.SelectedItem = item
                self.lines.ScrollIntoView(item)
                return
        self.lines.SelectedIndex = 0

    def _requests(self):
        return {r["Uid"]: _cell(r["Target"]).strip() for r in _rows(self.table)}

    def _move(self, sender, args):
        try:
            ui_theme.commit_grid(self.lines)
            selected = {row["Uid"] for row in self.lines.SelectedItems}
            original = self.data.original
            if sender == self.host.resetOrder:
                positions = original
            else:
                if not selected:
                    return
                _, positions = slot_moves(original, self._requests())
                positions = shift_slots(positions, selected, -1 if sender == self.host.up else 1)
            self.lines.UnselectAll()
            for r in _rows(self.table):
                key = r["Uid"]
                r["Target"] = str(positions[key]) if original[key] != positions[key] else u""
                r["Order"] = str(positions[key])
            self.host._select_rows(selected)
            self.host.feedback.Text = tr(u"Проверьте новые позиции и нажмите «Проверить изменения».")
        except Exception as exc:
            self.host.feedback.Text = u"{}".format(exc)

    def _add_field(self, key):
        if not self.data or self.approval or key not in self.data.fields or key in self.extra:
            return
        try:
            ui_theme.commit_grid(self.lines)
            field = "Extra" + str(len(self.extra))
            self.table.Columns.Add(field, String)
            for row in _rows(self.table):
                row[field] = self.data.fields[key][row["Uid"]]
            col = add_text_column(self.lines, field, key, DataGridLength(240.0))
            col.ElementStyle = self.host.window.Resources["Cell"]
            self.extra[key] = field
            self._filter_columns()
            self.lines.ScrollIntoView(self.lines.SelectedItem, col)
        except Exception as exc:
            self.host.feedback.Text = u"{}".format(exc)

    def _back(self, *args):
        self.approval = None
        w = self.host
        w.sheetPreview.Text = u""
        w.sheetPreview.Visibility = w.applySheet.Visibility = w.backSheet.Visibility = Visibility.Collapsed
        w.reviewSheet.Visibility = Visibility.Visible
        w.sheetTools.IsEnabled = w.sheetFields.IsEnabled = True
        self.lines.IsReadOnly = not self.data
        w.feedback.Text = tr(u"Shift выделяет диапазон. F2 меняет имя или параметр выделенных цепей. «Выше» и «Ниже» перемещают их вместе.")

    def review(self, doc):
        w = self.host
        ui_theme.commit_grid(self.lines)
        ui_theme.commit_grid(w.properties)
        names = {r["Uid"]: _cell(r["Load"]) for r in _rows(self.table)}
        values = {r["Uid"]: {key: _cell(r[field]) for key, field in self.extra.items()}
                  for r in _rows(self.table)}
        panel = {r["Field"]: _cell(r["Value"]) for r in _rows(self.fields)
                 if _cell(r["Value"]) != self.data.panel_fields[r["Field"]]}
        inputs = (self._requests(), names, values, panel)
        plan = PanelChange(doc, self.data.rows[0].panel_uid)
        plan.prepare_sheet(*inputs, baseline=self.data)
        plan.apply(w.windowHeading.Text, preview=True)
        self.approval = (inputs, plan.expected_numbers, plan.lines)
        w.sheetPreview.Text = u"\n".join(plan.lines)
        w.sheetPreview.ScrollToHome()
        w.sheetPreview.Visibility = w.applySheet.Visibility = w.backSheet.Visibility = Visibility.Visible
        w.reviewSheet.Visibility = Visibility.Collapsed
        w.sheetTools.IsEnabled = w.sheetFields.IsEnabled = False
        self.lines.IsReadOnly = True
        w.feedback.Text = tr(u"Предпросмотр. Проверьте номера и значения перед записью в Revit.")

    def apply(self, doc):
        inputs, numbers, lines = self.approval
        plan = PanelChange(doc, self.data.rows[0].panel_uid)
        plan.prepare_sheet(*inputs, baseline=self.data)
        plan.expected_numbers = numbers
        plan.lines = lines
        plan.apply(self.host.windowHeading.Text)
        changed = plan.changed | {uid for uid in numbers if plan.before[uid] != numbers[uid]}
        self.cancel()
        return changed
