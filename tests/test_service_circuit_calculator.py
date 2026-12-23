# -*- coding: utf-8 -*-
import pytest

from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_adapters import CircuitRecord
from lowlife.service_circuit_calculator import calculate_circuit_paths


@pytest.mark.parametrize("kind,expected", [
    ("SCS", 31), ("SPS", 32), ("SOUE", 32), (u"СПА", 32),
    ("SKUD", 31), (u"СОТС", 31), (u"АУГПТ", 31), (u"РФ", 31)])
def test_shaft_is_selected_by_system_even_on_assigned_fire_lines(kind, expected):
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord(kind, 1, 10, [11])
    c.network, c.route_ids = "fire", [1]
    line = dict(id=1, network="fire", workset=kind, p0=(0, 0, 0), p1=(20, 0, 0), install="tray")
    curves = [line, dict(line, id=2, p0=(0, 0, 12), p1=(20, 0, 12))]
    shafts = [(30+i, (i*4-1, -1, -1), (i*4+1, 1, 14)) for i in (1, 2, 3)]
    graph = build_document_graph(None, curves=curves, shafts=shafts, circuits=[c],
                                 shaft_names={31: u"Test_CБ", 32: u"Test_СПЗ", 33: u"Test_CC"},
                                 options={"shaft_margin": 0, "system": "auto"})
    row = calculate_circuit_paths(graph.networks[c.network], [c], {10: (0, 0, 0), 11: (0, 0, 12)})[0]
    assert set(row["paths"][0].edge_ids) == {1, 2, expected}


def test_only_security_and_shared_lines_for_access_control():
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord("SKUD", 1, 1, [2])
    c.network = "security"
    curves = [dict(id=i, network="security", workset=ws, p0=(0, i, 0),
                   p1=(5, i, 0), install="pipe")
              for i, ws in enumerate(("SKUD", u"СОТС", u"СПА", 33), 1)]
    graph = build_document_graph(None, curves=curves, circuits=[c], options={"shaft_margin": 0})
    assert {e["id"] for e in graph.networks[c.network].edges.values()} == {1, 4}


def test_branch_counts_only_shared_portions_once_and_preserves_vertical_drops():
    from lowlife.service_circuit_adapters import configure_circuit
    from lowlife.service_circuit_marks import output_values
    from lowlife import service_circuit_lengths as lengths
    g = build_graph([dict(id=4, p0=(0, 0, 0), p1=(20, 0, 0), install="tray")])
    pts = {1: (0, 0, -2), 2: (5, 0, -3), 3: (17, 0, -4)}
    for kind, expected in [("SKUD", 26), ("SCS", 33), (u"СОТС", 26)]:
        c = configure_circuit(CircuitRecord(kind, 10, 1, [2, 3]), kind, {})
        r = calculate_circuit_paths(g, [c], pts)[0]
        assert r["length"] == pytest.approx(expected)
        if kind != "SCS":
            assert r["parts"].tray == 17 and r["parts"].pipe == 9
            lengths.apply_route_stock(r, 15)
            lengths.apply_route_stock(r, 15)
            assert output_values(r)["total"] == pytest.approx(29.9)
            assert r["length"] == 26


def test_no_crossing_through_other_shaft_on_physical_tray_or_retry():
    from lowlife.service_circuit_runtime import build_document_graph
    line = dict(id=1, p0=(-3, 0, 0), p1=(0, 0, 0), install="tray")
    curves = [line, dict(line, id=2, p0=(0, 0, 12), p1=(3, 0, 12))]
    shafts = [(99, (-1, -1, -1), (1, 1, 14))]
    graph = build_document_graph(None, curves=curves, shafts=shafts,
                                 shaft_names={99:u"Test_СПЗ"}, options={"shaft_margin": 0})
    assert len(set(graph.components.values())) == 2
    assert len(set(graph.fire_physical.components.values())) == 1


def test_scoped_retry_uses_connected_run_when_same_floor_stub_is_isolated():
    c = CircuitRecord("SPS", 100, 1, [2])
    c.network, c.workset_id, c.level_ids = "fire", 4, {1:2,2:2}
    g = build_graph([
        dict(id=1, p0=(0,0,0), p1=(20,0,0), level_id=2, workset_id=7, install="tray"),
        dict(id=2, p0=(0,1,0), p1=(2,1,0), level_id=2, workset_id=4, install="tray")])
    r = calculate_circuit_paths(g,[c],{1:(1,.2,0),2:(19,0,0)})[0]
    assert r["status"] == "ok" and r["length"] == pytest.approx(18.2)
    assert r["alternate_attachment"]


def test_branch_prefers_one_component_and_one_feed_for_all_loads():
    g = build_graph([
        dict(id=1, p0=(0,0,0), p1=(10,0,0), install="tray"),
        dict(id=2, p0=(0,2,0), p1=(20,2,0), install="tray")])
    c = CircuitRecord("SKUD",1,10,[11,12],route_mode="branch")
    r = calculate_circuit_paths(g,[c],{10:(0,.1,0),11:(8,.1,0),12:(19,2,0)})[0]
    assert r["length"] == pytest.approx(19 + 1.9 + 1.9)
    assert r["paths"][0].node_ids[0] == r["paths"][1].node_ids[0]


def test_shaft_panel_can_also_feed_an_actual_drawn_line_at_its_level():
    g = build_graph([
        dict(id=1, p0=(0,0,0), p1=(0,0,12), install="shaft", terminals=[(0,0,0)]),
        dict(id=2, p0=(1,0,1), p1=(20,0,1), install="tray")])
    c = CircuitRecord(u"СОТС", 1, 1, [2])
    c.network = "security"
    r = calculate_circuit_paths(g,[c],{1:(0,0,0),2:(20,0,1)})[0]
    assert r["status"] == "ok" and r["length"] == 21


def test_estimated_junction_does_not_substitute_for_a_required_riser():
    from lowlife.service_circuit_risers import junction_candidates
    a = dict(id=1, workset="SPS", network="fire", host_z=0, level_id=11,
             p0=(-5,0,0), p1=(0,0,0), install="pipe")
    b = dict(a, id=2, host_z=10, level_id=12, p0=(0,0,10), p1=(5,0,10))
    graph = build_graph([a, b])
    assert not junction_candidates(graph, {1:a, 2:b}, "SPS", .1, require_shaft=True)


def test_same_level_panel_inside_shaft_prefers_local_graph_to_floor_detour():
    g = build_graph([
        dict(id=1, p0=(0,0,0), p1=(0,0,12), install="shaft", terminals=[(0,0,0)]),
        dict(id=2, p0=(0,0,12), p1=(20,0,12), install="tray"),
        dict(id=3, p0=(20,0,12), p1=(20,0,1), install="shaft"),
        dict(id=4, p0=(1,0,1), p1=(20,0,1), install="tray", level_id=10)])
    c = CircuitRecord(u"СОТС", 1, 1, [2])
    c.network, c.level_ids = "security", {1:10,2:10}
    c.route_ids = [4]
    r = calculate_circuit_paths(g,[c],{1:(0,0,0),2:(20,0,1)})[0]
    assert r["length"] == 21 and r["paths"][0].edge_ids == [4]


