# -*- coding: utf-8 -*-
"""Graphite Studio (dark) / Precision Pro (light), scoped to LowLife windows.

Revit's theme takes precedence over Windows. Icons and model data are untouched.
"""
try:
    unicode
except NameError:
    unicode = str

import io
import os

RESOURCE_PATH = os.path.join(os.path.dirname(__file__), 'xaml', 'ui_theme.xaml')
_STATE_KEY = 'LowLife.Theme.State'
SETTINGS_SEARCH_MIN_FIELDS = 6
PALETTES = {
    'dark': {
        'Background': '#202124', 'Surface': '#27282C', 'Chrome': '#191A1D',
        'Foreground': '#F3F1ED', 'Muted': '#B1B1B8', 'Border': '#45464C',
        'Selected': '#35363C', 'Editable': '#493722', 'AccentLabel': '#F7A654', 'Accent': '#F08C28', 'AccentText': '#21180D',
        'Success': '#8EDCB0', 'Danger': '#F29AA9', 'DangerSurface': '#40272E',
    },
    'light': {
        'Background': '#F5F6F8', 'Surface': '#FFFFFF', 'Chrome': '#FFFFFF',
        'Foreground': '#242932', 'Muted': '#626B79', 'Border': '#CCD2DC',
        'Selected': '#EAEFF5', 'Editable': '#FFF6E5', 'AccentLabel': '#9C4B08', 'Accent': '#F08C28', 'AccentText': '#21180D',
        'Success': '#176539', 'Danger': '#A92340', 'DangerSurface': '#FCE8EC',
    },
}


def bitmap(path):
    """Load an icon without keeping the extension file locked."""
    from System import Uri
    from System.Windows.Media.Imaging import BitmapCacheOption, BitmapImage
    bmp = BitmapImage()
    bmp.BeginInit()
    bmp.UriSource = Uri(path)
    bmp.CacheOption = BitmapCacheOption.OnLoad
    bmp.EndInit()
    return bmp


def current_theme():
    """Reuse pyRevit's theme helper; Windows app preference is the standalone fallback."""
    try:
        from pyrevit.revit.ui import get_current_theme
        name = unicode(get_current_theme()).lower()
        if name in PALETTES:
            return name
    except (ImportError, AttributeError, RuntimeError):
        pass
    try:
        try:
            import winreg
        except ImportError:
            import _winreg as winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize')
        try:
            value, _kind = winreg.QueryValueEx(key, 'AppsUseLightTheme')
            return 'light' if value else 'dark'
        finally:
            winreg.CloseKey(key)
    except (ImportError, OSError):
        return 'light'


def button_role(caption):
    """Shared action roles, independent of language and appearance."""
    from lowlife.i18n import source_text
    text = source_text(unicode(caption or u'')).strip().lower()
    groups = (
        ('danger', (u'удал', u'очист', 'delete', 'remove', 'clear')),
        ('neutral', (u'отмена', u'закрыть', u'назад', 'cancel', 'close', 'back')),
        ('transfer', (u'загруз', u'выгруз', u'импорт', u'экспорт', 'import', 'export', 'load')),
        ('primary', (u'далее', 'next', u'сохран', u'примен', u'созда', u'запуст', u'продолж', u'разобрать',
                     u'выполн', u'выбрать', u'обрезать', u'построить', u'отправить',
                     'crop', 'build', 'send', 'save', 'apply', 'create', 'run',
                     'continue', 'select', 'analyse', 'analyze', 'ok', u'ок')),
    )
    for role, prefixes in groups:
        if any(text.startswith(source_text(prefix)) for prefix in prefixes):
            return role
    return 'secondary'


