import pytest

from lowlife.service_circuit_graph import build_graph
from lowlife.service_circuit_adapters import CircuitRecord
from lowlife.service_circuit_calculator import calculate_circuit_paths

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
