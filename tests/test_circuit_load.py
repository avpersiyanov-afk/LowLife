import io
import os

from lowlife.circuit_load import summarize, equipment_type_summary, filter_records, conductor_parts, voltage_drop


def test_unassigned_circuit_skips_length_and_keeps_load():
    from lowlife.circuit_load import circuit_length_m, apply_mode

    class Unassigned(object):
        BaseEquipment = None

        @property
        def Length(self):
            raise AssertionError("Revit cannot compute Length without a panel")

    length = circuit_length_m(Unassigned())
    assert length is None
    row = apply_mode(dict(source_voltage=24, source_load=12, source_current=0.5,
                          length_m=length, conductor={"section_mm2": 1.5},
                          resistance=0.018, ampacity_a=None, equipment=[]))
    assert row["load_va"] == 12
    assert row["voltage_drop_v"] is None
    assert row["voltage_drop_pct"] is None


def test_summarize_load_and_limits():
    rows = [{"load_va": 2300, "reserve_a": -2, "voltage_drop_pct": 6},
            {"load_va": 1000, "reserve_a": 3, "voltage_drop_pct": 2}]
    assert summarize(rows) == {"count": 2, "load_va": 3300, "overloaded": 1, "drop_over_5": 1}


def test_equipment_types_and_filtering():
    rows = [{"number": "L1", "panel": "ЩР-1", "name": "Освещение", "equipment": [
        {"category": "Электрические приборы", "type": "Светильник"},
        {"category": "Электрические приборы", "type": "Светильник"}]}]
    assert equipment_type_summary(rows[0]["equipment"]) == u"Электрические приборы / Светильник (2)"
    assert filter_records(rows, u"светильник") == rows
    assert filter_records(rows, u"нет такого") == []


def test_load_window_uses_manager_navigation_and_load_controls():
    import xml.etree.ElementTree as ET
    root = os.path.dirname(os.path.dirname(__file__))
    path = os.path.join(root, "LowLife.tab", "ToolsCables.panel", "CircuitLoad.pushbutton", "script.py")
    with io.open(path, "r", encoding="utf-8") as stream:
        assert "circuit_manager_ui.show(revit.uidoc, load_settings=" in stream.read()
    layout = ET.parse(os.path.join(root, "lib", "lowlife", "xaml", "circuit_manager.xaml"))
    key = "{http://schemas.microsoft.com/winfx/2006/xaml}Name"
    controls = {e.get(key): e for e in layout.iter() if e.get(key)}
    assert controls["loadPane"].get("Visibility") == "Collapsed"
    assert [controls[name].get("Grid.Column", "0")
            for name in ("panelPane", "circuitPane", "loadPane")] == ["0", "2", "4"]
    assert controls["circuits"].get("SelectionMode") == "Extended"
    hidden = {col.get("Binding") for col in controls["circuits"].iter()
              if col.get("Visibility") == "Collapsed"}
    assert hidden == {"{Binding Kind}", "{Binding Id}"}
    assert {"panels", "searchBox", "loads", "loadMode", "equipment", "loadLimits", "loadCable"} <= set(controls)


def test_load_readings_keep_zero_and_small_estimated_currents():
    from lowlife.circuit_load import reading_text
    assert reading_text(None, True) == u"—"
    assert reading_text(0) == "0"
    assert reading_text(0.0003, True) == u"≈ 0.0003"


def test_copper_conductor_and_voltage_drop():
    conductor = conductor_parts(u"ВВГнг-LS 3x2,5мм²")
    assert conductor["mark"] == u"ВВГнг-LS 3x"
    assert conductor["section_mm2"] == 2.5
    result = voltage_drop(10, 20, 2.5, 230)
    assert round(result["volts"], 3) == 2.88


def test_no_voltage_or_conductor_does_not_invent_values():
    from lowlife.circuit_load import voltage_drop, conductor_parts
    assert voltage_drop(10, 20, None, None) == {"volts": None, "percent": None}
    assert conductor_parts(u"")["section_mm2"] is None


def test_selected_circuit_builds_bindable_equipment_rows():
    from lowlife.circuit_load import equipment_rows
    rows = equipment_rows({"equipment": [{"category": "Приборы", "type": "Светильник", "voltage_v": 230, "current_a": 1.2, "power_w": 276, "name": "L-01", "id": 10}]})
    assert rows[0].Category == "Приборы"
    assert rows[0].Type == "Светильник"
    assert rows[0].Power == 276


def test_family_parameter_rules():
    from lowlife.circuit_load import family_parameter_rules
    assert family_parameter_rules("Светильник=Мощность расчетная\nРозетка=Power") == {"светильник": "Мощность расчетная", "розетка": "Power"}


