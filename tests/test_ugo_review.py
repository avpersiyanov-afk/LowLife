# -*- coding: utf-8 -*-
"""UGO transfer decisions and real dialog control flow with simulated host modules."""
import copy
import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from lowlife import i18n, ugo_core as core


GROUPS = [dict(name='G', systems='S'), dict(name='H')]
SOURCE = dict(name=u'А_Датчик дыма : A', label=u'Извещатель', systems='S', groups='H')
TARGET = u'Б_Датчик дыма : A'
DEFAULT = dict(label=u'Из базы', systems='B')
CATALOG = [('new', TARGET), ('alt', u'Другой : A'), ('line', u'Линия : A')]


def suggestions():
    return core.match_catalog(CATALOG, {'old': SOURCE}, {'new', 'alt'}, {'new': DEFAULT})


def test_normalized_name_and_live_uid_never_prompt_or_lose_blanks():
    saved = {'old': dict(name=u'Ёж_1 : Тип', label='', groups='H'),
             'live': dict(SOURCE)}
    rows = core.match_catalog([('new', u'еж 1 : тип'), ('live', 'renamed')], saved)
    core.require_reviewed(rows)
    assert rows[0]['matched'] == saved['old']['name'] and rows[0]['label'] == ''
    assert rows[1]['label'] == SOURCE['label']
    assert not core.free_targets(rows)


def test_pending_has_no_transfer_and_blocks_export_even_outside_selected_list():
    before = copy.deepcopy((SOURCE, DEFAULT))
    rows = suggestions()
    assert rows[0]['label'] == DEFAULT['label'] and rows[0]['systems'] == 'B'
    source = rows[-1]
    assert source['uid'] == 'old' and not source['available']
    assert source['proposal'] == dict(uid='new', name=TARGET, reason='family')
    for group in GROUPS:
        assert core.selected_rows(rows, group) == [source]
    with pytest.raises(ValueError):
        core.validate(rows, GROUPS)
    with pytest.raises(ValueError):
        core.make_profile(rows, GROUPS, '')
    assert (SOURCE, DEFAULT) == before


@pytest.mark.parametrize('action,uid', [('confirm', 'new'), ('replace', 'alt')])
def test_decision_transfers_once_and_preset_is_portable(action, uid):
    rows = suggestions()
    old = rows[-1]
    core.resolve_proposal(rows, old, action, 'alt' if action == 'replace' else None)
    assert [r['uid'] for r in rows] == ['new', 'alt', 'line']
    for group in GROUPS:
        assert [r['uid'] for r in core.selected_rows(rows, group)] == [uid]
    if action == 'replace':
        assert rows[0]['label'] == DEFAULT['label'] and rows[0]['systems'] == 'B'
    profile = core.make_profile(rows, GROUPS, 'T')
    assigned = [r for r in profile['rows'] if r['groups'] == 'H']
    assert assigned == [dict(SOURCE, name=dict(CATALOG)[uid])]
    data = dict(rows={}, groups=[])
    core.seed_profile(data, profile)
    core.require_reviewed(core.match_catalog(CATALOG, data['rows'], {'new', 'alt'}))
    with pytest.raises(ValueError):
        core.resolve_proposal(rows, old, 'confirm')


def test_rejection_keeps_original_missing_and_target_independent():
    rows = suggestions()
    before = copy.deepcopy(rows[:-1])
    core.resolve_proposal(rows, rows[-1], 'reject')
    assert rows[:-1] == before
    assert not rows[-1]['available'] and rows[-1]['name'] == SOURCE['name']
    assert core.selected_rows(rows, GROUPS[1]) == [rows[-1]]
    assert SOURCE in core.make_profile(rows, GROUPS, '')['rows']
    assert 'proposal' not in rows[-1]


