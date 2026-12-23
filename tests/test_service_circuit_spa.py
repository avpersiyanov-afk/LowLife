# -*- coding: utf-8 -*-
import pytest

from lowlife.service_circuit_adapters import CircuitRecord
from lowlife.service_circuit_calculator import (
    assigned_spa_branch, calculate_circuit_paths, calculate_shared_drop)
from lowlife.service_circuit_graph import build_graph, shared_run
from lowlife.service_circuit_lengths import apply_route_stock


def test_spa_branch_counts_assigned_mezzanine_once_and_shares_terminal_drop():
    c = CircuitRecord(u"СПА", 1, 10, [11, 12], "sequence")
    c.network, c.workset_id, c.route_ids = "fire", 8, [21, 22]
    c.level_ids = {10: 1, 11: 2, 12: 2}
    pts = {10: (0, 0, 0), 11: (10, 1, 7), 12: (10, 2, 6)}
    g = build_graph([])
    g.mezzanines = {frozenset((1, 2))}
    edge = dict(id=21, workset_id=8, level_id=1, host_z=0, network="fire",
                install="pipe", workset=u"СПА", p0=(0, 0, 0), p1=(5, 0, 0))
    g.route_lines = {21: edge, 22: dict(edge, id=22, level_id=2, host_z=10,
                                       p0=(5, 0, 10), p1=(10, 0, 10))}
    limits = (3, 5)
    row = assigned_spa_branch(c, g, pts, limits, {})
    assert set(row["junction"]) == {21, 22}
    assert row["shared_drop"] == [22]
    assert row["length"] == pytest.approx(26)
    assert row["vertical"] == (10, 4)
    apply_route_stock(row, 15)
    assert row["adjusted"].total == pytest.approx(26 * 1.15)
    full = assigned_spa_branch(c, g, pts, limits, {"shared_drop": "no"})
    assert full["length"] == pytest.approx(34)
    assert not assigned_spa_branch(c, g, pts, limits, {"assigned_transition": 0})
    g.mezzanines.clear()
    assert not assigned_spa_branch(c, g, pts, limits, {})


def test_spa_local_route_cannot_cross_another_workset_or_floor():
    c = CircuitRecord(u"СПА", 7, 1, [2])
    c.network, c.workset_id, c.level_ids = "fire", 8, {1: 5, 2: 5}
    base = dict(id=11, level_id=5, workset_id=8, install="pipe", p0=(0, 0, 0), p1=(5, 0, 0))
    last = dict(base, id=13, p0=(8, 0, 0), p1=(12, 0, 0))
    for ws, level, allowed in ((8, 5, True), (9, 5, False), (8, 6, False)):
        mid = dict(base, id=12, workset_id=ws, level_id=level, p0=base["p1"], p1=last["p0"])
        h = build_graph([base, mid, last])
        args = (h, (1, 1, 0), (11, 1, 0), 2, 2, c.attachment_scope(1), c.attachment_scope(2))
        assert bool(shared_run(*args, workset=8, level=5)) == allowed
        assert not shared_run(*args, workset=8, level=5, assigned=[11, 13])


def test_spa_opposite_arms_require_a_real_shared_stem():
    c = CircuitRecord(u"СПА", 7, 1, [2])
    c.network, c.auxiliary, c.workset_id = "fire", True, 8
    c.level_ids = {1: 5, 2: 5}
    h = build_graph([dict(id=11, level_id=5, workset_id=8, install="pipe",
                          p0=(0, 0, 0), p1=(10, 0, 0))])
    pts = {1: (1, -1, 2), 2: (1, 1, 2)}
    row = calculate_circuit_paths(h, [c], pts)[0]
    assert calculate_shared_drop(h, row, pts)["length"] == pytest.approx(2)
    pts[2] = (1, 1, -1)
    assert not calculate_shared_drop(h, row, pts)
    pts[2] = pts[1]
    assert not calculate_shared_drop(h, row, pts)


