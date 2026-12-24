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


def _settings_window(doc, db, forms, title, first_run, saved):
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
        u"В этой папке появится папка с датой ГГММДД и подпапками выбранных форматов.",
        u"A YYMMDD folder will contain a subfolder for each selected format."))

    def pick(sender, args):
        folder = forms.pick_folder(title=folder_label, init_dir=path.Text.strip())
        if folder:
            path.Text = folder

    browse.Click += pick
    choices = {}
    for fmt in _formats(db):
        names = sorted(_setups(doc, db, fmt), key=natural_key)
        combo = ComboBox()
        combo.Items.Add(tr(u"Не экспортировать", u"Do not export"))
        combo.Items.Add(tr(u"Стандартные настройки Revit", u"Revit defaults"))
        for name in names:
            combo.Items.Add(name)
        current = saved.get("setups", {}).get(fmt)
        if fmt not in saved.get("formats", _formats(db)):
            combo.SelectedIndex = 0
        elif current and current not in names:
            combo.SelectedIndex = -1
        else:
            combo.SelectedIndex = names.index(current) + 2 if current else 1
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
            if combo.SelectedIndex > 0:
                setups[fmt] = unicode(combo.SelectedItem) if combo.SelectedIndex > 1 else u""
        if not setups:
            forms.alert(tr(u"Выберите хотя бы один формат.", u"Select at least one format."),
                        title=title)
            return
        values = dict(folder=folder, formats=[fmt for fmt in _formats(db) if fmt in setups],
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


def configure(doc, db, forms, title, first_run=False):
    win = _settings_window(doc, db, forms, title, first_run, load(doc, db) or {})
    if win.ShowDialog():
        return load(doc, db)
    return None
