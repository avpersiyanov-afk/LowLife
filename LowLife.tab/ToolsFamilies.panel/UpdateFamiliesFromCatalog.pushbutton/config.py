# -*- coding: utf-8 -*-
"""Shift+клик по кнопке «Обновление/проверка семейств» — окно настроек:
папка-каталог, тихий мониторинг при открытии проекта, авто-метка даты
при штатной загрузке семейства + имя видимого параметра для даты."""

from lowlife import ui_theme
import clr
from lowlife.i18n import tr
clr.AddReference('PresentationFramework')

from lowlife.dialogs import Forms
forms = Forms()

from lowlife import family_catalog as fc
from lowlife import param_autocomplete

from System.Windows import (
    Window, WindowStartupLocation, Thickness, FontWeights,
    TextWrapping
)
from System.Windows.Controls import (
    StackPanel, TextBlock, TextBox, CheckBox, Button, Orientation
)
from System.Windows.Media import Brushes


win = Window()
win.Title = tr(u"Обновление/проверка семейств — настройки")
win.Width = 640
win.Height = 440
win.WindowStartupLocation = WindowStartupLocation.CenterScreen

root_panel = StackPanel()

# --- папка каталога ---
folder_row = StackPanel()
folder_row.Orientation = Orientation.Horizontal
folder_lbl = TextBlock()
folder_lbl.Text = fc.load_catalog_root() or tr(u"(не задана)")
folder_lbl.Width = 470
folder_lbl.TextWrapping = TextWrapping.Wrap
folder_lbl.Foreground = Brushes.DimGray
pick_btn = Button()
pick_btn.Content = tr(u"Выбрать…")
pick_btn.Padding = Thickness(10, 3, 10, 3)
pick_btn.Margin = Thickness(8, 0, 0, 0)


def on_pick(sender, args):
    new = fc.pick_catalog_root(fc.load_catalog_root())
    folder_lbl.Text = new or tr(u"(не задана)")


pick_btn.Click += on_pick
folder_row.Children.Add(folder_lbl)
folder_row.Children.Add(pick_btn)
ui_theme.settings_field(root_panel, tr(u"Папка-каталог семейств"), folder_row)

# --- мониторинг при открытии ---
monitor_cb = CheckBox()
monitor_cb.Content = TextBlock()
monitor_cb.Content.Text = (
    tr(u"Тихая проверка актуальности при открытии проекта (уведомление, если "
    u"есть устаревшие; каталог не сканируется)")
)
monitor_cb.IsChecked = fc.load_monitor_enabled()
monitor_cb.Margin = Thickness(0, 16, 0, 0)
monitor_cb.Content.TextWrapping = TextWrapping.Wrap
root_panel.Children.Add(monitor_cb)

# --- авто-метка при штатной загрузке ---
autostamp_cb = CheckBox()
autostamp_cb.Content = TextBlock()
autostamp_cb.Content.Text = (
    tr(u"Ставить метку даты при штатной загрузке семейства из каталога "
    u"(меню Revit «Загрузить семейство»)")
)
autostamp_cb.IsChecked = fc.load_autostamp_enabled()
autostamp_cb.Margin = Thickness(0, 10, 0, 0)
autostamp_cb.Content.TextWrapping = TextWrapping.Wrap
root_panel.Children.Add(autostamp_cb)

# --- видимый параметр для даты ---
hint = (
    tr(u"Если задать имя текстового параметра типа — дата каталога дублируется "
    u"в него на всех типоразмерах, где он есть (скрытая метка пишется всегда).")
)
param_box = TextBox()
param_box.Text = fc.load_stamp_param_name()
param_box.Padding = Thickness(4)
param_autocomplete.attach(param_box, param_autocomplete.NameSource())
ui_theme.settings_field(root_panel, tr(u"Видимый параметр типа для даты (необязательно)"),
                        param_box, hint)

# --- кнопки ---
buttons = StackPanel()

cancel_btn = Button()
cancel_btn.Content = tr(u"Отмена")
cancel_btn.Padding = Thickness(12, 4, 12, 4)
cancel_btn.Margin = Thickness(0, 0, 8, 0)
ok_btn = Button()
ok_btn.Content = tr(u"Сохранить")
ok_btn.Padding = Thickness(12, 4, 12, 4)
ok_btn.FontWeight = FontWeights.Bold

state = {"ok": False}


def on_ok(sender, args):
    state["ok"] = True
    win.Close()


def on_cancel(sender, args):
    win.Close()


ok_btn.Click += on_ok
cancel_btn.Click += on_cancel
buttons.Children.Add(cancel_btn)
buttons.Children.Add(ok_btn)

ui_theme.settings_window(win, win.Title, root_panel, buttons)
ui_theme.apply(win).ShowDialog()

if state["ok"]:
    fc.save_monitor_enabled(bool(monitor_cb.IsChecked))
    fc.save_autostamp_enabled(bool(autostamp_cb.IsChecked))
    fc.save_stamp_param_name(param_box.Text.strip())
    forms.alert(tr(u"Настройки сохранены."), title=tr(u"Обновление/проверка семейств"))
