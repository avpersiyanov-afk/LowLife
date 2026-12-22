# -*- coding: utf-8 -*-
"""Modal UGO catalog editor; writes are performed after closing the dialog."""
try:
    unicode
except NameError:
    unicode = str

import copy
import uuid
import math
import clr
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')
from System.Collections.Generic import List
from System.Windows import Window, Thickness, WindowStartupLocation, TextWrapping
from System.Windows.Controls import (DockPanel, Dock, StackPanel, Orientation,
    TextBlock, TextBox, Button, ComboBox, CheckBox, DataGrid, DataGridTextColumn,
    DataGridLength, DataGridLengthUnitType, DataGridSelectionMode)
from System.Windows.Data import Binding, BindingMode, UpdateSourceTrigger
from Autodesk.Revit.DB import FilteredElementCollector, TextNoteType, Transaction, TransactionStatus
from lowlife import select_list, ui_theme
from lowlife.dialogs import Forms
forms = Forms()
from lowlife.i18n import tr
from lowlife.settings_core import JsonStore
from lowlife.scs_settings import _safe_element_name
from lowlife import text_search, ugo_core as core, ugo_revit as api


PROFILE = JsonStore('LowLifeUGO_settings.json', share=False)


def _pick_unused(rows, source_name):
    free = core.free_targets(rows)
    if not free:
        forms.alert(tr(u'Нет свободных типов.', u'No unused types.'))
        return None
    options = {r['name']: uid for uid, r in free.items()}
    if len(options) != len(free):
        # A displayed family/type name need not identify a single symbol.
        options = {u'{} [{}]'.format(r['name'], uid): uid for uid, r in free.items()}
    name = select_list.show_dropdown(
        sorted(options), title=tr(u'Заменить на свободный тип', u'Replace with an unused type'),
        prompt=tr(u'Исходный тип — {}. Найти замену', u'Source — {}. Find replacement').format(source_name))
    return options.get(name)


def _review_matches(rows):
    """Review the entire catalog before applying list and search filters."""
    pending = [r for r in rows if 'proposal' in r]
    if not pending:
        return True
    by_uid = {r['uid']: r for r in rows}
    confirm = tr(u'Подтвердить', u'Confirm')
    replace = tr(u'Заменить…', u'Replace…')
    reject = tr(u'Отклонить и оставить исходный тип недоступным',
                u'Reject and keep the source unavailable')
    cancel = tr(u'Отменить открытие списков', u'Cancel opening lists')
    for index, source in enumerate(pending, 1):
        proposal = source['proposal']
        target = by_uid[proposal['uid']]
        reason = (tr(u'Похожие имена семейств', u'Similar family names')
                  if proposal['reason'] == 'family' else
                  tr(u'Совпадает развёрнутое имя типа', u'Same descriptive type name'))
        title = tr(u'Проверка УГО — {} из {}', u'UGO review — {} of {}').format(index, len(pending))
        message = tr(u'Исходный тип\n{}\n\nПредложенный тип\n{}',
                     u'Source type\n{}\n\nSuggested type\n{}').format(source['name'], target['name'])
        details = tr(u'{}\n\nПеренести подпись «{}»\nСистемы — {}\nСписки — {}',
                     u'{}\n\nTransfer label “{}”\nSystems — {}\nLists — {}').format(
                         reason, source['label'], source['systems'] or u'—', source['groups'] or u'—')
        if target['label'] != target['name'] or target['systems'] or target['groups']:
            details += tr(u'\n\nПри подтверждении заменятся данные предложенного типа'
                          u'\nПодпись «{}»\nСистемы — {}\nСписки — {}',
                          u'\n\nConfirming will replace the suggested type’s data'
                          u'\nLabel “{}”\nSystems — {}\nLists — {}').format(
                              target['label'], target['systems'] or u'—', target['groups'] or u'—')
        while True:
            choice = forms.alert(message, title=title, sub_msg=details,
                                 options=[confirm, replace, reject, cancel])
            if choice == replace:
                uid = _pick_unused(rows, source['name'])
                if uid is None:
                    continue
                core.resolve_proposal(rows, source, 'replace', uid)
            elif choice == confirm:
                core.resolve_proposal(rows, source, 'confirm')
            elif choice == reject:
                core.resolve_proposal(rows, source, 'reject')
            else:
                return False
            break
    return True


