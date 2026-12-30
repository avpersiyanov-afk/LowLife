# -*- coding: utf-8 -*-
import pytest
from lowlife import bottom_elevations as marks


def test_box_on_negative_level_measures_center_from_instance_level():
    assert marks.elevation_values([400, 200], -800, 0) == (1100, 300)


def test_different_box_heights_keep_the_same_center():
    assert marks.elevation_values([125, 475], -800, 0) == (1100, 300)


def test_use_extremes_of_all_solids_not_mean_of_points():
    assert marks.elevation_values([900, 920, 920, 1100], 50, 0) == (950, 1000)


def test_separate_project_zero_and_level_with_signed_offsets():
    assert marks.elevation_values([1.25, 1.5], 2.0, 1.0) == (-0.625, 0.375)


def test_no_guess_without_solid():
    with pytest.raises(ValueError):
        marks.elevation_values([], 50, 0)


def test_detect_only_unambiguous_names_and_respect_custom_mapping():
    names = [u"A_Отметка от уровня", u"B_Отметка от нуля"]
    assert marks.parameter_names(names, {}) == tuple(names)
    names.append(u"C_Отметка от нуля")
    assert marks.parameter_names(names, {}) == (names[0], None)
    assert marks.parameter_names(names, {"bottom_zero_param": names[2]}) == (names[0], names[2])


def test_duplicate_definition_is_not_selected():
    assert marks.parameter_names([u"x", u"x"], {"bottom_zero_param": u"x"})[1] is None


class Field(object):
    def __init__(self, value):
        self.HasValue = value is not None
        self.value = value

    def AsDouble(self):
        return self.value


def test_empty_zero_is_written_and_matching_values_are_left_alone():
    fields = (Field(None), Field(2.0))
    assert marks.changes(fields, (0.0, 2.00000001)) == [(fields[0], 0.0)]
    assert marks.changes((Field(0.0), Field(2.0)), (0.0, 2.0)) == []


def test_both_stale_values_are_updated():
    fields = (Field(0.70), Field(0.75))
    assert marks.changes(fields, (0.85, 0.90)) == [(fields[0], 0.85), (fields[1], 0.90)]


def test_custom_name_missing_in_another_project_never_falls_back():
    names = [u"A_Отметка от уровня", u"A_Отметка от нуля"]
    assert marks.parameter_names(names, {"bottom_level_param": u"Other"}) == (None, names[1])


def test_only_one_changed_parameter_is_written():
    fields = (Field(-3.0), Field(1.0))
    assert marks.changes(fields, (-3.0, -0.5)) == [(fields[1], -0.5)]


def test_scope_does_not_expand_empty_selection_or_invalid_scope(monkeypatch):
    import sys
    from types import ModuleType

    db = ModuleType("Autodesk.Revit.DB")
    db.FamilyInstance = object
    db.IndependentTag = object()
    class ViewCollector(object):
        def __init__(self, document, view_id):
            self.view_id = view_id

        def OfClass(self, cls):
            return ["local-tag"] if self.view_id == 42 and cls is db.IndependentTag else []
    db.FilteredElementCollector = ViewCollector
    monkeypatch.setitem(sys.modules, db.__name__, db)
    tags = ModuleType("lowlife.tray_tags")
    tags.resolve_tagged_selection = lambda doc, picked, matches: list(picked)
    monkeypatch.setitem(sys.modules, tags.__name__, tags)
    equipment = ModuleType("lowlife.equipment_tags")
    equipment.elements_for_family_group = lambda doc, view, matches: [view]
    monkeypatch.setitem(sys.modules, equipment.__name__, equipment)
    doc = type("Doc", (), {"ActiveView": type("View", (), {"Id": 42})()})()
    assert marks.collect(doc, None, "tags", ()) == ["local-tag"]
    assert marks.collect(doc, None, "selection", (), picked=[]) == []
    assert marks.collect(doc, None, "view", ()) == [doc.ActiveView]
    assert marks.collect(doc, None, "model", ()) == [None]
    with pytest.raises(ValueError):
        marks.collect(doc, None, "unknown", ())