def _recolour(item, prop, foreground=False, default=None):
    """Replace only literal neutral UI colours; retain bindings and semantic colours."""
    from System.Windows.Media import SolidColorBrush
    from System.Windows.Data import BindingOperations
    from System.Windows import DependencyProperty
    if BindingOperations.IsDataBound(item, prop):
        return
    brush = item.ReadLocalValue(prop)
    if brush == DependencyProperty.UnsetValue and default:
        item.SetResourceReference(prop, 'LowLife.' + default)
        return
    if not isinstance(brush, SolidColorBrush) or brush.Color.A == 0:
        return
    values = (int(brush.Color.R), int(brush.Color.G), int(brush.Color.B))
    if max(values) - min(values) > 64:
        return
    brightness = sum(values) / 3.0
    if prop.Name == 'BorderBrush':
        key = 'Border'
    elif foreground:
        key = 'Muted' if 80 <= brightness < 210 else 'Foreground'
    else:
        if brightness < 60:  # Preserve black brand banners.
            return
        key = 'Surface' if brightness >= 242 else 'Selected'
    item.SetResourceReference(prop, 'LowLife.' + key)


def _decorate(root, resources, settings=False):
    from System.Windows import LogicalTreeHelper, DependencyObject, Thickness
    from System.Windows.Controls import (
        Button, TextBox, PasswordBox, TextBlock, Panel, Border, Control, Canvas,
        ToolTipService, ComboBox, DataGrid, ListBox, TabControl, TabItem, CheckBox,
        RadioButton, GroupBox, Label, TreeView, ListView,
    )
    from System.Windows.Media import Brushes
    from System.Windows.Data import BindingOperations
    from System.Windows.Documents import TextElement
    from System.Windows.Controls.Primitives import DataGridColumnHeader
    pending = [root]
    while pending:
        item = pending.pop()
        if not isinstance(item, DependencyObject):
            continue
        if isinstance(item, Canvas):  # Technical diagrams keep their own colours.
            if item.Background is None:
                item.Background = Brushes.White
            TextElement.SetForeground(item, Brushes.Black)
            continue
        if isinstance(item, Button):
            caption = item.Content if isinstance(item.Content, (str, unicode)) else item.Name
            role = button_role(caption)
            if item.IsDefault and role != 'danger':
                role = 'primary'
            item.Style = resources['LowLife.Button.' + role]
            for prop in (Control.ForegroundProperty, Control.BackgroundProperty,
                         Control.BorderBrushProperty):
                if not BindingOperations.IsDataBound(item, prop):
                    item.ClearValue(prop)
            if 0 < item.Height < 30:
                item.Padding = Thickness(4, 1, 4, 1)
        elif isinstance(item, TabItem):
            # Local defaults would override the selected-tab template trigger.
            _recolour(item, Control.BackgroundProperty)
            _recolour(item, Control.ForegroundProperty, True)
        elif isinstance(item, (TextBox, PasswordBox, ComboBox, DataGrid, ListBox, TabControl,
                               CheckBox, RadioButton, GroupBox, Label, TreeView, DataGridColumnHeader)):
            if not isinstance(item, (CheckBox, RadioButton, Label)):
                _recolour(item, Control.BackgroundProperty, default='Surface')
                _recolour(item, Control.BorderBrushProperty, default='Border')
            if (isinstance(item, ListBox) and (not isinstance(item, ListView) or item.View is None)
                    and item.ItemContainerStyle is None and item.ItemContainerStyleSelector is None):
                item.SetResourceReference(ListBox.ItemContainerStyleProperty, 'LowLife.ListItem')
            _recolour(item, Control.ForegroundProperty, True, 'Foreground')
            if isinstance(item, DataGrid):
                item.SetResourceReference(DataGrid.RowBackgroundProperty, 'LowLife.Surface')
                item.SetResourceReference(DataGrid.AlternatingRowBackgroundProperty, 'LowLife.Background')
        elif isinstance(item, TextBlock):
            _recolour(item, TextBlock.ForegroundProperty, True)
            _recolour(item, TextBlock.BackgroundProperty)
        elif isinstance(item, Border):
            _recolour(item, Border.BackgroundProperty)
            _recolour(item, Border.BorderBrushProperty)
        elif isinstance(item, Panel):
            _recolour(item, Panel.BackgroundProperty)
        if isinstance(item, (TextBox, PasswordBox)):
            if not settings and not (0 < item.Height < 30) and item.Padding == Thickness(0):
                item.Padding = Thickness(7, 4, 7, 4)
            parent = LogicalTreeHelper.GetParent(item)
            if isinstance(parent, Panel):
                index = parent.Children.IndexOf(item)
                if index + 1 < parent.Children.Count:
                    following = parent.Children[index + 1]
                    if (isinstance(following, TextBlock) and following.Text
                            and following.FontSize <= 11.5):
                        detail = unicode(following.Text)
                        old = unicode(item.ToolTip or u'')
                        if detail not in old:
                            item.ToolTip = detail + (u'\n\n' + old if old else u'')
        ToolTipService.SetShowDuration(item, 60000)
        ToolTipService.SetInitialShowDelay(item, 350)
        pending.extend(LogicalTreeHelper.GetChildren(item))


