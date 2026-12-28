# -*- coding: utf-8 -*-
"""The real adapter is exercised with strict API doubles; no Revit write API."""
import importlib
import sys
import types
from types import SimpleNamespace as Obj

import pytest

from lowlife import visibility_diagnostics_core as core
from lowlife import visibility_diagnostics as diag


class Id:
    def __init__(self, value):
        self.Value = int(value)
    def __eq__(self, other):
        return isinstance(other, Id) and self.Value == other.Value
    def __hash__(self):
        return hash(self.Value)
    def __str__(self):
        return str(self.Value)


Id.InvalidElementId = Id(-1)


class Point:
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class Transform:
    """Quarter turn around Z followed by a translation."""
    def __init__(self, rotate=0, shift=(0, 0, 0)):
        self.rotate, self.shift = rotate % 4, shift
    def OfPoint(self, p):
        x, y = p.X, p.Y
        for _ in range(self.rotate):
            x, y = -y, x
        return Point(x+self.shift[0], y+self.shift[1], p.Z+self.shift[2])
    def Multiply(self, other):
        def composed(p):
            return self.OfPoint(other.OfPoint(p))
        return Obj(OfPoint=composed)
    @property
    def Inverse(self):
        inv = Transform(-self.rotate)
        p = inv.OfPoint(Point(*[-v for v in self.shift]))
        return Transform(-self.rotate, (p.X, p.Y, p.Z))


Transform.Identity = Transform()


class Box:
    def __init__(self, lo=(0, 0, 1), hi=(1, 1, 2), transform=None):
        self.Min, self.Max = Point(*lo), Point(*hi)
        self.Transform = transform or Transform()


class Category:
    def __init__(self, id=-10, parent=None, name="Лотки", cuttable=False):
        self.Id, self.Parent, self.Name = Id(id), parent, name
        self.IsCuttable = cuttable


class Workset:
    def __init__(self, id, opened=True):
        self.Id, self.Name, self.IsOpen = Id(id), "СС", opened


class Doc:
    def __init__(self, workshared=False):
        self.IsWorkshared = workshared
        self.Title = "Модель"
        self.elements = {}
        self.worksets = {}
        self.defaults = {}
    def GetElement(self, id):
        return self.elements.get(id_value(id))
    def add(self, obj):
        self.elements[id_value(obj.Id)] = obj
        return obj
    def GetWorksetTable(self):
        return Obj(GetWorkset=lambda wsid: self.worksets.get(id_value(wsid)))


def id_value(id):
    return id.Value


class Level:
    def __init__(self, eid, z):
        self.Id, self.ProjectElevation = Id(eid), z
        self.Elevation = z + 1000  # deliberately different elevation base


class Range:
    Unlimited = Id(-200)
    def __init__(self):
        self.ids = {"top": Id(101), "bottom": Id(100), "cut": Id(100), "depth": Id(100)}
        self.offset = {"top": -1, "bottom": 0, "cut": 4, "depth": -2}
        self.disposed = False
    def GetLevelId(self, plane):
        return self.ids[plane]
    def GetOffset(self, plane):
        return self.offset[plane]
    def Dispose(self):
        self.disposed = True


class View:
    def __init__(self, doc, eid=50, view_type="Section"):
        self.Document, self.Id, self.ViewType = doc, Id(eid), view_type
        self.IsTemplate = False
        self.Name = "План"
        self.ViewTemplateId = Id.InvalidElementId
        self.cat_hidden = set()
        self.filters = {}
        self.temp = self.temp_props = False
        self.temp_ids = set()
        self.ws_modes = {}
        self.members = {}
        self.link_overrides = {}
        self.CropBoxActive = False
        self.CropBox = Box()
        self.IsSectionBoxActive = False
        self.controls = []
        self.free = []
    def GetCategoryHidden(self, cid):
        return id_value(cid) in self.cat_hidden
    def IsTemporaryHideIsolateActive(self):
        return self.temp
    def IsElementVisibleInTemporaryViewMode(self, mode, eid):
        return id_value(eid) in self.temp_ids
    def IsTemporaryViewPropertiesModeEnabled(self):
        return self.temp_props
    def GetFilters(self):
        return [Id(x) for x in self.filters]
    def GetFilterVisibility(self, fid):
        return self.filters[id_value(fid)][0]
    def GetIsFilterEnabled(self, fid):
        return self.filters[id_value(fid)][1]
    def GetWorksetVisibility(self, wsid):
        assert id_value(wsid) in self.Document.worksets, "foreign workset"
        return self.ws_modes.get(id_value(wsid), "global")
    def GetTemplateParameterIds(self):
        return [Id(p) for p in self.controls]
    def GetNonControlledTemplateParameterIds(self):
        return [Id(p) for p in self.free]
    def GetLinkOverrides(self, i):
        return self.link_overrides.get(id_value(i))
    def GetSectionBox(self):
        return self.CropBox


