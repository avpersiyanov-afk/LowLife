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
from test_opening_control_compatibility import load_function


class NetList(list):
    Add = list.append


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
                       SetFailuresPreprocessor=lambda handler: setattr(self, "handler", handler))

        def SetFailureHandlingOptions(self, options):
            pass

        def GetStatus(self):
            return self.status

        def Commit(self):
            if doc.tray in ("rejected", "corrupt"):
                assert self.handler.PreprocessFailures(Obj(GetSeverity=lambda: doc.tray)) == "rollback"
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
             FailureSeverity=Obj(Error="rejected", DocumentCorruption="corrupt"),
             FailureProcessingResult=Obj(ProceedWithRollBack="rollback"),
             Line=Obj, ElementId=int)
    for key, module in {
        "Autodesk.Revit": Obj(DB=db),
        "Autodesk.Revit.DB.Electrical": Obj(CableTray=type("CableTray", (), {}), CableTrayType=object),
        "Autodesk.Revit.UI.Selection": Obj(ObjectType=object),
        "Autodesk.Revit.Exceptions": Obj(OperationCanceledException=KeyboardInterrupt,
                                        CorruptModelException=SystemError,
                                        InternalException=BufferError,
                                        ModificationForbiddenException=PermissionError,
                                        ModificationOutsideTransactionException=ReferenceError,
                                        RegenerationFailedException=ArithmeticError),
        "System.Collections.Generic": Obj(List={int: NetList}),
        "lowlife.dialogs": Obj(Forms=object),
        "pyrevit": Obj(script=Obj(get_logger=logging.getLogger)),
    }.items():
        monkeypatch.setitem(sys.modules, key, module)
    for name in ("fire_boxes", "slab_marks", "tray_boxes", "opening_tasks_mep", "tray_boxes_core"):
        monkeypatch.setattr(lowlife, name, Obj(), raising=False)
    path = os.path.join(os.path.dirname(tray_bypass_core.__file__), "tray_bypass.py")
    build = runpy.run_path(path)["_build_first_valid"]

    def replace(document, tray, route, sources):
        assert tray == "original"
        document.attempts.append(route)
        document.tray = route
        if route == "collision":
            raise ValueError("collision")
        if route == "cancel":
            raise KeyboardInterrupt()
        if route == "regenerate":
            raise ArithmeticError()
        return [route]

    doc.replace = build.__globals__["_replace_route"]
    monkeypatch.setitem(build.__globals__, "_replace_route", replace)
    return doc, build


def test_retry_after_clash_and_failed_commit_stops_at_first_success(trial):
    doc, build = trial
    result = build(doc, 1, [(45, "collision"), (45, "rejected"), (60, "ok"), (30, "unused")], [])
    assert result == ["ok"]
    assert doc.attempts == ["collision", "rejected", "ok"]
    assert doc.tray == "ok"


def test_all_rejected_preserves_original(trial):
    doc, build = trial
    with pytest.raises(ValueError):
        build(doc, 1, [(45, "collision"), (60, "rejected")], [])
    assert doc.tray == "original"


@pytest.mark.parametrize("route, error", [("cancel", KeyboardInterrupt),
                                          ("regenerate", ArithmeticError),
                                          ("corrupt", RuntimeError)])
def test_fatal_failure_rolls_back_without_retry(trial, route, error):
    doc, build = trial
    with pytest.raises(error):
        build(doc, 1, [(45, route), (45, "unused")], [])
    assert doc.attempts == [route]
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

    def try_route(document, original, points, sources):
        assert points[2][0] == pytest.approx(3.9 - 50.0 / 304.8)
        document.attempts.append(points[2][2])
        document.tray = "detour"
        if points[2][2] > 0:
            raise ValueError("blocked above")
        return [Obj(Id=i) for i in range(1, 6)]

    for key, value in {
        "_pick_tray": lambda ui: tray,
        "_side_vector": lambda element: (0, 1, 0),
        "find_linked_crossings": lambda d, t: [pipe],
        "_validation_sources": lambda d: [],
        "_measure_bends": lambda d, key, modes, angle: {"vertical": (.05, .1)},
        "fire_boxes": Obj(coords=lambda xyz: xyz),
        "_replace_route": try_route,
    }.items():
        monkeypatch.setitem(api, key, value)
    api["run_tray_bypass"](doc, uidoc)
    assert len(doc.attempts) == 2
    assert doc.attempts[0] > 0 > doc.attempts[1]
    assert selected == [1, 2, 3, 4, 5]


