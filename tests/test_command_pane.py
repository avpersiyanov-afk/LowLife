# -*- coding: utf-8 -*-
"""Exercise command window recovery without loading the Revit or WPF assemblies."""
import importlib.util
import os
import sys
from types import SimpleNamespace
from unittest.mock import Mock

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


def test_last_document_closed_schedules_restore_for_next_model(commands, monkeypatch):
    pane = Mock(active=True, uiapp=SimpleNamespace(ActiveUIDocument=None))
    monkeypatch.setattr(panel_themes, 'restore_on_idle', Mock())
    commands.Pane.update_model(pane, args=object())
    assert pane.model.Text == pane.tagline
    panel_themes.restore_on_idle.assert_called_once_with(pane.uiapp)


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
