# -*- coding: utf-8 -*-
"""Independent linked-view assignments, grouped by host view."""

try:
    unicode  # noqa: F821 - IronPython/Python 2
except NameError:  # Python 3
    unicode = str

from lowlife import ui_theme
import clr
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')

from System.Windows import (Window, WindowStartupLocation, Thickness,
                            GridLength, GridUnitType, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, Visibility)
from System.Windows.Controls import (DockPanel, Dock, StackPanel, Orientation,
                                     TextBlock, TextBox, Button, CheckBox, ComboBox, Grid,
                                     ColumnDefinition, RowDefinition,
                                     ScrollViewer, ScrollBarVisibility, TreeView,
                                     TreeViewItem)
from lowlife.dialogs import Forms
forms = Forms()
from lowlife import link_views, select_list, text_search
from lowlife.i18n import tr


class _ViewOption(object):
    def __init__(self, view):
        self.view = view
        self.label = link_views.safe_name(view)


def _view_key(view):
    return u'{}'.format(view.Id)


def _place(grid, control, row, col):
    Grid.SetRow(control, row)
    Grid.SetColumn(control, col)
    control.Margin = Thickness(4, 6, 8, 6)
    control.VerticalAlignment = VerticalAlignment.Center
    grid.Children.Add(control)


def _text(value):
    block = TextBlock()
    block.Text = value
    block.TextWrapping = TextWrapping.Wrap
    return block