def activate_window(window):
    """Bring an existing modeless window back without creating another one."""
    from System.Windows import WindowState
    if window.WindowState == WindowState.Minimized:
        window.WindowState = WindowState.Normal
    window.Activate()


def apply(surface, theme=None, heading=None, banner=True):
    """Frame a new LowLife window once, before showing it in Revit.

    Never modify a live visual tree or subscribe to Revit theme events.
    Pages opt in explicitly before registration. Popup borders stay untouched.
    """
    from System.Windows import Window, FrameworkElement, Thickness, SystemParameters, SizeToContent
    from System.Windows.Controls import Page, ScrollViewer, ScrollBarVisibility
    window = isinstance(surface, Window)
    if not window and not (isinstance(surface, Page) and heading):
        return surface
    if surface.IsLoaded or (getattr(surface, 'AllowsTransparency', False) and not heading):
        return surface
    body = surface.Content
    if not isinstance(body, FrameworkElement) or body.Resources.Contains(_STATE_KEY):
        return surface

    title = heading or surface.Title or u'LowLife'
    outer, _page = _window_frame(surface, title, theme, banner)
    if window:
        # Keep the original workspace available under the banner. Auto-sized
        # pickers retain their own SizeToContent and compact dimensions.
        area = SystemParameters.WorkArea
        limit = area.Height
        if surface.SizeToContent == SizeToContent.Height:
            surface.MaxWidth = min(surface.MaxWidth, area.Width)
        surface.MaxHeight = min(surface.MaxHeight, limit)
        if banner:
            # Reserve the actual wrapped header height, including narrow windows.
            from System.Windows import Size
            header = outer.Children[0]
            width = surface.Width if surface.Width > 0 else area.Width
            header.Measure(Size(max(1, width - 18), area.Height))
            extra = header.DesiredSize.Height
            if surface.Height > 0:
                surface.Height = min(surface.Height + extra, limit)
            if surface.MinHeight > 0:
                surface.MinHeight = min(surface.MinHeight + extra, limit)
    _decorate(body, outer.Resources)
    surface.Content = None
    card = _card(body, outer.Resources)
    card.Padding = Thickness(0)
    card.Margin = Thickness(8)
    if (window and surface.SizeToContent == SizeToContent.Height
            and not isinstance(body, ScrollViewer)):
        viewport = ScrollViewer()
        viewport.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        viewport.Content = card
        outer.Children.Add(viewport)
    else:
        outer.Children.Add(card)
    surface.Content = outer
    return surface


def commit_grid(grid):
    """Commit the active WPF cell as well as its containing row."""
    from System.Windows.Controls import DataGridEditingUnit
    from lowlife.i18n import tr
    if not grid.CommitEdit(DataGridEditingUnit.Cell, True):
        raise ValueError(tr(u'Завершите редактирование ячейки.', u'Finish editing the cell.'))
    if not grid.CommitEdit(DataGridEditingUnit.Row, True):
        raise ValueError(tr(u'Завершите редактирование строки.', u'Finish editing the row.'))


