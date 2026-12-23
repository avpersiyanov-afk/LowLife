# -*- coding: utf-8 -*-
import pytest

from lowlife.scs_circuits import FT_TO_M
from lowlife.service_circuit_adapters import CircuitRecord
from lowlife.service_circuit_calculator import calculate_circuit_paths, calculate_shared_drop
from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_review import inspect_path, preview_segments


def test_spa_junction_has_real_common_stem_before_splitting():
    c = CircuitRecord(u"СПА", 7, 1, [2])
    c.auxiliary = True
    graph = build_graph([dict(id=11, p0=(0, 0, 0), p1=(10, 0, 0))])
    pts = {1: (-2, -1, 0.5), 2: (-2, 1, -1)}
    r = calculate_circuit_paths(graph, [c], pts)[0]
    assert r["status"] == "leads_only"
    local = calculate_shared_drop(graph, r, pts)
    assert local["length"] == pytest.approx(3.5)
    assert local["shared_drop"] == [11]
    assert local["vertical"] == (0, 1.5)
    c.auxiliary = False
    assert not calculate_shared_drop(graph, r, pts)
    c.auxiliary = True
    pts = {1: (0, -1, 0.5), 2: (0, 1, -1)}
    assert not calculate_shared_drop(graph, calculate_circuit_paths(graph, [c], pts)[0], pts)


def test_detour_uses_leg_before_stock_and_preview_is_limited_to_that_leg():
    c = CircuitRecord(u"СПА", 7, 1, [2, 3], "sequence")
    nodes = [(0, 0, 0), (12, 0, 0), (12, 2, 0), (0, 2, 0), (-10, 2, 0)]
    graph = build_graph([dict(id=i, p0=a, p1=b, install="pipe")
                         for i, (a, b) in enumerate(zip(nodes, nodes[1:]), 1)])
    pts = {1: nodes[0], 2: nodes[3], 3: nodes[4]}
    r = calculate_circuit_paths(graph, [c], pts, 0.1, 0.1)[0]
    legs = inspect_path(r, pts)
    assert len(legs) == 1
    assert legs[0]["metres"] == pytest.approx(26 * FT_TO_M)
    assert legs[0]["axes"] == pytest.approx(2 * FT_TO_M)
    assert len(preview_segments(r, pts, legs[0]["index"])["route"]) == 3
    assert len(preview_segments(r, pts)["route"]) == 4
    c.via = "1,2"
    assert not inspect_path(r, pts)


def test_projected_rise_drop_and_gap_without_phantom_line():
    c = CircuitRecord("SPS", 7, 1, [2])
    h = build_graph([dict(id=21, p0=(0, 0, 2), p1=(10, 0, 2), install="pipe")])
    pts = {1: (0, 1, 0), 2: (10, 0, 0)}
    r = calculate_circuit_paths(h, [c], pts)[0]
    assert set(preview_segments(r, pts)) == {"route", "lead", "up", "down"}
    for status in ("no_path", "off_route", "leads_only"):
        r.update(status=status, gap=[pts[1]], projections=[pts[2]])
        marks = preview_segments(r, pts)
        assert set(marks) == {"gap"}
        assert len(marks["gap"]) == 4
        assert all(abs(a[0] - b[0]) < 1 for a, b in marks["gap"])


def test_spa_relaxed_retry_rejects_foreign_workset_detour_at_common_tap(monkeypatch):
    from lowlife import service_circuit_calculator as calc
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord(u"СПА", 7, 1, [2])
    c.auxiliary, c.network, c.workset_id = True, "fire", 8
    c.level_ids = {1: 5, 2: 5}
    pts = {1: (0, -1, 0), 2: (0, 1.5, 0)}
    nodes = [(0, 0, 0), (20, 0, 0), (20, 1.8, 0), (0, 1.8, 0)]
    lines = [dict(id=i, p0=a, p1=b, network="fire", level_id=5, install="pipe",
                  workset_id=8 if i == 1 else 9)
             for i, (a, b) in enumerate(zip(nodes, nodes[1:]), 1)]
    opts = dict(horizontal=0.5, vertical=1, shaft_margin=0, system="auto", shared_drop="no", junction=0)
    graph = build_document_graph(None, curves=lines, circuits=[c], points=pts, options=opts)
    monkeypatch.setattr(calc, "prepare_document", lambda *args: (graph, [c], pts, {}))
    row = calc.calculate_document(None, opts)[0]
    assert row["status"] == "leads_only" and row["length"] is None
    assert row["rejected_workset"] in (2, 3)
    assert row["gap_ids"] == [[1]]
