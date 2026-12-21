# -*- coding: utf-8 -*-
"""Grouped results window for the sheet and schematic audit."""

import os
from collections import Counter

from lowlife.dialogs import Forms
forms = Forms()

from System import String
from System.Collections.Generic import List
from System.Windows import Visibility
from System.Windows.Controls import DataGridRow
from Autodesk.Revit.UI import ExternalEvent, ExternalEventRequest
from lowlife import documentation_history as history
from lowlife import documentation_report as report_data
from lowlife.documentation_navigation import NavigationHandler
from lowlife.link_datums_core import natural_key
from lowlife.xlsx_io import write_workbook

from lowlife import documentation_registry_core as registry, ui_theme, xaml_i18n
from lowlife.equipment_tags import id_int
from lowlife.xlsx_dialogs import save_xlsx_path
from lowlife.i18n import tr
from lowlife.link_views import safe_name


_XAML = os.path.join(os.path.dirname(__file__), "xaml", "documentation_check_results.xaml")
_FINDING_COLUMNS = report_data.Row._fields + ("Severity", "Change", "Cause", "RowIndex")
_WINDOW = None
_MATCH_COLUMNS = ("Kit", "Value", "Sheet", "View", "NodeId", "DeviceIds")


class _ResultsWindow(forms.WPFWindow):
    def __init__(self, doc, settings, checks, findings_by_check, sheet_count, node_count, matches, status, report, active, inventory, register, rules):
        forms.WPFWindow.__init__(self, xaml_i18n.load(_XAML), literal_string=True)
        self.document = doc
        self.model = doc.Title
        self.report = report
        self.pending = None
        self.closed = False
        self._all = checks
        self._checks = checks
        self._sheet_count = sheet_count
        self._rows, self._locations = report_data.snapshot(doc, checks, findings_by_check, settings)
        self._active = active
        self._items = [f for c in checks for f in findings_by_check.get(c.key, ())]
        self._changes, self._causes = [], []
        try:
            from Autodesk.Revit.DB import FilteredElementCollector, RevitLinkInstance
            links = sorted((link.UniqueId, bool(link.GetLinkDocument()))
                           for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance))
            sheet_scope = sorted((r.kit, r.sheet.UniqueId, sorted(inventory.get(r.sheet.UniqueId, ())))
                                 for r in active)
            scopes = history.check_scopes([c.key for c in checks], status, settings, rules, links,
                                          sheet_scope, register)
            self._changes, self._causes = history.track(doc, self._rows, self._locations, self._items, scopes)
        except Exception as exc:
            self._causes = history.primary_groups(self._rows, self._locations, self._items)
            self.feedback.Text = tr(u"История недоступна · {}", u"History unavailable · {}").format(exc)
        self._ready = False
        self._cards = report_data.result_cards(self._rows, self._items)
        self._expanded = set()
        self._sizes = {}
        self.severityFilter.ItemsSource = List[String]([tr(u"Все уровни важности", u"All priorities")] +
                                                     list(report_data.importance_levels()))
        self.severityFilter.SelectedIndex = 0
        self.severityFilter.SelectionChanged += self._refresh
        self.toggleCause.Click += self._toggle_cause
        self.goView.Click += lambda s, e: self._request("view")
        self._topics = registry.grouped(checks)
        self._status = status
        self._matches = bool(matches)
        self._node_count = node_count
        self.summary.Text = tr(u"Проверено листов: {}. Замечаний: {}.",
                               u"Sheets checked: {}. Findings: {}.").format(
                                   sheet_count, sum(len(rows) for rows in findings_by_check.values()))
        if self._changes:
            self.summary.Text += u" · " + u" · ".join(u"{} {}".format(k, v) for k, v in
                                                       sorted(Counter(c[0] for c in self._changes).items()))
        if status:
            self.summary.Text += tr(u" Пропущено или проверено частично: {}.",
                                    u" Skipped or partially checked: {}.").format(len(status))
        self.topics.ItemsSource = List[String](list(self._topics))
        ui_theme.set_rows(self.matches, _MATCH_COLUMNS, (
            (match.kit, match.value, safe_name(match.sheet), safe_name(match.view),
             u"{}".format(id_int(match.node.Id)),
             u", ".join(u"{}".format(id_int(device.Id)) for device in match.devices))
            for match in matches
        ))
        self._controls = ((self.kitFilter, "kit"), (self.systemFilter, "system"), (self.levelFilter, "level"))
        for control, field in self._controls:
            values = sorted({getattr(row, field) for row in self._rows if getattr(row, field)}, key=natural_key)
            control.ItemsSource = List[String]([tr(u"Все", u"All")] + values)
            control.SelectedIndex = 0
            control.SelectionChanged += self._refresh
        self.topics.SelectedIndex = 0
        self.topics.SelectionChanged += self._refresh
        self.groups.SelectionChanged += self._on_group_changed
        self.findings.SelectionChanged += self._update_actions
        self.tabs.SelectionChanged += self._update_actions
        self.findings.MouseDoubleClick += self._double_click
        self.goElement.Click += lambda s, e: self._request("element")
        self.goSheet.Click += lambda s, e: self._request("sheet")
        self.go3D.Click += lambda s, e: self._request("3d")
        self.openReport.Click += lambda s, e: self._request("report")
        self.saveHtml.Click += lambda s, e: self._request("html")
        self.saveReport.Click += self._save
        self.searchText.TextChanged += self._refresh
        self.resetFilters.Click += self._reset
        self.closeResults.Click += lambda s, e: self.Close()
        self.Closed += self._closed
        self._handler = NavigationHandler(self)
        self._event = ExternalEvent.Create(self._handler)
        self._ready = True
        self._refresh()

    def _closed(self, sender, args):
        global _WINDOW
        self.closed = True
        self._event.Dispose()
        if _WINDOW is self:
            _WINDOW = None

    def _reset(self, sender, args):
        self._ready = False
        for control, _ in self._controls:
            control.SelectedIndex = 0
        self.topics.SelectedIndex = 0
        self._expanded.clear()
        self.severityFilter.SelectedIndex = 0
        self.searchText.Clear()
        self.groups.SelectedIndex = -1
        self._ready = True
        self._refresh()

    def _refresh(self, *args):
        if not self._ready:
            return
        selected = self._selected_check()
        self._ready = False
        self._checks = self._topics[self.topics.SelectedItem]
        keys = {check.key for check in self._checks}
        filters = {field: control.SelectedItem for control, field in self._controls if control.SelectedIndex > 0}
        self._indices = [i for i in report_data.filtered_indices(self._rows, query=self.searchText.Text, **filters) if self._rows[i].key in keys]
        if self.severityFilter.SelectedIndex > 0:
            self._indices = [i for i in self._indices if self._cards[i]["rank"] == self.severityFilter.SelectedIndex-1]
        counts = Counter(self._rows[i].key for i in self._indices)
        labels = [tr(u"Все критерии · {}", u"All criteria · {}").format(len(self._indices))]
        labels.extend(u"{} · {}{}".format(check.title, counts[check.key],
                                         u" ⚠" if check.key in self._status else u"")
                      for check in self._checks)
        self.groups.ItemsSource = List[String](labels)
        self.groups.SelectedIndex = self._checks.index(selected) + 1 if selected in self._checks else 0
        self._ready = True
        self._on_group_changed()

    def _selected_check(self):
        index = self.groups.SelectedIndex
        return self._checks[index - 1] if 0 < index <= len(self._checks) else None

    def _on_group_changed(self, *args):
        if not self._ready:
            return
        check = self._selected_check()
        key = check.key if check else None
        indices = [i for i in self._indices if key is None or self._rows[i].key == key]
        groups = report_data.grouped_indices(indices, self._causes, self._cards)
        self._sizes = {self._causes[g[0]]: len(g) for g in groups}
        visible = [i for g in groups for i in (g if self._causes[g[0]] in self._expanded else g[:1])]
        ui_theme.set_rows(self.findings, _FINDING_COLUMNS,
                          (tuple(self._rows[i]) + (self._cards[i]["severity"],
                           self._changes[i][0] if self._changes else u"",
                           u"#{} × {}".format(self._causes[i], self._sizes[self._causes[i]]),
                           u"{}".format(i)) for i in visible))
        self.shown.Text = tr(u"Групп {} · замечаний {} из {} · двойной щелчок открывает объект",
                             u"Groups {} · findings {} of {} · double-click to locate").format(
                                 len(groups), len(indices), len(self._rows))
        if visible:
            self.findings.SelectedIndex = 0
        message = self._status.get(key, u"")
        if not check:
            limited = [item.key for item in self._checks if item.key in self._status]
            if limited:
                message = tr(u"Пропущены или проверены частично · {}",
                             u"Skipped or partially checked · {}").format(u", ".join(limited))
        self.status.Text = message
        self.status.Visibility = Visibility.Visible if message else Visibility.Collapsed
        self.emptyFindings.Visibility = Visibility.Collapsed if indices or message else Visibility.Visible
        self.emptyFindings.Text = (tr(u"Нет замечаний по фильтру", u"No findings match the filters")
                                   if self.severityFilter.SelectedIndex > 0 or self.searchText.Text.strip() or any(c.SelectedIndex > 0 for c, _ in self._controls) else tr(u"Замечаний нет"))
        self.tabs.SelectedIndex = 0
        schematic = key == "schematic"
        self.matchTab.Visibility = Visibility.Visible if schematic and self._matches else Visibility.Collapsed
        self.nodeSummary.Visibility = Visibility.Visible if schematic else Visibility.Collapsed
        if schematic:
            self.nodeSummary.Text = tr(u"Проверено узлов схемы: {}. Совпадение найдено для {}.",
                                       u"Schematic nodes checked: {}. Matches found for {}.").format(
                                           self._node_count, self.matches.Items.Count)
        self._update_actions()

    def _toggle_cause(self, *args):
        cause = self._causes[int(self.findings.SelectedItem["RowIndex"])]
        self._expanded.symmetric_difference_update([cause])
        self._on_group_changed()
        for row in self.findings.Items:
            if self._causes[int(row["RowIndex"])] == cause:
                self.findings.SelectedItem = row
                self.findings.ScrollIntoView(row)
                break

    def _location(self):
        row = self.findings.SelectedItem
        if row is not None and self.tabs.SelectedIndex == 0:
            return self._locations[int(row["RowIndex"])]

    def _update_actions(self, *args):
        loc = self._location()
        self.goView.IsEnabled = bool(loc and loc.view)
        self.toggleCause.IsEnabled = False
        self.cardText.Text = u""
        if loc:
            i = int(self.findings.SelectedItem["RowIndex"])
            cause = self._causes[i]
            self.toggleCause.IsEnabled = self._sizes.get(cause, 0) > 1
            self.toggleCause.Content = (tr(u"Свернуть группу", u"Collapse group") if cause in self._expanded
                                        else tr(u"Раскрыть группу", u"Expand group"))
            self.cardScroll.ScrollToTop()
            self.cardText.Text = report_data.card_text(self._rows[i], self._cards[i])
        self.goElement.IsEnabled = bool(loc and (loc.target or loc.sheet or loc.view))
        self.goSheet.IsEnabled = bool(loc and loc.sheet)
        self.go3D.IsEnabled = bool(loc and loc.can_3d)

    def _double_click(self, sender, args):
        if args.OriginalSource is None:
            return
        container = self.findings.ContainerFromElement(args.OriginalSource)
        if isinstance(container, DataGridRow) and self.goElement.IsEnabled:
            self._request("element")

    def _request(self, action):
        if self.pending is not None:
            return
        location = self._location()
        if action not in ("report", "html") and not location:
            return
        self.pending = (action, location)
        if self._event.Raise() != ExternalEventRequest.Accepted:
            self.pending = None
            self.feedback.Text = tr(u"Revit занят. Повторите действие.", u"Revit is busy. Try again.")

    def save_html(self):
        from lowlife.documentation_html import export
        path = forms.save_file(files_filter="HTML (*.html)|*.html", default_name="LowLife.html")
        if path:
            with forms.ProgressBar(title=u"HTML · {value}/{max_value}") as progress:
                export(path, self.document, self._active, self._rows, self._locations, self._items,
                       self._changes, self._causes, self._status, progress.update_progress)
            self.feedback.Text = path

    def _save(self, sender, args):
        try:
            path = save_xlsx_path(tr(u"Замечания по документации",
                                     u"Documentation findings"))
            if path:
                tables = report_data.tables(self.model, self._sheet_count, self._all, self._rows, self._status, self._cards, self._causes)
                if self._changes:
                    tables.append(history.history_table(self._changes))
                write_workbook(path, tables)
                self.feedback.Text = tr(u"Выгружены все замечания ({}) · {}",
                                        u"All findings exported ({}) · {}").format(len(self._rows), path)
        except Exception as exc:
            self.feedback.Text = tr(u"Ошибка выгрузки · {}", u"Export failed · {}").format(exc)


def show_results(doc, settings, checks, findings_by_check, sheet_count, node_count, matches, status, report, active, inventory, register, rules):
    global _WINDOW
    if _WINDOW is not None:
        _WINDOW.Close()
    window = _ResultsWindow(doc, settings, checks, findings_by_check, sheet_count, node_count,
                            matches, status, report, active, inventory, register, rules)
    _WINDOW = window
    ui_theme.apply(window).Show()
