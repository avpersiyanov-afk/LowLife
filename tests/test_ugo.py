# -*- coding: utf-8 -*-
import ast
from pathlib import Path

import pytest
from lowlife import ugo_core as core


def test_system_union_explicit_membership_and_exact_matches():
    rows = [dict(uid='a', systems=u'СПС, СОУЭ'),
            dict(uid='b', groups=u'Пожарная безопасность'),
            dict(uid='c', systems=u'СПС2'),
            dict(uid='d', groups=u'Другое')]
    group = dict(name=u'Пожарная безопасность', systems=u'СПС; СОУЭ')
    assert [r['uid'] for r in core.selected_rows(rows, group)] == ['a', 'b']
    assert core.selected_rows(rows, dict(name=u'Пустой', systems='')) == []


def test_catalog_preserves_edited_and_empty_labels_without_dropping_missing_types():
    saved = {'a': dict(label=u'Правка', systems=u'СПС'),
             'b': dict(label=''), 'deleted': dict(label=u'Удалён')}
    result = core.merge_catalog([('a', 'renamed'), ('b', 'B'), ('new', 'New : Type')], saved)
    assert [r['label'] for r in result] == [u'Правка', '', 'New : Type', u'Удалён']
    assert result[-1]['available'] is False
    assert result[0]['systems'] == u'СПС'
    assert saved['deleted']['label'] == u'Удалён'
    assert 'name' not in saved['a']


def test_rename_changes_only_exact_membership_and_validation_rejects_typos():
    rows = [dict(groups=u'А, АБ, Б, А')]
    core.rename_group(rows, u'А', u'Новое')
    assert rows[0]['groups'] == u'Новое, АБ, Б'
    groups = [dict(name=n) for n in [u'Новое', u'АБ', u'Б']]
    core.validate(rows, groups)
    with pytest.raises(ValueError):
        core.validate(rows, [dict(name=u'Новое')])
    with pytest.raises(ValueError):
        core.validate([], [dict(name='A'), dict(name='A')])
    with pytest.raises(ValueError):
        core.validate([], [dict(name=' ')])


def test_legend_name_is_a_valid_revit_name():
    assert core.legend_name(dict(name=u'СПС: корпус [1]')) == u'УГО - СПС корпус 1'


def test_shared_token_parser_keeps_default_normalization():
    from lowlife.slab_marks_core import split_words
    assert split_words(u'ДЫМ; Ёлка, ДЫМ') == [u'дым', u'елка']
    assert core.tokens(u'СПС; СОУЭ, СПС') == [u'СПС', u'СОУЭ']


def test_revit_registry_imports_datastorage_from_extensible_storage():
    path = Path(__file__).parents[1] / 'lib/lowlife/ugo_revit.py'
    tree = ast.parse(path.read_text(encoding='utf-8'))
    imports = {(node.module, alias.name)
               for node in tree.body if isinstance(node, ast.ImportFrom)
               for alias in node.names}
    assert ('Autodesk.Revit.DB.ExtensibleStorage', 'DataStorage') in imports
    assert ('Autodesk.Revit.DB', 'DataStorage') not in imports


def test_portable_preset_round_trip_and_existing_project_priority():
    group = dict(name=u'Схема', id='old', items=['item'], view_uid='view', systems=u'А')
    rows = [dict(uid='model', name=u'Датчик : Дым', groups=u'Схема', label=u'Извещатель'),
            dict(name='unused', label='unused')]
    preset = core.make_profile(rows, [group], u'Текст')
    assert len(preset['rows']) == 1
    assert set(preset['rows'][0]) == {'name', 'label', 'systems', 'groups'}
    assert preset['groups'] == [dict(name=u'Схема', systems=u'А')]
    data = dict(groups=[], rows={})
    core.seed_profile(data, preset)
    assert data['groups'][0]['id'] != 'old'
    assert data['groups'][0]['items'] == []
    assert 'view_uid' not in data['groups'][0]
    assert data['text_name'] == u'Текст'
    data['groups'][0]['name'] = 'edited'
    core.seed_profile(data, preset)
    assert data['groups'][0]['name'] == 'edited'
    missing = core.match_catalog([], data['rows'])
    assert not missing[0]['available']
    assert core.make_profile(missing, preset['groups'], u'Текст') == preset
    found = core.match_catalog([('new', u'ДАТЧИК : Дым')], data['rows'])
    assert len(found) == 1 and found[0]['uid'] == 'new'
    assert found[0]['label'] == u'Извещатель'


