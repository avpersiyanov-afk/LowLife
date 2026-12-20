# -*- coding: utf-8 -*-
"""Exercise the actual retry loop with a reversible stand-in for Revit."""
import logging
import os
import runpy
import sys
from types import SimpleNamespace as Obj

import pytest

import lowlife
from lowlife import tray_bypass_core


@pytest.fixture
def trial(monkeypatch):
    states = Obj(Started="started", Committed="committed", RolledBack="rolledback")
    doc = Obj(tray="original", attempts=[], GetElement=lambda key: doc.tray)

    class Transaction(object):
        def __init__(self, document, name):
            self.status = None

        def Start(self):
            assert doc.tray == "original"
            self.status = states.Started
            return self.status

        def GetFailureHandlingOptions(self):
            return Obj(SetClearAfterRollback=lambda flag: None,
                       SetFailuresPreprocessor=lambda handler: None)

        def SetFailureHandlingOptions(self, options):
            pass

        def GetStatus(self):
            return self.status

        def Commit(self):
            if doc.tray == "rejected":
                self.RollBack()
            else:
                self.status = states.Committed
            return self.status

        def RollBack(self):
            doc.tray = "original"
            self.status = states.RolledBack

        def Dispose(self):
            assert self.status != states.Started

    db = Obj(Transaction=Transaction, TransactionStatus=states, IFailuresPreprocessor=object,
             Line=Obj, ElementId=int)
    for key, module in {
        "Autodesk.Revit": Obj(DB=db),
        "Autodesk.Revit.DB.Electrical": Obj(CableTray=object, CableTrayType=object),
        "Autodesk.Revit.UI.Selection": Obj(ObjectType=object),
        "Autodesk.Revit.Exceptions": Obj(OperationCanceledException=KeyboardInterrupt,
                                        RegenerationFailedException=ArithmeticError),
        "System.Collections.Generic": Obj(List={int: list}),
        "lowlife.dialogs": Obj(Forms=object),
        "pyrevit": Obj(script=Obj(get_logger=logging.getLogger)),
    }.items():
        monkeypatch.setitem(sys.modules, key, module)
    for name in ("fire_boxes", "slab_marks", "tray_boxes", "opening_tasks_mep", "tray_boxes_core"):
        monkeypatch.setattr(lowlife, name, Obj(), raising=False)
    path = os.path.join(os.path.dirname(tray_bypass_core.__file__), "tray_bypass.py")
    build = runpy.run_path(path)["_build_first_valid"]

    def replace(document, tray, route):
        assert tray == "original"
        document.attempts.append(route)
        document.tray = route
        if route == "collision":
            raise ValueError("collision")
        if route == "cancel":
            raise KeyboardInterrupt()
        return [route]

    monkeypatch.setitem(build.__globals__, "_replace_route", replace)
    return doc, build


def test_retry_after_clash_and_failed_commit_stops_at_first_success(trial):
    doc, build = trial
    result = build(doc, 1, [(45, "collision"), (45, "rejected"), (60, "ok"), (30, "unused")])
    assert result == ["ok"]
    assert doc.attempts == ["collision", "rejected", "ok"]
    assert doc.tray == "ok"


def test_all_rejected_preserves_original(trial):
    doc, build = trial
    with pytest.raises(ValueError):
        build(doc, 1, [(45, "collision"), (60, "rejected")])
    assert doc.tray == "original"


def test_cancel_rolls_back_without_retry(trial):
    doc, build = trial
    with pytest.raises(KeyboardInterrupt):
        build(doc, 1, [(45, "cancel"), (45, "unused")])
    assert doc.attempts == ["cancel"]
    assert doc.tray == "original"


def test_button_needs_no_dialog_and_selects_only_successful_route(trial, monkeypatch):
    doc, build = trial
    api = build.__globals__
    doc.Application = Obj(ShortCurveTolerance=.001)
    curve = Obj(Direction=Obj(Z=0), GetEndPoint=lambda i: (10 * i, 0, 0))
    tray = Obj(Location=Obj(Curve=curve), Id=1, Width=.4, Height=.1)
    pipe = dict(start=4, end=5, mode="vertical", vertical_min=-.2, vertical_max=.2)
    selected = []
    uidoc = Obj(Selection=Obj(SetElementIds=selected.extend))

    def try_route(document, original, points):
        document.attempts.append(points[2][2])
        document.tray = "detour"
        if points[2][2] > 0:
            raise ValueError("blocked above")
        return [Obj(Id=i) for i in range(1, 6)]

    for key, value in {
        "_pick_tray": lambda ui: tray,
        "_side_vector": lambda element: (0, 1, 0),
        "find_linked_crossings": lambda d, t: [pipe],
        "fire_boxes": Obj(coords=lambda xyz: xyz),
        "_replace_route": try_route,
    }.items():
        monkeypatch.setitem(api, key, value)
    api["run_tray_bypass"](doc, uidoc)
    assert len(doc.attempts) == 2
    assert doc.attempts[0] > 0 > doc.attempts[1]
    assert selected == [1, 2, 3, 4, 5]