class ViewPlan(View):
    def __init__(self, doc, eid=50, view_type="FloorPlan"):
        super().__init__(doc, eid, view_type)
        self.range = Range()
        doc.add(Level(100, 0))
        doc.add(Level(101, 10))
    def GetViewRange(self):
        return self.range
    def GetTypeId(self):
        return Id(120)


class Element:
    def __init__(self, doc, eid=1, category=None, box=None):
        self.Document, self.Id = doc, Id(eid)
        self.Name = "Лоток"
        self.Category = category or Category()
        self.WorksetId = Id(2)
        self.ViewSpecific = False
        self.hidden = set()
        self.box = box or Box()
    def IsHidden(self, view):
        assert self.Document is view.Document, "foreign view passed"
        return id_value(view.Id) in self.hidden
    def get_BoundingBox(self, view):
        assert view is None, "always read model geometry"
        return self.box


class ElementType(Element):
    pass


class Link(Element):
    def __init__(self, host, linked, eid=20, transform=None, type_id=200):
        super().__init__(host, eid, Category(-99, name="Связи Revit"))
        self.linked, self.transform = linked, transform or Transform()
        self.type_id = Id(type_id)
        self.Name = "Связь"
    def GetLinkDocument(self):
        return self.linked
    def GetTotalTransform(self):
        return self.transform
    def GetTypeId(self):
        return self.type_id


class ParameterFilter:
    def __init__(self, doc, eid, matches=True, cats=(-10,)):
        self.doc, self.Id, self.Name = doc, Id(eid), "Фильтр СС"
        self.matches, self.cats = matches, cats
        self.calls = []
    def GetCategories(self):
        return [Id(x) for x in self.cats]
    def GetElementFilter(self):
        def passes(doc, eid):
            assert doc is self.doc, "foreign document passed to filter"
            self.calls.append(id_value(eid))
            return self.matches
        return Obj(PassesFilter=passes)


class SelectionFilter:
    def __init__(self, eid, ids):
        self.Id, self.Name = Id(eid), "Изоляция LowLife"
        self.ids = ids
    def GetElementIds(self):
        return [Id(x) for x in self.ids]


class IdSetFilter:
    def __init__(self, ids):
        self.ids = set(id_value(e) for e in ids)


class Collector:
    calls = []
    def __init__(self, doc, view=None, link=None):
        self.doc, self.view, self.link = doc, view, link
        self.cls = None
    def OfClass(self, cls):
        self.cls = cls
        return self
    def __iter__(self):
        return iter([x for x in self.doc.elements.values() if isinstance(x, self.cls)])
    def WherePasses(self, filter):
        self.filter = filter
        return self
    def ToElementIds(self):
        key = None if self.link is None else id_value(self.link)
        view = self.doc.GetElement(self.view)
        self.calls.append((key, self.filter.ids))
        value = view.members.get(key, set())
        if value is None:
            raise ValueError("unsupported collector")
        return [Id(x) for x in value.intersection(self.filter.ids)]


class FakeList(list):
    @classmethod
    def __class_getitem__(cls, _):
        return cls
    Add = list.append


class Bips:
    values = {}
    def __getattr__(self, name):
        return self.values.setdefault(name, len(self.values)+1)