def show(host_views, rows_by_host, active_view=None):
    result = {'choices': None}
    states = []
    model_checks = {}
    host_checks = {}
    host_rows = {}

    def model_key(row):
        return u'{}'.format(row['link'].GetTypeId())

    def model_selected(state):
        return bool(model_checks[model_key(state['row'])].IsChecked)

    win = Window()
    win.Title = tr(u"Виды связанных моделей", u"Linked model views")
    win.Width, win.Height = 1180, 820
    win.MinWidth, win.MinHeight = 820, 520
    win.WindowStartupLocation = WindowStartupLocation.CenterScreen
    outer = DockPanel()
    outer.Margin = Thickness(16)
    header = _text(tr(u"Выберите основные виды в дереве. Настройки связей ниже применяются отдельно к каждому отмеченному виду. Текущий вид отмечен автоматически.",
                      u"Choose host views in the tree. Link settings below apply separately to each checked view. The current view is checked automatically."))
    header.ToolTip = u'\n'.join(link_views.safe_name(v) for v in host_views)
    if not any(row.get('custom_available') for rows in rows_by_host for row in rows):
        header.Text += u'\n' + tr(
            u"Пользовательские настройки связей доступны через API только с Revit 2025.",
            u"Custom link settings are available through the API only in Revit 2025 or later.")
    header.Margin = Thickness(0, 0, 0, 12)
    DockPanel.SetDock(header, Dock.Top)
    outer.Children.Add(header)

    host_label = _text(tr(u"Основные виды", u"Host views"))
    host_label.FontSize = 15
    DockPanel.SetDock(host_label, Dock.Top)
    outer.Children.Add(host_label)
    host_search = TextBox()
    host_search.ToolTip = tr(u"Фильтр по имени и типу вида", u"Filter by view name and type")
    host_search.Margin = Thickness(0, 2, 0, 6)
    DockPanel.SetDock(host_search, Dock.Top)
    outer.Children.Add(host_search)
    host_tree = TreeView()
    host_tree.Height = 190
    host_tree.MinHeight = 120
    host_tree.Margin = Thickness(0, 0, 0, 10)
    DockPanel.SetDock(host_tree, Dock.Top)
    outer.Children.Add(host_tree)

    groups = {}
    for host in host_views:
        groups.setdefault(unicode(host.ViewType), []).append(host)
    for type_name in sorted(groups, key=lambda value: value.lower()):
        group_item = TreeViewItem()
        group_item.Header = _text(type_name)
        group_item.IsExpanded = True
        host_states = []
        for host in sorted(groups[type_name], key=lambda item: link_views.safe_name(item).lower()):
            item = TreeViewItem()
            check = CheckBox()
            name = link_views.safe_name(host)
            compatible = active_view is None or host.ViewType == active_view.ViewType
            check.Content = _text(name)
            check.IsEnabled = compatible
            check.IsChecked = bool(active_view is not None and host.Id == active_view.Id)
            check.ToolTip = (tr(u"Вид другого типа, чем текущий.",
                                u"This view has a different type from the current view.")
                             if not compatible else name)
            check.Margin = Thickness(2, 2, 2, 2)
            item.Header = check
            group_item.Items.Add(item)
            host_checks[u'{}'.format(host.Id)] = check
            host_states.append((host, item, u"{} {}".format(type_name, name)))
        groups[type_name] = (group_item, host_states)
        host_tree.Items.Add(group_item)

    def filter_hosts(sender, args):
        query = host_search.Text
        for group_item, states in groups.values():
            any_match = False
            for host, item, search_text in states:
                visible = text_search.matches(search_text, query)
                item.Visibility = Visibility.Visible if visible else Visibility.Collapsed
                any_match = any_match or visible
            group_item.Visibility = Visibility.Visible if any_match else Visibility.Collapsed

    host_search.TextChanged += filter_hosts

    buttons = StackPanel()
    buttons.Orientation = Orientation.Horizontal
    buttons.HorizontalAlignment = HorizontalAlignment.Right
    buttons.Margin = Thickness(0, 12, 0, 0)
    DockPanel.SetDock(buttons, Dock.Bottom)
    outer.Children.Add(buttons)

    grid = Grid()
    for fraction in (4, 3, 4):
        col = ColumnDefinition()
        col.Width = GridLength(fraction, GridUnitType.Star)
        grid.ColumnDefinitions.Add(col)
    grid.RowDefinitions.Add(RowDefinition())
    for col, caption in enumerate((tr(u"Связанная модель", u"Linked model"),
                                   tr(u"Сейчас", u"Current display"),
                                   tr(u"Новый вид", u"New view"))):
        _place(grid, _text(caption), 0, col)

    def selection_changed(state):
        def on_change(sender, args):
            picked = state['combo'].SelectedItem
            if picked is not None:
                state['view'] = picked.view
                state['combo'].ToolTip = picked.label
                state['check'].IsChecked = True
            else:
                state['view'] = None
                state['check'].IsChecked = bool(state['custom'].IsChecked)
        return on_change

    def mode_changed(state):
        def on_change(sender, args):
            state['check'].IsChecked = bool(state['custom'].IsChecked or state['view'] is not None)
        return on_change

    def search_changed(state):
        def on_change(sender, args):
            combo = state['combo']
            picked = combo.SelectedItem
            matches = text_search.rank(state['options'], state['search'].Text,
                                       key=lambda option: option.label)
            combo.ItemsSource = matches
            combo.SelectedItem = picked if picked in matches else None
        return on_change

    def copy_picker(source_host):
        def on_click(sender, args):
            source = [s for s in states if s['host'] == source_host and model_selected(s)
                      and s['check'].IsChecked
                      and (s['view'] is not None or s['custom'].IsChecked)]
            if not source:
                forms.alert(tr(u"Сначала выберите виды связей в этом блоке.",
                               u"Choose linked views in this section first."), title=win.Title)
                return
            targets = select_list.SelectFromList.show(
                [_ViewOption(v) for v in host_views if v != source_host],
                name_attr='label', multiselect=True,
                title=tr(u"Копировать настройки на виды", u"Copy settings to views"),
                button_name=tr(u"Копировать", u"Copy"))
            for target in targets or []:
                for dest in states:
                    if (dest['host'] != target.view or dest['row']['reason']
                            or not model_selected(dest)):
                        continue
                    for item in source:
                        if dest['row']['link'].Id == item['row']['link'].Id:
                            dest['search'].Text = u''
                            dest['combo'].SelectedItem = None
                            for option in dest['combo'].ItemsSource:
                                if item['view'] is not None and _view_key(option.view) == _view_key(item['view']):
                                    dest['combo'].SelectedItem = option
                                    break
                            dest['custom'].IsChecked = bool(item['custom'].IsChecked)
                            dest['check'].IsChecked = True
        return on_click

    entries = []
    for host, rows in zip(host_views, rows_by_host):
        entries.append((host, None))
        entries.extend((host, row) for row in rows)
    for i, (host, row) in enumerate(entries, 1):
        definition = RowDefinition()
        definition.Height = GridLength.Auto
        grid.RowDefinitions.Add(definition)
        host_rows.setdefault(host, []).append(definition)
        if row is None:
            label = _text(link_views.safe_name(host))
            label.FontSize = 16
            _place(grid, label, i, 0)
            Grid.SetColumnSpan(label, 2)
            copy_button = Button()
            copy_button.Content = tr(u"Копировать на другие виды…", u"Copy to other views…")
            copy_button.Padding = Thickness(8, 5, 8, 5)
            copy_button.IsEnabled = len(host_views) > 1
            copy_button.Click += copy_picker(host)
            _place(grid, copy_button, i, 2)
            continue
        check = CheckBox()
        check.Content = _text(row['name'])
        check.IsEnabled = row['reason'] is None
        check.IsChecked = False
        _place(grid, check, i, 0)
        current = _text(row['current'])
        _place(grid, current, i, 1)
        combo = ComboBox()
        combo.DisplayMemberPath = 'label'
        options = [_ViewOption(v) for v in row['views']]
        combo.ItemsSource = options
        combo.IsTextSearchEnabled = True
        combo.MaxDropDownHeight = 320
        combo.ToolTip = row['reason'] or tr(u"Выбрать вид…", u"Choose view…")
        combo.IsEnabled = row['reason'] is None
        search = TextBox()
        search.ToolTip = tr(u"Поиск видов: часть имени, слова в любом порядке.",
                            u"Search views: part of a name, words in any order.")
        search.Margin = Thickness(4, 0, 0, 4)
        search_line = DockPanel()
        search_label = _text(tr(u"Поиск", u"Search"))
        DockPanel.SetDock(search_label, Dock.Left)
        search_line.Children.Add(search_label)
        search_line.Children.Add(search)
        editor = StackPanel()
        editor.Children.Add(search_line)
        editor.Children.Add(combo)
        custom = CheckBox()
        custom.Content = tr(u"Пользовательские настройки", u"Custom settings")
        custom.ToolTip = tr(u"Включить пользовательский режим, сохранив выбранный связанный вид. Снимите галочку для режима «По связанному виду».",
                            u"Enable Custom mode while keeping the selected linked view. Uncheck for By linked view mode.")
        custom.IsChecked = False
        custom.IsEnabled = bool(row.get('custom_available'))
        custom.Margin = Thickness(0, 6, 0, 0)
        if not row.get('custom_available'):
            custom.Visibility = Visibility.Collapsed
        editor.Children.Add(custom)
        control = _text(row['reason']) if row['reason'] else editor
        _place(grid, control, i, 2)
        state = dict(host=host, row=row, view=None, check=check, combo=combo,
                     search=search, options=options,
                     custom=custom,
                     controls=(check, current, control))
        states.append(state)
        combo.SelectionChanged += selection_changed(state)
        search.TextChanged += search_changed(state)
        custom.Checked += mode_changed(state)
        custom.Unchecked += mode_changed(state)

    models = StackPanel()
    models.Children.Add(_text(tr(
        u"Настраиваемые модели — для всех выбранных видов. Снимите галочки с моделей, которые нужно оставить без изменений.",
        u"Models to configure on all selected views. Uncheck models to leave them unchanged.")))
    model_list = StackPanel()

    def update_models(sender, args):
        for state in states:
            visible = Visibility.Visible if model_selected(state) else Visibility.Collapsed
            for control in state['controls']:
                control.Visibility = visible

    # Group instances by link type, keeping per-instance assignments in each section.
    groups = {}
    for state in states:
        groups.setdefault(model_key(state['row']), []).append(state)
    labelled = []
    for key, group in groups.items():
        link = group[0]['row']['link']
        label = link_views.safe_name(link.Document.GetElement(link.GetTypeId()))
        labelled.append((label, key, group))
    for label, key, group in sorted(labelled, key=lambda item: item[0].lower()):
        check = CheckBox()
        check.Content = _text(label)
        check.IsChecked = False
        check.Margin = Thickness(4, 4, 8, 4)
        model_checks[key] = check
        model_list.Children.Add(check)
        check.Checked += update_models
        check.Unchecked += update_models
    model_scroll = ScrollViewer()
    model_scroll.MaxHeight = 120
    model_scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    model_scroll.Content = model_list
    models.Children.Add(model_scroll)
    models.Margin = Thickness(0, 0, 0, 12)
    DockPanel.SetDock(models, Dock.Top)
    outer.Children.Add(models)
    update_models(None, None)

    def host_selected(host):
        check = host_checks.get(u'{}'.format(host.Id))
        return bool(check is not None and check.IsChecked)

    def update_hosts(sender, args):
        for host, definitions in host_rows.items():
            height = GridLength.Auto if host_selected(host) else GridLength(0)
            for definition in definitions:
                definition.Height = height

    for check in host_checks.values():
        check.Checked += update_hosts
        check.Unchecked += update_hosts
    update_hosts(None, None)

    scroll = ScrollViewer()
    scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    scroll.Content = grid
    outer.Children.Add(scroll)

    def on_apply(sender, args):
        chosen = [s for s in states if host_selected(s['host'])
                  and model_selected(s) and s['check'].IsChecked]
        if not chosen:
            forms.alert(tr(u"Отметьте хотя бы одну связь.", u"Check at least one link."), title=win.Title)
            return
        missing = [u"{} / {}".format(link_views.safe_name(s['host']), s['row']['name'])
                   for s in chosen if s['view'] is None and not s['custom'].IsChecked]
        if missing:
            forms.alert(tr(u"Выберите вид для связей:\n{}", u"Choose a view for these links:\n{}").format(u'\n'.join(missing)), title=win.Title)
            return
        result['choices'] = [(host, [(s['row']['link'], link_views.CustomView(s['view'])
                                      if s['custom'].IsChecked else s['view']) for s in chosen
                                     if s['host'] == host]) for host in host_views
                             if any(s['host'] == host for s in chosen)]
        win.Close()

    cancel = Button()
    cancel.Content = tr(u"Отмена", u"Cancel")
    cancel.IsCancel = True
    cancel.Padding = Thickness(14, 5, 14, 5)
    cancel.Click += lambda sender, args: win.Close()
    buttons.Children.Add(cancel)
    apply_button = Button()
    apply_button.Content = tr(u"Применить", u"Apply")
    apply_button.Padding = Thickness(14, 5, 14, 5)
    apply_button.Margin = Thickness(8, 0, 0, 0)
    apply_button.Click += on_apply
    buttons.Children.Add(apply_button)
    win.Content = outer
    ui_theme.apply(win).ShowDialog()
    return result['choices']

