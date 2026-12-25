# -*- coding: utf-8 -*-
"""Modeless window. Access the model only in Revit callbacks."""
import os
import sys

from pyrevit import forms
from Autodesk.Revit.UI import IExternalEventHandler, ExternalEvent, ExternalEventRequest
from System import Array, String
from System.Windows import Visibility, WindowState, GridLength, GridUnitType
from System.Windows.Controls import DataGridLength, DataGridRow
from lowlife import circuit_load
from lowlife.circuit_load import reading_text
from System.Windows.Input import Key, Keyboard, ModifierKeys
from lowlife import circuit_manager as api, circuit_manager_core as core, ui_theme, xaml_i18n
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.opening_tasks_core import guid
from lowlife.workset_manager_dialog import confirm_lines

_XAML = os.path.join(os.path.dirname(__file__), "xaml", "circuit_manager.xaml")
_WINDOWS = {}


class Handler(IExternalEventHandler):
    __namespace__ = "LowLife.Circuits.Manager_" + guid().replace("-", "")

    def __init__(self, window):
        self.window = window

    def GetName(self):
        return "LowLife Circuit Manager"

    def Execute(self, uiapp):
        w = self.window
        if w.closed:
            w._detach(uiapp)
            return
        if not w.pending:
            return
        try:
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None or uidoc.Document != w.document:
                raise ValueError(tr(u"Вернитесь в модель, для которой открыто окно."))
            w.perform(uidoc, *w.pending)
        except Exception as exc:
            w.feedback.Text = u"{}".format(exc)
        finally:
            if w.load_view and not w.feedback.Text:
                w.loadHint.Visibility = Visibility.Visible
            w.pending = None
            w.window.IsEnabled = True
            if w.editor and w.editor.edit_key:
                try:
                    w.editor.begin_edit()
                except Exception as exc:
                    w.feedback.Text = u"{}".format(exc)