def test_cross_storey_controller_can_enter_sb_inside_its_bounds_without_assigned_lines():
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord("SKUD", 1, 10, [11])
    c.network, c.level_ids = "security", {10:1,11:2}
    g = build_document_graph(None, curves=[dict(id=4,workset="SKUD",network="security",
                             level_id=2,p0=(0,0,0),p1=(12,0,0),install="pipe")],
                             shafts=[(8,(-1,-1,-1),(1,1,10))],shaft_names={8:u"Тип_CБ"},
                             circuits=[c], points={10:(0,0,8)}, options={"shaft_margin":0})
    r = calculate_circuit_paths(g.networks[c.network],[c],{10:(0,0,8),11:(12,0,0)})[0]
    assert 8 in r["paths"][0].edge_ids


def test_video_workset_does_not_inherit_scs_or_access_control_route_rules():
    from lowlife.service_circuit_adapters import infer_system
    for kind in ("DATA", "SECURITY"):
        assert infer_system(kind, u"2_СОТ_к1") == u"СОТ"


def test_local_connection_on_same_run_avoids_remote_detour():
    c = CircuitRecord("SKUD", 100, 1, [2])
    g = build_graph([dict(id=i, p0=x, p1=y, install="pipe") for i,x,y in [
        (1,(0,0,0),(100,0,0)),(2,(100,0,0),(100,2,0)),(3,(100,2,0),(0,2,0))]])
    r = calculate_circuit_paths(g,[c],{1:(1,0.2,0),2:(3,1.8,0)})[0]
    assert r["length"] == pytest.approx(4)
    assert r["paths"][0].edge_ids


def test_scs_prefers_host_level_on_both_ends_and_ignores_foreign_system():
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord("SCS", 1, 10, [11])
    c.network = "data"
    c.workset_id = 12
    c.level_ids = {10: 5, 11: 5}
    line = dict(id=1, network="data", workset="SCS", workset_id=12, level_id=5,
                p0=(0, 0, 9), p1=(20, 0, 9), host_z=0, install="tray")
    curves = [line, dict(line, id=2, level_id=4, host_z=-10, p0=(0, 0, -1), p1=(20, 0, -1)),
              dict(line, id=3, workset="other", p0=(0, 0, .1), p1=(20, 0, .1)),
              dict(line, id=4, workset_id=13, p0=(0, 0, 2), p1=(20, 0, 2))]
    points = {10: (1, 0, 0), 11: (18, 0, 0)}
    other = CircuitRecord("SCS", 2, 10, [11])
    other.network, other.workset_id, other.level_ids = "data", 13, c.level_ids
    graph = build_document_graph(None, curves=curves, options={"shaft_margin": 0},
                                 circuits=[c, other], points=points)
    assert other.network == c.network != "data"
    h = graph.networks[c.network]
    assert 3 not in [e["id"] for e in h.edges.values()]
    for group in ([c, other], [other, c]):
        rows = calculate_circuit_paths(h, group, points)
        assert {r["circuit"].circuit_id: r["length"] for r in rows} == {1: 35, 2: 21}
    assert calculate_circuit_paths(h, [c], points, 1, .5)[0]["status"] == "off_route"


def test_scs_device_can_use_its_own_workset_without_moving_the_cabinet():
    from lowlife.service_circuit_adapters import SCS_NETWORK
    c = CircuitRecord("SCS", 1, 10, [11])
    c.network, c.workset_id = SCS_NETWORK, 12
    c.level_ids = {10: 5, 11: 5}
    c.device_worksets = {11: 13}
    h = build_graph([
        dict(id=1, p0=(0, 0, 2), p1=(10, 0, 2), level_id=5, workset_id=12),
        dict(id=2, p0=(10, 0, 2), p1=(10, 2, 2), level_id=5, workset_id=13),
        dict(id=3, p0=(10, 2, 2), p1=(0, 2, 2), level_id=5, workset_id=13)])
    row = calculate_circuit_paths(h, [c], {10: (1, .5, 0), 11: (4, 1.5, 0)})[0]
    assert row["paths"][0].edge_ids == [1, 2, 3]
    assert row["length"] == 22


def test_isolated_device_stub_does_not_hide_connected_circuit_workset():
    from lowlife.service_circuit_adapters import SCS_NETWORK
    c = CircuitRecord("SCS", 1, 10, [11])
    c.network, c.workset_id = SCS_NETWORK, 12
    c.level_ids = {10: 5, 11: 5}
    c.device_worksets = {11: 13}
    h = build_graph([
        dict(id=1, p0=(0, 0, 2), p1=(20, 0, 2), level_id=5, workset_id=12),
        dict(id=2, p0=(19, 1, 1), p1=(20, 1, 1), level_id=5, workset_id=13)])
    row = calculate_circuit_paths(h, [c], {10: (1, 0, 0), 11: (20, 1, 0)})[0]
    assert row["length"] == 24


def test_linked_face_is_not_an_intermediate_storey_for_a_vertical_junction():
    from lowlife.service_circuit_risers import junction_candidates
    first = dict(id=1, p0=(0, 0, 0), p1=(10, 0, 0), host_z=0, level_id=4,
                 workset="SCS", workset_id=7, network="data", install="pipe")
    second = dict(first, id=2, p0=(10, 0, 12), p1=(20, 0, 12), host_z=12, level_id=6)
    face = dict(first, id=3, p0=(100, 0, 4), p1=(110, 0, 4), host_z=4, level_id=None)
    for level, count in [(None, 1), (5, 0)]:
        lines = [first, second, dict(face, level_id=level)]
        assert len(junction_candidates(build_graph(lines), {e["id"]: e for e in lines}, "SCS", .5)) == count


def test_internal_scs_connector_branches_from_the_verified_cabinet_drop():
    from lowlife.service_circuit_calculator import calculate_shared_drop, report_table
    from lowlife.service_circuit_adapters import SCS_NETWORK
    h = build_graph([dict(id=70, p0=(0, 0, 9), p1=(12, 0, 9), install="tray")])
    c = CircuitRecord("SCS", 1, 10, [11])
    c.network = SCS_NETWORK
    pts = {10: (2, .5, 0), 11: (3, 3, 2)}
    original = calculate_circuit_paths(h, [c], pts)[0]
    assert original["status"] == "ok" and original["length"] > 15
    assert not calculate_shared_drop(h, original, pts)
    row = calculate_shared_drop(h, original, pts, inside=True)
    assert row["length"] == pytest.approx(5.5)
    assert row["shared_drop"] == [70]
    assert row["paths"][0].node_ids == [(2, .5, 0), (2, .5, 2), (3, .5, 2), (3, 3, 2)]
    assert u"шкафа" in report_table([row])[1][0][-1]
    c.route_ids = [70]
    assert not calculate_shared_drop(h, original, pts, inside=True)


