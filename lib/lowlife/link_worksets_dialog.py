# -*- coding: utf-8 -*-
"""One modal window for loaded models and their workset loading state."""
from lowlife import ui_theme
import clr
clr.AddReference('PresentationFramework')
from System.Windows import HorizontalAlignment, Window, Thickness, WindowStartupLocation, TextWrapping, Visibility
from System.Windows.Controls import (DockPanel, Dock, StackPanel, Orientation,
                                     TextBlock, TextBox, Button, CheckBox,
                                     ScrollViewer, ScrollBarVisibility, GroupBox,
                                     TreeView, TreeViewItem)
from lowlife import text_search
from lowlife.i18n import tr


def show(rows):
    result = {'choices': None}
    states = []
    win = Window()
    win.Title = tr(u'Рабочие наборы связей', u'Linked worksets')
    win.Width, win.Height = 850, 780
    win.MinWidth, win.MinHeight = 620, 580
    win.WindowStartupLocation = WindowStartupLocation.CenterScreen
    outer = DockPanel()
    outer.Margin = Thickness(16)
    win.Content = outer

    header = TextBlock()
    header.Text = tr(
        u'Флажок = рабочий набор открыт. Изменения действуют на все экземпляры связи во всём проекте. '
        u'Применение перезагрузит изменённые связи и очистит историю отмены Revit. Файлы связанных моделей не сохраняются.',
        u'Checked = workset open. Changes affect all link instances throughout this project. '
        u'Apply reloads changed links and clears Revit Undo history. Linked model files are not saved.')
    header.TextWrapping = TextWrapping.Wrap
    header.Margin = Thickness(0, 0, 0, 12)
    DockPanel.SetDock(header, Dock.Top)
    outer.Children.Add(header)
    tree = TreeView()
    tree.Height = 180
    tree.Margin = Thickness(0, 0, 0, 10)
    root = TreeViewItem()
    root.Header = tr(u'Все связи ({})', u'All links ({})').format(len(rows))
    root.IsExpanded = True
    tree.Items.Add(root)
    DockPanel.SetDock(tree, Dock.Top)
    outer.Children.Add(tree)

    search_label = TextBlock()
    search_label.Text = tr(u'Поиск по моделям и рабочим наборам во всех связях',
                           u'Search models and worksets across all links')
    DockPanel.SetDock(search_label, Dock.Top)
    outer.Children.Add(search_label)
    search = TextBox()
    search.ToolTip = search_label.Text
    search.Margin = Thickness(0, 0, 0, 10)
    DockPanel.SetDock(search, Dock.Top)
    outer.Children.Add(search)

    footer = StackPanel()
    footer.Orientation = Orientation.Horizontal
    footer.HorizontalAlignment = HorizontalAlignment.Right
    DockPanel.SetDock(footer, Dock.Bottom)
    outer.Children.Add(footer)
    content = StackPanel()
    empty = TextBlock()
    empty.Text = tr(u'Ничего не найдено', u'No matches found')
    content.Children.Add(empty)
    scroll = ScrollViewer()
    scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    scroll.Content = content
    outer.Children.Add(scroll)

    def set_group(checks, value):
        def clicked(sender, args):
            for check, workset in checks:
                if check.Visibility == Visibility.Visible:
                    check.IsChecked = value
        return clicked

    for row in rows:
        group = GroupBox()
        model_label = TextBlock()
        model_label.Text = u'{} ({})'.format(row['name'], row['instances'])
        item = TreeViewItem()
        item.Header = TextBlock()
        item.Header.Text = model_label.Text
        item.ToolTip = row['reason'] or row['name']
        root.Items.Add(item)
        group.Header = model_label
        group.Margin = Thickness(0, 0, 0, 10)
        panel = StackPanel()
        panel.Margin = Thickness(8)
        group.Content = panel
        content.Children.Add(group)
        checks = []
        state = dict(row=row, item=item, group=group, checks=checks)
        states.append(state)
        if row['reason']:
            note = TextBlock()
            note.Text = row['reason']
            note.TextWrapping = TextWrapping.Wrap
            panel.Children.Add(note)
        else:
            actions = StackPanel()
            actions.Orientation = Orientation.Horizontal
            panel.Children.Add(actions)
            for caption, value in ((tr(u'Открыть все', u'Open all'), True),
                                   (tr(u'Закрыть все', u'Close all'), False)):
                button = Button()
                button.Content = caption
                button.Margin = Thickness(0, 0, 8, 6)
                button.Padding = Thickness(10, 4, 10, 4)
                button.Click += set_group(checks, value)
                actions.Children.Add(button)
        for workset in row['worksets']:
            check = CheckBox()
            workset_label = TextBlock()
            workset_label.Text = workset['name']
            check.Content = workset_label
            check.ToolTip = workset['name']
            check.IsChecked = workset['opened']
            check.IsEnabled = not bool(row['reason'])
            check.Margin = Thickness(2, 4, 2, 4)
            panel.Children.Add(check)
            checks.append((check, workset))

    def filter_rows(sender, args):
        query = search.Text.strip()
        found = False
        for state in states:
            group = state['group']
            if not query and not (root.IsSelected or state['item'].IsSelected):
                group.Visibility = Visibility.Collapsed
                continue
            model = state['row']['name']
            whole_model = not query or text_search.matches(model, query)
            any_match = whole_model
            for check, workset in state['checks']:
                visible = whole_model or text_search.matches(
                    u'{} {}'.format(model, workset['name']), query)
                check.Visibility = Visibility.Visible if visible else Visibility.Collapsed
                any_match = any_match or visible
            group.Visibility = Visibility.Visible if any_match else Visibility.Collapsed
            found = found or any_match
        empty.Visibility = Visibility.Collapsed if found else Visibility.Visible
        scroll.ScrollToTop()

    def accept(sender, args):
        result['choices'] = [(s['row'], [w['id'] for check, w in s['checks'] if check.IsChecked])
                             for s in states if not s['row']['reason']]
        win.Close()

    tree.SelectedItemChanged += filter_rows
    search.TextChanged += filter_rows
    if states:
        states[0]['item'].IsSelected = True
    for caption, handler in ((tr(u'Отмена', u'Cancel'), lambda sender, args: win.Close()),
                             (tr(u'Применить', u'Apply'), accept)):
        button = Button()
        button.Content = caption
        button.Margin = Thickness(0, 10, 8, 0)
        button.Padding = Thickness(16, 6, 16, 6)
        button.Click += handler
        button.IsCancel = handler is not accept
        footer.Children.Add(button)
    ui_theme.apply(win).ShowDialog()
    return result['choices']
