# -*- coding: utf-8 -*-
"""Modeless window. Only the external event dereferences model objects after Show."""
import os
import sys

from pyrevit import forms
from Autodesk.Revit.UI import IExternalEventHandler, ExternalEvent, ExternalEventRequest
from System import Array, String
from System.Windows import Visibility, WindowState
from System.Windows.Controls import DataGridRow
from System.Windows.Input import Key, Keyboard, ModifierKeys
from lowlife import circuit_manager as api, circuit_manager_core as core, ui_theme, xaml_i18n
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.opening_tasks_core import guid
from lowlife.workset_manager_dialog import confirm_lines

_XAML = os.path.join(os.path.dirname(__file__), "xaml", "circuit_manager.xaml")
_WINDOW = None


class Handler(IExternalEventHandler):
    __namespace__ = "LowLife.Circuits.Manager_" + guid().replace("-", "")

    def __init__(self, window):
        self.window = window

    def GetName(self):
        return "LowLife Circuit Manager"

    def Execute(self, uiapp):
        w = self.window
        if w.closed or not w.pending:
            return
        try:
            uidoc = uiapp.ActiveUIDocument
            if uidoc is None or uidoc.Document != w.document:
                raise ValueError(tr(u"Вернитесь в модель, для которой открыто окно."))
            w.perform(uidoc, *w.pending)
        except Exception as exc:
            w.feedback.Text = u"{}".format(exc)
        finally:
            w.pending = None
            w.window.IsEnabled = True


class Manager(object):
    def __getattr__(self, name):
        control = self.window.FindName(name)
        if control is None:
            raise AttributeError(name)
        return control

    def __init__(self, uidoc):
        source = xaml_i18n.load(_XAML)
        if sys.version_info[0] == 2:
            self.window = forms.WPFWindow(source, literal_string=True)
        else:
            # pyRevit's CPython engine exposes WPFWindow as an unsupported stub.
            from System.Windows.Markup import XamlReader
            from System.Windows.Interop import WindowInteropHelper
            self.window = XamlReader.Parse(source)
            WindowInteropHelper(self.window).Owner = uidoc.Application.MainWindowHandle
        self.document = uidoc.Document
        self.window.Title += u"   ·   " + self.document.Title
        self.ready = self.closed = False
        self.pending = self.scope = None
        self.actions = {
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

    def _closed(self, *args):
        global _WINDOW
        self.closed = True
        self.event.Dispose()
        if _WINDOW is self:
            _WINDOW = None

    def _load(self, select=None, reset=False):
        rows = api.snapshot(self.document)
        self.ready = False
        self.rows = rows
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
        members = {}
        for row in rows:
            for m in row.members:
                members[m.uid] = m
        self.circuitsHeading.Text = tr(u"Цепи · выбрано {}").format(len(rows))
        self.membersHeading.Text = tr(u"Состав · устройств {}").format(len(members))
        ui_theme.set_rows(self.members, ("Uid", "Mark", "Device", "Level", "Category", "Id"),
                          ((m.uid, m.mark, m.name, m.level, m.category, str(m.number))
                           for m in sorted(members.values(), key=lambda m: natural_key(m.mark or m.name))),
                          ("Id",))
        for button in (self.editName, self.editParam, self.editWire, self.movePanel, self.selectCircuits):
            button.IsEnabled = bool(rows)
        self.showPanel.IsEnabled = any(r.panel_uid for r in rows)
        self.showDevices.IsEnabled = bool(members)
        self.addMember.IsEnabled = len(rows) == 1
        self._member_changed()

    def _member_changed(self, *args):
        n = self.members.SelectedItems.Count
        self.showMember.IsEnabled = n > 0
        self.removeMember.IsEnabled = (self.circuits.SelectedItems.Count == 1 and
                                       0 < n < self.members.Items.Count)

    def _key(self, sender, args):
        if args.Key == Key.F and Keyboard.Modifiers == ModifierKeys.Control:
            self.searchBox.Focus()
            self.searchBox.SelectAll()
            args.Handled = True
        elif args.Key == Key.F5:
            self._request(self.reload)
            args.Handled = True

    def _double_click(self, grid, args):
        if isinstance(grid.ContainerFromElement(args.OriginalSource), DataGridRow):
            self._request(self.showMember if grid == self.members else self.showDevices)

    def _request(self, button, *args):
        if self.pending or not button.IsEnabled:
            return
        self.pending = (self.actions[button], self._selected(),
                        [item["Uid"] for item in self.members.SelectedItems], button.Content)
        self.feedback.Text = u""
        try:
            if self.event.Raise() != ExternalEventRequest.Accepted:
                raise ValueError(tr(u"Revit занят. Повторите действие."))
            self.window.IsEnabled = False
        except Exception as exc:
            self.pending = None
            self.feedback.Text = u"{}".format(exc)

    def perform(self, uidoc, action, rows, members, title):
        if action == "reload":
            self._load({r.uid for r in rows})
            return
        if action == "selection":
            scope = {self.document.GetElement(i).UniqueId for i in uidoc.Selection.GetElementIds()}
            if not scope:
                raise ValueError(tr(u"Выделите устройство, панель или цепь в Revit."))
            self._reset(scope=scope)
            if self.circuits.Items.Count == 1:
                self.circuits.SelectedIndex = 0
            return
        if action in ("devices", "source", "member", "select"):
            targets = {"devices": [m.uid for r in rows for m in r.members],
                       "source": [r.panel_uid for r in rows if r.panel_uid],
                       "member": members, "select": [r.uid for r in rows]}
            api.locate(uidoc, targets[action], action != "select")
            return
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


def show(uidoc):
    global _WINDOW
    if _WINDOW is not None and _WINDOW.document == uidoc.Document:
        if _WINDOW.window.WindowState == WindowState.Minimized:
            _WINDOW.window.WindowState = WindowState.Normal
        _WINDOW.window.Activate()
        return
    if _WINDOW is not None:
        _WINDOW.window.Close()
    _WINDOW = Manager(uidoc)
    ui_theme.apply(_WINDOW.window).Show()