class Row(object):
    def __init__(self, data):
        self.uid = data['uid']
        self.name = data['name']
        self.label = data['label']
        self.systems = data['systems']
        self.groups = data['groups']
        self.point = data['point']
        self.matched = data.get('matched')
        self.available = data['available'] and self.point
        self.status = tr(u'Доступен', u'Available')
        if not data['available']:
            self.status = (tr(u'Неоднозначно', u'Ambiguous') if data.get('ambiguous')
                           else tr(u'Нет в модели', u'Missing'))
        elif not self.point:
            self.status = tr(u'Не точечный', u'Not point-based')
        elif data.get('reviewed'):
            self.status = tr(u'Подтверждено', u'Confirmed')
        elif self.matched:
            self.status = tr(u'По имени', u'By name')

    def data(self):
        return dict(uid=self.uid, name=self.name, label=self.label,
                    systems=self.systems or u'', groups=self.groups or u'')


def show(doc, original):
    data = copy.deepcopy(original)
    catalog = api.catalog(doc, data)
    if not _review_matches(catalog):
        return None
    core.require_reviewed(catalog)
    rows = [Row(r) for r in catalog]
    window = Window()
    window.Title = tr(u'Списки УГО', u'UGO lists')
    window.Width, window.Height = 1150, 760
    window.MinWidth, window.MinHeight = 900, 620
    window.WindowStartupLocation = WindowStartupLocation.CenterScreen
    root = DockPanel()
    root.Margin = Thickness(12)
    window.Content = root
    result = []

    def panel(dock=Dock.Top):
        p = StackPanel()
        p.Orientation = Orientation.Horizontal
        p.Margin = Thickness(0, 4, 0, 4)
        DockPanel.SetDock(p, dock)
        root.Children.Add(p)
        return p

    def label(parent, ru, en):
        value = TextBlock()
        value.Text = tr(ru, en)
        value.Margin = Thickness(4, 5, 8, 0)
        parent.Children.Add(value)
        return value

    def button(parent, ru, en, callback):
        value = Button()
        value.Content = tr(ru, en)
        value.Margin = Thickness(4, 0, 4, 0)
        value.Padding = Thickness(10, 5, 10, 5)
        value.Click += callback
        parent.Children.Add(value)
        return value

    def box(parent, value, width):
        control = TextBox()
        control.Text = unicode(value)
        control.Width = width
        parent.Children.Add(control)
        return control

    hint = TextBlock()
    hint.Text = tr(u'Системы и списки в строках — через запятую. Список включает явно назначенные узлы и узлы его систем. Подпись можно изменить.',
                   u'Separate systems and lists with commas. A list includes explicitly assigned items and items matching its systems. Labels are editable.')
    hint.TextWrapping = TextWrapping.Wrap
    DockPanel.SetDock(hint, Dock.Top)
    root.Children.Add(hint)
    group_bar = panel()
    label(group_bar, u'Список:', u'List:')
    groups = ComboBox()
    groups.Width = 235
    group_bar.Children.Add(groups)
    system_bar = panel()
    label(system_bar, u'Системы выбранного списка:', u'Systems in selected list:')
    group_systems = box(system_bar, '', 420)
    template_bar = panel()
    label(template_bar, u'Пустая легенда-образец:', u'Empty source legend:')
    templates = ComboBox()
    templates.Width = 275
    template_bar.Children.Add(templates)
    template_views = api.legends(doc)
    templates.Items.Add(tr(u'Авто — без оформления', u'Automatic — blank copy'))
    for view in template_views:
        templates.Items.Add(view.Name)
    templates.SelectedIndex = next((i for i, v in enumerate(template_views)
                                    if v.UniqueId == data.get('template_uid')), -1) + 1
    label(template_bar, u'Тип текста:', u'Text type:')
    texts = ComboBox()
    texts.Width = 260
    template_bar.Children.Add(texts)
    text_types = sorted(list(FilteredElementCollector(doc).OfClass(TextNoteType)),
                        key=lambda t: _safe_element_name(t) or '')
    for t in text_types:
        texts.Items.Add(_safe_element_name(t))
    texts.SelectedIndex = next((i for i, t in enumerate(text_types)
                               if t.UniqueId == data.get('text_uid')), next(
                                   (i for i, t in enumerate(text_types)
                                    if _safe_element_name(t) == data.get('text_name')),
                                   0 if text_types else -1))
    layout_bar = panel()
    label(layout_bar, u'Масштаб 1:', u'Scale 1:')
    scale = box(layout_bar, data.get('scale', 1), 55)
    label(layout_bar, u'Мин. шаг, мм:', u'Min. row, mm:')
    row_mm = box(layout_bar, data.get('row_mm', 12), 55)
    label(layout_bar, u'Отступ текста, мм:', u'Text gap, mm:')
    gap_mm = box(layout_bar, data.get('gap_mm', 8), 55)
    label(layout_bar, u'Ширина текста, мм:', u'Text width, mm:')
    width_mm = box(layout_bar, data.get('width_mm', 90), 55)
    search_bar = panel()
    label(search_bar, u'Поиск:', u'Search:')
    search = box(search_bar, '', 330)
    only_group = CheckBox()
    only_group.Content = tr(u'Только выбранный список', u'Selected list only')
    only_group.Margin = Thickness(12, 4, 0, 0)
    search_bar.Children.Add(only_group)
    only_group.IsChecked = bool(data['groups'])
    count = TextBlock()
    count.Margin = Thickness(12, 4, 0, 0)
    search_bar.Children.Add(count)
    bottom = panel(Dock.Bottom)
    remember = CheckBox()
    remember.Content = tr(u'Обновить шаблон для новых проектов', u'Update preset for new projects')
    remember.Margin = Thickness(10, 5, 0, 0)
    bottom.Children.Add(remember)
    bulk = panel(Dock.Bottom)
    grid = DataGrid()
    grid.AutoGenerateColumns = False
    grid.CanUserAddRows = grid.CanUserDeleteRows = False
    grid.SelectionMode = DataGridSelectionMode.Extended
    for key, ru, en, weight in [('name', u'Семейство : тип', u'Family : type', 2),
                                ('label', u'Подпись', u'Label', 2),
                                ('systems', u'Системы', u'Systems', 1),
                                ('groups', u'Списки', u'Lists', 1),
                                ('status', u'Состояние', u'Status', 0.6)]:
        col = DataGridTextColumn()
        col.Header = tr(ru, en)
        binding = Binding(key)
        binding.Mode = BindingMode.TwoWay
        binding.UpdateSourceTrigger = UpdateSourceTrigger.PropertyChanged
        col.Binding = binding
        col.IsReadOnly = key in ('name', 'status')
        col.Width = DataGridLength(weight, DataGridLengthUnitType.Star)
        grid.Columns.Add(col)
    root.Children.Add(grid)
    current = [None]

    def commit():
        ui_theme.commit_grid(grid)

    def refresh(*args):
        values = List[object]()
        keep_group()
        for row in rows:
            if only_group.IsChecked and (current[0] is None or
                    not core.selected_rows([row.data()], current[0])):
                continue
            if text_search.matches(u' '.join([row.name, row.label or '', row.systems or '', row.groups or '']), search.Text):
                values.Add(row)
        grid.ItemsSource = values
        count.Text = tr(u'Показано {} · недоступно {}', u'Shown {} · unavailable {}').format(
            values.Count, sum(1 for r in values if not r.available))

    def keep_group():
        if current[0] is not None:
            current[0]['systems'] = group_systems.Text.strip()

    def switch_group(*args):
        keep_group()
        index = groups.SelectedIndex
        current[0] = data['groups'][index] if index >= 0 else None
        group_systems.Text = current[0].get('systems', '') if current[0] else ''
        refresh()

    def refresh_groups(index=0):
        keep_group()
        current[0] = None
        groups.Items.Clear()
        for g in data['groups']:
            groups.Items.Add(g['name'])
        groups.SelectedIndex = min(index, len(data['groups']) - 1)

    def edit_group(rename=False):
        commit()
        old = current[0]
        if rename and old is None:
            return
        name = select_list.show_dropdown(None, default=old['name'] if rename else '',
                                    prompt=tr(u'Имя списка (без запятых и точек с запятой)', u'List name (no commas or semicolons)'),
                                    title=window.Title)
        if name is None:
            return
        name = name.strip()
        if not name or any(c in name for c in ',;\r\n') or any(g['name'] == name and (not rename or g is not old) for g in data['groups']):
            forms.alert(tr(u'Введите уникальное непустое имя без разделителей.', u'Enter a unique nonempty name without separators.'))
            return
        if rename:
            core.rename_group(list(data['rows'].values()), old['name'], name)
            for row in rows:
                value = row.data()
                core.rename_group([value], old['name'], name)
                row.groups = value['groups']
            old['name'] = name
            index = data['groups'].index(old)
        else:
            data['groups'].append(dict(id=unicode(uuid.uuid4()), name=name, systems='', items=[]))
            index = len(data['groups']) - 1
            only_group.IsChecked = False
        refresh_groups(index)
        refresh()

    def delete_group(*args):
        commit()
        group = current[0]
        if group is None:
            return
        if not forms.alert(tr(u'Удалить список? Созданная легенда останется в проекте.',
                              u'Delete the list? Its legend will remain in the project.'), yes=True, no=True):
            return
        for row in rows:
            row.groups = u', '.join(n for n in core.tokens(row.groups) if n != group['name'])
        for row in data['rows'].values():
            row['groups'] = u', '.join(n for n in core.tokens(row.get('groups')) if n != group['name'])
        keep_group()
        current[0] = None
        data['groups'].remove(group)
        refresh_groups()
        refresh()

    button(group_bar, u'Новый', u'New', lambda s, e: edit_group())
    button(group_bar, u'Переименовать', u'Rename', lambda s, e: edit_group(True))
    button(group_bar, u'Удалить', u'Delete', delete_group)

    def assign(*args):
        commit()
        if current[0]:
            for row in list(grid.SelectedItems):
                row.groups = u', '.join(core.tokens(row.groups + u', ' + current[0]['name']))
            refresh()

    def reset_labels(*args):
        commit()
        for row in list(grid.SelectedItems):
            row.label = row.name
        refresh()

    def replace_missing(*args):
        commit()
        selected = list(grid.SelectedItems)
        if len(selected) != 1 or selected[0].available:
            forms.alert(tr(u'Выберите одну строку с недоступным типом.', u'Select one unavailable type.'))
            return
        old = selected[0]
        options = [dict(r.data(), point=r.point, available=r.available, matched=r.matched)
                   for r in rows]
        uid = _pick_unused(options, old.name)
        if uid is not None:
            target = next(r for r in rows if r.uid == uid)
            target.matched = old.name
            target.status = tr(u'Подтверждено', u'Confirmed')
            target.groups, target.systems, target.label = old.groups, old.systems, old.label
            rows.remove(old)
            refresh()

    button(bulk, u'Заменить недоступный тип', u'Replace unavailable type', replace_missing)
    button(bulk, u'Выделенные → в список', u'Add selected to list', assign)
    button(bulk, u'Подпись из имени', u'Label from name', reset_labels)

    def finish(build=False):
        try:
            commit()
            keep_group()
            values = [r.data() for r in rows]
            core.validate(values, data['groups'])
            for field, control in [('row_mm', row_mm), ('gap_mm', gap_mm), ('width_mm', width_mm)]:
                value = float(control.Text.replace(',', '.'))
                if math.isnan(value) or math.isinf(value) or not 0 < value <= 1000:
                    raise ValueError(tr(u'Размеры должны быть больше 0 и не больше 1000 мм.', u'Dimensions must be above 0 and up to 1000 mm.'))
                data[field] = value
            data['scale'] = int(scale.Text)
            if not 1 <= data['scale'] <= 1000:
                raise ValueError(tr(u'Масштаб должен быть от 1 до 1000.', u'Scale must be between 1 and 1000.'))
            data['template_uid'] = template_views[templates.SelectedIndex - 1].UniqueId if templates.SelectedIndex > 0 else ''
            data['text_uid'] = text_types[texts.SelectedIndex].UniqueId if texts.SelectedIndex >= 0 else ''
            data['text_name'] = texts.SelectedItem or u''
            data['rows'] = {r['uid']: r for r in values}
            group = current[0] if build else None
            data['selected_group_id'] = current[0]['id'] if current[0] else ''
            if build and group is None:
                raise ValueError(tr(u'Выберите список.', u'Select a list.'))
            chosen = core.selected_rows(values, group) if group else []
            available = set(row.uid for row in rows if row.available)
            ready = [r for r in chosen if r['uid'] in available]
            if build and not ready:
                raise ValueError(tr(u'В списке нет доступных типов.', u'No available types in this list.'))
            if len(ready) < len(chosen) and not forms.alert(
                    tr(u'Построить {} из {}? Остальные типы останутся в списке.',
                       u'Build {} of {}? The other types will remain in the list.').format(
                           len(ready), len(chosen)), yes=True, no=True):
                return
            profile = (core.make_profile(values, data['groups'], data['text_name'])
                       if remember.IsChecked else None)
            result.append((data, group, ready, profile))
            window.Close()
        except Exception as error:
            forms.alert(unicode(error), title=window.Title)

    button(bottom, u'Сохранить списки', u'Save lists', lambda s, e: finish())
    button(bottom, u'Создать / обновить легенду', u'Create / update legend', lambda s, e: finish(True))
    button(bottom, u'Отмена', u'Cancel', lambda s, e: window.Close())
    groups.SelectionChanged += switch_group
    search.TextChanged += refresh
    only_group.Checked += refresh
    only_group.Unchecked += refresh
    group_systems.TextChanged += refresh
    available = [r.data() for r in rows if r.available]
    first = next((i for i, g in enumerate(data['groups']) if core.selected_rows(available, g)), 0)
    refresh_groups(next((i for i, g in enumerate(data['groups'])
                         if g['id'] == data.get('selected_group_id')), first))
    refresh()
    ui_theme.apply(window).ShowDialog()
    return result[0] if result else None


