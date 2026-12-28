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
from lowlife.list_drag import ListDragDrop, _container
from lowlife.param_autocomplete import active_doc
from lowlife import favorites_core
from Autodesk.Revit.UI import (DockablePane, IDockablePaneProvider, ExternalEvent,
                              ExternalEventRequest, IExternalEventHandler)
from System.Windows import Thickness, TextWrapping, VerticalAlignment, Visibility
from System.Windows.Controls import (DockPanel, WrapPanel, Button, Expander, TextBlock,
                                     Image, ContextMenu, MenuItem)
from System.Windows.Input import Key, Keyboard, ModifierKeys
from System.Windows.Media import Brushes
from lowlife.dialogs import Forms
forms = Forms()

_NS = 'LowLife.Commands.N' + uuid.uuid4().hex
_MIN_COMMAND_WIDTH = 128


def _fit_commands(box, args):
    """Share the available width between columns, keeping each row's own height."""
    if args.WidthChanged and box.ActualWidth > 0:
        columns = max(1, min(box.Children.Count, int(box.ActualWidth / _MIN_COMMAND_WIDTH)))
        box.ItemWidth = box.ActualWidth / columns


class _ButtonDrag(ListDragDrop):
    """One drag source per custom group, so a drop cannot change another panel."""
    FORMAT = u'LowLifePaneButton'

    def __init__(self, pane, box, title):
        ListDragDrop.__init__(self)
        self.pane, self.title = pane, title
        self.marked = None
        box.AllowDrop = True
        box.Background = Brushes.Transparent
        box.DragLeave += self._clear
        self._source(box, u'button', Button)
        self._target(box)

    def _clear(self, sender=None, args=None):
        if self.marked is not None:
            self.marked.ClearValue(Button.BorderThicknessProperty)
            self.marked = None

    def on_drag_over(self, sender, event):
        if self.source is not None:
            scroll = self.pane.scroll
            y = event.GetPosition(scroll).Y
            if y < 20:
                scroll.LineUp()
            elif y > scroll.ActualHeight - 20:
                scroll.LineDown()
        ListDragDrop.on_drag_over(self, sender, event)

    def _action(self, box, event):
        self._clear()
        if self.source is None or self.pane.pending is not None:
            return None
        buttons = box.Children
        index = self.source[1]
        item = _container(box, event.OriginalSource, Button)
        vertical = box.ActualWidth < 2 * box.ItemWidth
        if item is None:
            # Empty space after the last row's buttons.
            item, after = buttons[buttons.Count - 1], True
        else:
            point = event.GetPosition(item)
            after = (point.Y > item.ActualHeight / 2.0 if vertical
                     else point.X > item.ActualWidth / 2.0)
        at = buttons.IndexOf(item) + int(after)
        if at in (index, index + 1):
            return None
        self.marked = item
        if vertical:
            item.BorderThickness = Thickness(0, 0, 0, 3) if after else Thickness(0, 3, 0, 0)
        else:
            item.BorderThickness = Thickness(0, 0, 3, 0) if after else Thickness(3, 0, 0, 0)
        return self._drop, (buttons[index], item.Tag, after)

    def _drop(self, button, target, after):
        self._clear()
        self.pane.launch(button, None, 'move', self.title, (target, after))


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
        request = self.pane.pending
        self.pane.pending = None
        if request is None or not self.pane.active:
            return
        entry, action, panel_title, placement = request
        try:
            if action != 'run':
                from lowlife import favorites_ui
                if action == 'move':
                    saved = favorites_ui.move_on_panel(panel_title, entry, *placement)
                elif action == 'remove':
                    saved = favorites_ui.remove_from_favorites(panel_title, entry)
                else:
                    saved = favorites_ui.add_to_favorites(uiapp, entry)
                if saved:
                    offset = self.pane.scroll.VerticalOffset
                    self.pane.custom = favorites.load()
                    self.pane.render()
                    self.pane.scroll.ScrollToVerticalOffset(offset)
                return
            error = ribbon_search.run_button(uiapp, entry, from_pane=True)
        except Exception as exc:
            error = unicode(exc)
        if error:
            forms.alert(error, title=Commands.title)