def set_rows(grid, columns, rows, numeric=(), boolean=()):
    """Bind detached values to a sortable WPF DataGrid on either Python engine."""
    import clr
    clr.AddReference("System.Data")
    from System import Array, Object, String, Int64, Boolean
    from System.Data import DataTable
    table = DataTable()
    for column in columns:
        table.Columns.Add(column, Boolean if column in boolean else (Int64 if column in numeric else String))
    for row in rows:
        table.Rows.Add(Array[Object](row))
    grid.ItemsSource = table.DefaultView
    return table


def _palette(resources, colours, radius):
    from System.Windows import CornerRadius
    from System.Windows.Media import BrushConverter
    converter = BrushConverter()
    for key, value in colours.items():
        resources['LowLife.' + key] = converter.ConvertFromString(value)
    resources['LowLife.CornerRadius'] = CornerRadius(radius)


def command_page(skin):
    """Build the same local XAML and logo for commands and settings."""
    from System.Windows import Visibility
    from System.Windows.Markup import XamlReader
    from lowlife import about, xaml_i18n
    from lowlife.i18n import tr
    source = xaml_i18n.load(os.path.join(os.path.dirname(__file__), 'xaml', 'command_pane.xaml'))
    for key, value in PALETTES[skin].items():
        source = source.replace('@' + key + '@', value)
    page = XamlReader.Parse(source)
    page.FindName('tagline').Text = tr(about.TAGLINE)
    try:
        page.FindName('brand').Source = bitmap(os.path.join(
            about.extension_root(), 'docs', 'brand', 'lowlife-logo.png'))
    except Exception:
        page.FindName('brand').Visibility = Visibility.Collapsed
    return page


def _window_frame(surface, heading, theme=None, banner=True, settings=False):
    """Share command pane resources locally between dialogs and settings."""
    import clr
    from System.Windows.Controls import (
        DockPanel, Button, Expander, TextBox, PasswordBox, ComboBox,
        ComboBoxItem, CheckBox, RadioButton, DataGrid, TabItem, TabControl,
        ListBoxItem, TreeViewItem, DataGridRow, DataGridCell,
    )
    from System.Windows.Controls.Primitives import DataGridColumnHeader
    from System.Windows.Markup import XamlReader
    from System.Windows.Media import FontFamily
    from System.Windows.Documents import Hyperlink, TextElement

    surface.FontFamily = FontFamily('Segoe UI')
    surface.FontSize = 13
    surface.UseLayoutRounding = True
    skin = theme or current_theme()
    page = command_page(skin)
    outer = DockPanel()
    resources = outer.Resources
    _palette(resources, PALETTES[skin], 5)
    # Scope styles to the new content tree before attaching it to its host.
    # No host resources, live template replacement or ThemeChanged callbacks.
    with io.open(RESOURCE_PATH, encoding='utf-8') as stream:
        styles = XamlReader.Parse(stream.read())
    resources[_STATE_KEY] = skin
    for kind in (Hyperlink, TextBox, PasswordBox, ComboBox, ComboBoxItem, CheckBox, RadioButton,
                 DataGrid, DataGridColumnHeader, DataGridRow, DataGridCell, TabItem, TabControl):
        key = clr.GetClrType(kind)
        # A window's implicit DataGrid style can also set IsReadOnly,
        # AutoGenerateColumns, virtualization and edit permissions.
        if kind in (DataGrid, DataGridRow, DataGridCell) and surface.Resources.Contains(key):
            continue
        resources[key] = styles[key]
    resources['LowLife.ListItem'] = styles[clr.GetClrType(ListBoxItem)]
    if not settings:
        key = clr.GetClrType(TreeViewItem)
        if not surface.Resources.Contains(key):
            resources[key] = styles[key]
    for role in ('primary', 'danger', 'transfer', 'secondary', 'neutral'):
        key = 'LowLife.Button.' + role
        resources[key] = styles[key]
    resources[clr.GetClrType(Button)] = resources['LowLife.Button.secondary']
    resources[clr.GetClrType(Expander)] = page.Resources['Section']
    TextElement.SetForeground(outer, page.Foreground)
    outer.Background = page.Background
    if not getattr(surface, 'AllowsTransparency', False):
        surface.Background = page.Background
    surface.Foreground = page.Foreground
    if not banner:
        return outer, page
    banner = page.FindName('banner')
    title = page.FindName('count')
    title.Text = heading
    title.FontSize = 18
    if not heading or heading == 'LowLife':
        from System.Windows import Visibility
        title.Visibility = Visibility.Collapsed
    page.Content.Children.Remove(banner)
    outer.Children.Add(banner)
    return outer, page


