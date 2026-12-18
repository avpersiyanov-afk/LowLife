# -*- coding: utf-8 -*-

from collections import namedtuple
from types import SimpleNamespace

from lowlife import documentation_check_core as core


Row = namedtuple("Row", "kit number name")


def test_finding_export_preserves_original_rule_key_and_wide_ids():
    element = SimpleNamespace(Id=SimpleNamespace(Value=9223372036854775807))
    finding = SimpleNamespace(check_id="schematic", kit=u"СС", number="001",
                              rule=u"Проверка", sheet=None, target=element, detail="=42")
    assert core.finding_export_row(finding) == [
        "schematic", u"СС", "001", u"Проверка", None, "9223372036854775807", "=42"]


def test_numbering_by_set_reports_invalid_duplicates_and_intervals():
    rows = [Row("A", "", "Blank"), Row("A", "01", "First"),
            Row("A", "1", "Duplicate"), Row("A", "4", "Fourth"),
            Row("B", "2", "Second"), Row("B", "3a", "Suffix")]
    invalid, duplicates, gaps = core.numbering(rows)
    assert [row.name for row in invalid] == ["Blank", "Suffix"]
    assert duplicates == [(1, rows[1:3])]
    assert gaps == [("A", 2, 3), ("B", 1, 1)]


def test_register_filters_and_preserves_name_multiplicity():
    register = core.read_register(
        [[u"Комплект", u"Имя листа"], ["A", u"Обложка"], ["A", "Plan"],
         ["A", "Plan"], ["A", "Extra"], ["B", "Skip"]],
        [u"Обложка"], "a")
    missing, extra = core.compare_register([Row("A", "1", "Plan"), Row("A", "2", "Title")], register)
    assert missing == {("A", "Title"): 1}
    assert extra == {("A", "Plan"): 1, ("A", "Extra"): 1}


def test_frame_checks_all_four_sides_with_paper_tolerance():
    frame = (10, 20, 30, 40)
    assert core.contains_box(frame, (9.95, 20, 30, 40), 0.1)
    assert not core.contains_box(frame, (10, 20, 30, 40.2), 0.1)


def test_floor_number_uses_heading_number_and_ignores_elevation():
    assert core.floor_number(u"Экспликация помещений подземного -1-го этажа. Корпус E") == -1
    assert core.floor_number(u"Фрагмент -1.1.6 плана −1‑го этажа") == -1
    assert core.floor_number(u"План 2-го этажа") == 2
    assert core.floor_number(u"На 3-м этаже") == 3
    assert core.floor_number(u"1-го этажа и 2-го этажа") is None
    assert core.floor_number(u"Экспликация помещений · Этаж −1") == -1
    assert core.floor_number(u"60_План_Этаж 2_Оборудование") == 2
    assert core.floor_number(u"2-й этаж") == 2
    assert core.floor_number(u"0") == 0
    assert core.floor_number(u"Экспликация Б2.2 Этаж цокольный") is None
    assert core.floor_number(u"Этаж -3,340") is None
    assert core.floor_number(u"Этаж 1 / Этаж 2") is None


def test_release_prefixes_match_both_register_and_sheet_filter():
    prefixes = u" 21-Р- ; 39-Р- ; "
    assert core.kit_matches(u"21-р-СС", u"СС", prefixes)
    assert not core.kit_matches(u"АРХИВ 21-Р-СС", u"", prefixes)
    assert not core.kit_matches(u"21-Р-ОВ", u"СС", prefixes)
    assert core.read_register([(u"Задания", "A"), (u"39-Р-СС", "B")], [], "", prefixes) == [(u"39-Р-СС", "B")]


