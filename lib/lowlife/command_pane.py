# -*- coding: utf-8 -*-
"""LowLife command launcher. Only the external event posts Revit commands."""
try:
    unicode
except NameError:
    unicode = str

import os
import uuid
from lowlife import datum_filter_panel as dock
from lowlife import favorites, panel_themes as themes, ribbon_catalog, ui_theme
from lowlife.i18n import tr
from Autodesk.Revit.UI import (DockablePane, IDockablePaneProvider, ExternalEvent,
                              ExternalEventRequest, IExternalEventHandler)
from System.Windows import Thickness, HorizontalAlignment, TextWrapping
from System.Windows.Controls import (Page, DockPanel, Dock, StackPanel, Button,
                                     Expander, ScrollViewer, TextBlock, Image,
                                     TextBox, CheckBox, ScrollBarVisibility)
from System.Windows.Media import Brushes
from System.Windows.Input import Key, Keyboard, ModifierKeys
from pyrevit import forms

_NS = 'LowLife.Commands.N' + uuid.uuid4().hex


class Commands(object):
    guid = '14587bfc-7da3-451e-a11a-7aaaf09b2d8d'
    state_key = themes.WINDOW_KEY
    title = u'LowLife'


class Launch(IExternalEventHandler):
    __namespace__ = _NS

    def __init__(self, pane):
        self.pane = pane

    def GetName(self):
        return 'LowLife commands'

    def Execute(self, uiapp):
        entry = self.pane.pending
        self.pane.pending = None
        if entry is None or not self.pane.active:
            return
        try:
            from lowlife import ribbon_search
            error = ribbon_search.run_button(uiapp, entry, highlight=False)
        except Exception as exc:
            error = unicode(exc)
        if error:
            forms.alert(error, title=Commands.title)


