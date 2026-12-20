# -*- coding: utf-8 -*-
import pytest
from lowlife import documentation_mapping as mapping


def test_generation_counts_distinct_addresses_and_separates_missing_kits():
    nodes = [('K', '1', 'A', 'Node', 'one')] * 3 + [('K', '2', 'A', 'Node', 'one')]
    devices = [('K', '1', 'A', 'Device', 'type')] * 2 + [
        ('', '2', 'A', 'Device', 'type'), ('Other', '2', 'A', 'Wrong', 'type'),
        ('K', '1', 'B', 'OtherRole', 'type')]
    row, = mapping.propose(nodes, devices)
    assert (row['hits'], row['blank']) == (1, 1)
    assert not row['enabled']
    assert not mapping.approved([row])


def test_generation_does_not_infer_from_designation_alone_without_set():
    row, = mapping.propose([('A', 'x', 'D', 'Reader', 'wall')],
                            [('', 'y', 'D', 'Unrelated', 'camera')])
    assert not row['model_family']
    with pytest.raises(ValueError):
        mapping.approved([dict(row, enabled=True)])


def test_refresh_preserves_manual_changes_and_adds_new_variants():
    nodes = [('K', '1', 'D', 'N', 'Type')]
    first = [('K', '1', 'D', 'F', 'ABC-45')]
    row, = mapping.propose(nodes, first)
    edited = dict(row, enabled=True, model_type='abc')
    proposals = mapping.propose(nodes, first + [('K', '1', 'D', 'Alt', 'new')])
    entries = mapping.merge([edited], proposals)
    assert len(entries) == 2
    assert entries[0]['model_type'] == 'abc' and entries[0]['enabled']
    assert not entries[1]['enabled']
    assert mapping.merge(entries, proposals) == entries
    variants = mapping.approved(entries)['D', 'N', 'Type']
    devices = [('F', 'ABC-45'), ('F', 'other'), ('FF', 'ABC-45')]
    assert mapping.candidates(variants, devices, lambda item: item) == devices[:1]
    assert mapping.candidates(None, devices, lambda item: item) is devices


def test_two_approved_variants_and_all_types():
    rows = [dict(designation='A', node_family='F', node_type='N', enabled=True,
                 model_family=family, model_type=fragment) for family, fragment in [('M', ''), ('Other', 'x')]]
    variants = mapping.approved(rows)['A', 'F', 'N']
    models = [('M', '1'), ('Other', 'X2'), ('Other', '2')]
    assert mapping.candidates(variants, models, lambda x: x) == models[:2]


def test_mapping_store_is_shared_by_project_and_isolated_between_projects():
    assert mapping.store_for('10-A').path() == mapping.store_for('10-B').path()
    assert mapping.store_for('10-A').path() != mapping.store_for('11-A').path()
    assert mapping.store_for('Tower').path() != mapping.store_for('House').path()


def test_type_compatibility_and_quantities_are_independent():
    devices = [("Reader", "R1"), ("Switch", "S1")]
    rules = [[("Reader", "R")], [("Reader", "R")]]
    assert mapping.devices_without_nodes(devices, 2, rules, lambda x: x) == [devices[1]]
    assert mapping.devices_without_nodes(devices, 0, None, lambda x: x) == devices
    assert not mapping.devices_without_nodes(devices, 1, [None], lambda x: x)
    assert len(devices) == len(rules) == 2