def test_match_preserves_live_ids_and_prioritizes_names_over_suffixes():
    saved = {'a': dict(name='old', label='custom'),
             'b': dict(name=u'Х_Датчик дыма : A', label='B')}
    catalog = [('a', 'renamed'), ('c', u'У_Датчик дыма : A'),
               ('d', u'Х_Датчик дыма : A')]
    rows = core.match_catalog(catalog, saved)
    assert [r['label'] for r in rows] == ['custom', catalog[1][1], 'B']
    rows = core.match_catalog(catalog[:2], saved)
    assert rows[1]['label'] == catalog[1][1]
    assert rows[2]['proposal']['uid'] == 'c' and not rows[2]['available']
    core.resolve_proposal(rows, rows[2], 'confirm')
    assert [r['label'] for r in rows] == ['custom', 'B']


def test_unique_descriptive_type_renamed_family_and_ambiguity():
    saved = {'old': dict(name=u'А : Замок магнитный', label='X')}
    catalog = [('new', u'Б : Замок магнитный'), ('other', u'В : Замок магнитный')]
    rows = core.match_catalog(catalog, saved)
    assert rows[-1]['ambiguous'] and not rows[-1]['available']
    assert not any('proposal' in r for r in rows)
    rows = core.match_catalog(catalog, saved, {'new'})
    assert rows[-1]['proposal']['reason'] == 'type' and rows[0]['label'] == catalog[0][1]
    core.resolve_proposal(rows, rows[-1], 'confirm')
    assert rows[0]['label'] == 'X' and len(rows) == 2
    saved['second'] = dict(name=u'Г : Замок магнитный', label='Y')
    rows = core.match_catalog(catalog[:1], saved)
    assert len(rows) == 3 and all(r['ambiguous'] for r in rows[1:])


def test_family_copy_number_does_not_change_type_numbers_or_match_short_codes():
    saved = {'x': dict(name=u'Кнопка1 : Тип 1', label='X')}
    rows = core.match_catalog([('y', u'Кнопка : Тип 1')], saved)
    assert rows[-1]['proposal']['reason'] == 'family' and rows[0]['label'] != 'X'
    core.resolve_proposal(rows, rows[-1], 'confirm')
    assert rows[0]['label'] == 'X' and len(rows) == 1
    for name in (u'Кнопка : Тип 2', u'Другое : Тип 1'):
        missing = core.match_catalog([('y', name)], saved)[-1]
        assert not missing['available'] and 'proposal' not in missing


def test_engineering_defaults_fill_only_unassigned_live_types():
    saved = {'live': dict(name='A', label=''),
             'preset-0': dict(name=u'Ёж_1 : Тип', label=u'Из шаблона', groups='G')}
    defaults = dict(saved, new=dict(label='default'), other=dict(label='extra'))
    rows = core.match_catalog([('live', 'A'), ('new', u'еж 1 : тип'), ('other', 'C')],
                              saved, {'live', 'new', 'other'}, defaults)
    assert [r['label'] for r in rows] == ['', u'Из шаблона', 'extra']
    assert rows[1]['groups'] == 'G'
    assert 'matched' not in saved['preset-0']


def test_preset_does_not_bind_even_exact_names_to_linear_details():
    name = u'Узел : Тип'
    rows = core.match_catalog([('line', name)], {'old': dict(name=name, label='X')}, set())
    assert rows[0]['label'] == name
    assert not rows[1]['available'] and rows[1]['label'] == 'X'


@pytest.mark.parametrize('bad_row', [dict(name='A'), dict(name=None, label='X'),
                                     dict(name='A', label='X', systems=123)])
def test_invalid_preset_does_not_partially_seed_registry(bad_row):
    data = dict(groups=[], rows={})
    preset = dict(version=1, groups=[dict(name='G')], rows=[bad_row])
    with pytest.raises(ValueError):
        core.seed_profile(data, preset)
    assert data == dict(groups=[], rows={})


def test_preset_import_discards_external_ids_and_status_flags():
    data = dict(groups=[], rows={})
    core.seed_profile(data, dict(version=1, groups=[dict(name='G', view_uid='v')],
                               rows=[dict(name='A', label='', uid='old', matched='old', groups='G')]))
    row = data['rows']['preset-0']
    assert 'uid' not in row and 'matched' not in row and row['label'] == ''
    assert 'view_uid' not in data['groups'][0]