def _junction_case(start, stop, host, margin=0.5, extra=(), pair=(7, 8), **changes):
    from lowlife.service_circuit_calculator import retry_junctions, report_table
    from lowlife.service_circuit_marks import mark_text, output_values
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord("SCS", 10, 1, [2])
    c.network = "data"
    first = dict(id=7, p0=(0, 0, 0), p1=(10, 0, 0), host_z=0, workset="SCS",
                 workset_id=15, network="data", install="pipe")
    second = dict(first, id=8, p0=start, p1=stop, host_z=host)
    second.update(changes)
    curves = [first, second] + [dict(first, **kw) for kw in extra]
    points = {1: (1, 0, 0), 2: stop}
    doc = build_document_graph(None, curves=curves, options={"shaft_margin": 0})
    h = doc.networks["data"]
    row = calculate_circuit_paths(h, [c], points, .01, .01)[0]
    assert row["status"] == "no_path"
    row["network"] = "data"
    results = {10: row}
    retry_junctions(doc, results, points, (.01, .01), margin)
    assert calculate_circuit_paths(h, [c], points, .01, .01)[0]["status"] == "no_path"
    if results[10]["status"] == "ok":
        result = results[10]
        assert result["junction"] == list(pair)
        assert "J{}-{}".format(*pair) in output_values(result)["route"]
        assert str(pair[0]) in report_table([result])[1][0][-1]
        assert u"оценка" in mark_text(result)
        return result["length"], result["parts"].unknown
    if margin:
        assert report_table([results[10]])[1][0][-1]


def test_junction_retry_requires_one_local_connection_and_real_runs():
    assert _junction_case((10.2, 0, 10), (15, 0, 10), 10) == pytest.approx((24, 10.2))
    assert _junction_case((5, 0, 3), (5, 4, 3), 0) == pytest.approx((11, 3))
    assert _junction_case((5, .04, 13), (5, 4, 13), 10) == pytest.approx((21, 13.04))
    assert _junction_case((5, .1, 0), (5, 4, 0), 0) == pytest.approx((8, .1))


def test_junction_at_a_split_main_counts_the_shared_node_once():
    extra = [dict(id=9, p0=(10, 0, 0), p1=(16, 0, 0))]
    assert _junction_case((9.995, .1, 0), (9.995, 4, 0), 0, extra=extra) == pytest.approx((13.005, .105))
    # A short missing segment may also be the continuation of an elbow.
    elbow = [dict(id=9, p0=(10, 0, 0), p1=(10, -5, 0))]
    assert _junction_case((10, .1, 0), (15, .1, 0), 0, extra=elbow, pair=(8, 9)) == pytest.approx((14.1, .1))


def test_junction_retry_rejects_ambiguous_or_unrelated_geometry():
    for opts in (dict(margin=0), dict(workset_id=16), dict(workset="other"),
                 dict(host_z=None), dict(margin=.1),
                 dict(extra=[dict(id=9, p0=(1, 30, 5), p1=(2, 30, 5), host_z=5)])):
        assert not _junction_case((10.2, 0, 10), (15, 0, 10), 10, **opts)
    assert not _junction_case((0, 0, 10), (10, 0, 10), 10)
    assert not _junction_case((5, .1, 0), (8, .1, 0), 0)
    assert not _junction_case((5, .3, 0), (5, 4, 0), 0)
    assert not _junction_case((5, .1, 3), (5, 4, 3), 0)
    assert not _junction_case((5, .04, 13), (5, 4, 13), 10,
                              extra=[dict(id=9, p0=(0, .08, 0), p1=(10, .08, 0))])

def test_calculate_sequence_path():
    graph=build_graph([{"id":1,"p0":(0,0,0),"p1":(10,0,0),"length":10},{"id":2,"p0":(10,0,0),"p1":(20,0,0),"length":10}])
    c=CircuitRecord("SPS",1,100,[101],"sequence")
    result=calculate_circuit_paths(graph,[c],{100:(0,0,0),101:(20,0,0)})[0]
    assert result["status"]=="ok"
    assert result["length"]==20


def test_shared_run_uses_only_interval_and_both_drops():
    graph = build_graph([{"id": 7, "p0": (0, 0, 0), "p1": (10, 0, 0), "length": 20}])
    circuit = CircuitRecord("SCS", 4, 1, [2, 3])
    points = {1: (3, 0, 6), 2: (7, 0, 2), 3: (5, 0, 1)}
    for _ in range(2):
        row = calculate_circuit_paths(graph, [circuit], points)[0]
        assert row["length"] == 16 + 11
        assert [p.length for p in row["paths"]] == pytest.approx([8, 4])
        assert row["leads"] == [8, 7]


def test_partial_or_distant_devices_never_produce_a_total():
    graph = build_graph([{"id": 1, "p0": (0, 0, 0), "p1": (10, 0, 0)}])
    circuit = CircuitRecord("SCS", 4, 1, [2, 3])
    points = {1: (0, 0, 0), 2: (5, 0, 0)}
    for point, reason in [(None, "missing_endpoint"), ((4, 0, 11), "off_route"),
                          ((4, 6, 0), "off_route")]:
        points[3] = point
        row = calculate_circuit_paths(graph, [circuit], points)[0]
        assert row["status"] == reason
        assert row["failed"] == [3]
        assert row["length"] is None


def test_break_is_not_bridged_by_revit_length_or_nearby_edge():
    from lowlife.service_circuit_calculator import report_table
    graph = build_graph([{"id": 1, "p0": (0, 0, 0), "p1": (5, 0, 0)},
                         {"id": 2, "p0": (6, 0, 0), "p1": (12, 0, 0)}])
    circuit = CircuitRecord("SCS", 4, 1, [2])
    circuit.revit_length = 10
    circuit.path_length = 9
    rows = calculate_circuit_paths(graph, [circuit], {1: (5, 0, 0), 2: (6, 0, 0)})
    assert rows[0]["status"] == "no_path"
    assert rows[0]["gap"] == ((5, 0, 0), (6, 0, 0))
    assert rows[0]["length"] is None
    assert report_table(rows)[1][0][3:7] == ["—", "—", "—", "—"]


def test_coincident_snaps_do_not_replace_custom_path_with_two_leads():
    from lowlife.service_circuit_calculator import report_table
    graph = build_graph([{"id": 1, "p0": (0, 0, 0), "p1": (10, 0, 0)}])
    circuit = CircuitRecord("Security", 4, 1, [2])
    circuit.path_mode = "Custom"
    circuit.path_length = 100
    rows = calculate_circuit_paths(graph, [circuit], {1: (1, 0, 1), 2: (1, 0, 2)})
    assert rows[0]["status"] == "leads_only"
    assert rows[0]["gap"] == [(1, 0, 0)]
    assert report_table(rows)[1][0][3:7] == ["—", "—", "—", "—"]