@pytest.fixture
def api(monkeypatch):
    # Install only the read API surface. Transaction/Hide/Set/Load are absent.
    db = types.ModuleType("Autodesk.Revit.DB")
    values = dict(BuiltInParameter=Bips(), Element=Element, ElementId=Id,
        FamilyInstance=type("FamilyInstance", (Element,), {}),
        ElementType=ElementType, ElementIdSetFilter=IdSetFilter, FilteredElementCollector=Collector,
        Level=Level, LocationCurve=type("LocationCurve", (), {}), LocationPoint=type("LocationPoint", (), {}),
        Reference=object, RevitLinkInstance=Link, Transform=Transform, XYZ=Point, View=View,
        BoundingBoxXYZ=Box, ViewPlan=ViewPlan, PlanViewRange=Range,
        PlanViewPlane=Obj(TopClipPlane="top", CutPlane="cut", BottomClipPlane="bottom", ViewDepthPlane="depth"),
        LinkVisibility=Obj(ByHostView="host", ByLinkView="link", Custom="custom"),
        BuiltInCategory=Obj(OST_RvtLinks=-99, OST_Windows=-21, OST_Casework=-22, OST_GenericModel=-23),
        WorksetVisibility=Obj(Hidden="hidden", Visible="visible", UseGlobalSetting="global"),
        WorksetDefaultVisibilitySettings=Obj(GetWorksetDefaultVisibilitySettings=lambda doc:
                                               Obj(IsWorksetVisible=lambda wsid: doc.defaults[id_value(wsid)])),
        TemporaryViewMode=Obj(TemporaryHideIsolate="temp"),
        ParameterFilterElement=ParameterFilter, SelectionFilterElement=SelectionFilter)
    for k, v in values.items():
        setattr(db, k, v)
    autodesk = types.ModuleType("Autodesk")
    revit = types.ModuleType("Autodesk.Revit")
    autodesk.Revit, revit.DB = revit, db
    for name, val in [("Autodesk", autodesk), ("Autodesk.Revit", revit), ("Autodesk.Revit.DB", db),
                      ("System.Collections.Generic", Obj(List=FakeList))]:
        monkeypatch.setitem(sys.modules, name, val)
    # Force module reload with this read-only set of native doubles.
    import lowlife
    monkeypatch.delitem(sys.modules, "lowlife.linked_elements", raising=False)
    monkeypatch.delattr(lowlife, "linked_elements", raising=False)
    le = importlib.import_module("lowlife.linked_elements")
    monkeypatch.setattr("lowlife.i18n.current", lambda: "ru")
    Collector.calls = []
    yield Obj(db=db, le=le)
    sys.modules.pop("lowlife.linked_elements", None)
    if getattr(lowlife, "linked_elements", None) is le:
        delattr(lowlife, "linked_elements")


def setup(api, plan=True, workshared=False):
    doc = Doc(workshared)
    view = doc.add(ViewPlan(doc) if plan else View(doc))
    el = doc.add(Element(doc, eid=2**40+1))
    return doc, view, el, api.le.Item(el, doc)


def report(api, doc, view, item):
    return diag.diagnose(doc, view, [item])[0]


def rows(r, code):
    return [x for x in r["findings"] if x["code"] == code]


def test_hidden_category_parent_filter_and_temporary_collect_all(api):
    doc, view, el, item = setup(api)
    el.hidden.add(view.Id.Value)
    el.Category.Parent = Category(-11, name="Родитель")
    view.cat_hidden.add(-11)
    view.temp = True
    f = doc.add(ParameterFilter(doc, 300))
    selection = doc.add(SelectionFilter(301, [el.Id.Value]))
    view.filters = {300: (False, True), 301: (False, True)}
    r = report(api, doc, view, item)
    assert r["status"] == "confirmed" and r["element_id"] == 2**40+1
    assert {x["code"] for x in r["findings"] if x["level"] == "confirmed"} == {
        "element_hidden", "category_hidden", "temporary_hidden", "view_filter"}
    assert len(rows(r, "view_filter")) == 2
    assert f.calls == [el.Id.Value]


@pytest.mark.parametrize("visibility,enabled,matches,cats,expected", [
    (True, True, True, (-10,), False), (False, False, True, (-10,), False),
    (False, True, False, (-10,), False), (False, True, True, (-11,), False),
    (False, True, True, (-10,), True)])