def _update_current(sender, args):
    """Keep the one process-wide set of model subscriptions pointed at the live view."""
    pane = themes.active_window()
    if pane is not None:
        pane.update_model(sender, args)


def _group_key(group):
    # Empty panels lose their slot, so the next panel can inherit its number.
    if favorites_core.is_slot(group.Tag):
        return ('favorite', group.Header)
    return group.Tag


def _expanded_groups(pane):
    if pane.filtered:
        return set(pane.expanded)
    return set(_group_key(item) for item in pane.groups.Children
               if isinstance(item, Expander) and item.IsExpanded)


class Pane(IDockablePaneProvider):
    __namespace__ = _NS
    generation = _NS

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
        self.host = self.page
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
        dock.setup_page(data, self.host)

    def subscribe(self):
        self.uiapp.ViewActivated += _update_current
        self.uiapp.Application.DocumentClosed += _update_current
        self.uiapp.Application.DocumentSavedAs += _update_current

    def restore(self, previous):
        self.active = previous.active
        self.theme = previous.theme
        self.only_theme.IsChecked = previous.only_theme.IsChecked
        self.expanded = _expanded_groups(previous)
        # Render the last catalogue while pyRevit is rebuilding the ribbon.
        # switch() refreshes it from disk once at the next idle.
        self.entries = previous.entries
        self.custom = previous.custom
        self.filtered = True
        if previous.search.Text:
            self.search.Text = previous.search.Text  # TextChanged renders the groups.
        elif self.active:
            self.render()
        self.update_model()

    def update_model(self, sender=None, args=None):
        if not self.active:
            return
        doc = active_doc(self.uiapp)
        valid = doc is not None and doc.IsValidObject
        self.model.Text = doc.Title if valid else self.tagline
        if not valid and args is not None:
            # Closing the last document can destroy the host, but not the provider.
            themes.restore_on_idle(self.uiapp)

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
        self.expanded = _expanded_groups(self)
        self.filtered = bool(query.strip() or theme)
        self.groups.Children.Clear()
        for key, title, entries in groups:
            group = Expander()
            group.Tag = key
            group.Header = title
            group.DataContext = unicode(len(entries))
            group.Style = self.page.FindResource('Section')
            group.Expanded += lambda s, e, items=entries: self.populate(s, items)
            group.IsExpanded = self.filtered or _group_key(group) in self.expanded
            self.groups.Children.Add(group)
        if not groups:
            empty = TextBlock()
            empty.Text = tr(u'Ничего не найдено', u'No results')
            self.groups.Children.Add(empty)
        self.scroll.ScrollToTop()

    def populate(self, group, entries):
        if group.Content is None:
            box = WrapPanel()
            box.ItemWidth = _MIN_COMMAND_WIDTH
            box.SizeChanged += _fit_commands
            panel_title = group.Header if favorites_core.is_slot(group.Tag) else None
            for entry in entries:
                box.Children.Add(self.button(entry, panel_title))
            if panel_title and len(entries) > 1:
                _ButtonDrag(self, box, panel_title)
            group.Content = box

    def button(self, entry, panel_title=None):
        button = Button()
        button.Tag = entry
        description = ribbon_catalog.localized(entry, 'tooltip')
        if description:
            hint = TextBlock()
            hint.Text = description
            hint.TextWrapping = TextWrapping.Wrap
            # The longest schematic help exceeds 5,000 characters. Limit its height by widening it.
            hint.MaxWidth = 480 if len(description) < 2000 else 840
            button.ToolTip = hint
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
            icon.Width = icon.Height = 22
            icon.Margin = Thickness(0, 0, 6, 0)
            icon.Source = self.icons[path]
            row.Children.Add(icon)
        caption = TextBlock()
        caption.Text = ribbon_catalog.localized(entry, 'title')
        caption.TextWrapping = TextWrapping.Wrap
        caption.VerticalAlignment = VerticalAlignment.Center
        row.Children.Add(caption)
        button.Content = row
        button.Click += self.launch
        if favorites_core.can_add(entry):
            menu = ContextMenu()
            item = MenuItem()
            if panel_title:
                item.Header = tr(u'Удалить с моей панели', u'Remove from my panel')
                item.Click += lambda s, e: self.launch(button, e, 'remove', panel_title)
            else:
                item.Header = tr(u'На мою панель')
                item.Click += lambda s, e: self.launch(button, e, 'add')
            menu.Items.Add(item)
            button.ContextMenu = menu
        return button

    def launch(self, sender, args, action='run', panel_title=None, placement=None):
        if self.pending is not None:
            return
        self.pending = (sender.Tag, action, panel_title, placement)
        if self.event.Raise() != ExternalEventRequest.Accepted:
            self.pending = None
            forms.alert(tr(u'Revit занят. Повторите попытку.', u'Revit is busy. Try again.'))