def test_two_suggestions_protect_reserved_exact_linear_and_occupied_types():
    saved = {'a': dict(SOURCE), 'b': dict(name=u'Кнопка1 : B', label=''),
             'c': dict(name='Exact : C', label='Exact : C'),
             'live': dict(name='D', label='D', systems='S')}
    catalog = CATALOG + [('second', u'Кнопка : B'), ('exact', 'Exact : C'), ('live', 'D')]
    rows = core.match_catalog(catalog, saved, set(dict(catalog)) - {'line'})
    assert list(core.free_targets(rows)) == ['alt']
    first, second = rows[-2:]
    for uid in ('new', 'second', 'exact', 'live', 'line', 'missing', None):
        before = copy.deepcopy(rows)
        with pytest.raises(ValueError):
            core.resolve_proposal(rows, first, 'replace', uid)
        assert before == rows
    core.resolve_proposal(rows, first, 'replace', 'alt')
    with pytest.raises(ValueError):
        core.require_reviewed(rows)
    with pytest.raises(ValueError):
        core.resolve_proposal(rows, second, 'replace', 'alt')
    core.resolve_proposal(rows, second, 'confirm')
    assert rows[3]['label'] == ''
    assert set(core.free_targets(rows)) == {'new'}


def test_stale_target_or_unknown_answer_never_approves():
    rows = suggestions()
    for change in ({'point': False}, {'available': False}, {'name': 'renamed'}, {'uid': 'gone'}):
        changed = copy.deepcopy(rows)
        changed[0].update(change)
        with pytest.raises(ValueError):
            core.resolve_proposal(changed, changed[-1], 'confirm')
    with pytest.raises(ValueError):
        core.resolve_proposal(rows, rows[-1], 'ok')
    assert 'proposal' in rows[-1]


@pytest.fixture
def ui(monkeypatch):
    # Load the actual functions in isolation. No Revit DLLs, WPF or settings files.
    import lowlife
    monkeypatch.setattr(i18n, 'current', lambda: i18n.RU)
    for name in ('clr', 'System', 'System.Collections.Generic', 'System.Windows',
                 'System.Windows.Controls', 'System.Windows.Data', 'Autodesk.Revit.DB',
                 'Autodesk.Revit.DB.ExtensibleStorage', 'lowlife.scs_settings',
                 'lowlife.cloud_io', 'lowlife.room_explication_core', 'lowlife.dialogs',
                 'lowlife.settings_core', 'lowlife.select_list', 'lowlife.ui_theme'):
        stub = MagicMock()
        monkeypatch.setitem(sys.modules, name, stub)
        if name.startswith('lowlife.'):
            monkeypatch.setattr(lowlife, name.split('.')[1], stub, raising=False)

    def load(name):
        path = Path(__file__).parents[1] / 'lib' / 'lowlife' / (name + '.py')
        spec = importlib.util.spec_from_file_location(name, str(path))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    api = load('ugo_revit')
    monkeypatch.setattr(lowlife, 'ugo_revit', api, raising=False)
    return load('ugo_ui')


def test_direct_writes_blocked_before_revit_access(ui):
    rows = suggestions()
    data = dict(rows={r['uid']: r for r in rows})
    with pytest.raises(ValueError):
        ui.api.save(None, data)
    with pytest.raises(ValueError):
        ui.api.build(None, data, GROUPS[0], rows[:1])
    with pytest.raises(ValueError):
        ui.api.build(None, dict(rows={}), GROUPS[0], rows)


def test_dialog_exact_and_ambiguous_never_prompt(ui):
    catalog = [('a', 'A : B'), ('b', TARGET), ('c', TARGET)]
    rows = core.match_catalog(catalog, {'x': dict(name='a : b', label='X'), 'y': SOURCE})
    assert rows[-1]['ambiguous'] and ui._review_matches(rows)
    ui.forms.alert.assert_not_called()


@pytest.mark.parametrize('answer', [0, 1, 2])
def test_review_shows_both_types_and_defaults_before_decision(ui, answer):
    rows = suggestions()
    prompts = []

    def choose(message, title, sub_msg, options):
        prompts.append((message, sub_msg))
        return options[answer]

    ui.forms.alert.side_effect = choose
    ui.select_list.show_dropdown.side_effect = [None, CATALOG[1][1]]
    assert ui._review_matches(rows)
    assert len(prompts) == (2 if answer == 1 else 1)
    assert SOURCE['name'] in prompts[0][0] and TARGET in prompts[0][0]
    assert SOURCE['label'] in prompts[0][1] and DEFAULT['label'] in prompts[0][1]
    core.require_reviewed(rows)
    assigned = [ui.Row(r) for r in rows if r['groups'] == 'H']
    assert len(assigned) == 1
    row = assigned[0]
    assert row.uid == ['new', 'alt', 'old'][answer]
    assert row.available == (answer != 2)
    assert set(row.data()) == {'uid', 'name', 'label', 'systems', 'groups'}