def test_filter_requires_enabled_invisible_and_category_rule(api, visibility, enabled, matches, cats, expected):
    doc, view, el, item = setup(api)
    f = doc.add(ParameterFilter(doc, 300, matches, cats))
    view.filters[300] = (visibility, enabled)
    assert bool(rows(report(api, doc, view, item), "view_filter")) is expected


def test_filter_exception_and_unknown_collector_are_not_hidden_proof(api):
    doc, view, el, item = setup(api)
    view.filters[300] = (False, True)  # unavailable filter
    view.members[None] = None
    r = report(api, doc, view, item)
    assert r["membership"] is None and r["status"] == "unverified"
    assert rows(r, "filter_300_unverified") and not rows(r, "view_filter")


@pytest.mark.parametrize("opened,mode,default,code", [
    (False, "visible", True, "workset_closed"),
    (True, "hidden", True, "workset_hidden"),
    (True, "global", False, "workset_default_hidden"),
    (True, "visible", False, None),
    (True, "global", True, None)])
def test_effective_workset(api, opened, mode, default, code):
    doc, view, el, item = setup(api, workshared=True)
    doc.worksets[2], doc.defaults[2], view.ws_modes[2] = Workset(2, opened), default, mode
    r = report(api, doc, view, item)
    assert [f["code"] for f in r["findings"] if f["level"] == "confirmed"] == ([code] if code else [])


def test_template_attribution_only_controlled_parameter_and_active_settings(api):
    doc, view, el, item = setup(api, workshared=True)
    template = doc.add(View(doc, 55))
    template.IsTemplate = True
    template.Name = "Шаблон СС"
    model = api.db.BuiltInParameter.VIS_GRAPHICS_MODEL
    worksets = api.db.BuiltInParameter.VIS_GRAPHICS_WORKSETS
    template.controls = [model, worksets]
    template.free = [model]
    view.ViewTemplateId = template.Id
    view.cat_hidden.add(-10)
    doc.worksets[2], doc.defaults[2] = Workset(2), True
    template.ws_modes[2] = "hidden"
    view.ws_modes[2] = "visible"
    r = report(api, doc, view, item)
    assert rows(r, "category_hidden")[0]["template"] is None
    assert rows(r, "workset_hidden")[0]["template"] == "Шаблон СС"
    assert rows(r, "view_template")[0]["level"] == "info"
    view.temp_props = True
    r = report(api, doc, view, item)
    assert not rows(r, "workset_hidden")


@pytest.mark.parametrize("lo,hi,expected", [(10,12,"range_above"),(-5,-3,"range_below"),
                                           (-3,-1,None),(3,6,None),(9,9,"above_cut"),(5,6,"above_cut")])
def test_range_uses_real_project_elevations_depth_and_cut(api, lo, hi, expected):
    doc, view, el, item = setup(api)
    el.Category.IsCuttable = True
    el.box = Box((0,0,lo), (1,1,hi))
    r = report(api, doc, view, item)
    codes = {f["code"] for f in r["findings"] if f["level"] == "possible"}
    assert codes == ({expected} if expected else set())
    assert view.range.disposed


def test_unlimited_and_unresolved_are_distinct(api):
    doc, view, el, item = setup(api)
    el.box = Box((0,0,100), (1,1,101))
    view.range.ids["top"] = Range.Unlimited
    r = report(api, doc, view, item)
    assert not rows(r, "range_above") and "неограниченно" in rows(r, "range_planes")[0]["message"]
    view.range.ids["top"] = Id(999)
    r = report(api, doc, view, item)
    assert not rows(r, "range_above") and rows(r, "range_unverified")
    view.range.ids["depth"] = Id(999)
    el.box = Box((0,0,-100), (1,1,-99))
    assert not rows(report(api, doc, view, item), "range_below")


def test_rcp_upper_bound_includes_depth_and_no_above_cut_guess(api):
    doc, view, el, item = setup(api)
    view.ViewType = "CeilingPlan"
    view.range.ids["depth"] = Id(101)
    view.range.offset["depth"] = 3  # upper bound 13 rather than top 9
    el.box = Box((0,0,11),(1,1,12))
    r = report(api, doc, view, item)
    assert not rows(r, "range_above") and not rows(r, "above_cut")
    el.box = Box((0,0,14),(1,1,15))
    assert rows(report(api, doc, view, item), "range_above")


