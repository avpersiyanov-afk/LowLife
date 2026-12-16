# -*- coding: utf-8 -*-
import math
import sys
import types

import pytest

from lowlife.view_rotate import (
    align_angle, camera_plan_direction, natural_key, plan_angle, rotate_camera,
    rotate_point, rotate_vector, selected_cable_tray, standard_3d_view,
)


def _close(a, b, tol=1e-9):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def test_plan_angle():
    assert plan_angle((0, 1, 0)) == pytest.approx(math.pi / 2)
    assert plan_angle((0, 0, -1)) is None


@pytest.mark.parametrize("axis_deg, expected_deg", [
    (0, 0), (10, 10), (-10, -10), (80, -10), (100, 10),
    (180, 0), (270, 0), (30, 30), (60, -30), (45, 45), (-45, 45),
])
def test_align_angle_picks_nearest_quarter(axis_deg, expected_deg):
    a = math.radians(axis_deg)
    got = align_angle((1, 0, 0), (math.cos(a), math.sin(a), 0))
    assert math.degrees(got) == pytest.approx(expected_deg)


def test_align_angle_result_is_aligned():
    current = (0.3, -0.8, -0.5)
    axis = (math.cos(1.1), math.sin(1.1), 0.2)
    rot = rotate_vector(current, (0, 0, 1), align_angle(current, axis))
    cross_z = rot[0] * axis[1] - rot[1] * axis[0]
    dot = rot[0] * axis[0] + rot[1] * axis[1]
    assert abs(cross_z) < 1e-9 or abs(dot) < 1e-9


def test_align_angle_rejects_vertical():
    with pytest.raises(ValueError):
        align_angle((1, 0, 0), (0, 0, 1))


def test_rotate_vector_right_hand():
    assert _close(rotate_vector((1, 0, 0), (0, 0, 1), math.pi / 2), (0, 1, 0))
    assert _close(rotate_vector((1, 0, 0), (0, 0, 5), math.pi), (-1, 0, 0))


def test_rotate_point_about_offset_line():
    assert _close(rotate_point((2, 1, 7), (1, 1, 0), (0, 0, 1), math.pi / 2), (1, 2, 7))


def test_camera_plan_direction_top_view_uses_up():
    assert camera_plan_direction((0, 1, 0), (0, 0, -1)) == (0, 1, 0)
    assert camera_plan_direction((0, 0, 1), (1, 0, 0)) == (1, 0, 0)


def test_rotate_camera_keeps_pitch_and_orthogonality():
    up0 = (-0.408248290463863, -0.408248290463863, 0.816496580927726)
    fwd0 = (0.577350269189626, 0.577350269189626, 0.577350269189626)
    eye, up, fwd = rotate_camera((-5, -5, 5), up0, fwd0, (1, 2, 3), 0.7)
    assert fwd[2] == pytest.approx(fwd0[2])
    assert up[2] == pytest.approx(up0[2])
    assert eye[2] == pytest.approx(5)
    assert abs(sum(u * f for u, f in zip(up, fwd))) < 1e-9


def test_natural_key():
    names = [u"10", u"2", u"б", u"А", u"1", u"А.1"]
    assert sorted(names, key=natural_key) == [u"1", u"2", u"10", u"А", u"А.1", u"б"]


def test_selected_cable_tray_returns_only_single_tray(monkeypatch):
    db = types.ModuleType("Autodesk.Revit.DB")
    db.BuiltInCategory = types.SimpleNamespace(OST_CableTray=42)
    monkeypatch.setitem(sys.modules, "Autodesk", types.ModuleType("Autodesk"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit", types.ModuleType("Autodesk.Revit"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit.DB", db)

    category = lambda value: types.SimpleNamespace(Id=types.SimpleNamespace(IntegerValue=value))
    tray = types.SimpleNamespace(Category=category(42))
    wall = types.SimpleNamespace(Category=category(7))
    elements = {1: tray, 2: wall}
    doc = types.SimpleNamespace(GetElement=lambda element_id: elements[element_id])
    uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(GetElementIds=lambda: [1, 2]))
    assert selected_cable_tray(doc, uidoc) is tray


def test_selected_cable_tray_ignores_ambiguous_selection(monkeypatch):
    db = types.ModuleType("Autodesk.Revit.DB")
    db.BuiltInCategory = types.SimpleNamespace(OST_CableTray=42)
    monkeypatch.setitem(sys.modules, "Autodesk", types.ModuleType("Autodesk"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit", types.ModuleType("Autodesk.Revit"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit.DB", db)

    category = types.SimpleNamespace(Id=types.SimpleNamespace(IntegerValue=42))
    first = types.SimpleNamespace(Category=category)
    second = types.SimpleNamespace(Category=category)
    doc = types.SimpleNamespace(GetElement=lambda element_id: {1: first, 2: second}[element_id])
    uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(GetElementIds=lambda: [1, 2]))
    assert selected_cable_tray(doc, uidoc) is None


@pytest.mark.parametrize("cancel", [False, True])
def test_rotate_button_picks_once_before_transaction(monkeypatch, cancel):
    import os
    import runpy
    from lowlife import view_rotate

    calls = []
    view = object()
    ref = object()

    def pick(kind, selection_filter, prompt):
        calls.append(kind)
        if cancel:
            raise RuntimeError()
        return ref

    ns = types.SimpleNamespace
    modules = {
        "Autodesk.Revit.DB": ns(View3D=object, Transaction=lambda *args: ns(
            Start=lambda: calls.append("start"), Commit=lambda: calls.append("commit"))),
        "Autodesk.Revit.Exceptions": ns(OperationCanceledException=RuntimeError),
        "Autodesk.Revit.UI.Selection": ns(ObjectType=ns(PointOnElement="pick")),
        "pyrevit": ns(forms=ns(), script=ns(exit=sys.exit), revit=ns(
            doc=ns(ActiveView=view), uidoc=ns(Selection=ns(PickObject=pick),
                                             RefreshActiveView=lambda: calls.append("refresh")))),
    }
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.setattr(view_rotate, "unsupported_reason", lambda v: None)
    monkeypatch.setattr(view_rotate, "make_pick_filter", lambda doc, trays_only: None)
    monkeypatch.setattr(view_rotate, "picked_direction", lambda doc, r: (r, ""))
    monkeypatch.setattr(view_rotate, "align_view", lambda v, d: calls.append((v, d)))
    path = os.path.join(os.path.dirname(__file__), "..", "LowLife.tab", "Tools.panel",
                        "Rotate3DView.pushbutton", "script.py")
    if cancel:
        with pytest.raises(SystemExit):
            runpy.run_path(path)
        assert calls == ["pick"]
    else:
        runpy.run_path(path)
        assert calls == ["pick", "start", (view, ref), "commit", "refresh"]


def test_standard_3d_view_prefers_default_view(monkeypatch):
    db = types.ModuleType("Autodesk.Revit.DB")

    class View3D:
        def __init__(self, name, perspective=False):
            self.Name = name
            self.IsTemplate = False
            self.IsPerspective = perspective

    db.View3D = View3D
    db.FilteredElementCollector = lambda doc: types.SimpleNamespace(
        OfClass=lambda cls: [View3D(u"{3D}"), View3D(u"Other")])
    monkeypatch.setitem(sys.modules, "Autodesk", types.ModuleType("Autodesk"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit", types.ModuleType("Autodesk.Revit"))
    monkeypatch.setitem(sys.modules, "Autodesk.Revit.DB", db)

    result = standard_3d_view(types.SimpleNamespace())
    assert result.Name == u"{3D}"