def _card(body, resources):
    from System.Windows import CornerRadius, Thickness
    from System.Windows.Controls import Border
    card = Border()
    card.CornerRadius = CornerRadius(7)
    card.Background = resources['LowLife.Surface']
    card.BorderBrush = resources['LowLife.Border']
    card.BorderThickness = Thickness(1)
    card.Padding = Thickness(12, 6, 12, 12)
    card.Child = body
    return card


def settings_window(surface, heading, body, buttons, intro=None, scroll=True,
                    action_count=2):
    """Frame existing WPF controls. Leave grids with their own viewport bounded."""
    from System.Windows import (Thickness, FontWeights, TextWrapping, SystemParameters,
                                VerticalAlignment, HorizontalAlignment)
    from System.Windows.Controls import (
        Border, DockPanel, Dock, StackPanel, Orientation, WrapPanel,
        TextBlock, ScrollViewer, ScrollBarVisibility,
    )
    area = SystemParameters.WorkArea
    surface.MinWidth = min(area.Width, max(surface.MinWidth, 540))
    surface.MinHeight = min(area.Height, max(surface.MinHeight, 360))
    surface.Width = min(area.Width, max(surface.Width, 820))
    surface.MaxHeight = min(surface.MaxHeight, area.Height)
    outer, page = _window_frame(surface, heading, settings=True)
    resources = outer.Resources

    footer = Border()
    footer.BorderBrush = resources['LowLife.Border']
    footer.Background = resources['LowLife.Chrome']
    footer.BorderThickness = Thickness(0, 1, 0, 0)
    footer.Padding = Thickness(16, 8, 16, 8)
    bar = DockPanel()
    actions = StackPanel()
    actions.Orientation = Orientation.Horizontal
    actions.VerticalAlignment = VerticalAlignment.Center
    DockPanel.SetDock(actions, Dock.Right)
    bar.Children.Add(actions)
    utilities = WrapPanel()
    utilities.VerticalAlignment = VerticalAlignment.Center
    bar.Children.Add(utilities)
    # Transfer buttons are prepended by settings_transfer. Preserve their
    # handlers and let them wrap independently of the completion actions.
    children = list(buttons.Children)
    buttons.Children.Clear()
    for index, button in enumerate(children):
        button.HorizontalContentAlignment = HorizontalAlignment.Center
        button.Margin = Thickness(4)
        button.Padding = Thickness(8, 5, 8, 5)
        button.MinHeight = 32
        if index < len(children) - action_count:
            utilities.Children.Add(button)
        else:
            button.MinWidth = 92
            actions.Children.Add(button)
    if action_count > 1 or button_role(children[-1].Content) == 'neutral':
        children[-action_count].IsCancel = True
    role = button_role(children[-1].Content)
    if role not in ('danger', 'neutral'):
        role = 'primary'
    children[-1].Style = resources['LowLife.Button.' + role]
    children[-1].FontWeight = FontWeights.SemiBold
    footer.Child = bar
    DockPanel.SetDock(footer, Dock.Bottom)
    outer.Children.Add(footer)

    content = DockPanel()
    content.Margin = Thickness(10)
    if intro:
        subtitle = TextBlock()
        subtitle.Text = intro
        if body.MinWidth > 0:
            subtitle.MaxWidth = body.MinWidth
            subtitle.HorizontalAlignment = HorizontalAlignment.Left
        subtitle.TextWrapping = TextWrapping.Wrap
        subtitle.Foreground = resources['LowLife.Muted']
        subtitle.Margin = Thickness(0, 0, 0, 10)
        DockPanel.SetDock(subtitle, Dock.Top)
        content.Children.Add(subtitle)
    _decorate(body, resources, settings=True)
    card = _card(body, resources)
    content.Children.Add(card)
    if scroll:
        viewport = ScrollViewer()
        viewport.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        if body.MinWidth > 0:
            viewport.HorizontalScrollBarVisibility = ScrollBarVisibility.Auto
        viewport.Content = content
        if isinstance(body, StackPanel):
            _settings_search(page, outer, viewport, body)
        outer.Children.Add(viewport)
    else:
        outer.Children.Add(content)
    surface.Content = outer


