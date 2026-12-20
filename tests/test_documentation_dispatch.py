# -*- coding: utf-8 -*-
"""Exercise the audit dispatcher with a tiny in-memory drafting view."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace as Obj

import lowlife
from lowlife import documentation_mapping as mapping


def test_diagram_type_is_independent_of_count(monkeypatch):
    def module(name, **attrs):
        value = Obj(**attrs)
        monkeypatch.setitem(sys.modules, name, value)
        return value

    def load(name):
        path = Path(lowlife.__file__).parent / (name + ".py")
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    module("Autodesk.Revit.DB", BuiltInCategory=object, FamilyInstance=object,
           FilteredElementCollector=None, RevitLinkInstance=object, ScheduleSheetInstance=type(None),
           ViewPlan=object, Viewport=object, ViewType=Obj(DraftingView=1), ViewSheet=object,
           BuiltInParameter=object, IndependentTag=object, SectionType=object)
    module("lowlife.link_views", safe_name=lambda el: el.Name)
    module("lowlife.loi_check", element_info=None, read_param=None)
    module("lowlife.room_tags", _is_orphaned=None, _room_placed=None, _tagged_room_key=None)
    module("lowlife.params", param_to_text=None)
    module("lowlife.fire_alarm_circuits", device_category_id=lambda el: 1)
    module("lowlife.geometry", find_level_for_elevation=None, get_document_levels=None, get_element_level=None)
    module("lowlife.json_snapshot_common", safe_name=None)
    module("lowlife.room_info", get_point=None)
    module("lowlife.schedule_excel", rendered_rows=None)
    module("lowlife.engineering_revit", documentation_rules=lambda doc, rules: rules)
    monkeypatch.setattr(lowlife, "documentation_extra", load("documentation_extra"), raising=False)
    audit = load("documentation_check")
    view = Obj(Id=7, ViewType=1, Name="Diagram")
    row = audit.SheetRow("K", "01", "Plan", Obj())
    node = Obj(Id=1, family="Node")
    device = Obj(Id=2, family="Reader")
    calls = []
    audit._placements = lambda *a, **k: [Obj(view=view, element=Obj())] * 2
    audit._nodes = lambda *a: calls.append("nodes") or [(node, "K", "42", "D")]
    audit._modeled_device_index = lambda *a: calls.append("index") or {("K", "42", "D"): [device]}
    monkeypatch.setattr(mapping, "describe", lambda e: (e.family, "Type"))
    rule = dict(enabled=True, node_family="Node", node_type="Type", designation="D", model_family="Lock")
    config = dict(sheet_kit_param="set", audit_device_match_param="address", designation_param="symbol",
                  skip_sheet_names="", mapping_rows=[rule])
    checks = ["schematic", "SCH-101", "SCH-103"]
    findings, _, count = audit.run(Obj(), [row], config, checks=checks)
    assert count == 1 and calls == ["nodes", "index"]
    assert sorted(f.check_id for f in findings) == ["SCH-101", "schematic"]
    rule["model_family"] = "Reader"
    assert not audit.run(Obj(), [row], config, checks=checks)[0]