def test_reads_room_rows_in_manual_header_and_in_schedule_body():
    title = [u"Экспликация помещений", u"", u"", u""]
    floor = [u"Этаж 2", u"", u"", u""]
    heading = [u"Номер пом.", u"Наименование", u"Площадь, м²", u"Кат. помещения"]
    group = [u"Кофейня №21", u"", u"", u""]
    room = [u"П1.99.Р.21.1", u"Кофейня", u"78,3 м²", u""]
    total = [u"Итого", u"", u"78,3 м²", u""]
    native = core.read_room_table([title, floor, heading], [group, room, total])
    manual = core.read_room_table([title, floor, heading, group, room, total], [])
    assert manual == native
    assert core.floor_number(native.title) == 2
    assert len(native.rooms) == 1
    assert native.rooms[0]["number"] == room[0]
    custom = core.read_room_table([title, [u"Код", u"Помещение", u"Размер", u"Класс"]], [room],
                                  {"number": u"Код", "name": u"Помещение", "area": u"Размер"})
    assert custom.rooms == [{"number": room[0], "name": room[1], "area": room[2]}]


def test_room_comparison_detects_duplicates_missing_extra_and_changed_values():
    model = [
        {"number": "1", "name": u"Кофейня", "area_m2": 78.344, "category": ""},
        {"number": "2", "name": u"ПУИ", "area_m2": 2.9, "category": "B4"},
        {"number": "3", "name": u"Склад", "area_m2": 8.0, "category": ""},
        {"number": "5", "name": u"Холл", "area_m2": 5.0, "category": ""},
    ]
    table = [
        {"number": "1", "name": u"Кофейня", "area": u"78,3 м²", "category": ""},
        {"number": "2", "name": u"ПУИ", "area": u"3,1 м²", "category": "B3"},
        {"number": "4", "name": u"Склад", "area": u"8,0 м²", "category": ""},
        {"number": "5", "name": u"Холл", "area": u"5,0 м²", "category": ""},
        {"number": "5", "name": u"Холл", "area": u"5,0 м²", "category": ""},
    ]
    differences = core.compare_room_table(model, table, 0.01, compare_category=True)
    assert [(d.kind, d.number, d.field) for d in differences] == [
        ("value", "2", "category"), ("value", "2", "area"), ("missing", "3", None),
        ("extra", "4", None), ("duplicate_table", "5", None),
    ]


def test_device_match_requires_the_same_full_set_and_parameter_value():
    key = core.device_match_key(u" Комплект-1 ", u" А01 ")
    assert key == (u"Комплект-1", u"А01")
    assert key != core.device_match_key(u"Комплект-10", u"А01")
    assert key != core.device_match_key(u"Комплект-1", u"А02")
    assert key != core.device_match_key(u"Комплект-1", u"а01")
    assert core.device_match_key(u"Комплект-1", u" ") is None
    assert core.device_match_key(None, u"А01") is None


def test_custom_rule_checks_parameter_presence_and_text_conditions():
    base = {"name": u" Название ", "scope": "placed_view", "parameter": u"Имя",
            "sheet_filter": u" План ", "expected": u"АБ "}
    rule = core.parameter_rule(dict(base, operation="starts_with"))
    assert rule.name == u"Название"
    assert rule.sheet_filter == u"План"
    assert core.rule_matches(rule, True, u"аб-123")
    assert not core.rule_matches(rule, False, u"аб-123")

    rule = core.parameter_rule(dict(base, operation="equals"))
    assert core.rule_matches(rule, True, u" АБ")
    assert not core.rule_matches(rule, True, u"аб")

    rule = core.parameter_rule(dict(base, operation="filled", expected=""))
    assert core.rule_matches(rule, True, "0")
    assert not core.rule_matches(rule, True, " ")
    assert core.parameter_rule(dict(base, operation="contains", expected="")) is None
    assert core.parameter_rule(dict(base, operation=[])) is None


def test_designation_separates_device_from_connection_at_same_address():
    key = core.device_match_key
    device = key("K", "A", " Device ")
    connection = key("K", "A", "Connection")
    assert device == ("K", "A", "Device")
    assert device != connection
    assert device != key("K", "A", " ")
    assert device != key("K2", "A", "Device")
    assert key("K", "A") == ("K", "A")
    assert key("K", "", "Device") is None
    assert key("", "A", "Device") is None


def test_node_requires_a_configured_designation():
    problem = core.node_match_problem("Kit", "K", "Address", "A", "K", "Symbol", "")
    assert problem[-1] == ("Symbol",)
    assert "Symbol" in problem[0] and "Symbol" in problem[2]
    assert "Address" in problem[3]
