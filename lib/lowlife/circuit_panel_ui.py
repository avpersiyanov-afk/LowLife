# -*- coding: utf-8 -*-
"""Inline panel editing. WPF keeps detached values only, including during preview."""
from System import String
from System.Windows import Visibility, GridLength
from System.Windows.Controls import (DataGridLength, DataGridLengthUnitType, DataGridCellInfo,
                                     DataGridSelectionMode)

from lowlife import select_list, text_search, ui_theme
from lowlife.circuit_manager_core import slot_moves
from lowlife.circuit_panel import PanelChange
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.wire_catalog_ui import _cell, add_text_column


class PanelEditor(object):
    def __init__(self, manager):
        self.host = w = manager
        self.lines = w.circuits
        self.data = self.approval = self.edit_key = None
        w.up.Click += self._move
        w.down.Click += self._move
        w.resetOrder.Click += self._move
        w.addField.Click += self._add_field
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

    def start(self, doc, uid, focus_uid, edit_key=None):
        data = PanelChange(doc, uid).detached()
        w, grid = self.host, self.lines
        self.old = (w.index, w.summary.Text, w.windowHeading.Text, list(grid.Columns),
                    [col.DisplayIndex for col in grid.Columns], [r.uid for r in w._selected()],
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
            grid.SelectionMode = DataGridSelectionMode.Single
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
            self._focus(focus_uid)
        except Exception:
            self.cancel()
            raise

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
        grid.SelectionMode = DataGridSelectionMode.Extended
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
        ids = [str(row["Seq"]) for row in self.fields.Rows if text_search.matches(row["Field"], query)]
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
        return {r["Uid"]: _cell(r["Target"]).strip() for r in self.table.Rows}

    def _move(self, sender, args):
        try:
            ui_theme.commit_grid(self.lines)
            uid = self.lines.SelectedItem["Uid"] if self.lines.SelectedItem is not None else None
            original = self.data.original
            if sender == self.host.resetOrder:
                positions = original
            else:
                if not uid:
                    return
                _, positions = slot_moves(original, self._requests())
                order = sorted(positions, key=positions.get)
                index = order.index(uid) + (-1 if sender == self.host.up else 1)
                if 0 <= index < len(order):
                    other = order[index]
                    positions[uid], positions[other] = positions[other], positions[uid]
            self.lines.UnselectAll()
            for r in self.table.Rows:
                key = r["Uid"]
                r["Target"] = str(positions[key]) if original[key] != positions[key] else u""
                r["Order"] = str(positions[key])
            self._focus(uid)
            self.host.feedback.Text = tr(u"Проверьте новые позиции и нажмите «Проверить изменения».")
        except Exception as exc:
            self.host.feedback.Text = u"{}".format(exc)

    def _add_field(self, *args):
        try:
            ui_theme.commit_grid(self.lines)
            key = self.host.fieldChoice.SelectedItem
            if not key:
                return
            field = "Extra" + str(len(self.extra))
            self.table.Columns.Add(field, String)
            for row in self.table.Rows:
                row[field] = self.data.fields[key][row["Uid"]]
            col = add_text_column(self.lines, field, key, DataGridLength(240.0))
            col.ElementStyle = self.host.window.Resources["Cell"]
            self.extra[key] = field
            self.host.columnSearch.Text = u""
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
        w.feedback.Text = tr(u"Правьте жёлтые ячейки. Для смены номера укажите место в столбце «На позицию».")

    def review(self, doc):
        w = self.host
        ui_theme.commit_grid(self.lines)
        ui_theme.commit_grid(w.properties)
        names = {r["Uid"]: _cell(r["Load"]) for r in self.table.Rows}
        values = {r["Uid"]: {key: _cell(r[field]) for key, field in self.extra.items()}
                  for r in self.table.Rows}
        panel = {r["Field"]: _cell(r["Value"]) for r in self.fields.Rows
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
