# -*- coding: utf-8 -*-
import ast
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from lowlife import ar_levels_core as core
from lowlife.settings_core import _write_file_atomically, _read_file


def snapshot():
    return dict(schema=1, source=['host', 'link', []], categories=['OST_Doors'],
                levels=['A', 'B'], rows={'A': {'door': dict(box=[0, 0, 0, 900, 200, 2000])}, 'B': {}})


def test_latest_isolated_and_roundtrip(tmp_path):
    assert core.latest(str(tmp_path), 'ar_') is None
    for name in ['ar_20260101000000000000.json', 'ar_20260201000000000000.json',
                 'other_20260301000000000000.json', 'ar_20260401000000000000.tmp', 'ar_bad.json']:
        assert _write_file_atomically(str(tmp_path / name), snapshot())
    path = core.latest(str(tmp_path), 'ar_')
    assert path.endswith('ar_20260201000000000000.json')
    assert core.differences(_read_file(path, strict=True), snapshot()) == {}


@pytest.mark.parametrize('key', ['source', 'categories', 'levels', 'schema'])
def test_incompatible_scope(key):
    current = snapshot()
    current[key] = None
    with pytest.raises(ValueError):
        core.differences(snapshot(), current)


def test_level_transfer_marks_both_plans():
    current = snapshot()
    current['rows']['B']['door'] = current['rows']['A'].pop('door')
    diff = core.differences(snapshot(), current)
    assert diff['A'][0][0] == 'removed'
    assert diff['B'][0][0] == 'added'


def test_changed_and_moved():
    current = snapshot()
    row = current['rows']['A']['door']
    row['HandFlipped'] = True
    change = core.differences(snapshot(), current)['A'][0]
    assert [m[0] for m in core.markers(change)] == ['changed']
    row['box'][0] += 10
    change = core.differences(snapshot(), current)['A'][0]
    assert [m[0] for m in core.markers(change)] == ['removed', 'added']
    assert core.rectangle([0]*6, 50) == [(-50, -50), (50, -50), (50, 50), (-50, 50)]


def test_empty_level_elevation_and_deleted_level_are_reported():
    before = snapshot()
    before.update(level_names={'A': 'Ground', 'B': 'Roof'},
                  level_z_mm={'A': 0.0, 'B': 3000.0})
    current = snapshot()
    current.update(level_names={'B': 'Roof'}, level_z_mm={'B': 3500.0})
    current['rows']['A'].clear()
    assert core.level_differences(before, current) == ['A', 'B']
    assert core.differences(before, current)['A'][0][0] == 'removed'
    assert core.level_differences(current, current) == []
    assert core.differences(current, current) == {}


def test_legacy_baseline_adopts_elevations_without_false_changes():
    before, current = snapshot(), snapshot()
    before['level_names'] = current['level_names'] = {'A': 'Ground', 'B': 'Roof'}
    current['level_z_mm'] = {'A': 0.0, 'B': 3000.0}
    assert core.level_differences(before, current) == []
    assert core.differences(before, current) == {}


def adapter(name, **scope):
    path = Path(core.__file__).with_name('ar_levels.py')
    tree = ast.parse(path.read_text(encoding='utf-8'))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    scope.update(core=core, tr=lambda ru, en: en)
    exec(compile(tree, str(path), 'exec'), scope)
    return scope[name]


def test_category_selection_persisted_and_cancelled(tmp_path):
    data = dict(ar_folder=str(tmp_path), ar_categories=['Walls'])
    store = NS(read=lambda **kw: data, update=lambda values: data.update(values) or True)
    def select(options, **kw):
        assert [x.state for x in options] == [False, True]
        for x in options:
            x.state = not x.state
        return options
    picker = NS(show=lambda *a, **k: None)
    configure = adapter('configure', STORE=store, _settings=store.read, os=__import__('os'),
                        CATEGORIES=['Walls', 'Doors'], SelectFromList=picker,
                        forms=NS(alert=lambda *a, **k: False,
                                 TemplateListItem=lambda name, checked: NS(name=name, state=checked)),
                        DB=NS(LabelUtils=NS(GetLabelFor=str), BuiltInCategory=NS(Walls='Walls', Doors='Doors')))
    assert configure() is None
    assert data['ar_categories'] == ['Walls']
    picker.show = select
    assert configure() == (str(tmp_path), ['Doors'])
    assert data['ar_categories'] == ['Doors']


def test_snapshot_settings_use_legacy_options_until_saved(tmp_path):
    from lowlife.settings_core import JsonStore
    store = JsonStore(str(tmp_path / 'new.json'), share=False)
    legacy = JsonStore(str(tmp_path / 'old.json'), share=False)
    options = dict(ar_folder='АР', ar_categories=['Walls'])
    assert legacy.write(dict(options, custom_rules=['rule']))
    settings = adapter('_settings', STORE=store, os=__import__('os'),
                       JsonStore=lambda *a, **kw: legacy)
    assert settings() == options
    assert store.write(dict(options, ar_folder='new'))
    assert settings()['ar_folder'] == 'new'
    assert legacy.read()['ar_folder'] == 'АР'


def test_plan_failure_rolls_back():
    events = []
    tx = NS(Start=lambda: events.append('start'), GetStatus=lambda: 1,
            RollBack=lambda: events.append('rollback'))
    def fail(*args):
        raise RuntimeError('view creation failed')
    plans = adapter('_plans', _host_levels=lambda *a: {'A': NS(Id=1)}, COLORS={},
                    family_section=NS(existing_view_names=lambda doc: set()),
                    level_views=NS(_plan_types=lambda doc: {1: NS(Id=2)}),
                    DB=NS(Transaction=lambda *a: tx, TransactionStatus=NS(Started=1),
                          ViewFamily=NS(FloorPlan=1), ViewPlan=NS(Create=fail)))
    with pytest.raises(RuntimeError, match='view creation failed'):
        plans(None, None, {}, {'A': []}, '')
    assert events == ['start', 'rollback']
