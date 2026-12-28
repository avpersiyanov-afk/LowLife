# -*- coding: utf-8 -*-
"""
Списки выбора pyRevit с поиском LowLife.

`SelectFromList` — тот же `forms.SelectFromList`, но строка поиска ищет через
`text_search`: по части имени, слова в любом порядке, в любой раскладке (у
pyRevit — нечёткий поиск без смены раскладки). Режим регулярных выражений
pyRevit оставлен как есть. `CommandSwitchWindow` — то же для окна-переключателя.
`select_views` — `forms.select_views` на этом списке.

Подключение — вместо `forms.SelectFromList.show(...)`:
    from lowlife import select_list
    select_list.SelectFromList.show(...)
"""

from pyrevit import forms

from lowlife import text_search
from lowlife.i18n import N_, tr

_TEXT_KWARGS = ("title", "button_name", "message")


def _translated(kwargs):
    """Подписи окна (title=, button_name=, message=) на выбранном языке."""
    for key in _TEXT_KWARGS:
        if kwargs.get(key):
            kwargs[key] = tr(kwargs[key])
    return kwargs


class SelectFromList(forms.SelectFromList):
    def __init__(self, *args, **kwargs):
        settings = kwargs.pop("settings_window", False)
        footer = kwargs.pop("footer_control", None)
        self._min_search_chars = kwargs.pop("min_search_chars", 0)
        super(SelectFromList, self).__init__(*args, **kwargs)
        from lowlife import ui_theme
        if footer is not None:
            buttons = self.select_b.Parent.Children
            buttons.Insert(buttons.IndexOf(self.select_b), footer)
        if settings:
            from System.Windows.Controls import StackPanel, Button
            body = self.Content
            self.Content = None
            buttons = StackPanel()
            cancel = Button()
            cancel.Content = tr(u"Отмена")
            cancel.Click += lambda sender, args: self.Close()
            buttons.Children.Add(cancel)
            self.select_b.Parent.Children.Remove(self.select_b)
            buttons.Children.Add(self.select_b)
            ui_theme.settings_window(self, self.Title, body, buttons, scroll=False)
        else:
            ui_theme.apply(self)
            self.select_b.Style = self.Content.Resources['LowLife.Button.primary']

    @classmethod
    def show(cls, context, *args, **kwargs):
        return super(SelectFromList, cls).show(context, *args, **_translated(kwargs))

    def _list_options(self, option_filter=None):
        if len((option_filter or u"").strip()) < self._min_search_chars:
            self.list_lb.ItemsSource = None
            return
        # базовый метод заодно переключает подписи кнопок «Отметить все»/«Отметить»
        forms.SelectFromList._list_options(self, option_filter)
        if not option_filter or self.use_regex:
            return
        from System.Collections.ObjectModel import ObservableCollection
        found = text_search.rank(list(self._get_active_ctx()), option_filter, key=lambda x: x.name)
        self.list_lb.ItemsSource = ObservableCollection[forms.TemplateListItem](found)


class CommandSwitchWindow(forms.CommandSwitchWindow):
    def __init__(self, *args, **kwargs):
        show_filter = kwargs.pop("show_filter", True)
        super(CommandSwitchWindow, self).__init__(*args, **kwargs)
        from lowlife import ui_theme
        # Keep the existing options, keyboard handlers and switch state.
        from System.Windows import Thickness
        from System.Windows.Controls import Border, Label
        if isinstance(self.Content, Border):
            self.Content.ClearValue(Border.BackgroundProperty)
            self.Content.Margin = Thickness(0)
            self.Content.Effect = None
        self.message_label.ClearValue(Label.ForegroundProperty)
        if not show_filter:
            self.hide_element(self.search_tb)
            if self.button_list.Children.Count:
                self.button_list.Children[0].Focus()
        for option in self.button_list.Children:
            option.Margin = Thickness(3)
        ui_theme.apply(self, heading=tr(u"Выбор действия", u"Choose an action"))

    @classmethod
    def show(cls, context, *args, **kwargs):
        return super(CommandSwitchWindow, cls).show(context, *args, **_translated(kwargs))

    def _filter_options(self, option_filter=None):
        forms.CommandSwitchWindow._filter_options(self, option_filter)
        if not option_filter:
            return
        from System.Windows import Visibility
        for button in self.button_list.Children:
            visible = text_search.matches(button.Content, option_filter)
            button.Visibility = Visibility.Visible if visible else Visibility.Collapsed


def choose(options, title, multiple=False, sort_key=None, cancel_exits=False):
    labels = list(options)
    if sort_key:
        labels.sort(key=sort_key)
    selected = SelectFromList.show(labels, title=title, multiselect=multiple,
                                   button_name=tr(u'Выбрать', u'Select'))
    if not selected:
        if cancel_exits:
            raise SystemExit
        return [] if multiple else None
    return [options[label] for label in selected] if multiple else options[selected]