def install(uiapp, reload=False):
    previous = dock.install(uiapp, Commands, Pane)
    if not reload or getattr(previous, 'generation', None) == _NS or previous.pending is not None:
        return previous

    # Revit owns the registered Page for the process lifetime. Build the new
    # view off-screen, then move only its content into that same Page.
    host = getattr(previous, 'host', previous.page)
    original = host.Content, host.Background, host.Foreground
    current = Pane(uiapp, Commands)
    try:
        current.restore(previous)
        current.host = host
        content = current.page.Content
        current.page.Content = None
        host.Background = current.page.Background
        host.Foreground = current.page.Foreground
        host.Content = content
        dock.AppDomain.CurrentDomain.SetData(Commands.state_key, current)
    except Exception:
        host.Content, host.Background, host.Foreground = original
        current.event.Dispose()
        raise
    previous.active = False
    previous.event.Dispose()
    if not hasattr(previous, 'host'):
        # Pre-upgrade callbacks are bound to the now inactive provider.
        current.subscribe()
    return current


def waiting_for_host(uiapp=None):
    """Revit may report a pane on the home screen before it can show commands."""
    if uiapp is not None:
        doc = active_doc(uiapp)
        if doc is None or not doc.IsValidObject:
            return True
    pid = dock.pane_id(Commands)
    return DockablePane.PaneIsRegistered(pid) and not DockablePane.PaneExists(pid)


def switch(uiapp, enabled, remember=True, theme=None):
    """Keep the ribbon usable if registration, showing or persistence fails."""
    pane = themes.active_window()
    previous = pane is not None
    selected = theme or themes.load_selected()
    try:
        if enabled:
            pane = install(uiapp)
            # Check the native host and catalogue before hiding the ribbon.
            pane.active = True
            # Render the selected theme once, without rebuilding the old groups.
            pane.theme = selected
            pane.show(uiapp, refresh=True)
            if (not pane.entries or not pane.groups.Children.Count
                    or not uiapp.GetDockablePane(dock.pane_id(Commands)).IsShown()):
                raise RuntimeError(tr(u'Не удалось показать команды LowLife.',
                                      u'Could not display LowLife commands.'))
        else:
            if DockablePane.PaneExists(dock.pane_id(Commands)):
                uiapp.GetDockablePane(dock.pane_id(Commands)).Hide()
            if pane is not None:
                pane.active = False
        if not themes.restore_theme(uiapp, selected):
            raise RuntimeError(tr(u'Не найдена тема LowLife.', u'LowLife theme not found.'))
        if remember and not themes.save_window(enabled):
            raise RuntimeError(tr(u'Не удалось сохранить режим отображения.', u'Could not save display mode.'))
        return True
    except Exception as exc:
        # A stale active flag must not hide the ribbon after a failed refresh.
        if pane is not None:
            pane.active = previous and not enabled
            try:
                if DockablePane.PaneExists(dock.pane_id(Commands)):
                    host = uiapp.GetDockablePane(dock.pane_id(Commands))
                    if pane.active:
                        host.Show()
                        pane.active = host.IsShown()
                    else:
                        host.Hide()
            except Exception:
                pane.active = False
        themes.restore_theme(uiapp, selected)
        if remember:
            forms.alert(unicode(exc), title=Commands.title)
        return False