def _settings_search(page, outer, viewport, body):
    """Filter labelled rows in place, keeping unsaved values and expansion state."""
    from System.Windows import Thickness, Visibility
    from System.Windows.Controls import DockPanel, Dock, Expander, StackPanel, TextBlock
    from lowlife import text_search
    from lowlife.i18n import tr

    groups = []
    rows = []
    for item in body.Children:
        group = item if isinstance(item, Expander) else None
        children = group.Content.Children if group else [item]
        fields = [child for child in children if isinstance(child, StackPanel)
                  and isinstance(child.Tag, (str, unicode))]
        if group:
            count = len(fields) or sum(not isinstance(child, TextBlock) for child in children)
            group.DataContext = unicode(count)
            if fields:
                groups.append((group, fields))
        for field in fields:
            rows.append((field, (group.Header + u' ' if group else u'') + field.Tag))
    if len(rows) < SETTINGS_SEARCH_MIN_FIELDS:
        return
    bar = page.FindName('searchBar')
    search = page.FindName('search')
    label = page.FindName('label')
    clear = page.FindName('clear')
    label.Text = tr(u'Поиск настроек', u'Search settings')
    clear.ToolTip = tr(u'Очистить поиск', u'Clear search')
    clear.Visibility = Visibility.Collapsed
    clear.Click += lambda s, e: search.Clear()
    bar.Parent.Children.Remove(bar)
    bar.Margin = Thickness(10, 10, 10, 0)
    DockPanel.SetDock(bar, Dock.Top)
    outer.Children.Add(bar)
    empty = TextBlock()
    empty.Text = tr(u'Ничего не найдено', u'No results')
    empty.Margin = Thickness(0, 8, 0, 8)
    empty.Visibility = Visibility.Collapsed
    body.Children.Insert(0, empty)
    expanded = {}

    def filter_rows(sender, args):
        query = search.Text.strip()
        label.Visibility = Visibility.Collapsed if query else Visibility.Visible
        clear.Visibility = Visibility.Visible if query else Visibility.Collapsed
        for row, text in rows:
            row.Visibility = (Visibility.Visible if text_search.matches(text, query)
                              else Visibility.Collapsed)
        for group, fields in groups:
            if query:
                expanded.setdefault(group, group.IsExpanded)
                group.IsExpanded = True
            elif group in expanded:
                group.IsExpanded = expanded.pop(group)
            count = sum(row.Visibility == Visibility.Visible for row in fields)
            group.DataContext = unicode(count)
            group.Visibility = Visibility.Visible if count else Visibility.Collapsed
        empty.Visibility = (Visibility.Collapsed if any(
            row.Visibility == Visibility.Visible for row, text in rows) else Visibility.Visible)
        viewport.ScrollToTop()

    search.TextChanged += filter_rows


def settings_section(parent, caption):
    """Use the command pane expander, initially open for editing."""
    from System.Windows import Thickness
    from System.Windows.Controls import StackPanel, Expander
    group = Expander()
    group.Header = caption
    group.IsExpanded = True
    panel = StackPanel()
    panel.Margin = Thickness(9, 0, 9, 8)
    group.Content = panel
    parent.Children.Add(group)
    return panel


