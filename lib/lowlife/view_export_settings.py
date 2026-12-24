# -*- coding: utf-8 -*-
"""Per-model DWG/PDF choices and the Shift+click editor."""
try:
    unicode
except NameError:
    unicode = str
try:
    basestring
except NameError:
    basestring = str

import os

from lowlife.datum_filter_presets import document_key
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.settings_core import JsonStore


_STORE = JsonStore("LowLifeViewExport_settings.json", share=False)


def _formats(db):
    return ["DWG", "PDF"] if hasattr(db, "PDFExportOptions") else ["DWG"]


class FormatChoice(object):
    """One mutually exclusive choice shared by the picker and model defaults."""
    def __init__(self, db, default=None):
        self.control = None
        self.buttons = []
        self.available = _formats(db)
        if len(self.available) == 1:
            return

        from System.Windows import Thickness, VerticalAlignment, FontWeights
        from System.Windows.Controls import WrapPanel, TextBlock, RadioButton
        self.control = WrapPanel()
        self.control.Margin = Thickness(0, 10, 0, 0)
        label = TextBlock()
        label.Text = tr(u"Формат", u"Format")
        label.FontWeight = FontWeights.SemiBold
        label.VerticalAlignment = VerticalAlignment.Center
        self.control.Children.Add(label)
        for caption, formats in [(u"PDF", ["PDF"]), (u"DWG", ["DWG"]),
                                 (tr(u"Оба", u"Both"), self.available)]:
            button = RadioButton()
            button.Content = caption
            button.Margin = Thickness(18, 5, 0, 5)
            button.IsChecked = formats == (default or self.available)
            self.control.Children.Add(button)
            self.buttons.append((button, formats))

    def selected(self):
        for button, formats in self.buttons:
            if button.IsChecked:
                return formats
        return self.available


def load(doc, db):
    saved = _STORE.read().get(document_key(doc.Title, doc.PathName))
    if not isinstance(saved, dict) or not isinstance(saved.get("formats"), list):
        return None
    folder = saved.get("folder")
    formats = [fmt for fmt in _formats(db) if fmt in saved["formats"]]
    if not formats or not isinstance(folder, basestring) or not os.path.isabs(folder):
        return None
    setups = saved.get("setups", {})
    if not isinstance(setups, dict) or any(
            not isinstance(name, basestring) for name in setups.values()):
        return None
    return dict(folder=folder, formats=formats, setups=setups,
                open_folder=saved.get("open_folder", True))


def _setups(doc, db, fmt):
    if fmt == "DWG":
        return {unicode(name): name for name in db.BaseExportOptions.GetPredefinedSetupNames(doc)}
    return {unicode(item.Name): item for item in
            db.FilteredElementCollector(doc).OfClass(db.ExportPDFSettings)}


def export_options(doc, db, fmt, name):
    if not name:
        return db.DWGExportOptions() if fmt == "DWG" else db.PDFExportOptions()
    setup = _setups(doc, db, fmt).get(name)
    if setup is None:
        raise ValueError(tr(u"В модели нет конфигурации {} «{}».",
                            u"The model has no {} setup named “{}”.").format(fmt, name))
    if fmt == "DWG":
        return db.DWGExportOptions.GetPredefinedOptions(doc, setup)
    return setup.GetOptions()


