# -*- coding: utf-8 -*-
"""
Таблица «что маркировать и какой маркой» для режима «Поставить марки»
кнопки «Марки оборудования» (Tools.panel/TagEquipment).

Сначала выбираются типоразмеры без марки на виде, затем для каждого
задаётся марка подходящей категории. Прежний выбор по семейству служит
начальным значением, пока нет настройки для конкретного типа.

Показ — своё окно WPF (а не forms.SelectFromList): нужна таблица с выбором
значения в каждой строке (тот же приём, что skud_door_rooms_form.py).
"""

from lowlife import ui_theme
try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


import clr
from lowlife.i18n import N_, tr
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')

from System.Windows import (
    Window, WindowStartupLocation, Thickness, FontWeights, HorizontalAlignment,
    VerticalAlignment, TextWrapping, GridLength, GridUnitType
)
from System.Windows.Controls import (
    StackPanel, TextBlock, Button, ComboBox, Orientation, DockPanel, Dock,
    ScrollViewer, ScrollBarVisibility, Grid, ColumnDefinition
)
from System.Windows.Media import Brushes

from lowlife import settings_core, equipment_tags
from lowlife.equipment_tags_core import group_by_type

SKIP = N_(u"— не маркировать —")

_STORE = settings_core.JsonStore("LowLifeEquipmentTags_types.json", u"марок оборудования")

_COLUMNS = [(N_(u"Категория"), 190), (N_(u"Семейство"), None), (N_(u"Типоразмер"), None), (N_(u"Без марки"), 80),
            (N_(u"Марка"), 300)]


class TagGroup(object):
    """Пункт списка типов и строка таблицы назначения марок."""

    def __init__(self, key, element, count):
        self.key = key
        self.category, self.family = equipment_tags.family_group(element)
        self.type_name = equipment_tags._safe_name(element.Symbol)
        self.count = count
        self.name = u"{} | {} | {} ({})".format(
            self.category, self.family, self.type_name, count)
        self.options = []
        self.default = None


def load_saved():
    data = _STORE.read()
    return tuple(data[k] if isinstance(data.get(k), dict) else {}
                 for k in ("by_type", "by_family"))


def save_choice(groups, chosen):
    """Сохраняем только строки, показанные на втором шаге."""
    data, _families = load_saved()
    for g in groups:
        type_id = chosen.get(g.key)
        label = u""
        for name, tid in g.options:
            if type_id is not None and tid == type_id:
                label = name
        data[g.key] = label
    _STORE.update({"by_type": data})


def choose_tag_entries(doc, view, elements):
    from lowlife.dialogs import Forms
    forms = Forms()
    from lowlife import select_list
    tagged = equipment_tags.tags_by_element(doc, view)
    untagged = [el for el in elements if equipment_tags.equipment_key(el) not in tagged]
    skipped = len(elements) - len(untagged)
    if not untagged:
        return []  # Новых нет: уже стоящие марки всё равно участвуют в раскладке.

    by_group = group_by_type(untagged)
    groups = [TagGroup(key, els[0], len(els)) for key, els in by_group.items()]
    selected = select_list.SelectFromList.show(
        sorted(groups, key=lambda group: group.name),
        title=tr(u"Шаг 1 из 2. Выберите типоразмеры оборудования",
                 u"Step 1 of 2. Select equipment types"),
        button_name=tr(u"Далее", u"Next"), multiselect=True, name_attr="name", width=900)
    if not selected:
        forms.alert(tr(u"Отменено."), exitscript=True)

    saved, families = load_saved()
    options_by_cat = {}
    for group in selected:
        cat = by_group[group.key][0].Category
        cat_key = equipment_tags.id_int(cat.Id)
        if cat_key not in options_by_cat:
            types = equipment_tags.tag_types_for_category(doc, cat)
            default_id = equipment_tags.default_tag_type_id(doc, cat)
            types.sort(key=lambda s: default_id is None or s.Id != default_id)
            options_by_cat[cat_key] = [(equipment_tags.tag_type_label(s), s.Id) for s in types]
        group.options = options_by_cat[cat_key]
        fallback = group.options[0][0] if group.options else None
        group.default = saved.get(group.key, families.get(group.family, fallback)) or None

    chosen = show_groups(selected, skipped)
    if chosen is None:
        forms.alert(tr(u"Отменено."), exitscript=True)
    save_choice(selected, chosen)
    if not chosen:
        forms.alert(tr(u"Ничего не выбрано для маркировки."), exitscript=True)

    entries = []
    for key, type_id in chosen.items():
        for el in by_group[key]:
            entries.append((el, None, type_id))
    return entries


def _make_grid():
    grid = Grid()
    for _title, width in _COLUMNS:
        column = ColumnDefinition()
        column.Width = GridLength(1, GridUnitType.Star) if width is None else GridLength(width)
        grid.ColumnDefinitions.Add(column)
    return grid


def _place(grid, element, column):
    Grid.SetColumn(element, column)
    element.Margin = Thickness(2, 2, 6, 2)
    element.VerticalAlignment = VerticalAlignment.Center
    grid.Children.Add(element)