def test_detection_keeps_its_scope_but_validation_uses_each_placement(trial):
    doc, build = trial
    api = build.__globals__
    links = {}
    ar = Obj(Title="A-АР")
    for key, source in enumerate((ar, Obj(Title="KR"), Obj(Title="MEP"), ar), 1):
        links[key] = Obj(Id=Obj(Value=key), GetLinkDocument=lambda s=source: s,
                         GetTotalTransform=lambda k=key: Obj(Inverse=-k))
    doc.GetElement = links.get
    api["slab_marks"].model_sources = load_function("slab_marks.py", "model_sources", dict(
        FilteredElementCollector=lambda d: Obj(OfClass=lambda cls: links.values()),
        RevitLinkInstance=object, Transform=Obj(Identity=Obj(Inverse=0)),
        id_value=api["id_value"], tr=api["tr"]))
    assert [key for key, _, _ in api["linked_sources"](doc)] == [3]
    sources = api["_validation_sources"](doc)
    assert [item[2] for item in sources] == [0, -1, -2, -3, -4]
    assert sources[0][:2] == (None, doc)
    assert sources[1][1] is sources[4][1] is ar
    links[2].GetLinkDocument = lambda: None
    assert len(api["linked_sources"](doc)) == 1
    sources = api["_validation_sources"](doc)
    assert [item[2] for item in sources] == [0, -1, -3, -4]
    with pytest.raises(ValueError):
        api["slab_marks"].model_sources(doc, strict=True)

    def broken_link():
        raise RuntimeError("GetLinkDocument failed")

    links[2].GetLinkDocument = broken_link
    with pytest.raises(RuntimeError, match="GetLinkDocument failed"):
        api["_validation_sources"](doc)


def test_validation_includes_structures_equipment_and_mep_without_expanding_detection(trial):
    _, build = trial
    api = build.__globals__
    names = api["_VALIDATION_CATEGORIES"]
    categories = type("Categories", (), {name: name for name in names})
    api["DB"].BuiltInCategory = categories
    api["DB"].ElementMulticategoryFilter = set
    api["List"][categories] = NetList
    initial = api["_communication_filter"]()
    final = api["_communication_filter"](final=True)
    assert "OST_Floors" not in initial and initial < final
    assert {"OST_Floors", "OST_Roofs", "OST_Ceilings", "OST_Walls", "OST_StructuralFraming",
            "OST_StructuralColumns", "OST_StructuralFoundation", "OST_Sprinklers",
            "OST_CableTray", "OST_CableTrayFitting", "OST_ConduitFitting", "OST_PipeFitting",
            "OST_DuctFitting", "OST_FlexPipeCurves", "OST_PipeInsulations", "OST_DuctTerminal",
            "OST_MechanicalEquipment", "OST_ElectricalEquipment", "OST_PlumbingFixtures"} <= final
    del categories.OST_Floors
    with pytest.raises(ValueError, match="OST_Floors"):
        api["_communication_filter"](final=True)


class Document:
    def __init__(self, title):
        self.Title = title
        self.elements = []

    def Equals(self, other):
        return self is other

    def add(self, key, *geometry):
        element = Obj(Document=self, Id=key, ViewSpecific=False, Category="wall",
                      get_Geometry=lambda options: geometry)
        self.elements.append(element)
        return element


class Body:
    """Solid occupying a set of unit cells along X, with a possible through opening."""
    def __init__(self, *cells):
        self.cells = set(cells)
        self.Volume = len(self.cells)
        self.disposed = False

    def GetBoundingBox(self):
        return min(self.cells), max(self.cells)

    def Dispose(self):
        self.disposed = True


