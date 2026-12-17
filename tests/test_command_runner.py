# -*- coding: utf-8 -*-
import sys
from types import SimpleNamespace as Stub

import pytest

from lowlife.command_runner import execute_button


@pytest.mark.parametrize("enabled,document,available,expected", [
    (True, True, None, True),
    (False, True, None, False),
    (True, False, None, False),
    (True, True, False, False),
    (True, False, True, True),
])
def test_hidden_button_runs_once_only_when_available(monkeypatch, enabled, document,
                                                     available, expected):
    calls = []
    command = Stub(IsSubclassOf=lambda base: True)
    availability = Stub(IsCommandAvailable=lambda app, categories: available)
    assembly = Stub(GetType={'Run': command, 'Check': lambda: availability}.get)
    manager = Stub(runtime=Stub(CMD_EXECUTOR_TYPE=object),
                   execute_command_cls=lambda cls: calls.append(cls))
    monkeypatch.setitem(sys.modules, 'pyrevit', Stub(
        DB=Stub(CategorySet=list), UI=Stub(Result=Stub(Failed=-1)),
        revit=Stub(get_selection_category_set=list)))
    monkeypatch.setitem(sys.modules, 'pyrevit.loader', Stub(sessionmgr=manager))
    monkeypatch.setitem(sys.modules, 'pyrevit.coreutils', Stub(
        assmutils=Stub(find_loaded_asm=lambda name: [assembly])))
    button = Stub(Visible=False, Enabled=enabled, AssemblyName='LowLife.dll',
                  ClassName='Run', AvailabilityClassName='Check' if available is not None else '')
    app = Stub(ActiveUIDocument=object() if document else None)
    assert execute_button(app, button) is expected
    assert calls == ([command] if expected else [])