def filter_dropdown(choices, options, query):
    """Use the same ranked choices in an embedded picker and a separate dialog."""
    selected = choices.SelectedItem
    matches = text_search.rank(options, query) if query.strip() else options
    choices.Items.Clear()
    for option in matches:
        choices.Items.Add(option)
    if selected in matches:
        choices.SelectedItem = selected
    elif len(matches) == 1:
        choices.SelectedIndex = 0
    if matches and hasattr(choices, "ScrollIntoView"):
        choices.ScrollIntoView(choices.SelectedItem or matches[0])


def show_dropdown(options, title=u"LowLife", prompt=None, default=u"", show_list=False, owner=None):
    """Выбор с поиском (show_list — видимый список) или ввод текста (options=None)."""
    from System.Windows import (
        HorizontalAlignment, SizeToContent, Thickness, Window, WindowStartupLocation, TextWrapping
    )
    from System.Windows.Controls import Button, ComboBox, Label, ListBox, Orientation, StackPanel, TextBox, TextBlock
    from System.Windows.Interop import WindowInteropHelper
    from pyrevit import HOST_APP
    from lowlife import ui_theme

    window = Window()
    window.Title = tr(title)
    window.Width = 460
    window.SizeToContent = SizeToContent.Height
    window.WindowStartupLocation = WindowStartupLocation.CenterOwner
    if owner is None:
        WindowInteropHelper(window).Owner = HOST_APP.uiapp.MainWindowHandle
    else:
        window.Owner = owner
    body = StackPanel()
    body.Margin = Thickness(16)
    window.Content = body

    search = TextBox()
    search.MinHeight = 30
    search.Padding = Thickness(7, 5, 7, 5)
    search_label = Label()
    caption = TextBlock()
    caption.Text = prompt or tr(u"Поиск")
    caption.TextWrapping = TextWrapping.Wrap
    search_label.Content = caption
    search_label.Target = search
    body.Children.Add(search_label)
    body.Children.Add(search)
    if options is not None:
        if show_list:
            choices = ListBox()
            choices.Height = 320
        else:
            choices = ComboBox()
            choices.MinHeight = 26
            choices.MaxDropDownHeight = 320
        choices.Margin = Thickness(0, 8, 0, 12)
        body.Children.Add(choices)

    ok = Button()
    ok.Content = u"OK"
    ok.IsDefault = True
    ok.IsEnabled = False
    ok.MinWidth = 84
    ok.MinHeight = 26
    cancel = Button()
    cancel.Content = tr(u"Отмена")
    cancel.IsCancel = True
    cancel.MinWidth = 84
    cancel.MinHeight = 26
    cancel.Margin = Thickness(0, 0, 8, 0)
    buttons = StackPanel()
    buttons.Orientation = Orientation.Horizontal
    buttons.HorizontalAlignment = HorizontalAlignment.Right
    buttons.Margin = Thickness(0, 12, 0, 0)
    buttons.Children.Add(cancel)
    buttons.Children.Add(ok)
    body.Children.Add(buttons)

    def refresh(*args):
        filter_dropdown(choices, options, search.Text)

    def selection_changed(*args):
        ok.IsEnabled = choices.SelectedIndex >= 0

    def accept(*args):
        window.DialogResult = True

    if options is None:
        search.Text = default
        search.SelectAll()
        ok.IsEnabled = True
    else:
        search.TextChanged += refresh
        choices.SelectionChanged += selection_changed
        refresh()
    ok.Click += accept
    window.Loaded += lambda sender, args: search.Focus()
    ui_theme.apply(window)
    if not window.ShowDialog():
        return None
    return search.Text if options is None else choices.SelectedItem


def select_views(title=N_(u"Выбор видов"), button_name=N_(u"Выбрать"), multiple=True, filterfunc=None, doc=None):
    """Как forms.select_views (без use_selection): виды модели в списке с поиском LowLife."""
    from pyrevit import revit
    doc = doc or revit.doc
    views = revit.query.get_all_views(doc=doc)
    if filterfunc:
        views = [v for v in views if filterfunc(v)]
    return SelectFromList.show(
        sorted([forms.ViewOption(v) for v in views], key=lambda x: x.name),
        title=title, button_name=button_name, multiselect=multiple, checked_only=True)


def select_sheets(title=N_(u"Выбор листов"), button_name=N_(u"Выбрать"), multiple=True,
                  filterfunc=None, doc=None):
    """Как forms.select_sheets: листы в списке с поиском LowLife. Пустышки не показываются."""
    from pyrevit import revit
    doc = doc or revit.doc
    sheets = revit.query.get_sheets(doc=doc, include_placeholders=False)
    if filterfunc:
        sheets = [s for s in sheets if filterfunc(s)]
    return SelectFromList.show(
        sorted([forms.SheetOption(s) for s in sheets], key=lambda x: x.name),
        title=title, button_name=button_name, multiselect=multiple, checked_only=True)