def test_wire_diameter_is_not_section():
    label = "Cable 1х2х0,80"
    assert conductor_parts(label)["section_mm2"] is None
    assert conductor_parts(label, descriptions=["диаметр 0,8 мм (сечением 0,5 мм.кв.)"])["section_mm2"] == 0.5


def test_modes_recalculate_load_drop_and_reserve_without_partial_totals():
    from lowlife.circuit_load import apply_mode
    record = dict(source_voltage=None, source_current=None, source_load=None,
                  ampacity_a=1, length_m=10, resistance=0.018, conductor={"section_mm2": 0.5},
                  equipment=[dict(readings={}, modes={"A": (12, 0.002), "B": (24, 0.001)})
                             for _ in range(2)])
    assert apply_mode(record)["current_a"] is None
    assert apply_mode(record, "A")["current_a"] == 0.004
    assert record["load_va"] == 0.048
    assert record["reserve_a"] == 0.996
    assert round(record["voltage_drop_pct"], 5) == 0.024
    assert apply_mode(record, "B")["current_a"] == 0.002
    del record["equipment"][0]["modes"]["B"]
    assert apply_mode(record, "B")["current_a"] is None
    assert record["voltage_drop_pct"] is None
    assert apply_mode(record)["voltage_v"] is None


def test_zero_circuit_values_do_not_hide_equipment_and_mixed_voltages_do_not_sum():
    from lowlife.circuit_load import apply_mode
    record = dict(source_voltage=230, source_current=0, source_load=0, ampacity_a=None,
                  length_m=10, resistance=0.018, conductor={"section_mm2": None},
                  equipment=[dict(readings={"power_w": 1, "voltage_v": 230}, modes={})])
    assert apply_mode(record)["current_a"] == 1 / 230
    assert record["estimated"]
    assert record["power_w"] == record["load_va"] == 1
    record["equipment"].append(dict(readings={"voltage_v": 12, "current_a": 1}, modes={}))
    assert apply_mode(record)["current_a"] is None
    assert record["load_va"] is None


def test_custom_conductor_mask_controls_voltage_drop():
    from lowlife.circuit_load import apply_mode
    conductor = conductor_parts(u"Cable [0,75]", u"{mark} [{section}]")
    assert conductor["mark"] == u"Cable"
    assert conductor["section_mm2"] == 0.75
    record = dict(source_voltage=24, source_current=1, source_load=None,
                  ampacity_a=None, length_m=10, resistance=0.018,
                  conductor=conductor, equipment=[])
    assert abs(apply_mode(record)["voltage_drop_v"] - 0.48) < 1e-9
    assert abs(record["voltage_drop_pct"] - 2.0) < 1e-9


def test_custom_mask_reversed_and_literal_characters():
    conductor = conductor_parts(u"1.5 / Cable", u"{section} / {mark}")
    assert conductor["mark"] == u"Cable"
    assert conductor["section_mm2"] == 1.5


def test_invalid_mask_and_diameter_do_not_invent_section():
    assert conductor_parts(u"Cable 0,8", u"{mark} {diameter}")["section_mm2"] is None
    assert conductor_parts(u"Cable 0,8", u"{mark} [{section}]")["section_mm2"] is None
    assert conductor_parts(u"Cable 0", u"{mark} {section}")["section_mm2"] is None
    assert conductor_parts(u"Cable 0,8", None)["section_mm2"] is None


def test_ambiguous_conductor_masks_keep_explicit_area_fallback():
    for mask in ("", " ", "{mark}{section}", "{section}{mark}",
                 "{mark} {mark} {section}", "{mark} {section} {section}",
                 "{mark} {unknown} {section}", "{section}"):
        assert conductor_parts("A 12", mask)["section_mm2"] is None
        assert conductor_parts("A 2mm2", mask)["section_mm2"] == 2
        assert conductor_parts("A", mask, ["1,5 mm2"])["section_mm2"] == 1.5


def test_conductor_section_boundaries():
    mask = "{mark} {section}"
    assert conductor_parts(u"A - 2мм²")["mark"] == "A"
    assert conductor_parts("A12", mask)["section_mm2"] is None
    assert conductor_parts("A  12", mask)["section_mm2"] == 12
    assert conductor_parts("A.+(1,5)", "{mark}.+({section})")["section_mm2"] == 1.5
    for value in ("0", "-1", "1.2.3", "inf", "9" * 400):
        assert conductor_parts("A " + value, mask)["section_mm2"] is None
        assert conductor_parts("A " + value + " mm2")["section_mm2"] is None
        assert conductor_parts("A", None, [value + " mm2"])["section_mm2"] is None