def test_rotated_crop_and_section_box_dont_classify_touching(api):
    doc, view, el, item = setup(api, plan=False)
    view.CropBoxActive = True
    view.CropBox = Box((0,0,0),(2,2,2), Transform(1,(10,0,0)))
    el.box = Box((0,0,0),(1,1,1), Transform(1,(10,0,50)))
    assert not rows(report(api, doc, view, item), "crop_box")  # XY only
    el.box = Box((0,0,0),(1,1,1), Transform(1,(20,0,0)))
    assert rows(report(api, doc, view, item), "crop_box")
    view.ViewType, view.IsSectionBoxActive = "ThreeD", True
    assert rows(report(api, doc, view, item), "section_box")


def test_native_collector_groups_by_distinct_link_instances_no_fallback(api):
    doc, view, el, item = setup(api)
    source = Doc()
    linked = source.add(Element(source, eid=el.Id.Value))
    a = doc.add(Link(doc, source, 20))
    b = doc.add(Link(doc, source, 21, Transform(1,(0,0,30))))
    ia, ib = api.le.Item(linked, source, a), api.le.Item(linked, source, b)
    view.members = {None: set(), 20: {linked.Id.Value}, 21: None}
    reports = diag.diagnose(doc, view, [item, ia, ib, ia])
    assert [r["membership"] for r in reports] == [False, True, None]
    assert [r["link_id"] for r in reports] == [None, 20, 21]
    assert len(Collector.calls) == 3
    assert not rows(reports[1], "range_above")
    assert rows(reports[2], "range_above")
    assert reports[0]["status"] == "unexplained"  # box exists, not fake visible


def test_linked_view_does_not_apply_host_element_id_filters(api):
    doc, view, el, item = setup(api)
    source = Doc(True)
    linked = source.add(Element(source, eid=el.Id.Value))
    source.worksets[2], source.defaults[2] = Workset(2), True
    linked_view = source.add(ViewPlan(source, eid=60))
    linked_view.ws_modes[2] = "hidden"
    source.add(SelectionFilter(301, [linked.Id.Value]))
    linked_view.filters[301] = (False, True)
    host_filter = doc.add(ParameterFilter(doc, 302))
    view.filters[302] = (False, True)  # category mismatch with link instance
    link = doc.add(Link(doc, source, eid=20))
    view.link_overrides[200] = Obj(LinkVisibilityType="link", LinkedViewId=linked_view.Id)
    r = report(api, doc, view, api.le.Item(linked, source, link))
    assert rows(r, "linked_view") and rows(r, "workset_hidden")[0]["scope"] == "linked_view"
    assert rows(r, "view_filter")[0]["level"] == "possible"
    assert not host_filter.calls
    assert not any(f["level"] == "confirmed" for f in r["findings"])
    view.link_overrides[20] = Obj(LinkVisibilityType="custom")
    r = report(api, doc, view, api.le.Item(linked, source, link))
    assert rows(r, "link_custom_unverified") and not rows(r, "view_filter")
    assert rows(r, "linked_rules_unverified")


def test_link_unloaded_and_explicit_id_never_silent_substitution(api):
    doc, view, el, item = setup(api)
    link = doc.add(Link(doc, None))
    found, note = diag.resolve_query(doc, "20:123")
    assert note and "ТОЛЬКО" in note and found[0].element is link
    r = report(api, doc, view, found[0])
    assert rows(r, "link_unloaded") and r["status"] == "confirmed"
    assert diag.resolve_query(doc, "host:"+str(el.Id))[0][0].element is el
    with pytest.raises(ValueError):
        diag.resolve_query(doc, "20:-1")


def test_bare_id_ambiguity_and_unresolved_target(api):
    doc, view, el, item = setup(api)
    source = Doc()
    linked = source.add(Element(source, eid=el.Id.Value))
    a, b = doc.add(Link(doc, source, 20)), doc.add(Link(doc, source, 21))
    found, note = diag.resolve_query(doc, str(el.Id))
    assert len(found) == 3 and note is None
    assert diag.resolve_query(doc, "21:"+str(el.Id))[0][0].link is b


