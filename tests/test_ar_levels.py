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


@pytest.mark.parametrize('name', ['Машино-место', 'МАШИНОМЕСТО', 'Машино место'])
def test_parking_number_without_name_and_legacy_comparison(name):
    before, after = snapshot(), snapshot()
    before['rows']['A']['door'].update(boundary=[], name=name + ' 42', number='42')
    after['room_number_param'] = 'Project number'
    row = after['rows']['A']['door']
    row.update(boundary=[], name=core.room_name(name), number='P-003')
    assert row['name'] == ''
    assert core.differences(before, after) == {}
    row['boundary'] = [[[0, 0], [1, 0], [1, 1]]]
    kind, old, new = core.differences(before, after)['A'][0]
    assert kind == 'changed' and old['name'] == old['number'] == ''
    assert new['number'] == 'P-003'
    assert before['rows']['A']['door']['number'] == '42'


def test_room_project_number_change():
    before, after = snapshot(), snapshot()
    for data, number in [(before, '001'), (after, '002')]:
        data['room_number_param'] = 'Project number'
        data['rows']['A']['door'].update(boundary=[], name=core.room_name('Кладовая'), number=number)
    kind, old, new = core.differences(before, after)['A'][0]
    assert kind == 'changed' and new['name'] == 'Кладовая'
    assert (old['number'], new['number']) == ('001', '002')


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


def test_html_report(tmp_path):
    import json
    from lowlife import ar_levels_html as html
    before, after = snapshot(), snapshot()
    for data in (before, after):
        data.update(level_names={'A': 'Этаж', 'B': 'Кровля'}, time='12:30',
                    link_name='АР </script>', link_frame_mm=[[0, 0, 0]])
        data['rows']['A']['door'].update(id=42, category='Двери', type='Д', name='Д')
    after['rows']['A']['door']['box'][0] = 100
    after['level_names'].pop('B')
    after['link_frame_mm'][0][0] = 2
    path = tmp_path / 'report.html'
    html.save(str(path), before, after, core.differences(before, after))
    result = path.read_text('utf8')
    assert result.count('</script>') == 1
    payload = json.loads(result.split('const data=')[1].split(';\n')[0])
    assert payload['link'] == before['link_name']
    assert payload['warning'] and 'Кровля' in payload['pages'][1]['note']
    item = payload['pages'][0]['items'][0]
    assert item['kind'] == 'changed' and item['old'] != item['new']
    assert [k for k, _ in item['boxes']] == ['removed', 'added']
    assert '"pages": []' in html.render(before, before, {})
    plan = dict(view='План </script>', walls=[[[[10, 0], [20, 0], [20, 10]]]],
                doors=[[[[1, 2], [3, 4]]]], rooms=[dict(name='Холл', number='1',
                xy=[5, 6], loops=[[[0, 0], [0, 5], [5, 0]]])], skipped=0)
    result = html.render(before, after, core.differences(before, after), {'A': plan})
    assert result.count('</script>') == 1
    pages = json.loads(result.split('const data=')[1].split(';\n')[0])['pages']
    assert pages[0]['plan'] == plan and not pages[0]['bounds']
    assert pages[1]['plan'] is None
    assert pages[0]['items'][0] == item


@pytest.mark.parametrize('action', ['preview', 'cancel', 'normal'])
def test_html_choice(tmp_path, action, monkeypatch):
    import lowlife
    monkeypatch.setattr(lowlife, 'ar_plan', NS(collect=lambda link, levels, param: {}), raising=False)
    import os
    import hashlib
    from datetime import datetime
    from contextlib import nullcontext
    before, after = snapshot(), snapshot()
    for data in (before, after):
        data.update(source=['host|doc|link', 'model', []], level_names={'A': 'A', 'B': 'B'}, time='12:30')
        data['rows']['A']['door'].update(id=42, type='Д', name='Д', category='Двери')
    after['rows']['A'].clear()
    doc = NS(PathName='', IsWorkshared=False, Title='x', ProjectInformation=NS(UniqueId='doc'))
    model = NS(IsWorkshared=False, ProjectInformation=NS(UniqueId='model'))
    link = NS(UniqueId='link', Id=1, GetLinkDocument=lambda: model)
    events = []
    def alert(msg, options=None, **kw):
        if options and action != 'cancel':
            return options[int(action == 'normal')]
        return False
    clock = NS(utcnow=lambda: datetime(2026, 1, 1))
    run = adapter('run', os=os, hashlib=hashlib, datetime=clock, _read_file=_read_file,
                  _settings=lambda: dict(ar_folder=str(tmp_path), ar_categories=before['categories']),
                  loaded_links=lambda doc: [link], safe_name=str, id_value=int,
                  SelectFromList=NS(show=lambda choices, **kw: choices[0]),
                  document_key=lambda *args: 'host',
                  level_views=NS(document_levels=lambda m: [NS(UniqueId='A')]),
                  forms=NS(WarningBar=lambda **kw: nullcontext(), alert=alert),
                  _capture=lambda *a: after, _plans=lambda *a: events.append('plans') or {'A': NS(Name='A')},
                  _write_file_atomically=lambda *a: events.append('snapshot') or True,
                  _report=lambda *a: events.append('report'))
    prefix = 'LowLife_AR_' + hashlib.sha256(b'host|doc|link').hexdigest()[:24] + '_'
    assert _write_file_atomically(str(tmp_path / (prefix + '20000101000000000000.json')), before)
    run(doc, NS(RequestViewChange=lambda v: None), True)
    assert bool(list(tmp_path.glob('*.html'))) == (action != 'cancel')
    assert events == (['plans', 'snapshot', 'report'] if action == 'normal' else [])
