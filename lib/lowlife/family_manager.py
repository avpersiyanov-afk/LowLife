# -*- coding: utf-8 -*-
'''Modal family manager. Keep selection on rows, independent of filters.'''
try:
    unicode
except NameError:
    unicode = str

import os
from lowlife import family_catalog as fc, family_library as library
from lowlife import ui_theme, xaml_i18n, text_search, select_list
from lowlife.i18n import tr
from Autodesk.Revit.DB import TransactionGroup, TransactionStatus
from System import AppDomain
from System.Windows import Visibility, Thickness, Window, TextWrapping
from System.Windows.Markup import XamlReader
from System.Windows.Controls import (TreeViewItem, CheckBox, TextBox, ScrollBarVisibility,
                                     DataGridTemplateColumn, Button, StackPanel, Orientation)
from System.Windows.Threading import DispatcherTimer
from System import TimeSpan

forms = fc.forms


class Manager(object):
    def __init__(self, doc, root, entries, cached):
        self.doc, self.entries = doc, entries
        self.win = XamlReader.Parse(xaml_i18n.load(os.path.join(
            os.path.dirname(__file__), 'family_manager.xaml')))
        for name in ('Refresh Folder PathLabel Tabs Clear Mark Filter Search Tree Table Run '
                     'Summary Overwrite Rename Star NameLabel Source Preview NoImage Pick '
                     'Compare ReadTypes Info Types Tiles Gallery Prev Next Cards PageNumber').split():
            setattr(self, name, self.win.FindName(name))
        self.result = None
        self.PathLabel.Text = root + (tr(u"   ·   кэш 10 мин", u"   \xb7   10 min cache") if cached else u"")
        self.PathLabel.ToolTip = self.PathLabel.Text
        self.favorites = set(library._preferences.read().get('favorites', []))
        families = [f for f, cat in fc._iter_loadable_families(doc)]
        self.present = fc.project_family_names(doc)
        names = set(n.lower() for n in self.present)
        self.model = []
        for mr in fc.build_matches(families, entries, root):
            row = fc._StatusRow(mr)
            row.Color = {fc.STATUS_STALE: '#F08C28', fc.STATUS_CURRENT: '#38A779',
                         fc.STATUS_REVIEW: '#D5A631', fc.STATUS_NO_STAMP: '#D5A631'}.get(mr.status, '#9299A1')
            row.entry = mr.entry
            row.Selected = mr.verified and mr.status == fc.STATUS_STALE
            if not mr.entry and len(mr.candidates) > 1:
                row.CatalogFile = tr(u"{} совпадения · выбрать…", u"{} matches \xb7 choose\u2026").format(len(mr.candidates))
            self.model.append(row)
        self.catalog = []
        from collections import Counter
        copies = Counter(e.name.lower() for e in entries)
        for e in entries:
            row = fc._LoadRow(e, e.name.lower() in names)
            row.Selected = False
            row.Color = "#9299A1" if row.InModel else "#359BE5"
            row.Status = tr(u"В проекте", u"In project") if row.InModel else tr(u"Новое", u"New")
            row.duplicate = copies[e.name.lower()] > 1
            if row.duplicate:
                row.Status += u"  \u00d7" + unicode(copies[e.name.lower()])
                row.Color = "#D5A631"
            row.FamilyName = e.name
            row.CatalogFile = e.rel
            row.Category = row.Folder
            row.names, row.chosen = [], None
            self.catalog.append(row)
        self.data = fc.List[object]()
        self.Table.ItemsSource = self.data
        fc._attach_datagrid_sorting(self.Table, self.data)
        self.busy = False
        self.Tabs.SelectionChanged += self.change_tab
        self.Search.TextChanged += self.filter_rows
        self.Tree.SelectedItemChanged += self.filter_rows
        self.Filter.SelectionChanged += self.filter_rows
        self.Table.SelectionChanged += self.details
        self.Table.MouseDoubleClick += self.double_click
        self.Table.PreviewMouseLeftButtonDown += self.toggle
        self.Mark.Click += self.mark
        self.Clear.Click += self.mark
        self.Pick.Click += self.pick
        self.Star.Click += self.favorite
        self.ReadTypes.Click += self.types
        self.Compare.Click += self.compare
        self.Run.Click += self.submit
        self.Tiles.Content = tr(u"Плитки", u"Tiles")
        self.page = 0
        self.Tiles.Click += self.gallery
        self.Prev.Click += self.gallery
        self.Next.Click += self.gallery
        self.Cards.SelectionChanged += self.focus_card
        self.Refresh.Click += self.restart
        self.Folder.Click += self.restart
        self.timer = DispatcherTimer()
        self.timer.Interval = TimeSpan.FromMilliseconds(500)
        self.timer.Tick += self.summary
        self.win.Loaded += lambda s, a: self.timer.Start()
        self.win.Closed += lambda s, a: self.timer.Stop()
        self.change_tab()
        ui_theme.apply(self.win)

    def change_tab(self, *_):
        self.busy = True
        self.project = self.Tabs.SelectedIndex in (1, 2)
        self.rows = self.model if self.project else self.catalog
        self.Table.Columns.Clear()
        check = fc._check_col(u"\u2713")
        check.Width = fc.DataGridLength(32)
        self.Table.Columns.Add(check)
        columns = [(tr(u"Семейство", u"Family"), "FamilyName", 220),
                   (tr(u"Статус", u"Status"), "Status", 148 if self.project else 110)]
        if self.project:
            columns.append((tr(u"В модели", u"Model date"), "ModelDate", 121))
        columns.extend([(tr(u"Файл", u"File date"), "CatalogDate", 121),
                        (tr(u"Источник", u"Source"), "CatalogFile" if self.project else "Folder", 116)])
        for label, key, width in columns:
            if key in ("FamilyName", "Status"):
                col = DataGridTemplateColumn()
                col.Header, col.SortMemberPath = label, key
                col.IsReadOnly = True
                col.CanUserSort = True
                col.CellTemplate = self.win.Resources["NameCell" if key == "FamilyName" else "StatusCell"]
                col.Width = fc._star(2) if key == "FamilyName" else fc.DataGridLength(width)
            else:
                col = fc._text_col(label, key, fc.DataGridLength(width))
            col.MinWidth = width
            self.Table.Columns.Add(col)
        self.Mark.Content = (tr(u"Отметить устаревшие", u"Select outdated") if self.project
                             else tr(u"Отметить новые", u"Select new"))
        self.Rename.Visibility = self.Pick.Visibility = self.Compare.Visibility = (
            Visibility.Visible if self.project else Visibility.Collapsed)
        self.ReadTypes.Visibility = Visibility.Collapsed if self.project else Visibility.Visible
        self.Filter.Items.Clear()
        self.Filter.Items.Add(tr(u"Все статусы", u"All statuses"))
        self.Filter.Items.Add(tr(u"Только отмеченные", u"Selected only"))
        for status in sorted(set(r.Status for r in self.rows)):
            self.Filter.Items.Add(status)
        self.Filter.SelectedIndex = 0
        self.Search.Clear()
        self.Tree.Items.Clear()
        top = TreeViewItem()
        top.Header = tr(u"Все категории", u"All categories") if self.project else tr(u"Все папки", u"All folders")
        self.Tree.Items.Add(top)
        nodes = {u"": top}
        for category in sorted(set(r.Category for r in self.rows)):
            path = u""
            for part in ([category] if self.project else category.split(os.sep)):
                parent = nodes[path]
                path = os.path.join(path, part)
                if path not in nodes:
                    node = TreeViewItem()
                    node.Tag, node.Header = path, part or u"\u2014"
                    parent.Items.Add(node)
                    nodes[path] = node
        top.IsExpanded = top.IsSelected = True
        self.busy = False
        self.filter_rows()

    def filter_rows(self, *_):
        if self.busy:
            return
        ui_theme.commit_grid(self.Table)
        self.busy = True
        self.data.Clear()
        self.page = 0
        branch = self.Tree.SelectedItem.Tag if self.Tree.SelectedItem else None
        for r in self.rows:
            if self.Tabs.SelectedIndex == 2 and r.mr.status in (fc.STATUS_CURRENT, fc.STATUS_NO_CATALOG):
                continue
            if self.Tabs.SelectedIndex == 3 and r.entry.path not in self.favorites:
                continue
            if branch and branch != r.Category and (self.project or not r.Category.startswith(branch + os.sep)):
                continue
            if self.Filter.SelectedIndex == 1 and not r.Selected:
                continue
            if self.Filter.SelectedIndex > 1 and self.Filter.SelectedItem != r.Status:
                continue
            search = [r.FamilyName, r.Category, r.CatalogFile] + getattr(r, 'names', [])
            if self.Search.Text and not text_search.matches(u" ".join(search), self.Search.Text):
                continue
            self.data.Add(r)
        self.Table.Items.Refresh()
        self.busy = False
        self.details()
        self.gallery()
        self.summary()

    def gallery(self, sender=None, args=None):
        show = bool(self.Tiles.IsChecked)
        self.Gallery.Visibility = Visibility.Visible if show else Visibility.Collapsed
        self.Table.Visibility = Visibility.Collapsed if show else Visibility.Visible
        if not show:
            self.Table.Items.Refresh()
            return
        pages = max(1, (self.data.Count + 8) // 9)
        self.page += 1 if sender == self.Next else (-1 if sender == self.Prev else 0)
        self.page = max(0, min(pages-1, self.page))
        self.Prev.IsEnabled = self.page > 0
        self.Next.IsEnabled = self.page + 1 < pages
        self.PageNumber.Text = u"{} / {}".format(self.page+1, pages)
        self.Cards.Items.Clear()
        for row in list(self.data)[self.page*9:self.page*9+9]:
            row.Picture = library.preview(row.entry) if row.entry else None
            self.Cards.Items.Add(row)

    def focus_card(self, sender, args):
        if sender.SelectedItem:
            self.Table.SelectedItem = sender.SelectedItem

    def summary(self, *_):
        selected = [r for r in self.rows if r.Selected]
        hidden = len(selected) - sum(1 for r in self.data if r.Selected)
        self.Summary.Text = tr(u"В списке {}   ·   выбрано {}   ·   вне фильтра {}",
                               u"Shown {}   \xb7   selected {}   \xb7   hidden {}").format(
                                   self.data.Count, len(selected), hidden)
        self.Run.Content = (tr(u"Обновить ({})", u"Update ({})") if self.project
                            else tr(u"Загрузить ({})", u"Load ({})")).format(len(selected))
        self.Run.IsEnabled = bool(selected)

    def mark(self, sender, args):
        ui_theme.commit_grid(self.Table)
        if sender == self.Clear:
            for r in self.rows:
                r.Selected = False
        else:
            for r in self.data:
                r.Selected = (r.mr.verified and r.mr.status == fc.STATUS_STALE
                              if self.project else not r.InModel and not r.duplicate)
        self.filter_rows()

    def details(self, *_):
        if self.busy:
            return
        r = self.Table.SelectedItem
        e = r.entry if r else None
        self.Types.Children.Clear()
        self.Pick.IsEnabled = bool(r)
        self.Star.IsEnabled = self.Compare.IsEnabled = self.ReadTypes.IsEnabled = bool(e)
        self.Star.Content = u"\u2605" if e and e.path in self.favorites else u"\u2606"
        self.NameLabel.Text = r.FamilyName if r else tr(u"Выберите семейство", u"Select a family")
        self.Source.Text = r.CatalogFile if r else u""
        self.Source.ToolTip = e.path if e else self.Source.Text
        self.Preview.Source = library.preview(e) if e else None
        self.NoImage.Visibility = Visibility.Collapsed if self.Preview.Source else Visibility.Visible
        self.Info.Text = u""
        if not r:
            return
        if self.project:
            self.Info.Text = r.Status + u"\n" + ((r.mr.stamp or {}).get('file') or u"")
        elif r.names:
            self.render_types(r)
        else:
            self.Info.Text = tr(u"По умолчанию загружаются все типоразмеры.", u"All types load by default.")

    def favorite(self, *_):
        path = self.Table.SelectedItem.entry.path
        self.favorites.symmetric_difference_update([path])
        library._preferences.update({'favorites': sorted(self.favorites)})
        if self.Tabs.SelectedIndex == 3:
            self.filter_rows()
        else:
            self.details()

    def toggle(self, sender, args):
        from System.Windows.Media import VisualTreeHelper
        from System.Windows.Controls import DataGridCell
        cell = args.OriginalSource
        while cell is not None and not isinstance(cell, DataGridCell):
            cell = VisualTreeHelper.GetParent(cell)
        if cell and cell.Column.DisplayIndex == 0:
            args.Handled = True
            if args.ClickCount == 1:
                r = cell.DataContext
                r.Selected = not r.Selected
                self.Table.SelectedItem = r
                self.Table.Items.Refresh()
                self.summary()

    def double_click(self, sender, args):
        if not self.Table.SelectedItem or not self.Table.CurrentColumn or self.Table.CurrentColumn.DisplayIndex == 0:
            return
        if self.project:
            self.pick()
        else:
            self.types()

    def pick(self, *_):
        r = self.Table.SelectedItem
        if not r:
            return
        entries = sorted(self.entries, key=lambda e: (
            e.name.lower() != r.FamilyName.lower(), -fc.similarity(r.FamilyName, e.name), e.rel))
        choice = select_list.SelectFromList.show([fc.EntryOption(e) for e in entries],
            title=tr(u"Источник для {}", u"Source for {}").format(r.FamilyName), multiselect=False)
        if choice:
            r.entry = r.mr.entry = choice.entry
            r.mr.verified = False
            r.Color = "#D5A631"
            r.mr.status = fc.STATUS_REVIEW
            r._refresh()
            r.Selected = True
            self.gallery()
            self.Table.Items.Refresh()
            self.details()

    def types(self, *_):
        r = self.Table.SelectedItem
        if not r.names:
            r.names = fc.read_family_type_names(self.doc.Application, r.entry.path)
        if not r.names:
            self.Info.Text = tr(u"Типы не прочитаны. Доступна загрузка целиком.",
                                u"Cannot read types. Only a full load is available.")
            return
        if r.chosen is None:
            r.chosen = set(r.names)
        self.render_types(r)

    def render_types(self, r):
        self.Types.Children.Clear()
        def count_types():
            self.Info.Text = tr(u"Типоразмеры   {} / {}", u"Types   {} / {}").format(
                len(r.chosen), len(r.names))

        def change_all(sender, args):
            r.chosen = set(r.names) if sender.Tag else set()
            r.Selected = bool(r.chosen)
            self.render_types(r)
            self.Cards.Items.Refresh()
            self.Table.Items.Refresh()

        count_types()
        actions = StackPanel()
        actions.Orientation = Orientation.Horizontal
        for caption, value in [(tr(u"Все", u"All"), True), (tr(u"Снять все", u"Clear all"), False)]:
            button = Button()
            button.Content, button.Tag = caption, value
            button.Margin = Thickness(0, 0, 5, 6)
            button.Click += change_all
            actions.Children.Add(button)
        self.Types.Children.Add(actions)
        for name in r.names:
            box = CheckBox()
            box.Content = name
            box.IsChecked = name in r.chosen
            box.Margin = Thickness(0, 3, 0, 3)
            def changed(sender, args):
                if sender.IsChecked:
                    r.chosen.add(sender.Content)
                else:
                    r.chosen.discard(sender.Content)
                r.Selected = bool(r.chosen)
                count_types()
                self.Cards.Items.Refresh()
                self.Table.Items.Refresh()
            box.Click += changed
            self.Types.Children.Add(box)

    def compare(self, *_):
        r = self.Table.SelectedItem
        try:
            content = library.compare(self.doc, r.mr.family, r.entry)
        except Exception as ex:
            forms.alert(unicode(ex))
            return
        dialog = Window()
        dialog.Title = r.FamilyName
        dialog.Owner = self.win
        dialog.Width, dialog.Height = 720, 520
        box = TextBox()
        box.IsReadOnly = True
        box.Text = content
        box.TextWrapping = TextWrapping.Wrap
        box.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        box.Padding = Thickness(14)
        dialog.Content = box
        ui_theme.apply(dialog).ShowDialog()

    def restart(self, sender, args):
        if any(r.Selected for r in self.catalog + self.model) and not forms.alert(
                tr(u"Обновление списка сбросит выбор. Продолжить?", u"Refreshing clears selections. Continue?"),
                yes=True, no=True, ok=False):
            return
        if sender == self.Folder and not fc.pick_catalog_root():
            return
        self.result = 'refresh'
        self.win.Close()

    def submit(self, *_):
        ui_theme.commit_grid(self.Table)
        selected = [r for r in self.rows if r.Selected]
        if not selected:
            return
        if any(not r.entry for r in selected):
            forms.alert(tr(u"Для отмеченных строк выберите источник через «Файл…».",
                           u"Choose a source via File for every selected row."))
            return
        if not self.project and any(r.chosen == set() for r in selected):
            forms.alert(tr(u"Выберите хотя бы один тип в каждом семействе.", u"Choose at least one type per family."))
            return
        if not self.project and len(set(r.entry.name.lower() for r in selected)) != len(selected):
            forms.alert(tr(u"Оставьте один файл для каждого имени семейства.", u"Keep only one file per family name."))
            return
        rename = self.project and bool(self.Rename.IsChecked)
        overwrite = bool(self.Overwrite.IsChecked)
        plan = []
        for r in selected:
            types = getattr(r, 'chosen', None)
            label = tr(u"все типы", u"all types") if types is None else unicode(len(types))
            plan.append(u"{}   \u2190   {}   \xb7   {}".format(r.FamilyName, r.entry.rel, label))
        self.summary()
        prompt = [self.Run.Content, self.Summary.Text]
        if overwrite:
            prompt.append(self.Overwrite.Content)
        if rename:
            prompt.append(self.Rename.Content)
        if not forms.alert(u"\n".join(prompt), expanded=u"\n".join(plan), yes=True, no=True, ok=False):
            return
        self.result = (self.project, selected, rename, overwrite)
        self.win.Close()


def execute(doc, request, present):
    project, selected, rename, overwrite = request
    total = {}
    domain = AppDomain.CurrentDomain
    key = 'LowLife.FamilyManager.Active'
    previous = domain.GetData(key)
    domain.SetData(key, True)
    try:
        with forms.ProgressBar(title=tr(u"Семейства {value}/{max_value}", u"Families {value}/{max_value}"),
                               cancellable=True) as progress:
            for index, row in enumerate(selected):
                if progress.cancelled:
                    forms.alert(tr(u"Остановлено. Обработано {}", u"Stopped. Processed {}").format(index))
                    break
                e = row.entry
                group = TransactionGroup(doc, tr(u"Семейство", u"Family") + u" \xb7 " + row.FamilyName)
                try:
                    if not library.current(e):
                        raise ValueError(tr(u"Файл изменился или недоступен. Обновите список.",
                                            u"Source changed or inaccessible. Refresh the list."))
                    if group.Start() != TransactionStatus.Started:
                        raise ValueError(tr(u"Не удалось начать транзакцию", u"Cannot start transaction"))
                    if project:
                        job = (row.mr.family, e.path, row.FamilyName, e.rel, e.name)
                        result = fc.apply_updates(doc, [job], rename, overwrite)
                    else:
                        subset = sorted(row.chosen) if row.chosen and len(row.chosen) < len(row.names) else None
                        result = fc.apply_loads(doc, [(e, subset)], present, overwrite)
                    if result['failed'] or result.get('rename_failed'):
                        group.RollBack()
                        result['updated'] = []
                    elif not library.current(e):
                        raise ValueError(tr(u"Источник изменился при загрузке", u"Source changed during load"))
                    elif group.Assimilate() != TransactionStatus.Committed:
                        raise ValueError(tr(u"Транзакция отменена", u"Transaction rolled back"))
                except Exception as ex:
                    if group.HasStarted() and not group.HasEnded():
                        group.RollBack()
                    result = {'failed': [(row.FamilyName, e.rel, unicode(ex))]}
                finally:
                    group.Dispose()
                for name, items in result.items():
                    total.setdefault(name, []).extend(items)
                progress.update_progress(index+1, len(selected))
    finally:
        domain.SetData(key, previous)
    for name in ('loaded', 'updated', 'unchanged', 'renamed', 'failed', 'rename_failed', 'stamp_failed', 'debug'):
        total.setdefault(name, [])
    return total


def run(doc, output):
    if not doc or doc.IsFamilyDocument or doc.IsReadOnly:
        forms.alert(tr(u"Откройте редактируемый проект.", u"Open an editable project."))
        return
    refresh = False
    while True:
        root = fc.resolve_catalog_root()
        if not root:
            return
        entries, cached = library.snapshot(root, refresh)
        if not entries:
            forms.alert(tr(u"В каталоге не найдено ни одного .rfa:\n{}").format(root))
            return
        manager = Manager(doc, root, entries, cached)
        manager.win.ShowDialog()
        request = manager.result
        if not request:
            return
        if request == 'refresh':
            refresh = True
            continue
        result = execute(doc, request, manager.present)
        if request[0]:
            fc.render_result_md(output, result)
            summary = fc.result_summary_lines(result)
        else:
            fc.render_load_result_md(output, result)
            summary = fc.load_summary_lines(result)
        forms.alert(u"\n".join(summary), title=manager.win.Title)
        return