def test_no_mutating_api_and_bad_view_rejected(api):
    doc, view, el, item = setup(api)
    view.ViewType = "DrawingSheet"
    with pytest.raises(ValueError):
        diag.diagnose(doc, view, [item])
    view.ViewType = "FloorPlan"
    view.IsTemplate = True
    with pytest.raises(ValueError):
        diag.diagnose(doc, view, [item])


@pytest.mark.parametrize("first,second,expected", [
    (core.plane(core.FINITE, 1), core.plane(core.FINITE, 0), core.plane(core.FINITE,0)),
    (core.plane(core.FINITE, 1), core.plane(core.UNKNOWN), core.plane(core.UNKNOWN)),
    (core.plane(core.UNLIMITED), core.plane(core.UNKNOWN), core.plane(core.UNLIMITED)),
])
def test_outer_range_bound_invariant(first,second,expected):
    assert core.union_bound(first,second,True) == expected


def test_noncuttable_tray_above_cut_is_not_a_cause(api):
    doc, view, el, item = setup(api)
    el.box = Box((0,0,6), (1,1,8))
    assert not rows(report(api, doc, view, item), "above_cut")
    del el.Category.IsCuttable
    r = report(api, doc, view, item)
    assert rows(r, "above_cut_unverified") and not rows(r, "above_cut")


def test_family_exceptions_and_cutting_parameter(api):
    doc, view, _, _ = setup(api)
    el = doc.add(api.db.FamilyInstance(doc, eid=999))
    el.Category = Category(-23, cuttable=True)
    el.box = Box((0,0,6), (1,1,8))
    item = api.le.Item(el, doc)
    assert not rows(report(api, doc, view, item), "above_cut")
    el.Category = Category(-10, cuttable=True)
    el.Symbol = Obj(Family=Obj(get_Parameter=lambda p: Obj(AsInteger=lambda: 0)))
    assert not rows(report(api, doc, view, item), "above_cut")
    el.Symbol = Obj(Family=Obj(get_Parameter=lambda p: Obj(AsInteger=lambda: 1)))
    assert rows(report(api, doc, view, item), "above_cut")


def test_link_instance_hidden_is_separate_from_source_view(api):
    doc, view, _, _ = setup(api)
    source = Doc()
    linked = source.add(Element(source))
    link = doc.add(Link(doc, source))
    link.hidden.add(view.Id.Value)
    r = report(api, doc, view, api.le.Item(linked, source, link))
    assert rows(r, "element_hidden")[0]["scope"] == "link_instance"
    assert r["status"] == "confirmed"


def test_failed_transform_is_not_identity_or_outside_range(api):
    doc, view, _, _ = setup(api)
    source = Doc()
    linked = source.add(Element(source, box=Box((0,0,50),(1,1,51))))
    link = doc.add(Link(doc, source))
    def fail():
        raise ValueError("transform unavailable")
    link.GetTotalTransform = fail
    r = report(api, doc, view, api.le.Item(linked, source, link))
    assert rows(r, "geometry_unverified") and not rows(r, "range_above")


def test_unknown_filter_enabled_status_is_not_a_hidden_filter(api):
    doc, view, el, item = setup(api)
    doc.add(ParameterFilter(doc, 300))
    view.filters[300] = (False, True)
    def unavailable(fid):
        raise AttributeError("unsupported")
    view.GetIsFilterEnabled = unavailable
    r = report(api, doc, view, item)
    assert rows(r, "filter_300_unverified") and not rows(r, "view_filter")


def test_structural_upwards_range_is_not_treated_as_floor_plan(api):
    doc, view, el, item = setup(api)
    view.ViewType = "EngineeringPlan"
    doc.add(Obj(Id=Id(120), PlanViewDirection="Up"))
    el.box = Box((0,0,50),(1,1,51))
    r = report(api, doc, view, item)
    assert rows(r, "range_unverified") and not rows(r, "range_above")