def test_vertical_actuator_pair_needs_short_projection_and_real_drop():
    c = CircuitRecord(u"СПА", 7, 1, [2])
    c.auxiliary = True
    pts = {1: (2, 0, 2), 2: (2, 0, 4)}
    for slope, expected in ((0.1, True), (2, False)):
        g = build_graph([dict(id=8, p0=(0, 0, 0), p1=(10, 0, slope), install="pipe")])
        r = calculate_circuit_paths(g, [c], pts)[0]
        local = calculate_shared_drop(g, r, pts, limits=(2, 5))
        assert bool(local) == expected
        if local:
            assert local["length"] == pytest.approx(2)


def test_spa_main_uses_one_drop_for_module_group_only_on_same_run():
    c = CircuitRecord(u"СПА", 1, 10, [11, 12, 13], "sequence")
    c.network, c.workset_id, c.route_ids, c.main_loop = "fire", 8, [21], True
    c.level_ids = {key: 1 for key in [10, 11, 12, 13]}
    line = dict(id=21, workset_id=8, level_id=1, install="pipe", p0=(0, 0, 5), p1=(20, 0, 5))
    g = build_graph([line])
    pts = {10: (0, 0, 5), 11: (10, 0, 1), 12: (11, 0, 2), 13: (20, 0, 5)}
    row = calculate_circuit_paths(g, [c], pts)[0]
    assert row["length"] == pytest.approx(34)
    g.spa_tap_limit = 1.5
    row = calculate_circuit_paths(g, [c], pts)[0]
    assert row["tap_legs"] == [(11, 12, [21])]
    assert row["length"] == pytest.approx(28)
    assert row["vertical"] == (4, 4)
    assert row["ordered_pairs"] == [(10, 11), (11, 12), (12, 13)]
    c.route_ids = [33]
    assert calculate_circuit_paths(g, [c], pts)[0]["length"] == pytest.approx(34)
    c.route_ids = [21]
    g.spa_tap_limit = .5
    assert calculate_circuit_paths(g, [c], pts)[0]["length"] == pytest.approx(34)


def test_return_runs_preserve_traversed_length():
    from lowlife.service_circuit_review import return_runs
    c = CircuitRecord(u"СПА", 1, 10, [11, 12], "sequence")
    c.main_loop = True
    graph = build_graph([dict(id=4, p0=(0, 0, 0), p1=(30, 0, 0), install="pipe")])
    pts = {10: (0, 0, 0), 11: (30, 0, 0), 12: (10, 0, 0)}
    row = calculate_circuit_paths(graph, [c], pts)[0]
    assert return_runs(row) == [(11, pytest.approx(6.096))]
    assert row["length"] == pytest.approx(50)


def test_panel_selection_empty_mixed_and_no_indirect_outputs(monkeypatch):
    from types import SimpleNamespace
    import sys
    from lowlife.service_circuit_runtime import panel_circuit_ids
    a, b = [SimpleNamespace(Id=SimpleNamespace(IntegerValue=i)) for i in (1, 2)]
    first = SimpleNamespace(Id=SimpleNamespace(IntegerValue=3), BaseEquipment=a)
    second = SimpleNamespace(Id=SimpleNamespace(IntegerValue=4), BaseEquipment=b)
    doc = SimpleNamespace(GetElement={1: a, 2: b, 3: first}.get)
    def systems(item):
        if item is a:
            return [], [first, second]
        return ([first], [second]) if item is b else ([], [])
    fake = SimpleNamespace(_systems=systems)
    monkeypatch.setitem(sys.modules, "lowlife.level_assign", fake)
    assert panel_circuit_ids(doc, []) == set()
    assert panel_circuit_ids(doc, [3, 4]) == set()
    assert panel_circuit_ids(doc, [1, 3]) == {3}
    assert panel_circuit_ids(doc, [1, 2, 1]) == {3, 4}