def test_ring_and_tee_with_tolerance():
    graph = build_graph([{"id": 1, "p0": (-10, 0, 0), "p1": (10, 0, 0)},
                         {"id": 2, "p0": (0, 0.002, 0), "p1": (0, 5, 0), "length": 5}])
    circuit = CircuitRecord("SPS", 4, 1, [2, 3], "sequence", True)
    points = {1: (-5, 0, 0), 2: (0, 5, 0), 3: (5, 0, 0)}
    row = calculate_circuit_paths(graph, [circuit], points)[0]
    assert row["length"] == 30
    assert len(row["paths"]) == 3


def test_nearest_isolated_stub_does_not_hide_connected_run():
    graph = build_graph([{"id": 1, "p0": (0, 0, 0), "p1": (20, 0, 0)},
                         {"id": 2, "p0": (0, 1, 0), "p1": (2, 1, 0)}])
    circuit = CircuitRecord("SCS", 4, 1, [2])
    row = calculate_circuit_paths(graph, [circuit], {1: (1, 1, 1), 2: (18, 0, 0)})[0]
    assert row["paths"][0].edge_ids == [1]
    assert row["length"] == 19

def test_shaft_connects_levels_and_preserves_installation():
    from lowlife.service_circuit_risers import shaft_edges
    curves = [{"id": 1, "p0": (0, 0, 0), "p1": (20, 0, 0), "install": "tray"},
              {"id": 2, "p0": (0, 0, 12), "p1": (20, 0, 12), "install": "pipe_open"}]
    shafts = [(9, (9, -1, 0), (11, 1, 12))]
    graph = build_graph(curves + shaft_edges(curves, shafts, 0))
    c = CircuitRecord("SCS", 1, 1, [2])
    row = calculate_circuit_paths(graph, [c], {1: (0, 0, 0), 2: (20, 0, 12)})[0]
    assert row["length"] == 32
    assert row["paths"][0].edge_ids == [1, 9, 2]
    parts = row["parts"]
    assert (parts.tray, parts.pipe_open, parts.unknown) == (10, 10, 12)
    assert not shaft_edges(curves, [(9, (9, -1, 0), (11, 1, 5))], 0)


def test_loop_order_and_duplicate_addresses():
    from lowlife.service_circuit_adapters import configure_circuit
    c = CircuitRecord("FireAlarm", 1, 1, [2, 3])
    configure_circuit(c, "SPS", {2: "1.1.2", 3: "1.1.1"}, True)
    assert c.device_ids == [3, 2] and c.ring and c.route_mode == "sequence"
    configure_circuit(c, "SOUE", {2: "1.1.1", 3: "1.1.1"}, False)
    assert c.order_error


def test_prefer_real_run_to_coincident_projections():
    graph = build_graph([{"id": 8, "p0": (0, 0, 0), "p1": (-3, 0, 0)},
                         {"id": 9, "p0": (0, 3, 0), "p1": (6, 3, 0)}])
    row = calculate_circuit_paths(graph, [CircuitRecord("SCS", 9, 1, [2])],
                                  {1: (1, 0, 0), 2: (2, 0, 0)})[0]
    assert row["length"] == 7
    assert row["paths"][0].edge_ids == [9]


def test_reserve_port_never_gets_a_length():
    graph = build_graph([{"id": 2, "p0": (0, 0, 0), "p1": (1, 0, 0)}])
    c = CircuitRecord("SCS", 1, 1, [2])
    c.reserve = True
    row = calculate_circuit_paths(graph, [c], {1: (0, 0, 0), 2: (1, 0, 0)})[0]
    assert row["status"] == "reserve"
    assert row["length"] is None


def test_shared_nearest_endpoint_does_not_hide_run_on_same_component():
    # A branch ends between two devices. The continuous main is within reach.
    graph = build_graph([{"id": 8, "p0": (0, 0, 0), "p1": (0, 3, 0)},
                         {"id": 9, "p0": (-5, 3, 0), "p1": (5, 3, 0)}])
    c = CircuitRecord("SCS", 1, 1, [2])
    points = {1: (-1, 0, 0), 2: (2, 0, 0)}
    row = calculate_circuit_paths(graph, [c], points)[0]
    assert row["length"] == 9
    assert set(row["paths"][0].edge_ids) == {9}
    assert row["leads"] == [6]
    assert calculate_circuit_paths(graph, [c], points, 2)[0]["status"] == "leads_only"


def test_exact_snap_cannot_be_moved_to_force_a_nonzero_path():
    graph = build_graph([{"id": 8, "p0": (0, 0, 0), "p1": (0, 3, 0)},
                         {"id": 9, "p0": (-5, 3, 0), "p1": (5, 3, 0)}])
    c = CircuitRecord("SCS", 1, 1, [2])
    points = {1: (0, 0, 0), 2: (2, 0, 0)}
    assert calculate_circuit_paths(graph, [c], points)[0]["length"] is None


def test_assigned_route_selects_control_network_and_source_inside_shaft():
    from lowlife.service_circuit_runtime import build_document_graph
    c = CircuitRecord("Controls", 1, 1, [2])
    c.network = "fire"
    c.route_ids = [7]
    points = {1: (1, 0, 0), 2: (20, 0, 20)}
    curves = [{"id": 7, "p0": (0, 0, 20), "p1": (20, 0, 20),
               "network": "control", "install": "tray"}]
    shafts = [(9, (-2, -2, -1), (2, 2, 21))]
    graph = build_document_graph(None, options={"shaft_margin": 0, "system": "auto"},
                                 curves=curves, shafts=shafts, circuits=[c], points=points)
    assert c.network == "control"
    row = calculate_circuit_paths(graph.networks[c.network], [c], points)[0]
    assert row["length"] == pytest.approx(41)
    assert set(row["paths"][0].edge_ids) == {7, 9}
    assert row["parts"].unknown == pytest.approx(21)
    points[1] = (2.1, 0, 0)
    assert calculate_circuit_paths(graph.networks[c.network], [c], points)[0]["length"] is None


def test_mixed_assigned_networks_and_forced_system_do_not_override_choice():
    from lowlife.service_circuit_runtime import build_document_graph
    curves = [{"id": i, "network": k, "p0": (0, 0, 0), "p1": (1, 0, 0)}
              for i, k in [(7, "control"), (8, "security")]]
    for mode, ids in [("auto", [7, 8]), ("SPS", [7])]:
        c = CircuitRecord("SPS", 1, 1, [2])
        c.network, c.route_ids = "fire", ids
        build_document_graph(None, options={"shaft_margin": 0, "system": mode},
                             curves=curves, shafts=[], circuits=[c], points={})
        assert c.network == "fire"