def _button(text, bold=False):
    btn = Button()
    btn.Content = text
    btn.Padding = Thickness(10, 4, 10, 4)
    btn.Margin = Thickness(0, 0, 8, 0)
    if bold:
        btn.FontWeight = FontWeights.Bold
    return btn


def show_groups(groups, skipped_tagged=0):
    """
    Окно выбора. Возвращает None (отмена) или {key: ElementId типа марки}
    только для строк, где марка выбрана.
    """
    result = {"value": None}

    win = Window()
    win.Title = tr(u"Шаг 2 из 2. Назначьте марки", u"Step 2 of 2. Assign tags")
    win.Width = 1150
    win.Height = 560
    win.WindowStartupLocation = WindowStartupLocation.CenterScreen

    outer = DockPanel()
    outer.LastChildFill = True

    header = StackPanel()
    header.Margin = Thickness(16, 12, 16, 6)
    DockPanel.SetDock(header, Dock.Top)

    title = TextBlock()
    title.Text = tr(u"Выбранное оборудование без марки на этом виде")
    title.FontSize = 16
    title.FontWeight = FontWeights.Bold
    header.Children.Add(title)

    hint = TextBlock()
    hint.Text = tr(
        u"Для каждого типоразмера выберите марку или «не маркировать». "
        u"Выбор запоминается. Новые и существующие марки раскладываются вместе. "
        u"Закреплённые марки остаются на месте.",
        u"Choose a tag for each equipment type or skip it. Choices are remembered. "
        u"New and existing tags are arranged together. Pinned tags stay in place.")
    if skipped_tagged:
        hint.Text += tr(u" Уже с маркой на этом виде (без создания дублей): {}.").format(skipped_tagged)
    hint.FontSize = 11
    hint.Foreground = Brushes.Gray
    hint.TextWrapping = TextWrapping.Wrap
    hint.Margin = Thickness(0, 2, 0, 8)
    header.Children.Add(hint)

    tools = StackPanel()
    tools.Orientation = Orientation.Horizontal
    tools.Margin = Thickness(0, 0, 0, 8)
    none_btn = _button(tr(u"Всем — не маркировать"))
    reset_btn = _button(tr(u"Всем — как в прошлый раз"))
    tools.Children.Add(none_btn)
    tools.Children.Add(reset_btn)
    header.Children.Add(tools)

    head = _make_grid()
    for index, (column_title, _width) in enumerate(_COLUMNS):
        cell = TextBlock()
        cell.Text = tr(column_title)
        cell.FontWeight = FontWeights.Bold
        _place(head, cell, index)
    header.Children.Add(head)

    body = StackPanel()
    body.Margin = Thickness(16, 0, 16, 8)

    rows = []  # (group, combo, names)

    def default_index(group, names):
        return names.index(group.default) if group.default in names else 0

    for group in groups:
        row = _make_grid()
        for index, text in enumerate([group.category, group.family, group.type_name, unicode(group.count)]):
            cell = TextBlock()
            cell.Text = text or u""
            cell.TextWrapping = TextWrapping.Wrap
            _place(row, cell, index)

        names = [SKIP] + [name for name, _tid in group.options]
        combo = ComboBox()
        for name in names:
            combo.Items.Add(tr(name) if name == SKIP else name)
        combo.SelectedIndex = default_index(group, names)
        if not group.options:
            combo.IsEnabled = False
            combo.ToolTip = tr(u"Для этой категории не загружено ни одной марки")
        _place(row, combo, 4)
        body.Children.Add(row)
        rows.append((group, combo, names))

    def on_none(sender, args):
        for _g, combo, _n in rows:
            combo.SelectedIndex = 0

    def on_reset(sender, args):
        for group, combo, names in rows:
            combo.SelectedIndex = default_index(group, names)

    none_btn.Click += on_none
    reset_btn.Click += on_reset

    buttons = StackPanel()
    buttons.Orientation = Orientation.Horizontal
    buttons.HorizontalAlignment = HorizontalAlignment.Right
    buttons.Margin = Thickness(16, 8, 8, 12)
    DockPanel.SetDock(buttons, Dock.Bottom)

    cancel_btn = _button(tr(u"Отмена"))
    ok_btn = _button(tr(u"Поставить марки"), bold=True)

    def on_ok(sender, args):
        chosen = {}
        for group, combo, _names in rows:
            index = combo.SelectedIndex
            if index > 0 and combo.IsEnabled:
                chosen[group.key] = group.options[index - 1][1]
        result["value"] = chosen
        win.Close()

    def on_cancel(sender, args):
        win.Close()

    ok_btn.Click += on_ok
    cancel_btn.Click += on_cancel
    buttons.Children.Add(cancel_btn)
    buttons.Children.Add(ok_btn)

    scroll = ScrollViewer()
    scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
    scroll.Content = body

    outer.Children.Add(header)
    outer.Children.Add(buttons)
    outer.Children.Add(scroll)

    win.Content = outer
    ui_theme.apply(win).ShowDialog()

    return result["value"]
