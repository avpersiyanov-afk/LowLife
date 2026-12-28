# -*- coding: utf-8 -*-
"""Exercise command window layout and recovery without Revit or WPF assemblies."""
import importlib.util
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

import lowlife
from lowlife import panel_themes


@pytest.fixture
def commands(monkeypatch):
    monkeypatch.setitem(sys.modules, 'lowlife.dialogs', Mock())
    for name in ('System.Windows', 'System.Windows.Controls', 'System.Windows.Input'):
        monkeypatch.setitem(sys.modules, name, Mock())
    api = Mock(IDockablePaneProvider=object, IExternalEventHandler=object)
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.UI', api)
    for name in ('datum_filter_panel', 'ribbon_search'):
        monkeypatch.setattr(lowlife, name, Mock(), raising=False)
    path = os.path.join(os.path.dirname(panel_themes.__file__), 'command_pane.py')
    spec = importlib.util.spec_from_file_location('test_pane_provider', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_home_screen_with_registered_host_waits_for_document(commands):
    app = SimpleNamespace(ActiveUIDocument=None)
    commands.DockablePane.PaneIsRegistered.return_value = True
    commands.DockablePane.PaneExists.return_value = True
    assert commands.waiting_for_host(app)
    app.ActiveUIDocument = SimpleNamespace(Document=SimpleNamespace(IsValidObject=False))
    assert commands.waiting_for_host(app)
    app.ActiveUIDocument.Document.IsValidObject = True
    assert not commands.waiting_for_host(app)
    commands.DockablePane.PaneExists.return_value = False
    assert commands.waiting_for_host()


def test_group_wraps_in_catalog_order_and_resizes_without_rebuilding(commands):
    layout = MagicMock()
    size_changed = layout.SizeChanged
    commands.WrapPanel.return_value = layout
    pane = Mock()
    pane.button.side_effect = lambda entry: entry
    group = SimpleNamespace(Content=None)
    entries = list(range(5))
    commands.Pane.populate(pane, group, entries)
    commands.Pane.populate(pane, group, entries)
    assert group.Content is layout
    assert [call.args[0] for call in layout.Children.Add.call_args_list] == entries
    layout.Children.Count = len(entries)
    resize = size_changed.__iadd__.call_args.args[0]
    for width, columns in [(280, 2), (430, 3), (190, 1)]:
        layout.ActualWidth = width
        resize(layout, SimpleNamespace(WidthChanged=True))
        assert layout.ItemWidth == pytest.approx(width / columns)


@pytest.mark.parametrize('repeats', [60, 200])
def test_command_wraps_full_description_and_skips_empty_tooltips(commands, repeats):
    pane = Mock(skin='light', icons={})
    commands.Button.side_effect = lambda: MagicMock(ToolTip=None)
    commands.TextBlock.side_effect = Mock
    description = u'Длинное описание команды. ' * repeats
    entry = dict(folder='folder', title=u'Команда', tooltip=description)
    tip = commands.Pane.button(pane, entry).ToolTip
    assert tip.Text == description
    assert tip.TextWrapping == commands.TextWrapping.Wrap
    assert 0 < tip.MaxWidth <= 840
    entry['tooltip'] = ''
    assert commands.Pane.button(pane, entry).ToolTip is None


def test_last_document_closed_schedules_restore_for_next_model(commands, monkeypatch):
    pane = Mock(active=True, uiapp=SimpleNamespace(ActiveUIDocument=None))
    monkeypatch.setattr(panel_themes, 'restore_on_idle', Mock())
    commands.Pane.update_model(pane, args=object())
    assert pane.model.Text == pane.tagline
    panel_themes.restore_on_idle.assert_called_once_with(pane.uiapp)


def test_reload_replaces_only_content_and_keeps_one_host(commands, monkeypatch):
    domain = commands.dock.AppDomain.CurrentDomain
    app = Mock()
    original = SimpleNamespace(active=True, pending=None, page=Mock(), event=Mock())
    commands.dock.install.return_value = original
    assert commands.install(app) is original
    factory = Mock(side_effect=[Mock(), Mock()])
    monkeypatch.setattr(commands, 'Pane', factory)
    previous = original
    for index in range(2):
        previous.pending = None
        commands.dock.install.return_value = previous
        current = commands.install(app, reload=True)
        assert current.host is original.page
        assert current.active and not previous.active
        current.restore.assert_called_once_with(previous)
        domain.SetData.assert_called_with(commands.Commands.state_key, current)
        previous.event.Dispose.assert_called_once_with()
        assert current.subscribe.call_count == (1 if index == 0 else 0)
        previous = current


def test_failed_reload_keeps_previous_view_and_event(commands, monkeypatch):
    previous = SimpleNamespace(active=True, pending=None, page=Mock(), event=Mock())
    content = previous.page.Content
    commands.dock.install.return_value = previous
    fresh = Mock()
    monkeypatch.setattr(commands, 'Pane', Mock(return_value=fresh))
    commands.dock.AppDomain.CurrentDomain.SetData.side_effect = RuntimeError('publish')
    with pytest.raises(RuntimeError):
        commands.install(Mock(), reload=True)
    assert previous.active
    assert previous.page.Content is content
    previous.event.Dispose.assert_not_called()
    fresh.event.Dispose.assert_called_once_with()


def test_reload_preserves_search_theme_and_unfiltered_groups(commands):
    previous = Mock(active=True, filtered=True, expanded={'Tools'}, theme='SCS')
    previous.search.Text = u'Длина'
    previous.only_theme.IsChecked = True
    current = Mock()
    commands.Pane.restore(current, previous)
    assert current.expanded == {'Tools'}
    assert current.theme == 'SCS' and current.only_theme.IsChecked
    assert current.search.Text == u'Длина'
    assert current.entries is previous.entries
    current.update_model.assert_called_once_with()


def test_reload_waits_for_pending_launch_and_skips_same_generation(commands):
    previous = Mock(pending=object())
    commands.dock.install.return_value = previous
    assert commands.install(Mock(), reload=True) is previous
    previous.pending = None
    previous.generation = commands.Pane.generation
    assert commands.install(Mock(), reload=True) is previous
    previous.event.Dispose.assert_not_called()


def test_model_events_reach_only_the_current_view(commands, monkeypatch):
    current = Mock()
    monkeypatch.setattr(panel_themes, 'active_window', Mock(side_effect=[None, current]))
    commands._update_current('app', 'hidden')
    commands._update_current('app', 'visible')
    current.update_model.assert_called_once_with('app', 'visible')


@pytest.mark.parametrize('failure', [None, 'hidden', 'empty', 'blank', 'render', 'missing'])
def test_reload_checks_old_provider_before_hiding_ribbon(commands, monkeypatch, failure):
    app = Mock()
    host = app.GetDockablePane.return_value
    host.IsShown.return_value = failure != 'hidden'
    pane = Mock(active=True, entries=[] if failure == 'empty' else [object()])
    pane.groups.Children.Count = 0 if failure == 'blank' else 1
    if failure == 'render':
        pane.show.side_effect = RuntimeError('render')
    if failure == 'missing':
        app.GetDockablePane.side_effect = RuntimeError('missing host')
    monkeypatch.setattr(commands, 'install', lambda uiapp: pane)
    monkeypatch.setattr(panel_themes, 'active_window', lambda: pane if pane.active else None)
    layouts = []

    def restore(uiapp, theme):
        assert pane.show.called
        layouts.append((theme, pane.active))
        return theme

    monkeypatch.setattr(panel_themes, 'restore_theme', restore)
    assert commands.switch(app, True, remember=False, theme='SCS') == (failure is None)
    assert layouts == [('SCS', failure is None)]
    pane.show.assert_called_once_with(app, refresh=True)