def test_vertical_transition_is_local_to_assigned_ends_and_reported():
    from lowlife.service_circuit_calculator import calculate_assigned_transition, report_table
    c = CircuitRecord("SPS", 1, 1, [2])
    c.network = "fire"
    c.route_ids = [7, 8]
    points = {1: (0, 0, 0), 2: (20, 0, 10)}
    lines = {7: dict(id=7, p0=points[1], p1=(10, 0, 0), workset="SPS",
                     host_z=-1, network="fire", install="pipe"),
             8: dict(id=8, p0=(10.1, 0, 10), p1=points[2], workset="SPS",
                     host_z=9, network="fire", install="pipe")}
    row = calculate_assigned_transition(c, lines, points, (2, 3), 0.2)
    assert row["length"] == pytest.approx(30)
    assert row["parts"].unknown == pytest.approx(10.1)
    assert report_table([row])[1][0][-1]
    assert not calculate_assigned_transition(c, lines, points, (2, 3), 0.05)
    assert not calculate_assigned_transition(c, lines, points, (2, 3), 0)
    for edit in [dict(workset="other"), dict(network="other"), dict(host_z=-1)]:
        changed = {7: lines[7], 8: dict(lines[8], **edit)}
        assert not calculate_assigned_transition(c, changed, points, (2, 3), 0.2)
    c.route_ids = [7]
    assert not calculate_assigned_transition(c, lines, points, (2, 3), 0.2)


def test_two_possible_level_transitions_must_not_be_guessed():
    from lowlife.service_circuit_calculator import calculate_assigned_transition
    c = CircuitRecord("SPS", 1, 1, [2])
    c.network, c.route_ids = "fire", [7, 8]
    lines = {i: dict(id=i, p0=(0, 0, z), p1=(10, 0, z), workset="SPS",
                     host_z=z, network="fire", install="pipe") for i, z in [(7, 0), (8, 10)]}
    points = {1: (1, 0, 0), 2: (9, 0, 10)}
    assert not calculate_assigned_transition(c, lines, points, (1, 1), 0.2)


def test_two_shaft_sources_cannot_substitute_for_a_drawn_run():
    from lowlife.service_circuit_risers import shaft_edges
    lines = [dict(id=7, p0=(0, 0, 20), p1=(20, 0, 20), install="tray")]
    points = {1: (0, 0, 0), 2: (0, 0, 10)}
    links = shaft_edges(lines, [(9, (-2, -2, -1), (2, 2, 21))], 0,
                        sources=list(points.values()))
    graph = build_graph(lines + links)
    row = calculate_circuit_paths(graph, [CircuitRecord("SCS", 1, 1, [2])], points)[0]
    assert row["length"] is None


def test_verified_shared_vertical_drop_counts_only_interval_and_flags_estimate():
    from lowlife.service_circuit_calculator import calculate_shared_drop, report_table
    from lowlife.service_circuit_marks import mark_text, output_values
    graph = build_graph([dict(id=12, p0=(0, 0, 0), p1=(10, 0, 0), install="tray")])
    c = CircuitRecord("Controls", 45, 1, [2])
    points = {1: (3, 1, -2), 2: (3, 1, -6)}
    original = calculate_circuit_paths(graph, [c], points)[0]
    assert original["status"] == "leads_only"
    row = calculate_shared_drop(graph, original, points)
    assert row["length"] == 4
    assert row["parts"].pipe == 4 and row["parts"].tray == 0
    assert row["paths"][0].node_ids == [(3, 1, -2), (3, 1, -6)]
    assert row["leads"] == [0]
    assert row["shared_drop"] == [12]
    _, table, summary = report_table([row])
    assert "12" in table[0][-1]
    assert table[0][13] == u"(0.91, 0.30, -0.61) → (0.91, 0.30, -1.83)"
    assert u"подвод" in summary
    assert "D" in output_values(row)["route"]
    assert u"подвод" in mark_text(row)
    assert original["length"] is None and len(graph.edges) == 1


def test_branch_of_overlapping_leads_follows_drops_and_respects_ring():
    from lowlife.service_circuit_calculator import calculate_shared_drop
    graph = build_graph([dict(id=4, p0=(0, 0, 0), p1=(10, 0, 0))])
    points = {1: (2, 1, -1), 2: (2, 3, -2)}
    c = CircuitRecord("SPS", 1, 1, [2], "sequence", True)
    row = calculate_shared_drop(graph, calculate_circuit_paths(graph, [c], points)[0], points)
    assert [p.length for p in row["paths"]] == [5, 5]
    assert row["length"] == 10


def test_aligned_devices_share_a_branch_even_if_the_junction_is_offset():
    from lowlife.service_circuit_calculator import calculate_shared_drop
    g = build_graph([dict(id=4, p0=(0, 0, 0), p1=(0, 5, 0))])
    c = CircuitRecord("Controls", 2, 1, [2])
    pts = {1: (1, -0.5, 1), 2: (3, -0.5, 2)}
    original = calculate_circuit_paths(g, [c], pts)[0]
    row = calculate_shared_drop(g, original, pts)
    assert row["length"] == 5
    assert row["paths"][0].node_ids == [(1, -0.5, 1), (1, -0.5, 0),
                                       (3, -0.5, 0), (3, -0.5, 2)]
    pts[2] = (-3, -0.5, 2)
    assert not calculate_shared_drop(g, calculate_circuit_paths(g, [c], pts)[0], pts)


def test_shared_anchor_without_shared_segment_never_creates_a_cable():
    from lowlife.service_circuit_calculator import calculate_shared_drop
    g = build_graph([dict(id=4, p0=(0, 0, 0), p1=(10, 0, 0))])
    c = CircuitRecord("Controls", 2, 1, [2])
    for pair in [((1, -1, 1), (1, 1, 1)), ((1, 1, 1), (1, 1, 1)),
                 ((-1, 1, 1), (-2, 2, 2)), ((2, 1, 1), (2, 8, 1))]:
        pts = {1: pair[0], 2: pair[1]}
        row = calculate_circuit_paths(g, [c], pts)[0]
        assert not calculate_shared_drop(g, row, pts)
    c.route_ids = [4]
    pts = {1: (1, 1, 1), 2: (1, 1, 2)}
    assert not calculate_shared_drop(g, calculate_circuit_paths(g, [c], pts)[0], pts)


def test_native_network_retry_cannot_override_assigned_or_completed_routes():
    from lowlife.service_circuit_calculator import retry_system_network
    c = CircuitRecord("Controls", 45, 1, [2])
    c.network = "fire"
    graph = build_graph([])
    graph.networks = {"control": build_graph([dict(id=8, p0=(0, 0, 0), p1=(5, 0, 0))])}
    points = {1: (1, 0, 0), 2: (4, 0, 0)}
    failed = dict(circuit=c, status="off_route", network="fire")
    rows = {45: failed}
    c.route_ids = [7]
    retry_system_network(graph, rows, points, (2, 2))
    assert rows[45] is failed
    c.route_ids = []
    retry_system_network(graph, rows, points, (2, 2))
    assert rows[45]["network"] == "control"
    assert rows[45]["length"] == pytest.approx(3)
    from lowlife.service_circuit_calculator import report_table
    assert report_table([rows[45]])[1][0][-1]
    complete = rows[45]
    retry_system_network(graph, rows, points, (2, 2))
    assert rows[45] is complete


