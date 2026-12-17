from lowlife.service_circuit_risers import direction_for_path, shaft_matches_type

def test_direction_for_path():
    assert direction_for_path([1, 2, 3], {1: 0, 2: 1, 3: 2}) == "up"
    assert direction_for_path([1, 2], {1: 2, 2: 1}) == "down"
    assert direction_for_path([1, 2, 3], {1: 1, 2: 2, 3: 1}) == "up/down"

def test_shaft_type_keyword():
    assert shaft_matches_type("ВИС_СС_СПЗ", ["СС", "СБ", "СПЗ"])
    assert not shaft_matches_type("АР_", ["СС", "СБ", "СПЗ"])


def test_shaft_clearance_is_limited_and_explicit():
    from lowlife.service_circuit_risers import shaft_edges
    curves = [{"p0": (0, 0, z), "p1": (1, 0, z)} for z in (0, 10)]
    shaft = [(1, (0.9, -1, 1), (2, 1, 9))]
    assert not shaft_edges(curves, shaft, 0)
    assert not shaft_edges(curves, shaft, 0, 0.99)
    edges = shaft_edges(curves, shaft, 0, 1.0)
    assert any(e["install"] == "shaft_clearance" and e["p1"][2]-e["p0"][2] == 10 for e in edges)
