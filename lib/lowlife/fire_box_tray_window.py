# -*- coding: utf-8 -*-
"""Modeless tray browser. Only the external event reads live Revit elements."""
import os

from Autodesk.Revit.UI import ExternalEvent
from System.Windows.Controls import Button, DataGridRow, ItemsControl, StackPanel
from lowlife.dialogs import Forms
forms = Forms()

from lowlife import text_search, ui_theme, xaml_i18n
from lowlife.i18n import tr
from lowlife.opening_tasks_window import SelectionHandler

_WINDOW = None
_XAML = os.path.join(os.path.dirname(__file__), 'xaml', 'fire_box_tray_window.xaml')


class TrayWindow(forms.WPFWindow):
    def __init__(self, document, rows):
        forms.WPFWindow.__init__(self, xaml_i18n.load(_XAML), literal_string=True)
        self.document = document
        self.rows = rows
        self.closed = False
        self.filtering = False
        self.selection_uids = []
        self.Title = tr(u'ID лотков в ОКК', u'Tray IDs in fire enclosures')
        body = self.Content
        self.Content = None
        buttons = StackPanel()
        close = Button()
        close.Content = tr(u'Закрыть', u'Close')
        close.Click += self._close
        buttons.Children.Add(close)
        ui_theme.settings_window(
            self, self.Title, body, buttons, scroll=False, action_count=1,
            intro=tr(u'Щёлкните по строке, чтобы выделить лоток в модели. Для нескольких строк используйте Ctrl или Shift.',
                     u'Click a row to select the tray in Revit. Use Ctrl or Shift to select multiple rows.'))
        close.IsCancel = False
        self.Width = min(self.Width, 640)
        self._filter()
        self.selection_handler = SelectionHandler(self)
        self.selection_event = ExternalEvent.Create(self.selection_handler)
        self.Closed += self._closed
        self.traySearch.TextChanged += self._filter
        self.trayGrid.SelectionChanged += self._select
        self.trayGrid.PreviewMouseLeftButtonUp += self._repeat_click

    def _filter(self, *args):
        query = self.traySearch.Text.strip()
        visible = [row for row in self.rows if not query or
                   text_search.matches(u'{} {}'.format(row[0], row[1]), query)]
        self.filtering = True
        try:
            ui_theme.set_rows(self.trayGrid, ('TrayId', 'TrayType', 'Uid'), visible,
                              numeric=('TrayId',))
            self.resultCount.Text = u'{} / {}'.format(len(visible), len(self.rows))
        finally:
            self.filtering = False

    def _select(self, grid, event):
        if self.closed or self.filtering:
            return
        self.selection_uids = [item['Uid'] for item in grid.SelectedItems]
        self.selection_event.Raise()

    def _repeat_click(self, grid, event):
        # Revit selection may have changed since this row was first selected.
        row = ItemsControl.ContainerFromElement(grid, event.OriginalSource)
        if isinstance(row, DataGridRow) and row.IsSelected:
            self._select(grid, event)

    def _close(self, sender, event):
        self.Close()

    def _closed(self, sender, event):
        global _WINDOW
        self.closed = True
        self.selection_event.Dispose()
        if _WINDOW is self:
            _WINDOW = None


def show(document, rows):
    global _WINDOW
    if _WINDOW is not None:
        _WINDOW.Close()
    if not rows:
        forms.alert(tr(u'В ОКК не найдено кабельных лотков.', u'No cable trays found in fire enclosures.'))
        return
    _WINDOW = TrayWindow(document, rows)
    _WINDOW.Show()