def test_scs_stock_uses_vertical_coefficient_for_drops_and_keeps_raw_graph():
    from lowlife import service_circuit_lengths as lengths
    from lowlife.service_circuit_marks import output_values, mark_text
    from lowlife.service_circuit_calculator import report_table
    c = CircuitRecord("SCS", 1, 10, [11])
    points = {10: (-1, 0, -2), 11: (10, 4, 6)}
    graph = build_graph([
        dict(id=1, p0=(0, 0, 0), p1=(10, 0, 0), install="tray"),
        dict(id=2, p0=(10, 0, 0), p1=(10, 0, 3), install="step"),
        dict(id=3, p0=(10, 0, 3), p1=(10, 4, 3), install="pipe_open")])
    row = calculate_circuit_paths(graph, [c], points)[0]
    assert row["length"] == 23
    assert row.get("lead_vertical") == [5]
    for _ in range(2):
        lengths.apply_scs_stock(row, (1.1, 1.15, 1.2))
    values = output_values(row)
    assert values["tray"] == 11
    assert values["pipe_open"] == pytest.approx(4.6)
    assert values["unknown"] == pytest.approx(3.6)
    assert values["pipe"] == pytest.approx(7.15)
    assert values["total"] == pytest.approx(26.35)
    assert row["parts"].total == 23
    columns, rows, summary = report_table([row])
    assert len(columns) == len(rows[0])
    assert rows[0][3] == "8.03" and "7.01" in rows[0]
    assert "8.03" in mark_text(row)


