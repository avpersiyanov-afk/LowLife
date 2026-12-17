from lowlife.service_circuit_adapters import normalize_system_kind, CircuitRecord

def test_normalize_system_kind_aliases():
    assert normalize_system_kind("СКУД") == "SKUD"
    assert normalize_system_kind("СПС") == "SPS"

def test_circuit_record_accepts_multiple_devices():
    record = CircuitRecord("SKUD", 10, 20, [30, 31], "per_device")
    assert record.device_ids == [30, 31]


def test_workset_precedes_revit_type_and_order_accepts_floor_codes():
    from lowlife.service_circuit_adapters import configure_circuit, infer_system
    assert infer_system("NURSECALL", "2_СОУЭ_к1") == "SOUE"
    assert infer_system("SECURITY", "2_СКУД") == "SKUD"
    assert infer_system("SECURITY", "2_СОТС") != "SKUD"
    c = CircuitRecord("NurseCall", 5, 1, [4, 3])
    configure_circuit(c, "SOUE", {4: "a.3.П1.10", 3: "a.3.П1.9"})
    assert not c.order_error and c.device_ids == [3, 4]
    configure_circuit(c, "SOUE", {4: "a.3.П1.12", 3: "a.3.П1.9"})
    assert c.order_error


def test_soue_allows_floor_change_with_continuous_numbering_only():
    from lowlife.service_circuit_adapters import configure_circuit
    c = CircuitRecord("NurseCall", 5, 1, [4, 3])
    configure_circuit(c, "SOUE", {4: "a.3.1.2", 3: "a.3.П1.1"})
    assert not c.order_error and c.device_ids == [3, 4]
    configure_circuit(c, "SOUE", {4: "a.4.1.2", 3: "a.3.П1.1"})
    assert c.order_error
    configure_circuit(c, "SPS", {4: "1.1.2", 3: "1.2.1"})
    assert c.order_error