@pytest.fixture
def geometry(trial, monkeypatch):
    _, build = trial
    api = build.__globals__
    db = api["DB"]
    db.Options = lambda: Obj(Dispose=lambda: None)
    db.ViewDetailLevel = Obj(Fine="fine")
    api["_communication_filter"] = lambda final: Obj(Dispose=lambda: None)
    db.ConnectorType = Obj(End="end")
    db.ConnectorProfileType = Obj(Rectangular="rect")
    api["fire_boxes"].connectors = lambda el: getattr(el, "ports", [])
    api["fire_boxes"].connector_dimensions = lambda port: (port.Width, port.Height)
    api["tray_boxes"].ft = lambda mm: mm / 304.8
    api["tray_boxes"]._box_points = lambda bounds: bounds
    monkeypatch.setitem(sys.modules, "Autodesk.Revit.DB", Obj(Mesh=type("Mesh", (), {})))

    class Collector:
        def __init__(self, doc):
            self.items = doc.elements

        def WhereElementIsNotElementType(self):
            return self

        def WherePasses(self, rule):
            if isinstance(rule, tuple):
                lo, hi = rule
                self.items = [el for el in self.items if not hasattr(el, "x") or lo <= el.x <= hi]
            return self

        def __iter__(self):
            return iter(self.items)

    db.SolidUtils = Obj(CreateTransformed=lambda body, inverse: Body(*map(inverse, body.cells)))
    ns = dict(FilteredElementCollector=Collector, BoundingBoxIntersectsFilter=lambda box: box,
              _box_points=lambda box: box, _outline=lambda pts: pts, SolidUtils=db.SolidUtils,
              Solid=Body, GeometryInstance=Obj, safe_name=lambda el: "obstacle", tr=api["tr"],
              id_value=int,
              BooleanOperationsUtils=Obj(ExecuteBooleanOperation=lambda a, b, mode: Body(*(a.cells & b.cells))),
              BooleanOperationsType=Obj(Intersect=1), InvalidOperationException=RuntimeError)
    for file, name in (("tray_boxes.py", "_solids"), ("opening_tasks_neighbors.py", "overlaps_volume"),
                       ("documentation_registry.py", "_clashes")):
        load_function(file, name, ns)
    monkeypatch.setitem(sys.modules, "lowlife.documentation_registry", Obj(_clashes=ns["_clashes"]))
    host = Document("host")
    return api, host, [(None, host, lambda x: x)], ns


def test_cut_geometry_not_opening_task_controls_passage(geometry):
    api, host, sources, _ = geometry
    tray = host.add(1, Body(1))
    wall = host.add(2, Body(0, 2))
    wall.has_opening_task = True
    api["_check_route"]([tray], sources)
    wall.get_Geometry = lambda options: [Obj(GetInstanceGeometry=lambda: [Body(0, 1, 2)])]
    with pytest.raises(ValueError, match="#2"):
        api["_check_route"]([tray], sources)


def test_same_id_other_document_and_two_placements_are_distinct(geometry):
    api, host, sources, ns = geometry
    tray = host.add(1, Body(10))
    link = Document("AR")
    link.add(1, Body(3)).x = 3
    sources.extend([(Obj(Id=7), link, lambda x: x - 1), (Obj(Id=8), link, lambda x: 13 - x)])
    api["_check_route"]([tray], sources[:2])
    with pytest.raises(ValueError, match="AR.*#8.*#1"):
        api["_check_route"]([tray], sources)
    link.elements[0].x = 9
    cache = {}
    list(ns["_clashes"](tray, sources[:2], cache, set(), strict_options=Obj()))
    assert (link, 7, 1) in cache and (host, None, 1) in cache


@pytest.mark.parametrize("part", ["segment", "bend", "neighbor", "nested", "mesh",
                                  "boolean", "volume", "transform"])
def test_missing_or_unreadable_geometry_cannot_pass(geometry, part):
    api, host, sources, ns = geometry
    tray = host.add(1, Body(1))
    bend = host.add(2, Body(2))
    neighbor = host.add(3, Body(3))

    def fail(*args):
        raise RuntimeError("geometry failure")

    if part == "boolean":
        ns["BooleanOperationsUtils"].ExecuteBooleanOperation = fail
    elif part == "volume":
        ns["BooleanOperationsUtils"].ExecuteBooleanOperation = lambda *args: Obj(
            Volume=float("nan"), Dispose=lambda: None)
    elif part == "mesh":
        mesh = sys.modules["Autodesk.Revit.DB"].Mesh()
        mesh.NumTriangles = 3
        neighbor.get_Geometry = lambda opts: [Body(4), mesh]
    elif part == "transform":
        sources[0] = (None, host, fail)
    elif part == "nested":
        neighbor.get_Geometry = lambda opts: [Body(4), Obj(GetInstanceGeometry=lambda: None)]
    else:
        {"segment": tray, "bend": bend, "neighbor": neighbor}[part].get_Geometry = lambda opts: []
    with pytest.raises((ValueError, RuntimeError)):
        api["_check_route"]([tray, bend], sources)


def test_fitting_free_port_overlap_is_bounded_by_projected_section(geometry):
    api, host, _, _ = geometry
    tray = api['CableTray']
    axis = Obj(DotProduct=lambda value: value)
    a = Obj(Owner=tray(), Shape="rect", Width=.5, Height=.1,
            CoordinateSystem=Obj(Inverse=0, BasisZ=axis))
    b = Obj(Owner=tray(), Shape="rect", Width=.5, Height=.1,
            CoordinateSystem=Obj(BasisZ=-.8, BasisX=0., BasisY=.6))
    api["fire_boxes"].matching_sections = lambda p, q: True
    point = Obj(X=.2, Y=.04, Z=.03)
    api['DB'].SolidUtils.CreateTransformed = lambda hit, inverse: Obj(
        GetBoundingBox=lambda: [point], Dispose=lambda: None)
    inside = api['_inside_port']
    assert inside(None, a, .001, b)
    assert not inside(None, a, .001)
    point.Z = .04
    assert not inside(None, a, .001, b)