class Pane(IDockablePaneProvider):
    __namespace__ = _NS

    def __init__(self, uiapp, definition):
        self.active = False
        self.pending = self.theme = None
        self.entries = []
        self.custom = {}
        self.icons = {}
        self.expanded = set()
        self.filtered = False
        self.page = Page()
        self.page.Background = Brushes.White
        self.page.Foreground = Brushes.Black
        layout = DockPanel()
        layout.Margin = Thickness(8)
        self.page.Content = layout
        self.label = TextBlock()
        self.search = TextBox()
        self.search.Padding = Thickness(5)
        self.only_theme = CheckBox()
        self.only_theme.Margin = Thickness(0, 6, 0, 8)
        for control in (self.label, self.search, self.only_theme):
            DockPanel.SetDock(control, Dock.Top)
            layout.Children.Add(control)
        self.scroll = ScrollViewer()
        self.scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.groups = StackPanel()
        self.scroll.Content = self.groups
        layout.Children.Add(self.scroll)
        self.search.TextChanged += self.render
        self.search.KeyDown += self.on_key
        self.only_theme.Click += self.render
        self.handler = Launch(self)
        self.event = ExternalEvent.Create(self.handler)

    def SetupDockablePane(self, data):
        dock.setup_page(data, self.page)

    def select_theme(self, theme):
        self.theme = theme
        if self.only_theme.IsChecked:
            self.render()

    def show(self, uiapp, refresh=False):
        if not DockablePane.PaneExists(dock.pane_id(Commands)):
            raise RuntimeError(tr(u'Панель зарегистрирована. Перезапустите Revit, чтобы открыть закрепляемую панель.'))
        if refresh or not self.entries:
            self.entries = ribbon_catalog.list_buttons()
            self.custom = favorites.load()
            self.icons.clear()
            self.render()
        uiapp.GetDockablePane(dock.pane_id(Commands)).Show()

    def on_key(self, sender, args):
        if args.Key == Key.Escape:
            self.search.Clear()
            args.Handled = True
        elif (args.Key == Key.Enter and Keyboard.Modifiers == getattr(ModifierKeys, 'None')
              and self.search.Text.strip() and self.groups.Children.Count):
            first = self.groups.Children[0]
            if isinstance(first, Expander) and first.Content is not None:
                self.launch(first.Content.Children[0], args)
                args.Handled = True

    def render(self, sender=None, args=None):
        self.label.Text = tr(u'Поиск команд', u'Search commands')
        self.only_theme.Content = tr(u'Только выбранная на ленте тема', u'Only the selected ribbon theme')
        query = self.search.Text
        theme = self.theme if self.only_theme.IsChecked else None
        groups = themes.command_groups(self.entries, self.custom, theme, query)
        if not self.filtered:
            self.expanded = set(item.Tag for item in self.groups.Children
                                if isinstance(item, Expander) and item.IsExpanded)
        self.filtered = bool(query.strip() or theme)
        self.groups.Children.Clear()
        for key, title, entries in groups:
            group = Expander()
            group.Tag = key
            group.Header = u'{}  ·  {}'.format(title, len(entries))
            group.Margin = Thickness(0, 2, 0, 3)
            group.HorizontalContentAlignment = HorizontalAlignment.Stretch
            group.Expanded += lambda s, e, items=entries: self.populate(s, items)
            group.IsExpanded = self.filtered or key in self.expanded
            self.groups.Children.Add(group)
        if not groups:
            empty = TextBlock()
            empty.Text = tr(u'Ничего не найдено', u'No results')
            self.groups.Children.Add(empty)
        self.scroll.ScrollToTop()

    def populate(self, group, entries):
        if group.Content is None:
            box = StackPanel()
            for entry in entries:
                box.Children.Add(self.button(entry))
            group.Content = box

    def button(self, entry):
        button = Button()
        button.Tag = entry
        button.ToolTip = ribbon_catalog.localized(entry, 'tooltip')
        button.HorizontalContentAlignment = HorizontalAlignment.Stretch
        button.Padding = Thickness(5, 3, 5, 3)
        button.Margin = Thickness(0, 1, 0, 0)
        row = DockPanel()
        path = os.path.join(entry['folder'], 'icon.png')
        if path not in self.icons:
            try:
                self.icons[path] = ui_theme.bitmap(path)
            except Exception:
                self.icons[path] = None
        if self.icons[path] is not None:
            icon = Image()
            icon.Width = icon.Height = 22
            icon.Margin = Thickness(0, 0, 6, 0)
            icon.Source = self.icons[path]
            row.Children.Add(icon)
        caption = TextBlock()
        caption.Text = ribbon_catalog.localized(entry, 'title')
        caption.TextWrapping = TextWrapping.Wrap
        row.Children.Add(caption)
        button.Content = row
        button.Click += self.launch
        return button

    def launch(self, sender, args):
        if self.pending is not None:
            return
        self.pending = sender.Tag
        if self.event.Raise() != ExternalEventRequest.Accepted:
            self.pending = None
            forms.alert(tr(u'Revit занят. Повторите попытку.', u'Revit is busy. Try again.'))


def install(uiapp):
    return dock.install(uiapp, Commands, Pane)


def switch(uiapp, enabled, remember=True, theme=None):
    """Keep the ribbon usable if registration, showing or persistence fails."""
    pane = themes.active_window()
    previous = pane is not None
    try:
        if enabled:
            pane = install(uiapp)
            pane.show(uiapp, refresh=True)
        if pane is not None:
            pane.active = enabled
        if not themes.restore_theme(uiapp, theme or themes.load_selected()):
            raise RuntimeError(tr(u'Не найдена тема LowLife.', u'LowLife theme not found.'))
        if not enabled and DockablePane.PaneExists(dock.pane_id(Commands)):
            uiapp.GetDockablePane(dock.pane_id(Commands)).Hide()
        if remember and not themes.save_window(enabled):
            raise RuntimeError(tr(u'Не удалось сохранить режим отображения.', u'Could not save display mode.'))
    except Exception as exc:
        if pane is not None:
            pane.active = previous
            if DockablePane.PaneExists(dock.pane_id(Commands)):
                host = uiapp.GetDockablePane(dock.pane_id(Commands))
                if previous:
                    host.Show()
                else:
                    host.Hide()
            themes.restore_theme(uiapp, themes.load_selected())
        forms.alert(unicode(exc), title=Commands.title)
