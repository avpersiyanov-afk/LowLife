# -*- coding: utf-8 -*-
"""User-wide DWG/PDF choices and the Shift+click editor."""
try:
    unicode
except NameError:
    unicode = str
try:
    basestring
except NameError:
    basestring = str

import os

from lowlife.good_export_dwg import DWG_SETUP_NAME, dwg_options
from lowlife.i18n import tr
from lowlife.link_datums_core import natural_key
from lowlife.settings_core import JsonStore


_STORE = JsonStore("LowLifeViewExport_settings.json")


def kit_parameter(config):
    """Use the existing documentation setting until export has its own value."""
    name = config.get("sheet_kit_param")
    if name is None:
        from lowlife.documentation_check_settings import SETTINGS
        name = SETTINGS.store.read().get("sheet_kit_param", u"")
    return (name or u"").strip()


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


def _validated(saved, db):
    if not isinstance(saved, dict) or not isinstance(saved.get("formats"), list):
        return None
    folder = saved.get("folder")
    formats = [fmt for fmt in _formats(db) if fmt in saved["formats"]]
    if not formats or not isinstance(folder, basestring) or not os.path.isabs(folder):
        return None
    setups = saved.get("setups", {})
    if not isinstance(setups, dict):
        return None
    # Ignore obsolete DWG names even when old per-model preferences disagree.
    setups = dict(setups)
    setups.pop("DWG", None)
    for value in setups.values():
        if isinstance(value, basestring):
            continue
        if not isinstance(value, list) or not value or not all(
                isinstance(name, basestring) and name for name in value):
            return None
    values = dict(folder=folder, formats=formats, setups=setups,
                  open_folder=saved.get("open_folder", True))
    kit = saved.get("sheet_kit_param")
    if isinstance(kit, basestring):
        values["sheet_kit_param"] = kit.strip()
    return values


def load(db):
    saved = _STORE.read()
    if isinstance(saved.get("formats"), list):
        return _validated(saved, db)

    # Older files were keyed by document. Leave them intact until the user saves.
    profiles = [_validated(value, db) for value in saved.values()]
    profiles = [profile for profile in profiles if profile]
    if not profiles:
        return None
    shared = profiles[0]
    for key in ("folder", "formats", "open_folder"):
        if any(profile[key] != shared[key] for profile in profiles[1:]):
            return None
    if hasattr(db, "PDFExportOptions"):
        names = [profile["setups"].get("PDF", u"") for profile in profiles]
        if not all(isinstance(name, basestring) for name in names):
            return None
        names = set(names)
        if len(names) > 1:
            if not all(names):
                return None
            shared["setups"]["PDF"] = sorted(names, key=natural_key)
    return shared


def _setup_name(saved, available):
    """Only use an old setup name when the current model has exactly one match."""
    if not saved:
        return u""
    candidates = saved if isinstance(saved, list) else [saved]
    matches = [name for name in candidates if name in available]
    return matches[0] if len(matches) == 1 else None


def _pdf_setups(doc, db):
    return {unicode(item.Name): item for item in
            db.FilteredElementCollector(doc).OfClass(db.ExportPDFSettings)}


def export_options(doc, db, fmt, name):
    if fmt == "DWG":
        return dwg_options(db)
    if not name:
        return db.PDFExportOptions()
    available = _pdf_setups(doc, db)
    match = _setup_name(name, available)
    if match is None:
        labels = u", ".join(name) if isinstance(name, list) else name
        raise ValueError(tr(u"Выберите конфигурацию {}. Нет однозначного совпадения для «{}».",
                            u"Choose a {} setup. No unique match for “{}”.").format(fmt, labels))
    return available[match].GetOptions()


def _settings_window(doc, db, forms, title, first_run, saved, selected_formats=None):
    from System.Windows import Window, SizeToContent, WindowStartupLocation, Thickness
    from System.Windows.Controls import (Button, CheckBox, ComboBox, Dock, DockPanel,
                                         StackPanel, TextBox)
    from lowlife import param_autocomplete, ui_theme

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
        u"ГГММДД → комплект → DWG и PDF",
        u"YYMMDD → set → DWG and PDF"))
    kit_box = TextBox()
    kit_box.Text = kit_parameter(saved)
    ui_theme.settings_field(body, tr(u"Параметр комплекта", u"Set parameter"), kit_box, tr(
        u"Если у листа или вида нет значения, файл попадёт в папку «Без комплекта».",
        u"Sheets and views without a value go into the “No set” folder."))
    param_autocomplete.attach_by_keys({"sheet_kit_param": kit_box}, param_autocomplete.NameSource(doc))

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
    combo = None
    if hasattr(db, "PDFExportOptions"):
        names = sorted(_pdf_setups(doc, db), key=natural_key)
        combo = ComboBox()
        combo.Items.Add(tr(u"Стандартные настройки Revit", u"Revit defaults"))
        for name in names:
            combo.Items.Add(name)
        previous = saved.get("setups", {}).get("PDF")
        current = _setup_name(previous, names)
        if current is None:
            combo.SelectedIndex = -1
        else:
            combo.SelectedIndex = names.index(current) + 1 if current else 0
        label = tr(u"Конфигурация {}", u"{} setup").format("PDF")
        hint = None
        if current is None:
            hint = tr(u"Выберите конфигурацию. В этой модели нет однозначного совпадения.",
                      u"Choose a setup. There is no unique match in this model.")
        elif isinstance(previous, list):
            hint = tr(u"Сохранённые варианты имён: {}", u"Saved setup names: {}").format(
                u", ".join(previous))
        ui_theme.settings_field(body, label, combo, hint)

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
        if combo is not None:
            if combo.SelectedIndex < 0:
                forms.alert(tr(u"Выберите конфигурацию {}.", u"Choose a {} setup.").format("PDF"),
                            title=title)
                return
            chosen = unicode(combo.SelectedItem) if combo.SelectedIndex > 0 else u""
            setups["PDF"] = previous if isinstance(previous, list) and chosen == current else chosen
        values = dict(folder=folder, formats=defaults.selected() if defaults else selected_formats,
                      setups=setups, open_folder=bool(open_folder.IsChecked),
                      sheet_kit_param=unicode(kit_box.Text).strip())
        if _STORE.write(values):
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
        u"Настройки общие для всех моделей. Для DWG всегда используется встроенная конфигурация «{}».",
        u"Settings apply to all models. DWG always uses the built-in “{}” setup.").format(DWG_SETUP_NAME))
    return ui_theme.apply(win)


def configure(doc, db, forms, title, first_run=False, selected_formats=None):
    win = _settings_window(doc, db, forms, title, first_run, load(db) or {},
                           selected_formats=selected_formats)
    if win.ShowDialog():
        return load(db)
    return None
