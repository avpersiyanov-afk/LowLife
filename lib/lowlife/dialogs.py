# -*- coding: utf-8 -*-
"""LowLife dialogs only. Never patch pyRevit's global forms module."""
try:
    unicode
except NameError:
    unicode = str

from lowlife import ui_theme
from lowlife.i18n import tr


def _choices(ok, cancel, yes, no, retry, options):
    if options:
        return [(label, label) for label in options]
    items = []
    if cancel:
        items.append((tr(u'Отмена', u'Cancel'), False))
    if no:
        items.append((tr(u'Нет', u'No'), False))
    if retry:
        items.append((tr(u'Повторить', u'Retry'), True))
    if yes:
        items.append((tr(u'Да', u'Yes'), True))
    elif ok:
        items.append((u'OK', True))
    return items


def _message(api, msg, title, sub_msg, expanded, footer, choices, options, warn_icon, theme=None):
    from System.Windows import (Thickness, TextWrapping, HorizontalAlignment,
                                SystemParameters, FontWeights)
    from System.Windows.Controls import (Button, StackPanel, TextBlock, Expander,
                                         WrapPanel, DockPanel, Dock, ScrollViewer,
                                         ScrollBarVisibility)
    if api is None:
        # A standalone STA worker must never acquire a Revit window owner.
        from System.Windows import Window, WindowStartupLocation, SizeToContent, ResizeMode
        win = Window()
        win.WindowStartupLocation = WindowStartupLocation.CenterScreen
        win.SizeToContent = SizeToContent.Height
        win.ResizeMode = ResizeMode.NoResize
    else:
        win = api.WPFWindow(
            '<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation" '
            'WindowStartupLocation="CenterOwner" ShowInTaskbar="False" '
            'SizeToContent="Height" ResizeMode="NoResize"/>', literal_string=True)
    win.Width = min(520, SystemParameters.WorkArea.Width)
    win.MaxHeight = SystemParameters.WorkArea.Height
    if not title and api is not None:
        from pyrevit import EXEC_PARAMS
        title = EXEC_PARAMS.command_name
    win.Title = title or u'LowLife'
    frame, _ = ui_theme._window_frame(win, title or u'', theme=theme)
    resources = frame.Resources
    body = StackPanel()
    body.Margin = Thickness(16)
    actions = WrapPanel()
    actions.HorizontalAlignment = HorizontalAlignment.Right
    actions.Margin = Thickness(12, 4, 12, 8)
    DockPanel.SetDock(actions, Dock.Bottom)
    frame.Children.Add(actions)
    for index, value in enumerate((msg, sub_msg, expanded, footer)):
        if not value:
            continue
        text = TextBlock()
        text.TextWrapping = TextWrapping.Wrap
        text.Text = unicode(value)
        if index == 0:
            text.FontWeight = FontWeights.SemiBold
            text.FontSize = 16
            if warn_icon:
                text.Foreground = resources['LowLife.AccentLabel']
        else:
            text.Margin = Thickness(0, 8, 0, 0)
            text.Foreground = resources['LowLife.Muted']
        if index == 2:
            details = Expander()
            details.Header = tr(u'Подробнее', u'Details')
            details.Content = text
            body.Children.Add(details)
        else:
            body.Children.Add(text)

    def choose(sender, args):
        win.Tag = sender.Tag
        win.Close()

    for label, response in choices:
        button = Button()
        button.Tag = response
        button.Margin = Thickness(4)
        button.MinWidth = 88
        if options:
            caption = TextBlock()
            caption.Text = label
            caption.TextWrapping = TextWrapping.Wrap
            button.Content = caption
            body.Children.Add(button)
        else:
            button.Content = label
            button.IsDefault = len(choices) == 1 and response is True
            button.IsCancel = response is False and not any(b.IsCancel for b in actions.Children)
            actions.Children.Add(button)
        role = ui_theme.button_role(label)
        if response is True:
            role = 'danger' if ui_theme.button_role(msg) == 'danger' else 'primary'
        button.Style = resources['LowLife.Button.' + role]
        button.Click += choose
    scroll = ScrollViewer()
    scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    scroll.MaxHeight = SystemParameters.WorkArea.Height * 0.65
    scroll.Content = body
    frame.Children.Add(scroll)
    win.Content = frame
    return win


class Forms(object):
    """Keep the original API for file pickers, selection classes and utilities."""
    def __init__(self):
        from pyrevit import forms
        self.api = forms

    def __getattr__(self, name):
        return getattr(self.api, name)

    def alert(self, msg, *args, **kwargs):
        from types import ModuleType
        if not isinstance(self.api, ModuleType) or not hasattr(self.api, 'WPFWindow'):
            return self.api.alert(msg, *args, **kwargs)
        return self._alert(msg, *args, **kwargs)

    def _alert(self, msg, title=None, sub_msg=None, expanded=None, footer='',
               ok=True, cancel=False, yes=False, no=False, retry=False,
               warn_icon=True, options=None, exitscript=False):
        choices = _choices(ok, cancel, yes, no, retry, options)
        try:
            win = _message(self.api, msg, title, sub_msg, expanded, footer,
                           choices, options, warn_icon)
        except Exception:
            # Legacy engines may not expose WPF. Preserve the native decision.
            return self.api.alert(msg, title=title, sub_msg=sub_msg, expanded=expanded,
                                  footer=footer, ok=ok, cancel=cancel, yes=yes, no=no,
                                  retry=retry, warn_icon=warn_icon, options=options,
                                  exitscript=exitscript)
        win.ShowDialog()
        response = win.Tag
        if exitscript and (response is None or response is False or
                           (not options and ok and not any((cancel, yes, no, retry)))):
            import sys
            sys.exit()
        return response if response is not None else False

    def ProgressBar(self, *args, **kwargs):
        return self._bar(self.api.ProgressBar(*args, **kwargs), True)

    def WarningBar(self, *args, **kwargs):
        return self._bar(self.api.WarningBar(*args, **kwargs), False)

    def _bar(self, bar, progress):
        if not hasattr(bar, 'pbar_text' if progress else 'message_tb'):
            return bar
        from System.Windows import Thickness, VerticalAlignment
        from System.Windows.Controls import DockPanel, Dock
        panel, page = ui_theme._window_frame(bar, '', banner=False)
        grid = bar.Content
        grid.Background = panel.Resources['LowLife.Chrome']
        text = bar.pbar_text if progress else bar.message_tb
        text.Foreground = panel.Resources['LowLife.Foreground']
        if progress:
            bar.Resources['pyRevitAccentBrush'] = panel.Resources['LowLife.Accent']
            bar.pbar.Background = panel.Resources['LowLife.Border']
            bar.pbar.Height = 4
            bar.pbar.VerticalAlignment = VerticalAlignment.Bottom
            bar.pbar.Foreground = panel.Resources['LowLife.Accent']
            bar.cancel_b.Height = 23
            bar.cancel_b.Content = tr(u'Отмена', u'Cancel')
            bar.cancel_b.Style = panel.Resources['LowLife.Button.neutral']
        logo = page.FindName('brand')
        logo.Parent.Children.Remove(logo)
        logo.Width = logo.Height = 22
        logo.Margin = Thickness(8, 0, 8, 0)
        DockPanel.SetDock(logo, Dock.Left)
        panel.Children.Add(logo)
        bar.Content = None
        panel.Children.Add(grid)
        bar.Content = panel
        return bar