def test_link_override_read_from_controlling_template_only(api):
    doc, view, _, _ = setup(api)
    template = doc.add(View(doc, 55))
    template.Name = "Шаблон"
    template.IsTemplate = True
    template.controls = [api.db.BuiltInParameter.VIS_GRAPHICS_RVT_LINKS]
    view.ViewTemplateId = template.Id
    source = Doc()
    link = doc.add(Link(doc, source))
    linked = source.add(Element(source, category=Category(17, Category(-11))))
    item = api.le.Item(linked, source, link)
    view.cat_hidden.update([17, -11])
    template.link_overrides[200] = Obj(LinkVisibilityType="host")

    def reject_local_read(_):
        raise ValueError("The view does not support link graphical overrides.")

    view.GetLinkOverrides = reject_local_read
    r = report(api, doc, view, item)
    assert rows(r, "linked_by_host")[0]["template"] == template.Name
    hidden = rows(r, "linked_host_category")
    assert len(hidden) == 1 and "-11" in hidden[0]["message"]
    assert not rows(r, "link_settings_unverified")
    view.temp_props = True
    del view.GetLinkOverrides
    view.link_overrides[20] = Obj(LinkVisibilityType="custom")
    r = report(api, doc, view, item)
    assert rows(r, "link_custom_unverified")[0]["template"] is None
    assert not rows(r, "linked_by_host")


def test_closed_workset_also_reports_graphic_setting(api):
    doc, view, _, item = setup(api, workshared=True)
    doc.worksets[2] = Workset(2, False)
    view.ws_modes[2] = "hidden"
    r = report(api, doc, view, item)
    assert rows(r, "workset_closed") and rows(r, "workset_hidden")


@pytest.mark.parametrize("text", ["0", "host:", "1:2:3", "-1", "9223372036854775808", "²"])
def test_bad_input_explains_accepted_formats(api, text):
    with pytest.raises(ValueError, match="host:123"):
        diag.resolve_query(Doc(), text)


@pytest.mark.parametrize("action", ["cancel", "ambiguous", "linked", "selection"])
def test_button_reports_only_chosen_target_and_respects_cancel(api, monkeypatch, action):
    import lowlife
    from lowlife import visibility_diagnostics_ui as ui
    doc, view, el, _ = setup(api)
    doc.ActiveView = view
    source = Doc()
    source.add(Element(source, el.Id.Value))
    doc.add(Link(doc, source))
    doc.add(Link(doc, source, eid=21))
    el.Name = "Тест | <Лоток>"
    el.hidden.add(view.Id.Value)
    uidoc = Obj(Document=doc, Selection=Obj(
        GetReferences=lambda: [],
        GetElementIds=lambda: [el.Id] if action == "selection" else []))
    tables, choices, prompts = [], [], []

    def enter(*args, **kwargs):
        prompts.append(kwargs["prompt"])
        return None if action == "cancel" else str(el.Id.Value)

    def choose(options, title):
        choices.extend(options)
        if action == "linked":
            return next(it for it in options.values() if it.is_linked and it.link.Id.Value == 21)

    output = Obj(print_md=lambda text: None, print_table=lambda **kw: tables.append(kw))
    pyrevit = Obj(revit=Obj(doc=doc, uidoc=uidoc), script=Obj(get_output=lambda: output))
    monkeypatch.setitem(sys.modules, "pyrevit", pyrevit)
    monkeypatch.setitem(sys.modules, "lowlife.dialogs", Obj(Forms=lambda: Obj(alert=pytest.fail)))
    monkeypatch.setattr(lowlife, "select_list", Obj(show_dropdown=enter, choose=choose), raising=False)
    if action == "linked":
        monkeypatch.setattr("lowlife.i18n.current", lambda: "en")
    ui.main()
    assert len(prompts) == (0 if action == "selection" else 1)
    assert len(choices) == (3 if action in ("ambiguous", "linked") else 0)
    if action in ("cancel", "ambiguous"):
        assert not tables and not Collector.calls
        return
    summary, details = tables
    assert len(summary["table_data"]) == 1
    row = summary["table_data"][0]
    assert row[1] == el.Id.Value
    if action == "linked":
        assert row[2] == 21 and summary["title"] == "Diagnose invisibility"
        assert all(r[1] == 21 for r in details["table_data"])
    else:
        assert "|" not in row[0] and "&lt;Лоток&gt;" in row[0]
        assert details["table_data"][0][3] == "Подтверждено"
