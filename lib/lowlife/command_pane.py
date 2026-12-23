# -*- coding: utf-8 -*-
"""LowLife command launcher. Only the external event runs Revit commands."""
try:
    unicode
except NameError:
    unicode = str

import os
import uuid
from lowlife import datum_filter_panel as dock
from lowlife import favorites, panel_themes as themes, ribbon_catalog, ribbon_search, ui_theme
from lowlife.i18n import tr
from lowlife.param_autocomplete import active_doc
from lowlife import favorites_core
from Autodesk.Revit.UI import (DockablePane, IDockablePaneProvider, ExternalEvent,
                              ExternalEventRequest, IExternalEventHandler)
from System.Windows import Thickness, TextWrapping, VerticalAlignment, Visibility
from System.Windows.Controls import DockPanel, StackPanel, Button, Expander, TextBlock, Image
from System.Windows.Input import Key, Keyboard, ModifierKeys
from lowlife.dialogs import Forms
forms = Forms()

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
            error = ribbon_search.run_button(uiapp, entry, from_pane=True)
        except Exception as exc:
            error = unicode(exc)
        if error:
            forms.alert(error, title=Commands.title)


class Pane(IDockablePaneProvider):
    __namespace__ = _NS

    def __init__(self, uiapp, definition):
        self.uiapp = uiapp
        self.active = False
        self.pending = self.theme = None
        self.entries = []
        self.custom = {}
        self.icons = {}
        self.expanded = set()
        self.filtered = False
        self.skin = ui_theme.current_theme()
        self.page = ui_theme.command_page(self.skin)
        # Reuse the wrapping line below LowLife only in the command pane.
        self.model = self.page.FindName('tagline')
        self.model.Foreground = self.page.Foreground
        self.tagline = self.model.Text
        for name in ('label', 'search', 'only_theme', 'scroll', 'groups', 'count', 'clear'):
            setattr(self, name, self.page.FindName(name))
        self.clear.Click += lambda s, e: self.search.Clear()
        self.search.TextChanged += self.render
        self.search.KeyDown += self.on_key
        self.only_theme.Click += self.render
        self.handler = Launch(self)
        self.event = ExternalEvent.Create(self.handler)

    def SetupDockablePane(self, data):
        dock.setup_page(data, self.page)

    def subscribe(self):
        self.uiapp.ViewActivated += self.update_model
        self.uiapp.Application.DocumentClosed += self.update_model
        self.uiapp.Application.DocumentSavedAs += self.update_model

    def update_model(self, sender=None, args=None):
        if not self.active:
            return
        doc = active_doc(self.uiapp)
        self.model.Text = doc.Title if doc is not None and doc.IsValidObject else self.tagline

    def select_theme(self, theme):
        if self.theme == theme:
            return
        self.theme = theme
        if self.only_theme.IsChecked:
            self.render()

    def show(self, uiapp, refresh=False):
        if not DockablePane.PaneExists(dock.pane_id(Commands)):
            raise RuntimeError(tr(u'Панель зарегистрирована. Перезапустите Revit, чтобы открыть закрепляемую панель.'))
        self.update_model()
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
        self.only_theme.Content.Text = tr(u'Только выбранная на ленте тема', u'Only the selected ribbon theme')
        query = self.search.Text
        self.label.Visibility = Visibility.Collapsed if query else Visibility.Visible
        self.clear.Visibility = Visibility.Visible if query else Visibility.Collapsed
        self.clear.ToolTip = tr(u'Очистить поиск', u'Clear search')
        theme = self.theme if self.only_theme.IsChecked else None
        groups = themes.command_groups(self.entries, self.custom, theme, query)
        total = len(set(favorites_core.button_key(item)
                        for _, _, items in groups for item in items))
        self.count.Text = tr(u'Команд: {}', u'Commands: {}').format(total)
        if not self.filtered:
            self.expanded = set(item.Tag for item in self.groups.Children
                                if isinstance(item, Expander) and item.IsExpanded)
        self.filtered = bool(query.strip() or theme)
        self.groups.Children.Clear()
        for key, title, entries in groups:
            group = Expander()
            group.Tag = key
            group.Header = title
            group.DataContext = unicode(len(entries))
            group.Style = self.page.FindResource('Section')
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
        button.Style = self.page.FindResource('Command')
        row = DockPanel()
        path = os.path.join(entry['folder'], 'icon.png')
        if self.skin == 'dark':
            dark = os.path.join(entry['folder'], 'icon.dark.png')
            if os.path.isfile(dark):
                path = dark
        if path not in self.icons:
            try:
                self.icons[path] = ui_theme.bitmap(path)
            except Exception:
                self.icons[path] = None
        if self.icons[path] is not None:
            icon = Image()
            icon.Width = icon.Height = 26
            icon.Margin = Thickness(0, 0, 9, 0)
            icon.Source = self.icons[path]
            row.Children.Add(icon)
        caption = TextBlock()
        caption.Text = ribbon_catalog.localized(entry, 'title')
        caption.TextWrapping = TextWrapping.Wrap
        caption.VerticalAlignment = VerticalAlignment.Center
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


def waiting_for_host():
    """Revit can register the provider before creating its dockable window."""
    pid = dock.pane_id(Commands)
    return DockablePane.PaneIsRegistered(pid) and not DockablePane.PaneExists(pid)


def switch(uiapp, enabled, remember=True, theme=None):
    """Keep the ribbon usable if registration, showing or persistence fails."""
    pane = themes.active_window()
    previous = pane is not None
    try:
        if enabled:
            pane = install(uiapp)
        elif DockablePane.PaneExists(dock.pane_id(Commands)):
            uiapp.GetDockablePane(dock.pane_id(Commands)).Hide()
        if pane is not None:
            pane.active = enabled
        if not themes.restore_theme(uiapp, theme or themes.load_selected()):
            raise RuntimeError(tr(u'Не найдена тема LowLife.', u'LowLife theme not found.'))
        if enabled:
            pane.show(uiapp, refresh=True)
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
