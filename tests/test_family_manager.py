# -*- coding: utf-8 -*-
'''Regression cases for catalog matching, selection and transaction results.'''
import os
from types import SimpleNamespace as Obj

from lowlife import favorites_core
from test_family_i18n import _definitions


def test_catalog_paths_take_priority_and_no_guess_can_be_current(tmp_path):
    root = str(tmp_path)
    scope = _definitions('family_catalog', ['MatchRow', 'build_matches', 'stamp_status',
                         'similarity', '_norm', '_bigrams'],
                         ['STATUS_CURRENT', 'STATUS_NO_CATALOG', 'STATUS_STALE', 'STATUS_REVIEW',
                          'STATUS_NO_STAMP', '_STATUS_ORDER', 'STALE_TOLERANCE_SEC'],
                         {'os': os, '_safe_element_name': lambda f: f.name,
                          'read_stamp': lambda f: f.stamp})
    a, b = [Obj(name='Box-1', path=os.path.join(root, folder, 'Box-1.rfa'), mtime=200)
            for folder in ('A', 'B')]

    def match(name, path=None, epoch=1, files=(a, b)):
        fam = Obj(name=name, stamp=dict(file=path, epoch=epoch) if path else None)
        return scope['build_matches']([fam], files, root)[0]

    assert match('Box-10').entry is None
    assert match('Box-1').entry is None
    assert match('Box-1').status == scope['STATUS_REVIEW']
    assert match('Box-1', files=[a]).status == scope['STATUS_NO_STAMP']
    assert not match('Box-1', os.path.relpath(a.path, root)).verified
    assert not match('Box-1', os.path.join(root, 'missing.rfa')).verified
    assert match('Renamed', b.path).entry is b
    assert match('Renamed', b.path).verified
    assert match('Renamed', b.path).status == scope['STATUS_STALE']
    assert match('Box-1', a.path, 200).status == scope['STATUS_CURRENT']
    assert match('Box-1', a.path, 202).status == scope['STATUS_REVIEW']


def test_type_failure_rolls_back_whole_batch_even_for_existing_symbols():
    events = []
    tx = Obj(Start=lambda: events.append('start'), RollBack=lambda: events.append('rollback'),
             Commit=lambda: events.append('commit'))
    scope = _definitions('family_catalog', ['load_catalog_symbols', '_compact_symbol_errors',
                         '_invalid_name_chars'], namespace={
        'os': os, 'Transaction': lambda *_: tx,
        '_load_symbol': lambda doc, path, name, options: (name == 'A', 'rejected'),
        '_family_has_symbol': lambda *_: True})
    n, errors = scope['load_catalog_symbols'](None, 'absent.rfa', 'example', ['A', 'B'], None)
    assert events == ['start', 'rollback']
    assert n == 0 and 'rejected' in errors[0]


def test_catalog_subset_never_marks_whole_family(tmp_path):
    family = Obj(Id=1)
    entry = Obj(path=str(tmp_path / 'Box.rfa'), name='Box', rel='Box.rfa')
    scope = _definitions('family_catalog', ['apply_loads'], namespace={
        'os': os, 'make_load_options': lambda value: value,
        'find_family_by_name': lambda *_: family, '_checkout_family': lambda *_: None,
        'load_catalog_symbols': lambda *_: (1, []), 'read_stamp': lambda *_: None})
    result = scope['apply_loads'](None, [(entry, ['A'])], {'Box'})
    assert len(result['updated']) == 1 and not result['failed']
    scope['load_catalog_symbols'] = lambda *_: (1, ['incomplete'])
    result = scope['apply_loads'](None, [(entry, ['A', 'B'])], {'Box'})
    assert result['failed'] and not result['updated']


def test_both_pinned_commands_map_to_one_manager():
    refs = [dict(panel='ToolsFamilies', path=[button + 'FamiliesFromCatalog'])
            for button in ('Update', 'Load')]
    result = favorites_core.normalize(dict(panels=[dict(title='Library', buttons=refs)]))
    assert result['panels'][0]['buttons'] == refs[1:]


def test_index_reuse_and_forced_refresh(tmp_path):
    cache = {}
    calls = []
    store = Obj(read=lambda: cache, write=lambda data, notify: cache.update(data))
    entry = Obj(rel=u'А.rfa', mtime=12.25, mtime_iso='date')
    fc = Obj(scan_catalog=lambda root: calls.append(root) or [entry],
             CatalogEntry=lambda path, root, cached: (path, cached))
    scope = _definitions('family_library', ['snapshot'], namespace={
        '_cache': store, 'os': os, 'time': Obj(time=lambda: 10), 'fc': fc})
    root = str(tmp_path)
    assert scope['snapshot'](root)[1] is False
    assert scope['snapshot'](root)[0][0] == (os.path.join(root, entry.rel), (12.25, 'date'))
    assert scope['snapshot'](root, True)[1] is False
    assert scope['snapshot'](root + 'other')[1] is False
    assert len(calls) == 3