def settings_field(parent, caption, control, hint=None):
    """Use one label, editor and optional explanation for simple and custom forms."""
    from System.Windows import Thickness, FontWeights, TextWrapping
    from System.Windows.Controls import TextBlock, TextBox, ComboBox, StackPanel

    row = StackPanel()
    row.Tag = caption + u' ' + (hint or u'')
    parent.Children.Add(row)
    label = TextBlock()
    label.Text = caption
    label.TextWrapping = TextWrapping.Wrap
    label.FontWeight = FontWeights.SemiBold
    label.Margin = Thickness(0, 10, 0, 5)
    row.Children.Add(label)
    if isinstance(control, (TextBox, ComboBox)):
        control.Padding = Thickness(7, 5, 7, 5)
        control.MinHeight = 30
    row.Children.Add(control)
    if hint:
        note = TextBlock()
        note.Text = hint
        note.FontSize = 12
        note.TextWrapping = TextWrapping.Wrap
        note.SetResourceReference(TextBlock.ForegroundProperty, 'LowLife.Muted')
        note.Margin = Thickness(0, 4, 0, 4)
        row.Children.Add(note)


def settings_form(surface, heading, intro, fields, buttons):
    """Display TextSettings fields with the same layout as custom editors."""
    from System.Windows.Controls import StackPanel
    from lowlife.i18n import tr

    root = StackPanel()
    panel = root
    for field, control in fields:
        if field.section:
            panel = settings_section(root, tr(field.section)) if field.label else root
        settings_field(panel, field.title() + (u' *' if field.required else u''),
                       control, tr(field.hint) if field.hint else None)
    settings_window(surface, heading, root, buttons, intro)


def apply_tk(surface, theme=None):
    """Use Windows light/dark appearance for the standalone mail application."""
    from tkinter import ttk, Text, Canvas
    colours = PALETTES[theme or current_theme()]
    style = ttk.Style(surface)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    style.configure('.', font=('Segoe UI', 10), background=colours['Background'], foreground=colours['Foreground'])
    style.configure('TEntry', fieldbackground=colours['Surface'], foreground=colours['Foreground'])
    style.configure('TCombobox', fieldbackground=colours['Surface'], foreground=colours['Foreground'])
    style.configure('Treeview', background=colours['Surface'], fieldbackground=colours['Surface'],
                    foreground=colours['Foreground'], rowheight=26)
    style.map('Treeview', background=[('selected', colours['Selected'])],
              foreground=[('selected', colours['Foreground'])])
    for role in ('primary', 'secondary', 'transfer', 'danger', 'neutral'):
        background = colours['Accent'] if role == 'primary' else colours['Surface']
        foreground = colours['AccentText'] if role == 'primary' else colours['Foreground']
        if role == 'danger':
            background, foreground = colours['DangerSurface'], colours['Danger']
        key = 'LowLife.' + role + '.TButton'
        style.configure(key, background=background, foreground=foreground,
                        bordercolor=colours['Border'], padding=(12, 6))
        style.map(key, background=[('disabled', colours['Background']), ('pressed', colours['Selected']),
                                   ('active', background)],
                  foreground=[('disabled', colours['Muted']), ('pressed', colours['Foreground'])])
    surface.configure(background=colours['Background'])
    pending = [surface]
    while pending:
        widget = pending.pop()
        if isinstance(widget, ttk.Button):
            widget.configure(style='LowLife.' + button_role(widget.cget('text')) + '.TButton')
        elif isinstance(widget, Text):
            widget.configure(background=colours['Surface'], foreground=colours['Foreground'],
                             insertbackground=colours['Foreground'])
        elif isinstance(widget, Canvas):
            widget.configure(background=colours['Background'])
        elif isinstance(widget, ttk.Label) and unicode(widget.cget('foreground')).lower() in ('gray', 'grey', '#666666', '#888888'):
            widget.configure(foreground=colours['Muted'])
        pending.extend(widget.winfo_children())