def test_only_the_complete_intersection_at_a_physical_joint_is_allowed(geometry):
    api, host, sources, _ = geometry
    tray = host.add(1, Body(1, 2))
    bend = host.add(2, Body(1))
    for el in (tray, bend):
        el.ports = [Obj(Owner=el, IsConnected=True, ConnectorType="end", Shape="rect",
                        Width=.5, Height=.1, Origin=Obj(DistanceTo=lambda p: 0),
                        CoordinateSystem=Obj(Inverse=0), IsConnectedTo=lambda ref: True)]
    first, second = tray.ports[0], bend.ports[0]
    first.AllRefs, second.AllRefs = [second], [first]
    edge = Obj(X=.25, Y=.05, Z=.001)

    def transform(body, inverse):
        if callable(inverse):
            return Body(*map(inverse, body.cells))
        points = [edge, Obj(X=0, Y=0, Z=.1 if 2 in body.cells else 0)]
        return Obj(GetBoundingBox=lambda: points, Dispose=lambda: None)

    api["DB"].SolidUtils.CreateTransformed = transform
    check = api["_check_route"]
    check([tray, bend], sources)
    for obj, attr, value in [(second, "IsConnectedTo", lambda port: False),
                             (second, "ConnectorType", "logical"), (second, "IsConnected", False),
                             (edge, "X", .3), (edge, "Y", .1), (edge, "Z", .02)]:
        previous = getattr(obj, attr)
        setattr(obj, attr, value)
        with pytest.raises(ValueError):
            check([tray, bend], sources)
        setattr(obj, attr, previous)
    bend.get_Geometry = lambda opts: [Body(1, 2)]
    with pytest.raises(ValueError):
        check([tray, bend], sources)
    bend.get_Geometry = lambda opts: [Body(1), Body(2)]
    with pytest.raises(ValueError):
        check([tray, bend], sources)


@pytest.mark.parametrize("failure", ["bend", "transition", "missing", "new_pair"])
def test_real_replacement_checks_regenerated_route_before_commit(trial, geometry, failure):
    doc, build = trial
    api, host, sources, _ = geometry
    db, fire = api["DB"], api["fire_boxes"]
    api["_replace_route"] = doc.replace
    api["_id_int"] = int
    db.XYZ = lambda *xyz: xyz
    db.Line = Obj(CreateBound=lambda a, b: (a, b))
    tray = host.add(1, Body(0))
    tray.Location = Obj()
    segment = host.add(2, Body(1))
    bend = host.add(3)
    transition = host.add(4)
    host.add(5, Body(9))
    doc.GetElement = lambda key: tray
    fire.nearest_connector = lambda el, end: Obj(AllRefs=[])
    fire.join = lambda *args: bend
    fire.fitting_members = lambda el: {3: bend, 4: transition}
    fire.connected_curves = lambda el, members: {1: tray, 2: segment}

    def create(document, original, points):
        assert document.tray == "original"
        document.tray = points[0][2]
        document.attempts.append(document.tray)
        document.regens = 0
        return [segment]

    def regenerate():
        doc.regens += 1
        blocked = doc.tray == 1 and doc.regens == 2
        hits = {"bend": 9, "new_pair": 1}
        bend.get_Geometry = lambda opts: [Body(hits.get(failure, 2) if blocked else 2)]
        transition.get_Geometry = lambda opts: (
            [] if blocked and failure == "missing" else
            [Body(9 if blocked and failure == "transition" else 3)])

    api["_create_segments"] = create
    doc.Regenerate = regenerate
    routes = [(45, [(0, 0, 0), (1, 0, z), (2, 0, 0)]) for z in (1, -1, 2)]
    assert build(doc, 1, routes, sources) == [tray, segment]
    assert doc.attempts == [1, -1] and doc.tray == -1



def test_column_clash_preserves_link_transform_and_excludes_remote_objects(geometry):
    api, host, sources, ns = geometry
    tray = host.add(1, Body(10))
    link = Document("structure")
    column = link.add(2, Body(3))
    link.add(3, Body(5))
    inverse = lambda x: 13 - x
    sources.append((Obj(Id=7), link, inverse))
    found = list(ns["_clashes"](tray, sources, {}, set(), strict_options=Obj(),
                                return_elements=True))
    assert found == [(column, inverse)]