def run(uidoc):
    doc = uidoc.Document
    try:
        pending = api.load(doc)
    except Exception as error:
        forms.alert(unicode(error), title=tr(u'Списки УГО', u'UGO lists'))
        return
    if not pending['rows'] and not pending['groups']:
        try:
            core.seed_profile(pending, PROFILE.read(strict=True, missing={}))
        except Exception as error:
            forms.alert(tr(u'Не удалось прочитать шаблон УГО. Открыт пустой список.\n{}',
                           u'Could not read the UGO preset. Opening an empty list.\n{}').format(error))
    while True:
        try:
            choice = show(doc, pending)
        except Exception as error:
            forms.alert(unicode(error), title=tr(u'Списки УГО', u'UGO lists'))
            return
        if choice is None:
            return
        data, group, rows, profile = choice
        # build mutates UID mappings; do not retain a rolled-back run's mappings.
        pending = copy.deepcopy(data)
        view = None
        try:
            with Transaction(doc, tr(u'Списки УГО', u'UGO lists')) as tx:
                tx.Start()
                if group is not None:
                    view = api.build(doc, data, group, rows)
                api.save(doc, data)
                if tx.Commit() != TransactionStatus.Committed:
                    raise ValueError(tr(u'Списки УГО не сохранены.', u'UGO lists were not saved.'))
        except Exception as error:
            forms.alert(unicode(error), title=tr(u'Списки УГО', u'UGO lists'))
            continue
        if profile is not None and not PROFILE.write(profile, notify=False):
            forms.alert(tr(u'В модели сохранено. Шаблон не обновлён.',
                           u'Saved in the model. The preset was not updated.'))
            return
        if view is not None:
            try:
                uidoc.ActiveView = view
            except Exception as error:
                forms.alert(tr(u'Легенда сохранена, но открыть её не удалось: {}',
                               u'The legend was saved but could not be opened: {}').format(error))
        forms.alert(tr(u'Сохранено.', u'Saved.'))
        return