class Manager(object):
    def __getattr__(self, name):
        control = self.window.FindName(name)
        if control is None:
            raise AttributeError(name)
        return control

    def __init__(self, uidoc, load_settings=None):
        self.load_settings = load_settings
        self.load_view = load_settings is not None
        source = xaml_i18n.load(_XAML)
        if sys.version_info[0] == 2:
            self.window = forms.WPFWindow(source, literal_string=True)
        else:
            # pyRevit's CPython engine exposes WPFWindow as an unsupported stub.
            from System.Windows.Markup import XamlReader
            from System.Windows.Interop import WindowInteropHelper
            self.window = XamlReader.Parse(source)
            WindowInteropHelper(self.window).Owner = uidoc.Application.MainWindowHandle
        self.editor = None
        self.hint = self.feedback.Text
        if self.load_view:
            self.editSchedule.Visibility = Visibility.Collapsed
            self.window.Title = self.windowHeading.Text = tr(u"Нагрузка электрических цепей")
            self.memberPane.Visibility = self.editActions.Visibility = Visibility.Collapsed
            self.createActions.Visibility = Visibility.Collapsed
            self.loadPane.Visibility = Visibility.Visible
            for i, size, minimum in ((0, 1.8, 145), (2, 3.6, 245), (4, 5, 420)):
                column = self.workspaceGrid.ColumnDefinitions[i]
                column.MinWidth = minimum
                column.Width = GridLength(float(size), GridUnitType.Star)
            self.panelsHeading.Height = self.circuitHeader.Height = 32
            self.circuits.Columns[0].Width = DataGridLength(128.0)
            self.circuitSystemColumn.Visibility = self.circuitIdColumn.Visibility = Visibility.Visible
            self.allLoads.Visibility = Visibility.Visible
            self.allLoads.Click += lambda *_: self.circuits.UnselectAll()
            self.feedback.Text = u""
            self.loadHint.Visibility = Visibility.Visible
            self.loadMode.SelectionChanged += self._refresh_loads
            self.loads.SelectionChanged += self._load_details
        else:
            from lowlife.circuit_panel_ui import PanelEditor
            self.editor = PanelEditor(self)
        self.document = uidoc.Document
        self.window.Title += u"   \u00b7   " + self.document.Title
        self.ready = self.closed = False
        self.pending = self.scope = None
        self.actions = {
            self.editSchedule: "sheet", self.reviewSheet: "review", self.applySheet: "apply",
            self.reload: "reload", self.bySelection: "selection", self.showDevices: "devices",
            self.showPanel: "source", self.selectCircuits: "select", self.showMember: "member",
            self.editName: "name", self.editWire: "wire", self.editParam: "param",
            self.movePanel: "panel", self.addMember: "add", self.removeMember: "remove",
            self.createSingle: "single", self.createEach: "per_device",
        }
        self.issueFilter.ItemsSource = Array[String]([tr(u"Все цепи"), tr(u"Без панели"),
                                                      tr(u"Без имени нагрузки"), tr(u"Без устройств")])
        self.issueFilter.SelectedIndex = 0
        self.systemFilter.SelectionChanged += self._filter
        self.issueFilter.SelectionChanged += self._filter
        self.searchBox.TextChanged += self._filter
        self.panels.SelectionChanged += self._panel_changed
        self.circuits.SelectionChanged += self._circuit_changed
        self.members.SelectionChanged += self._member_changed
        self.circuits.MouseDoubleClick += self._double_click
        self.members.MouseDoubleClick += self._double_click
        self.resetFilters.Click += self._reset
        self.window.PreviewKeyDown += self._key
        for button in self.actions:
            button.Click += self._request
        self._load()
        self.handler = Handler(self)
        self.event = ExternalEvent.Create(self.handler)
        self.window.Closed += self._closed
        self.selection_handler = None
        if not self.load_view:
            uiapp = uidoc.Application
            self.last_selection = None
            self.selection_handler = self._selection_changed
            self.use_idle = not hasattr(uiapp, "SelectionChanged")
            if self.use_idle:  # Revit 2022
                uiapp.Idling += self.selection_handler
            else:
                uiapp.SelectionChanged += self.selection_handler
            self._selection_changed(uiapp, None)

    def _closed(self, *args):
        self.closed = True
        if self.load_view:
            self.event.Dispose()
        else:
            # Unsubscribe in Revit's API context, outside the WPF Closed event.
            self.event.Raise()
        if _WINDOWS.get(self.load_view) is self:
            del _WINDOWS[self.load_view]

    def _detach(self, uiapp):
        if self.selection_handler is None:
            return
        if self.use_idle:
            uiapp.Idling -= self.selection_handler
        else:
            uiapp.SelectionChanged -= self.selection_handler
        self.selection_handler = None
        self.event.Dispose()

    def _selection_changed(self, uiapp, args):
        try:
            if self.closed:
                self._detach(uiapp)
                return
            if args is not None and not self.use_idle:
                if args.GetDocument() == self.document:
                    self._follow_selection(args.GetSelectedElements())
                return
            uidoc = uiapp.ActiveUIDocument
            if uidoc is not None and uidoc.Document == self.document:
                self._follow_selection(uidoc.Selection.GetElementIds())
        except Exception as exc:
            self.feedback.Text = u"{}".format(exc)

    def _follow_selection(self, ids):
        current = next(iter(ids)) if len(ids) == 1 else None
        if current == self.last_selection:
            return
        self.last_selection = current
        if current is None or self.pending or not self.ready or self.editor.data:
            return
        self._show_selection([current], automatic=True)

    def _show_selection(self, ids, automatic=False):
        elements = (self.document.GetElement(i) for i in ids)
        scope = {el.UniqueId for el in elements if el is not None}
        if automatic:
            # Keep the target circuit when selecting unconnected devices to add.
            if not core.filter_rows(self.rows, selection=scope):
                self.feedback.Text = tr(
                    u"Для выбранного элемента цепей в списке нет. Выбор в менеджере сохранён.",
                    u"No circuits in the list for this element. The manager selection is unchanged.")
                return
            self.feedback.Text = self.hint
        elif not scope:
            raise ValueError(tr(u"Выделите устройство, панель или цепь в Revit."))
        self._reset(scope=scope)
        if self.circuits.Items.Count == 1:
            self.circuits.SelectedIndex = 0

    def _load(self, select=None, reset=False):
        rows = api.snapshot(self.document, self.load_settings)
        self.ready = False
        self.rows = rows
        if self.load_view:
            modes = sorted(set(k for r in rows for e in r.load["equipment"] for k in e["modes"]))
            current = self.loadMode.SelectedItem
            self.loadMode.ItemsSource = Array[String]([tr(u"По параметрам оборудования")] + modes)
            self.loadMode.SelectedIndex = modes.index(current) + 1 if current in modes else 0
        self.index = {r.uid: r for r in rows}
        systems = [tr(u"Все системы")] + sorted(set(r.system for r in rows))
        current = self.systemFilter.SelectedItem
        self.systemFilter.ItemsSource = Array[String](systems)
        self.systemFilter.SelectedIndex = systems.index(current) if current in systems else 0
        if reset:
            self._reset()
        else:
            self.ready = True
            self._filter()
        self._select_rows(select)

    def _select_rows(self, select):
        if select:
            self.ready = False
            for item in self.circuits.Items:
                if item["Uid"] in select:
                    self.circuits.SelectedItems.Add(item)
            self.ready = True
            self._circuit_changed()
            if self.circuits.SelectedItem is not None:
                self.circuits.ScrollIntoView(self.circuits.SelectedItem)

    def _reset(self, *args, **kwargs):
        self.ready = False
        self.scope = kwargs.get("scope")
        self.systemFilter.SelectedIndex = self.issueFilter.SelectedIndex = 0
        self.searchBox.Text = u""
        self.panels.SelectedIndex = -1
        self.ready = True
        self._filter()

    def _filter(self, *args):
        if not self.ready:
            return
        system = self.systemFilter.SelectedItem if self.systemFilter.SelectedIndex > 0 else None
        self.filtered = core.filter_rows(self.rows, self.searchBox.Text, system, self.scope,
                                         self.issueFilter.SelectedIndex)
        selected = self._panel_key()
        groups = [(u"*", tr(u"Все панели"), len(self.filtered))] + core.panel_groups(self.filtered)
        self.ready = False
        ui_theme.set_rows(self.panels, ("Uid", "Label", "Qty"),
                          ((uid or u"", label, str(n)) for uid, label, n in groups), ("Qty",))
        keys = [uid or u"" for uid, label, n in groups]
        self.panels.SelectedIndex = keys.index(selected) if selected in keys else 0
        self.ready = True
        self._panel_changed()

    def _panel_key(self):
        row = self.panels.SelectedItem
        return row["Uid"] if row is not None else u"*"

    def _panel_changed(self, *args):
        if not self.ready:
            return
        key = self._panel_key()
        rows = [r for r in self.filtered if key == u"*" or key == (r.panel_uid or u"")]
        self.ready = False
        if self.load_view:
            visibility = Visibility.Visible if key == u"*" else Visibility.Collapsed
            self.loads.Columns[6].Visibility = visibility
            self.circuits.Columns[2].Visibility = visibility
        self.visible_rows = rows
        ui_theme.set_rows(self.circuits, ("Uid", "Num", "Load", "Panel", "Qty", "Kind", "Wire", "Workset", "Id"),
                          ((r.uid, r.number, r.name, r.panel or tr(u"Без панели"), str(r.count), r.system,
                            r.wire, r.workset, str(r.element_id)) for r in rows), ("Qty", "Id"))
        self.summary.Text = tr(u"Показано {} из {}").format(len(rows), len(self.rows))
        if self.scope is not None:
            self.summary.Text += tr(u" · По выделению")
        self.empty.Visibility = Visibility.Collapsed if rows else Visibility.Visible
        self.empty.Text = (tr(u"Совпадений нет. Сбросьте фильтры.") if self.rows else
                           tr(u"Цепей пока нет. Выделите устройства в Revit и создайте цепь."))
        self.ready = True
        self._circuit_changed()

    def _selected(self):
        return [self.index[r["Uid"]] for r in self.circuits.SelectedItems]

    def _circuit_changed(self, *args):
        if not self.ready:
            return
        rows = self._selected()
        self.circuitsHeading.Text = tr(u"Цепи · выбрано {}").format(len(rows))
        self.selectCircuits.IsEnabled = bool(rows)
        self.showPanel.IsEnabled = any(r.panel_uid for r in rows)
        if self.load_view:
            self.allLoads.IsEnabled = bool(rows)
            self.showDevices.IsEnabled = any(r.members for r in rows)
            self._refresh_loads()
            return
        self.editSchedule.IsEnabled = bool(core.panel_key(rows, self._panel_key()))
        members = {}
        for row in rows:
            for m in row.members:
                members[m.uid] = m
        self.membersHeading.Text = tr(u"Состав · устройств {}").format(len(members))
        ui_theme.set_rows(self.members, ("Uid", "Mark", "Device", "Level", "Category", "Id"),
                          ((m.uid, m.mark, m.name, m.level, m.category, str(m.number))
                           for m in sorted(members.values(), key=lambda m: natural_key(m.mark or m.name))),
                          ("Id",))
        for button in (self.editName, self.editParam, self.editWire, self.movePanel):
            button.IsEnabled = bool(rows)
        self.showDevices.IsEnabled = bool(members)
        self.addMember.IsEnabled = len(rows) == 1
        self._member_changed()

    def _refresh_loads(self, *args):
        if not self.ready:
            return
        rows = self._selected() or self.visible_rows
        mode = self.loadMode.SelectedItem if self.loadMode.SelectedIndex > 0 else None
        active = self.loads.SelectedItem
        uid = active["Uid"] if active is not None else None
        values = []
        selected = 0
        for row in rows:
            if row.uid == uid:
                selected = len(values)
            data = circuit_load.apply_mode(row.load, mode)
            values.append((row.uid, row.number or str(row.element_id),
                           reading_text(data["voltage_v"]),
                           reading_text(data["current_a"], data["estimated"]),
                           reading_text(data["power_w"]),
                           reading_text(data["load_va"], data["estimated"]),
                           reading_text(data["voltage_drop_pct"], data["estimated"]),
                           row.panel or tr(u"Без панели")))
        self.loadPane.RowDefinitions[1].Height = (
            GridLength.Auto if len(values) <= 3 else GridLength(1.25, GridUnitType.Star))
        self.loadHeading.Text = tr(u"Нагрузка · {}").format(len(values))
        ui_theme.set_rows(self.loads, ("Uid", "Num", "Voltage", "Current", "Power",
                                       "Apparent", "Drop", "Panel"), values)
        if values:
            self.loads.SelectedIndex = selected
            self.loads.ScrollIntoView(self.loads.SelectedItem)
        else:
            self._load_details()

    def _load_details(self, *args):
        active = self.loads.SelectedItem
        if active is None:
            self.loadTitle.Text = self.loadCable.Text = self.loadLimits.Text = u""
            self.equipment.ItemsSource = None
            return
        row = self.index[active["Uid"]]
        data = row.load
        self.loadTitle.Text = tr(u"Панель {} · Цепь {} · Устройств {}").format(
            row.panel or tr(u"Без панели"), active["Num"], data["element_count"])
        self.loadCable.Text = tr(u"Кабель {} · {} мм² · {} м").format(
            data["wire"] or row.wire or u"\u2014", reading_text(data["conductor"]["section_mm2"]),
            reading_text(data["length_m"]))
        self.loadLimits.Text = tr(u"Допустимый ток {} А · Запас {} А · ΔU {} В").format(
            reading_text(data["ampacity_a"]), reading_text(data["reserve_a"], data["estimated"]),
            reading_text(data["voltage_drop_v"], data["estimated"]))
        ui_theme.set_rows(self.equipment, ("Device", "Voltage", "Current", "Power", "Type", "Category", "Id"),
                          ((e.Name or e.Type, reading_text(e.Voltage), e.CurrentText, reading_text(e.Power),
                            e.Type, e.Category, str(e.Id)) for e in circuit_load.equipment_rows(data)), ("Id",))

    def _member_changed(self, *args):
        n = self.members.SelectedItems.Count
        self.showMember.IsEnabled = n > 0
        self.removeMember.IsEnabled = (self.circuits.SelectedItems.Count == 1 and
                                       0 < n < self.members.Items.Count)

    def _key(self, sender, args):
        if self.editor and self.editor.data:
            if args.Key == Key.F and Keyboard.Modifiers == ModifierKeys.Control:
                self.columnSearch.Focus()
                self.columnSearch.SelectAll()
                args.Handled = True
            return
        if args.Key == Key.F and Keyboard.Modifiers == ModifierKeys.Control:
            self.searchBox.Focus()
            self.searchBox.SelectAll()
            args.Handled = True
        elif args.Key == Key.F5:
            self._request(self.reload)
            args.Handled = True

    def _double_click(self, grid, args):
        if isinstance(grid.ContainerFromElement(args.OriginalSource), DataGridRow):
            if grid == self.circuits and self.editor:
                if self.editor.data:
                    if not self.editor.approval and grid.CurrentColumn in (grid.Columns[0], grid.Columns[1]):
                        self.editor.edit_key = "Target"
                        self.editor.begin_edit()
                        args.Handled = True
                    return
                if self.editSchedule.IsEnabled and grid.CurrentColumn in (grid.Columns[0], grid.Columns[1]):
                    key = "Target" if grid.CurrentColumn == grid.Columns[0] else "Load"
                    self._request(self.editSchedule, edit_key=key)
                    args.Handled = True
                    return
            self._request(self.showMember if grid == self.members else self.showDevices)

    def _request(self, button, *args, **kwargs):
        if self.pending or not button.IsEnabled:
            return
        self.pending = (self.actions[button], self._selected(),
                        [item["Uid"] for item in self.members.SelectedItems], button.Content,
                        kwargs.get("edit_key"))
        self.feedback.Text = u""
        if self.load_view:
            self.loadHint.Visibility = Visibility.Collapsed
        try:
            if self.event.Raise() != ExternalEventRequest.Accepted:
                raise ValueError(tr(u"Revit занят. Повторите действие."))
            self.window.IsEnabled = False
        except Exception as exc:
            self.pending = None
            self.feedback.Text = u"{}".format(exc)

    def perform(self, uidoc, action, rows, members, title, edit_key=None):
        if self.editor and self.editor.data:
            if action not in ("review", "apply", "devices", "source", "member", "select"):
                return
        if action == "sheet":
            key = core.panel_key(rows, self._panel_key())
            if self.editor and key:
                self.editor.start(self.document, key, rows[0].uid if rows else None, edit_key)
            return
        if action == "review":
            self.editor.review(self.document)
            return
        if action == "reload":
            self._load({r.uid for r in rows})
            return
        if action == "selection":
            self._show_selection(uidoc.Selection.GetElementIds())
            return
        if action in ("devices", "source", "member", "select"):
            targets = {"devices": [m.uid for r in rows for m in r.members],
                       "source": [r.panel_uid for r in rows if r.panel_uid],
                       "member": members, "select": [r.uid for r in rows]}
            try:
                api.locate(uidoc, targets[action], action != "select")
            finally:
                # Remember our own selection before Revit delivers a delayed event.
                if not self.load_view:
                    self._follow_selection(uidoc.Selection.GetElementIds())
            return
        if action == "apply":
            selected = self.editor.apply(self.document) or {r.uid for r in rows}
            message = tr(u"Схема щита обновлена. Отмена в Revit — Ctrl+Z.")
        else:
            change = api.Change(self.document, action, [] if action in ("single", "per_device") else rows)
            change.prepare(uidoc, members)
            if not change.lines or not confirm_lines(title, change.lines, tr(u"Отмена"), self.window):
                return
            selected = change.apply(title)
            message = tr(u"Готово. Цепей: {}. Отмена в Revit — Ctrl+Z.").format(len(selected))
        try:
            self._load(selected, reset=action in ("single", "per_device", "panel"))
        except Exception as exc:
            message += tr(u" Нажмите F5. Ошибка обновления: {}").format(exc)
        self.feedback.Text = message


def show(uidoc, load_settings=None):
    key = load_settings is not None
    existing = _WINDOWS.get(key)
    if existing is not None and existing.document == uidoc.Document:
        if existing.window.WindowState == WindowState.Minimized:
            existing.window.WindowState = WindowState.Normal
        existing.window.Activate()
        return
    if existing is not None:
        existing.window.Close()
    manager = Manager(uidoc, load_settings)
    _WINDOWS[key] = manager
    ui_theme.apply(manager.window).Show()
