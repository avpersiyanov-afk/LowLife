# -*- coding: utf-8 -*-
from lowlife.service_circuit_graph import build_graph, find_path


def test_shaft_type_matches_mixed_alphabets_without_widening_filter():
    from lowlife.service_circuit_risers import shaft_matches_type
    assert shaft_matches_type(u"AB_ CБ", [u"СБ"])
    assert shaft_matches_type(u"AB_ СС", [u"cc"])
    assert not shaft_matches_type(u"AB_ CБ", [u"СС", ""])


def test_sibling_route_family_requires_same_pattern_and_known_discipline():
    from lowlife.service_circuit_runtime import route_family
    families = {"net_data": ("data", {"Line": "pipe"}),
                "net_fire": ("fire", {"Line": "tray"})}
    siblings = set()
    assert route_family("abc_net_data_20", "SCS", families, siblings)[0] == "data"
    assert route_family("abc_net_aux_20", "SCS", families, siblings) == families["net_data"]
    assert route_family("abc_net_aux_20", "SPS", families, siblings) == families["net_fire"]
    assert not route_family("other_net_aux_20", "SCS", families, siblings)
    assert not route_family("abc_net_aux_20", "", families, siblings)
    assert not route_family("abc_net_aux_20", "SCS", families, set())
    assert route_family("abc_net_fire_20", "SCS", families, siblings)[0] == "fire"

def test_graph_keeps_shared_edge_and_length():
    curves = [
        {"id": 1, "p0": (0, 0, 0), "p1": (10, 0, 0), "length": 10, "install": "tray"},
        {"id": 2, "p0": (10, 0, 0), "p1": (20, 0, 0), "length": 10, "install": "tray"},
    ]
    graph = build_graph(curves, 0.01)
    path = find_path(graph, (0, 0, 0), (20, 0, 0))
    assert path.node_ids[0] == (0, 0, 0)
    assert path.length == 20


def test_crossing_route_lines_must_share_a_3d_point():
    lines = [{"id": 1, "p0": (-5, 0, 0), "p1": (5, 0, 0)},
             {"id": 2, "p0": (0, -5, 0), "p1": (0, 5, 0)},
             {"id": 3, "p0": (1, -5, 1), "p1": (1, 5, 1)}]
    g = build_graph(lines, intersections=True)
    assert find_path(g, (-5, 0, 0), (0, 5, 0)).length == 10
    assert find_path(g, (-5, 0, 0), (1, 5, 1)).length is None
    assert find_path(build_graph(lines), (-5, 0, 0), (0, 5, 0)).length is None


def test_reject_invalid_lengths_before_search():
    import pytest
    for value in (-1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            build_graph([{"id": 5, "p0": (1, 0, 0), "p1": (0, 0, 0), "length": value}])


def test_same_host_step_uses_height_not_coordinate_order():
    from lowlife.service_circuit_risers import offset_edges
    a = {"id": 1, "p0": (0, 0, 4), "p1": (10.000001, 0, 4), "host_z": 0, "workset": 7}
    b = {"id": 2, "p0": (10, 0, 9), "p1": (15, 0, 9), "host_z": 0, "workset": 7}
    steps = offset_edges([a, b])
    assert len(steps) == 1
    assert steps[0]["length"] == 5
    assert not offset_edges([a, dict(b, host_z=4)])
    assert not offset_edges([a, dict(b, workset=8)])
    assert not offset_edges([a, dict(b, p0=(10.1, 0, 9))])


def test_rounding_at_vertical_limit_does_not_drop_device():
    from lowlife.service_circuit_graph import attachment_options
    g = build_graph([{"id": 8, "p0": (0, 0, 9.842519685), "p1": (10, 0, 9.842519685)}])
    assert attachment_options(g, (2, 0, 0), 1, 3 / 0.3048)
    assert not attachment_options(g, (2, 0, -0.01), 1, 3 / 0.3048)