@pytest.mark.parametrize('close', [None, False, 'cancel'])
def test_cancel_after_one_confirmation_never_opens_transaction_or_writes(ui, close):
    saved = {'a': dict(SOURCE), 'b': dict(name=u'Кнопка1 : B', label='Y')}
    original = dict(rows=saved, groups=GROUPS)
    before = copy.deepcopy(original)
    ui.api.load = MagicMock(return_value=original)
    ui.api.catalog = lambda doc, data: core.match_catalog(
        CATALOG + [('second', u'Кнопка : B')], data['rows'])
    answers = iter(['confirm', close])

    def choose(message, **kwargs):
        answer = next(answers)
        if answer == 'cancel':
            return kwargs['options'][-1]
        return kwargs['options'][0] if answer == 'confirm' else answer

    ui.forms.alert.side_effect = choose
    ui.run(MagicMock())
    assert ui.forms.alert.call_count == 2 and original == before
    ui.Transaction.assert_not_called()
    ui.PROFILE.write.assert_not_called()


def test_picker_distinguishes_duplicate_names_and_does_not_guess(ui):
    rows = core.match_catalog([('a', 'X'), ('b', 'X')], {})
    ui.select_list.show_dropdown.side_effect = lambda labels, **kw: labels[1]
    assert ui._pick_unused(rows, 'old') == 'b'
    assert ui._pick_unused([], 'old') is None
    assert ui.select_list.show_dropdown.call_count == 1


def test_reopen_saved_registry_after_rejection_keeps_both_rows(ui):
    rows = suggestions()
    core.resolve_proposal(rows, rows[-1], 'reject')
    saved = {r['uid']: ui.Row(r).data() for r in rows}
    reopened = core.match_catalog(CATALOG, saved, {'new', 'alt'})
    assert ui._review_matches(reopened)
    ui.forms.alert.assert_not_called()
    assert reopened[0]['label'] == DEFAULT['label']
    assert [r['uid'] for r in core.selected_rows(reopened, GROUPS[1])] == ['old']
    assert not reopened[-1]['available']


def test_review_english_reason_and_no_free_replacement(ui, monkeypatch):
    monkeypatch.setattr(i18n, 'current', lambda: i18n.EN)
    rows = core.match_catalog([('t', u'А : Замок магнитный')],
                              {'s': dict(name=u'Б : Замок магнитный', label='')})
    answers = iter(['Replace…', None, 'Confirm'])
    ui.forms.alert.side_effect = lambda *a, **kw: next(answers)
    assert ui._review_matches(rows)
    assert 'Same descriptive type name' in ui.forms.alert.call_args.kwargs['sub_msg']
    assert rows[0]['label'] == '' and ui.Row(rows[0]).status == 'Confirmed'
    ui.select_list.show_dropdown.assert_not_called()


def test_failed_commit_reopens_reviewed_data_without_writing_profile(ui):
    rows = suggestions()
    core.resolve_proposal(rows, rows[-1], 'confirm')
    saved = {r['uid']: ui.Row(r).data() for r in rows}
    data = dict(rows=saved, groups=copy.deepcopy(GROUPS))
    data['groups'][0]['id'] = 'group'
    original = copy.deepcopy(data)
    profile = core.make_profile(rows, GROUPS, 'T')
    ui.api.load = MagicMock(return_value=dict(rows={'old': SOURCE}, groups=GROUPS))
    ui.show = MagicMock(side_effect=[(data, data['groups'][0], [saved['new']], profile), None])
    ui.api.build = MagicMock(side_effect=lambda doc, d, g, rs: g.update(view_uid='rolled-back'))
    ui.api.save = MagicMock()
    tx = ui.Transaction.return_value.__enter__.return_value
    tx.Commit.return_value = 'Failed'
    ui.run(MagicMock())
    tx.Commit.assert_called_once()
    assert ui.show.call_count == 2 and ui.show.call_args.args[1] == original
    ui.PROFILE.write.assert_not_called()
