from lowlife.service_circuit_marks import mark_text, mark_key
from lowlife.service_circuit_adapters import CircuitRecord

def test_mark_text_for_failed_route():
    c=CircuitRecord("SPS", 4, 1, [2], "sequence")
    assert mark_text({"circuit":c,"status":"no_path"}) == "4 | ПУТЬ НЕ НАЙДЕН"

def test_mark_key_is_stable():
    assert mark_key("SCS", 4, 10) == "ServiceCircuit:SCS:4:10"


def test_graph_mark_and_parameter_values():
    from lowlife.service_circuit_marks import output_values
    from lowlife.service_circuit_graph import build_graph
    from lowlife.service_circuit_calculator import calculate_circuit_paths
    c = CircuitRecord("SCS", 7, 1, [2])
    c.number = "C-7"
    g = build_graph([{"id": 42, "p0": (0, 0, 0), "p1": (10, 0, 0), "install": "tray"}])
    row = calculate_circuit_paths(g, [c], {1: (0, 0, 0), 2: (10, 0, 0)})[0]
    values = output_values(row)
    assert values["number"] == "C-7" and values["route"] == "42"
    assert values["tray"] == values["total"] == 10
    assert "3.05" in mark_text(row) and "C-7" in mark_text(row)
    assert not output_values({"status": "off_route"})
