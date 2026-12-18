# -*- coding: utf-8 -*-
"""Exercise access-zone reconciliation with a fake document, not Revit."""
import os
import runpy
import sys
import types

import pytest

import lowlife


@pytest.fixture
def zones(monkeypatch):
    def module(name, **fields):
        value = types.ModuleType(name)
        for key, field in fields.items():
            setattr(value, key, field)
        monkeypatch.setitem(sys.modules, name, value)
        return value

    db = module("Autodesk.Revit.DB", IUpdater=object,
                BuiltInCategory=type("Category", (), {"OST_GenericModel": 1}))
    module("Autodesk", Revit=module("Autodesk.Revit", DB=db))
    module("Autodesk.Revit.DB.Electrical", CableTray=object)
    module("Autodesk.Revit.DB.ExtensibleStorage", AccessLevel=object, DataStorage=list, Entity=object,
           ExtensibleStorageFilter=object, Schema=object, SchemaBuilder=object)
    module("Autodesk.Revit.Exceptions", OperationCanceledException=Exception)
    module("System", Guid=lambda v: v, String=str)
    module("System.Collections")
    module("System.Collections.Generic", List=list)
    module("pyrevit", forms=object(), script=object())
    monkeypatch.setattr(lowlife, "fire_boxes",
                        type("FireBoxes", (), {"eid": staticmethod(int)}), raising=False)
    monkeypatch.setattr(lowlife, "select_list", object(), raising=False)

    path = os.path.join(os.path.dirname(__file__), "..", "lib", "lowlife", "access_zones.py")
    flow = runpy.run_path(path)
    return flow["reconcile"].__globals__


class Element(object):
    def __init__(self, uid, id_, kind="tray", wall=None):
        self.UniqueId, self.Id, self.kind, self.wall = uid, id_, kind, wall


class Doc(object):
    def __init__(self, elements):
        self.elements = {el.UniqueId: el for el in elements}

    def GetElement(self, uid):
        return self.elements.get(uid)


def test_replace_old_source_creates_new_zones_and_does_not_touch_other_sources(zones):
    first, second = Element("new-1", 11), Element("new-2", 12)
    other = Element("unrelated", 20)
    old_key, other_key = ("old", "tray", ""), ("unrelated", "tray", "")
    zones["_group_zones"] = lambda *a: {
        "old": {old_key: [("old-zone", {"source_id": 10})]},
        "unrelated": {other_key: [("other-zone", {"source_id": 20})]},
    }
    zones["_eligible"] = lambda el: (el.kind, el.wall)
    zones["_geometry"] = lambda el, kind, side: ("shape-" + el.UniqueId,)
    calls = []
    zones["_apply"] = lambda doc, schema, el, existing, desired: calls.append((el, existing, desired))
    result = zones["reconcile"](Doc([first, second, other]), None, [first, second],
                                "bottom", auto=True, deleted=[10])

    assert result == {"updated": 2, "skipped": [], "failed": []}
    assert [row[0].UniqueId if row[0] else None for row in calls] == [None, "new-1", "new-2"]
    assert old_key in calls[0][1] and calls[0][2] == {}
    assert ("new-1", "tray", "") in calls[1][2]
    assert ("new-2", "tray", "") in calls[2][2]


def test_surviving_source_keeps_key_and_osk_blocked_face_creates_no_zone(zones):
    tray = Element("tray", 11)
    blocked = Element("box", 20, "osk", "no_left")
    key = ("tray", "tray", "")
    old = {key: [("existing-zone", {"source_id": 11})]}
    zones["_group_zones"] = lambda *a: {"tray": old}
    zones["_eligible"] = lambda el: (el.kind, el.wall)
    zones["_geometry"] = lambda el, kind, side: ("shape-after-move",)
    calls = []
    zones["_apply"] = lambda doc, schema, el, existing, desired: calls.append((el, existing, desired))
    result = zones["reconcile"](Doc([tray, blocked]), None, [tray, blocked], "left", auto=True)

    assert result == {"updated": 1, "skipped": [20], "failed": []}
    assert calls == [(tray, old, {key: {"geometry": ("shape-after-move",), "selected_face": False}})]


def test_settings_uses_extensible_storage_for_control(zones):
    storage = sys.modules["Autodesk.Revit.DB.ExtensibleStorage"].DataStorage
    control = {"type": "control", "auto": True}
    zones["_members"] = lambda doc, cls: doc[cls]
    zones["_read"] = lambda element, schema: element
    assert zones["_settings"]({storage: []}, None) == (None, {})
    element, config = zones["_settings"]({storage: [control]}, None)
    assert element is control
    assert config["auto"] is True