def test_stock_is_only_for_routed_scs_and_finite_factors():
    from lowlife import service_circuit_lengths as lengths
    assert hasattr(lengths, "apply_scs_stock")
    row = dict(status="ok", circuit=CircuitRecord("SPS", 1, 2, [3]))
    lengths.apply_scs_stock(row, (1.1, 1.2, 1.3))
    assert "adjusted" not in row
    row.update(status="reserve", circuit=CircuitRecord("SCS", 1, 2, [3]))
    lengths.apply_scs_stock(row, (1.1, 1.2, 1.3))
    assert "adjusted" not in row
    row.update(status="ok")
    for bad in (0.9, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            lengths.apply_scs_stock(row, (bad, 1, 1))


def test_scs_mandatory_points_follow_graph_without_changing_other_circuits():
    g = build_graph([dict(id=i, p0=p, p1=q, install="tray") for i, p, q in [
        (1, (0, 0, 0), (10, 0, 0)), (2, (0, 0, 0), (0, 6, 0)),
        (3, (0, 6, 0), (10, 6, 0)), (4, (10, 6, 0), (10, 0, 0))]])
    cs = [CircuitRecord("SCS", i, 1, [2]) for i in range(6)]
    for c, via in zip(cs, ("3", "", "42", "3@2", "2@1, 3@1", "wrong")):
        c.via = via
    rows = calculate_circuit_paths(g, cs, {1: (0, 0, -1), 2: (10, 0, -1)})
    assert rows[0]["length"] == rows[4]["length"] == 24
    assert rows[1]["length"] == 12
    assert sum(rows[0]["leads"]) == 2
    assert all(rows[i]["status"] == "via" and rows[i]["length"] is None for i in (2, 3, 5))
    assert all(1 not in p.edge_ids for p in rows[0]["paths"])
    assert len(g.nodes) == 4


def test_scs_reports_offset_height_and_blocks_disconnected_waypoint():
    from lowlife.service_circuit_calculator import report_table
    g = build_graph([
        dict(id=1, p0=(0, 0, 0), p1=(5, 0, 0), install="tray"),
        dict(id=2, p0=(5, 0, 0), p1=(5, 0, 10), install="step"),
        dict(id=2, p0=(5, 0, 10), p1=(10, 0, 10), install="pipe"),
        dict(id=3, p0=(55, 0, 10), p1=(65, 0, 10), install="pipe")])
    cs = [CircuitRecord("SCS", i, 1, [2]) for i in range(3)]
    cs[0].via = "3"
    cs[1].via = "2"
    rows = calculate_circuit_paths(g, cs, {1: (0, 0, 0), 2: (10, 0, 10)})
    assert rows[0]["status"] == "via"
    assert rows[1]["length"] == rows[2]["length"] == 20
    assert "3.05" in report_table(rows)[1][2][-1]


def test_soue_open_floor_branches_and_spa_ranges():
    from lowlife.service_circuit_adapters import configure_circuit
    c = CircuitRecord("NurseCall", 1, 10, [2, 1, 4, 3])
    configure_circuit(c, "SOUE", {1: "7.1.1", 2: "7.1.2", 3: "7.2.1", 4: "7.2.2"}, True)
    assert not c.ring and not c.order_error
    assert c.pairs == [(10, 1), (1, 2), (10, 3), (3, 4)]
    line = dict(id=1, p0=(0, 0, 0), p1=(10, 0, 0), install="tray")
    row = calculate_circuit_paths(build_graph([line]), [c],
                                  {i: (i, 0, 0) for i in [1, 2, 3, 4, 10]})[0]
    # Common feed 10 -> 3 once, then 3 -> 1, 1 -> 2 and 3 -> 4.
    assert row["length"] == 11
    assert sum(row["branch_legs"]) == row["parts"].total == 11
    spa = CircuitRecord("FireAlarm", 2, 10, [1, 2, 3])
    configure_circuit(spa, u"СПА", {1: "7.1.12", 2: "7.1.8-11", 3: "7.1.7"})
    assert spa.route_mode == "sequence" and spa.device_ids == [3, 2, 1]
    configure_circuit(spa, u"СПА", {1: "7.1.12", 2: "7.1.8-12", 3: "7.1.7"})
    assert spa.order_error


def test_only_sps_can_use_paired_mezzanine():
    from lowlife.service_circuit_risers import mezzanine_pairs
    from lowlife.service_circuit_calculator import calculate_assigned_transition
    pairs = mezzanine_pairs({1: u"АР_Этаж 3", 2: u"АР_Этаж 3 (Антресоль)", 3: u"Этаж 2"})
    assert pairs == {frozenset((1, 2))}
    c = CircuitRecord("SPS", 9, 10, [11], "sequence")
    c.network, c.route_ids = "fire", [1, 2]
    base = dict(id=1, network="fire", level_id=1, host_z=0, workset="SPS",
                p0=(0, 0, 0), p1=(10, 0, 0), install="pipe")
    lines = {1: base, 2: dict(base, id=2, level_id=2, host_z=12, p0=(10, 0, 12), p1=(15, 0, 12))}
    args = (c, lines, {10: (0, 0, 0), 11: (15, 0, 12)}, (1, 2), 0.1)
    assert calculate_assigned_transition(*args, allowed=pairs)["length"] == 27
    assert not calculate_assigned_transition(*args, allowed=set())
    c.system_kind = "SOUE"
    assert not calculate_assigned_transition(*args, allowed=pairs)


def test_expand_addressed_loop_excludes_branch_and_fills_only_known_gaps():
    from lowlife.service_circuit_adapters import expand_loops
    main = CircuitRecord("SPS", 1, 10, [6])
    branch = CircuitRecord("SPS", 2, 1, [4, 2])
    addresses = {i: "1.1.{}".format(i) for i in range(1, 7)}
    addresses[10] = "1"
    expand_loops([main, branch], addresses, {i: "SPS" for i in addresses}, {1})
    assert main.device_ids == [1, 5, 6]
    assert branch.device_ids == [2, 3, 4]
    assert not main.order_error and not branch.order_error


@pytest.mark.parametrize("kind", ["SPS", u"СПА", "SOUE"])
def test_serial_branch_and_trunk_follow_membership_not_numeric_interval(kind):
    from lowlife.service_circuit_adapters import configure_circuit, expand_loops
    from lowlife.service_circuit_adapters import link_circuit_branches
    main = CircuitRecord(kind, 1, 10, [9, 2, 8, 3, 1, 7])
    branch = CircuitRecord(kind, 2, 3, [6, 4, 5])
    addresses = {i: "1.1.{}".format(i) for i in range(1, 10)}
    addresses[10] = "1"
    for c in (main, branch):
        configure_circuit(c, kind, addresses)
    if kind != "SOUE":
        expand_loops([main, branch], addresses, {i: kind for i in addresses}, {3})
    link_circuit_branches([main, branch], addresses)
    assert main.branch_ids == [2]
    assert main.device_ids == [1, 2, 3, 7, 8, 9] and not main.order_error
    assert branch.device_ids == [4, 5, 6] and not branch.order_error
    g = build_graph([dict(id=11, p0=(0, 0, 0), p1=(6, 0, 0), install="pipe"),
                     dict(id=12, p0=(3, 0, 0), p1=(3, 3, 0), install="pipe")], intersections=True)
    pts = {i: (j, 0, 0) for j, i in enumerate([10, 1, 2, 3, 7, 8, 9])}
    pts.update({i: (3, i-3, 0) for i in range(4, 7)})
    rows = calculate_circuit_paths(g, [main, branch], pts)
    assert [row["length"] for row in rows] == [6, 3]


@pytest.mark.parametrize("kind", ["SPS", u"СПА", "SOUE"])
def test_address_is_numeric_within_explicit_circuit_only(kind):
    from lowlife.service_circuit_adapters import configure_circuit
    c = CircuitRecord("FIREALARM", 1, 10, [3, 2, 4])
    configure_circuit(c, kind, {3: "10", 2: "2", 4: "7"})
    assert c.device_ids == [2, 4, 3] and c.route_mode == "sequence" and not c.order_error
    configure_circuit(c, kind, {3: "01", 2: "1", 4: "7"})
    assert c.order_error
    configure_circuit(c, kind, {2: "1.1.1", 3: "1.1.2"})
    assert c.order_error and c.missing_addresses == [4]


def test_empty_address_is_reported_without_using_a_type_code():
    from lowlife.service_circuit_adapters import configure_circuit
    from lowlife.service_circuit_calculator import report_table
    c = CircuitRecord("FIREALARM", 1, 10, [3, 2])
    configure_circuit(c, "SPS", {2: "1.2.2"})
    c.address_fields = [u"Test_Address"]
    row = calculate_circuit_paths(build_graph([]), [c], {})[0]
    assert row["failed"] == [3] and row["length"] is None
    _, table, summary = report_table([row])
    assert u"Test_Address" in summary and u"ID 3" in table[0][-1]


def test_spa_auxiliary_loads_never_sorted_like_loop_modules():
    from lowlife.service_circuit_adapters import configure_circuit
    c = CircuitRecord("Controls", 1, 10, [2, 3])
    configure_circuit(c, u"СПА", {2: "1.1.1", 3: u"Клапан-2"}, auxiliary=True)
    assert not c.order_error and c.route_mode == "branch" and c.device_ids == [2, 3]


def test_overlapping_main_addresses_and_backward_branch_do_not_get_reordered():
    from lowlife.service_circuit_adapters import expand_loops
    main = CircuitRecord("SPS", 1, 10, [6])
    branch = CircuitRecord("SPS", 2, 4, [5, 2])
    addresses = {i: "1.1.{}".format(i) for i in range(1, 7)}
    addresses[10] = "1"
    expand_loops([main, branch], addresses, {i: "SPS" for i in addresses}, {4})
    assert branch.order_error
    assert branch.order_conflicts == [(2, "1.1.2", "1.1.4")]
    addresses[7] = "1.1.6"
    expand_loops([main], addresses, {i: "SPS" for i in addresses}, set())
    assert main.order_error


def test_single_feed_soue_keeps_increasing_pairs_at_either_end():
    g = build_graph([dict(id=10, p0=(0, 0, 0), p1=(10, 0, 0), install="pipe")])
    c = CircuitRecord("SOUE", 10, 1, [2, 3, 4], "sequence")
    points = {1: (10, 0, 0), 2: (2, 0, 0), 3: (5, 0, 0), 4: (9, 0, 0)}
    row = calculate_circuit_paths(g, [c], points)[0]
    assert row["length"] == 8 and row["ordered_pairs"] == [(2, 3), (3, 4), (4, 1)]
    points[1] = (0, 0, 0)
    row = calculate_circuit_paths(g, [c], points)[0]
    assert row["length"] == 9 and row["ordered_pairs"] == [(1, 2), (2, 3), (3, 4)]


def test_building_prefix_keeps_same_number_panels_separate():
    from lowlife.fire_alarm import parse_device_address, parse_panel_address
    from lowlife.service_circuit_adapters import expand_loops, loop_span
    addresses = {1: "E.1.1.1", 2: "E.1.1.2-5", 3: "A.1.1.3", 4: "1.1.3", 10: "E.1"}
    assert parse_panel_address("E.1") is None
    assert parse_device_address("E.1.1.1") is None
    assert loop_span("1.2.3.4") is None
    main = CircuitRecord("SPS", 9, 10, [1])
    expand_loops([main], addresses, {i: "SPS" for i in addresses}, set())
    assert main.device_ids == [1, 2]


def test_nested_memberships_do_not_fill_unrelated_gaps():
    from lowlife.service_circuit_adapters import configure_circuit, expand_loops, link_circuit_branches
    addresses = {i: "1.1.{}".format(i) for i in range(1, 10)}
    addresses[10] = "1"
    main = CircuitRecord("SPS", 1, 10, [1])
    first = CircuitRecord("SPS", 2, 3, [4, 6])
    second = CircuitRecord("SPS", 3, 4, [5])
    records = [main, first, second]
    expand_loops(records, addresses, {i: "SPS" for i in addresses}, {3})
    assert main.device_ids == [1, 2, 3, 7, 8, 9] and first.device_ids == [4, 6]
    for c in records:
        configure_circuit(c, "SOUE", addresses)
    link_circuit_branches(records, addresses)
    assert not main.order_error and not first.order_error and main.branch_ids == [2, 3]
    configure_circuit(main, "SOUE", addresses)
    link_circuit_branches([main, first], addresses)
    assert main.order_error


def test_spa_shared_stem_requires_straight_free_end():
    from lowlife.service_circuit_calculator import calculate_shared_drop
    edge = dict(id=14, p0=(0, 0, 0), p1=(5, 0, 0), install="pipe")
    g = build_graph([edge])
    c = CircuitRecord(u"СПА", 1, 2, [3])
    pts = {2: (6, 1, 1), 3: (7, -1, 2)}
    row = calculate_circuit_paths(g, [c], pts)[0]
    assert row["status"] == "leads_only" and not calculate_shared_drop(g, row, pts)
    c.auxiliary = True
    assert calculate_shared_drop(g, row, pts)["length"] == 6
    bend = build_graph([edge, dict(id=15, p0=(5, 0, 0), p1=(5, 3, 0), install="pipe")])
    assert not calculate_shared_drop(bend, row, pts)
    pts[3] = pts[2]
    assert not calculate_shared_drop(g, row, pts)


def test_addressed_loop_detour_requires_assigned_common_run_on_same_level():
    runs = [dict(id=11, p0=(0, 0, 0), p1=(50, 0, 0), install="pipe", level_id=7),
            dict(id=12, p0=(50, 0, 0), p1=(50, 3, 0), install="pipe", level_id=7),
            dict(id=13, p0=(50, 3, 0), p1=(0, 3, 0), install="pipe", level_id=7)]
    c = CircuitRecord(u"СПА", 4, 1, [2, 3], "sequence")
    c.level_ids = {1: 7, 2: 7, 3: 7}
    c.route_ids = [11]
    points = {1: (1, 0, 0), 2: (5, 0.1, 0), 3: (8, 2.9, 0)}
    row = calculate_circuit_paths(build_graph(runs), [c], points, 4, 2)[0]
    assert row["local_run"] and row["paths"][-1].edge_ids == [11]
    assert row["length"] == pytest.approx(10.1)
    c.route_ids = [12]
    assert calculate_circuit_paths(build_graph(runs), [c], points, 4, 2)[0]["length"] > 80
    c.route_ids = [11]
    c.level_ids[3] = 8
    assert calculate_circuit_paths(build_graph(runs), [c], points, 4, 2)[0]["length"] > 80


def test_branch_counts_vertical_feed_once_and_each_device_drop():
    g = build_graph([dict(id=11, p0=(0, 0, 0), p1=(10, 0, 0), install="pipe")])
    c = CircuitRecord("SKUD", 4, 1, [2, 3], "branch")
    row = calculate_circuit_paths(g, [c], {1: (0, 0, -4), 2: (5, 0, -2), 3: (10, 0, -3)})[0]
    assert row["vertical"] == (4, 5)
    assert row["length"] == 19


def test_scs_shaft_tip_requires_one_free_end_and_confirmed_other_storey():
    from lowlife.service_circuit_risers import shaft_edges
    top = dict(id=19, p0=(0, 0, 10), p1=(8, 0, 10), level_id=8, workset_id=11)
    end = dict(top, id=22, p0=(4, 0, 0), p1=(1.7, 0, 0), level_id=7)
    shaft = (90, (-1, -1, 0), (1, 1, 11))
    links = shaft_edges([top, end], [shaft], 0.5, junction=0.5)
    assert {e["id"] for e in links} == {"J22-90", 90}
    assert not shaft_edges([top, end], [shaft], 0.5, junction=0)
    assert not shaft_edges([top, end], [shaft], 0, junction=1)
    assert not shaft_edges([top, end], [shaft, (91,) + shaft[1:]], 0.5, junction=0.5)
    assert not shaft_edges([top, dict(end, workset_id=10)], [shaft], 0.5, junction=0.5)
    assert not shaft_edges([top, dict(end, level_id=8)], [shaft], 0.5, junction=0.5)
    parallel = dict(end, p0=(1.7, 10, 0))
    assert not shaft_edges([top, parallel], [shaft], 0.5, junction=0.5)
    assert not shaft_edges([top, end, parallel], [shaft], 0.5, junction=0.5)
    assert not shaft_edges([top, end, dict(end, id=23)], [shaft], 0.5, junction=0.5)


def test_high_speaker_tap_does_not_create_a_riser_or_relax_horizontal_limit():
    line = dict(id=10, p0=(0, 0, 0), p1=(10, 0, 0), install="pipe", level_id=7)
    g = build_graph([line])
    g.allow_mezzanine_leads = True
    c = CircuitRecord("SOUE", 10, 1, [2], "sequence")
    c.network = "call"
    pts = {1: (0, 0, 0), 2: (5, 0, 12)}
    assert calculate_circuit_paths(g, [c], pts, 1, 9)[0]["status"] == "off_route"
    c.mezzanine_leads = {2: (7, 13)}
    row = calculate_circuit_paths(g, [c], pts, 1, 9)[0]
    assert row["length"] == 17 and row["high_taps"] == [2]
    assert row["vertical"] == (12, 0)
    pts[2] = (5, 2, 12)
    assert calculate_circuit_paths(g, [c], pts, 1, 9)[0]["status"] == "off_route"
    assert len(g.edges) == 1


def test_diagnostics_show_gap_edges_and_only_eligible_shaft_without_adding_path():
    from lowlife.service_circuit_calculator import diagnose_route
    c = CircuitRecord("SPS", 7, 1, [2])
    h = build_graph([dict(id=21, p0=(0, 0, 0), p1=(10, 0, 0), install="pipe"),
                     dict(id=22, p0=(10, 0, 11), p1=(20, 0, 11), install="pipe")])
    g = build_graph([])
    g.networks = {"fire": h}
    g.shafts = [(70, (9, 0, 0), (12, 1, 12)), (71, (15, 0, 0), (16, 1, 12))]
    g.shaft_groups = {70: u"СБ", 71: u"СПЗ"}
    row = calculate_circuit_paths(h, [c], {1: (0, 0, 0), 2: (20, 0, 11)})[0]
    row["network"] = "fire"
    diagnose_route(g, row, 0)
    assert row["gap_ids"] == [[21], [22]]
    assert row["shaft_check"][1][1] == 71
    assert row["length"] is None