def _settings_window(doc, db, forms, title, first_run, saved, selected_formats=None):
    from System.Windows import Window, SizeToContent, WindowStartupLocation, Thickness
    from System.Windows.Controls import (Button, CheckBox, ComboBox, Dock, DockPanel,
                                         StackPanel, TextBox)
    from lowlife import ui_theme

    win = Window()
    win.Title = title
    win.Width = 820
    win.SizeToContent = SizeToContent.Height
    win.WindowStartupLocation = WindowStartupLocation.CenterScreen
    body = StackPanel()
    folder_label = tr(u"Папка экспорта", u"Export folder")
    row = DockPanel()
    browse = Button()
    browse.Content = tr(u"Обзор…", u"Browse…")
    browse.Margin = Thickness(8, 0, 0, 0)
    DockPanel.SetDock(browse, Dock.Right)
    row.Children.Add(browse)
    path = TextBox()
    path.Text = saved.get("folder", u"")
    path.Padding = Thickness(7, 5, 7, 5)
    row.Children.Add(path)
    ui_theme.settings_field(body, folder_label, row, tr(
        u"Для каждой выгрузки создаётся отдельная папка ГГММДД_ЧЧ-ММ-СС с подпапками выбранных форматов.",
        u"Each export creates a new YYMMDD_HH-MM-SS folder with a subfolder for each selected format."))

    def pick(sender, args):
        folder = forms.pick_folder(title=folder_label, init_dir=path.Text.strip())
        if folder:
            path.Text = folder

    browse.Click += pick
    defaults = None
    if selected_formats is None:
        defaults = FormatChoice(db, saved.get("formats"))
        if defaults.control is not None:
            ui_theme.settings_field(body, tr(u"По умолчанию", u"Default"), defaults.control, tr(
                u"Для экспорта текущего вида или листа. В списке можно выбрать другой формат.",
                u"Used for the active view or sheet. You can change the format in the list."))
    choices = {}
    for fmt in _formats(db):
        names = sorted(_setups(doc, db, fmt), key=natural_key)
        combo = ComboBox()
        combo.Items.Add(tr(u"Стандартные настройки Revit", u"Revit defaults"))
        for name in names:
            combo.Items.Add(name)
        current = saved.get("setups", {}).get(fmt)
        if current and current not in names:
            combo.SelectedIndex = -1
        else:
            combo.SelectedIndex = names.index(current) + 1 if current else 0
        label = tr(u"Конфигурация {}", u"{} setup").format(fmt)
        hint = (tr(u"Конфигурация «{}» недоступна. Выберите другую.",
                   u"Setup “{}” is unavailable. Choose another.").format(current)
                if combo.SelectedIndex < 0 else None)
        ui_theme.settings_field(body, label, combo, hint)
        choices[fmt] = combo

    open_folder = CheckBox()
    open_folder.Content = tr(u"Открыть папку после экспорта", u"Open folder after export")
    open_folder.IsChecked = saved.get("open_folder", True)
    open_folder.Margin = Thickness(0, 16, 0, 8)
    body.Children.Add(open_folder)

    def save(sender, args):
        folder = unicode(path.Text).strip().strip(u'"')
        if not os.path.isabs(folder):
            forms.alert(tr(u"Укажите полный путь к папке экспорта.",
                           u"Enter the full path to the export folder."), title=title)
            return
        setups = {}
        for fmt, combo in choices.items():
            if combo.SelectedIndex < 0:
                forms.alert(tr(u"Выберите конфигурацию {}.", u"Choose a {} setup.").format(fmt),
                            title=title)
                return
            setups[fmt] = unicode(combo.SelectedItem) if combo.SelectedIndex > 0 else u""
        values = dict(folder=folder, formats=defaults.selected() if defaults else selected_formats,
                      setups=setups, open_folder=bool(open_folder.IsChecked))
        if _STORE.update({document_key(doc.Title, doc.PathName): values}):
            win.DialogResult = True

    buttons = StackPanel()
    cancel = Button()
    cancel.Content = tr(u"Отмена")
    buttons.Children.Add(cancel)
    ok = Button()
    ok.Content = (tr(u"Сохранить и экспортировать", u"Save and export") if first_run
                  else tr(u"Сохранить"))
    ok.IsDefault = True
    ok.Click += save
    buttons.Children.Add(ok)
    ui_theme.settings_window(win, title, body, buttons, tr(
        u"Настройки сохраняются для текущей модели. Изменить их можно через Shift+клик.",
        u"Settings are saved for this model. Shift+click to edit them."))
    return ui_theme.apply(win)


def configure(doc, db, forms, title, first_run=False, selected_formats=None):
    win = _settings_window(doc, db, forms, title, first_run, load(doc, db) or {},
                           selected_formats=selected_formats)
    if win.ShowDialog():
        return load(doc, db)
    return None
