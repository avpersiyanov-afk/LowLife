# -*- coding: utf-8 -*-
import ast
import copy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from lowlife import export_rename as export, settings_core as settings
from lowlife.element_ids import id_value


def test_id_does_not_read_32_bit_property_on_new_api():
    class Modern:
        Value = 2 ** 40

        @property
        def IntegerValue(self):
            raise OverflowError()

    assert id_value(Modern()) == 2 ** 40
    assert id_value(NS(IntegerValue=22)) == 22
    assert id_value(None) is None


def test_failed_settings_write_preserves_previous_file(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'settings_folder', lambda: str(tmp_path))
    store = settings.JsonStore('test.json', share=False)
    assert store.write({'saved': 1})
    assert not store.write({'bad': object()}, notify=False)
    assert store.read() == {'saved': 1}
    assert [p.name for p in tmp_path.iterdir()] == ['test.json']


def test_shared_settings_survive_replace_failure(tmp_path, monkeypatch):
    path = tmp_path / 'shared.json'
    path.write_text('{"saved":1}')
    monkeypatch.setattr(settings, 'shared_settings_path', lambda: str(path))
    monkeypatch.setattr(settings, 'is_shared_key', lambda k: True)
    def fail(*args):
        raise OSError()
    monkeypatch.setattr(settings, '_replace_file', fail)
    settings.remember_shared({}, {'key': 'value'})
    assert settings.read_shared() == {'saved': 1}


CFG = dict(from_token='_', to_token='', extensions=['.pdf'], recursive=True)


def test_all_rename_conflicts_skipped(tmp_path):
    for name in ['A_B.pdf', 'aB_.pdf', 'C_D.pdf', 'cd.pdf', 'E_F.pdf']:
        (tmp_path / name).touch()
    plan = export.plan_renames(str(tmp_path), CFG)
    assert [Path(src).name for src, dst, state in plan if state == 'ok'] == ['E_F.pdf']
    assert export.apply_renames(plan) == (1, [])
    assert (tmp_path / 'EF.pdf').exists()


@pytest.mark.parametrize('replacement', ['/', ':', '?', '*', 'CON'])
def test_invalid_target_stops_rename(tmp_path, replacement):
    (tmp_path / '_.pdf').touch()
    with pytest.raises(ValueError):
        export.plan_renames(str(tmp_path), dict(CFG, to_token=replacement))


def test_walk_limit_refuses_partial_plan(tmp_path, monkeypatch):
    (tmp_path / 'A_B.pdf').touch()
    (tmp_path / 'nested').mkdir()
    monkeypatch.setattr(export, 'MAX_WALK_DIRS', 1)
    with pytest.raises(ValueError):
        export.plan_renames(str(tmp_path), CFG)


def test_highlight_restore_and_commit_failure():
    path = Path(export.__file__).with_name('circuit_highlight.py')
    tree = ast.parse(path.read_text(encoding='utf-8'))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    class Color:
        IsValid = True
        Green = Blue = 0
        def __init__(self, red):
            self.Red = red

    class Graphics:
        ProjectionLineColor = CutLineColor = Color(10)
        ProjectionLineWeight = CutLineWeight = 3
        def __getattr__(self, name):
            if not name.startswith('Set'):
                raise AttributeError(name)
            return lambda value: setattr(self, name[3:], value)

    views = {}
    el = NS(Id=2 ** 40)
    view = NS(Id=22, state=Graphics())
    view.GetElementOverrides = lambda eid: copy.copy(view.state)
    view.SetElementOverrides = lambda eid, settings: setattr(view, 'state', settings)
    doc = NS(GetHashCode=lambda: 1, GetElement=lambda eid: view if eid == 22 else el)
    tx = NS(Start=lambda: None, Commit=lambda: True, GetStatus=lambda: False)
    ns = dict(Transaction=lambda *args: tx, TransactionStatus=NS(Committed=True, Started=2),
              Color=Color, HIGHLIGHT_COLOR=Color(255), LINE_WEIGHT=6, tr=str)
    exec(compile(tree, str(path), 'exec'), ns)
    ns.update(_highlighted_views=lambda: views, _find_solid_fill_pattern_id=lambda doc: None,
              collect_elements_without_circuit=lambda *args: [el], has_circuit=lambda el: True)
    assert ns['highlight_elements_without_circuit'](doc, view) == 1
    assert view.state.CutLineColor.Red == 255
    view.state.ProjectionLineWeight = 8
    before = view.state
    tx.Commit = lambda: False
    with pytest.raises(RuntimeError):
        ns['clear_highlight'](doc, view)
    assert views
    view.state = before  # Revit rolls the model back on failed commit
    tx.Commit = lambda: True
    ns['_recheck_and_clear'](doc)
    assert not views
    assert view.state.CutLineColor.Red == 10
    assert view.state.CutLineWeight == 3
    assert view.state.ProjectionLineWeight == 8
