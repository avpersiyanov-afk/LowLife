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
