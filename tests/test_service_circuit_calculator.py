# -*- coding: utf-8 -*-
import pytest

from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_adapters import CircuitRecord
from lowlife.service_circuit_calculator import calculate_circuit_paths


def test_scs_shaft_exclusion_is_configurable_and_does_not_change_other_networks():
    from lowlife.service_circuit_runtime import build_document_graph
    from lowlife.service_circuit_adapters import SCS_NETWORK
    line = dict(id=1, network="data", workset="SCS", p0=(-3, 0, 0), p1=(0, 0, 0), install="tray")
    curves = [line, dict(line, id=2, p0=(0, 0, 12), p1=(3, 0, 12))]
    shafts = [(99, (-1, -1, -1), (1, 1, 14))]
    for exclude, count in [(u"СПЗ", 2), (u"", 1)]:
        graph = build_document_graph(None, curves=curves, shafts=shafts,
                                     shaft_names={99: u"Test_СПЗ"},
                                     options={"shaft_margin": 0, "scs_excluded_shafts": exclude})
        assert len(set(graph.networks[SCS_NETWORK].components.values())) == count
        assert len(set(graph.networks["data"].components.values())) == 1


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
