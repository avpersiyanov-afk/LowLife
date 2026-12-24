"""Exercise the real adapter functions without loading Revit or WPF."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parents[1]


def load_function(file, name, ns):
    tree = ast.parse((ROOT / 'lib/lowlife' / file).read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.body = [n for n in node.body if not isinstance(n, ast.ImportFrom)]
    exec(compile(ast.Module(body=[node], type_ignores=[]), file, 'exec'), ns)
    return ns[name]


class Lists:
    def __class_getitem__(cls, _):
        return cls

    def __new__(cls, items=()):
        return list(items)


class Filter:
    def __init__(self):
        self.ids = []
        self.writes = 0
        self.Id = 99

    def SetElementIds(self, ids):
        self.ids = list(ids)
        self.writes += 1

    def GetElementIds(self):
        return self.ids


class Collector(list):
    def OfClass(self, _):
        return self

    def WherePasses(self, _):
        return self

    def WhereElementIsNotElementType(self):
        return self


def box(eid, status, owner=True, project='P'):
    return NS(Id=eid, UniqueId=str(eid), Category=NS(Id=1), status=status,
              data=dict(owner_uid=str(eid) if owner else 'original', project=project),
              LookupParameter=lambda _: NS(AsString=lambda: status))


def test_nonfilterable_family_parameter_uses_selection_and_reuses_filter():
    instances = [box(1, 'Issued'), box(2, 'Draft')]
    saved = {}
    ns = dict(doc=None, use_parameters=False, root='P/1', prefix='Control', instances=instances,
              settings={'opening_status_param': 'Status'}, FilterElement=object,
              SelectionFilterElement=Filter, List=Lists, ElementId=int,
              _selection_filter=lambda *args: Filter(),
              safe_name=lambda s, _: s, api=NS(core=NS(guid=lambda: 'guid')),
              existing=lambda key, _: saved.get(key),
              remember=lambda key, f: saved.setdefault(key, f))
    pf = load_function('opening_tasks_views.py', 'pf', ns)
    f = pf('/color/1', 'Issued', 'Issued')
    assert f.ids == [1]
    assert pf('/color/1', 'Issued', 'Issued') is f
    assert pf('/hide/2', 'Others', 'Issued', True).ids == [2]
    # No rule factory is available: any attempted parameter-rule creation fails.


def test_filterable_parameter_path_uses_parameter_rules():
    calls = []
    class ParamFilter:
        @staticmethod
        def Create(doc, name, categories, rules):
            calls.append((categories, rules))
            return NS()
    ns = dict(use_parameters=True, root='P/1', prefix='Control',
              doc=None, categories=[1], ids={'opening_json_param': 5, 'opening_status_param': 6},
              existing=lambda *args: None, remember=lambda key, f: f,
              FilterElement=object, SelectionFilterElement=Filter, List=Lists, ElementFilter=object,
              ParameterFilterElement=ParamFilter,
              ParameterFilterRuleFactory=NS(CreateContainsRule=lambda *a: ('contains', a),
                  CreateEqualsRule=lambda *a: ('equals', a)),
              ElementParameterFilter=lambda *a: a, LogicalAndFilter=lambda a: a,
              safe_name=lambda s, _: s, api=NS(core=NS(guid=lambda: 'guid')))
    pf = load_function('opening_tasks_views.py', 'pf', ns)
    pf('/color/1', 'Issued', 'Issued')
    assert calls == [([1], [(('contains', (5, 'task_id')),),
                            (('equals', (6, 'Issued')), False)])]


def test_fallback_membership_refreshes_after_status_change_and_deletion():
    issued, hidden, other_project = Filter(), Filter(), Filter()
    issued.ids = [10]  # stale deleted element
    hidden.ids = [20]
    objects = {'i': issued, 'h': hidden, 'o': other_project}
    elements = [box(1, 'Issued'), box(2, 'Draft'), box(3, 'Issued', owner=False),
                box(4, 'Issued', project='Q')]
    registry = {'control_views': {'P/1/color/1': 'i', 'P/1/hide/2': 'h', 'Q/1/color/1': 'o'}}
    doc = NS(GetElement=objects.get)
    ns = dict(SelectionFilterElement=Filter, FamilyInstance=object,
              FilteredElementCollector=lambda _: Collector(elements),
              List=Lists, ElementId=int, STATUSES=[('Draft', None), ('Issued', None)],
              api=NS(metadata=lambda el: el.data, boxes=NS(_id_int=int)))
    sync = load_function('opening_tasks_views.py', 'sync_selection_filters', ns)
    sync(doc, {'opening_project': 'P', 'opening_status_param': 'Status'}, registry)
    assert issued.ids == [1]
    assert hidden.ids == [2]
    assert other_project.writes == 0
    sync(doc, {'opening_project': 'P', 'opening_status_param': 'Status'}, registry)
    assert issued.writes == 1  # unchanged membership is not rewritten
    elements[:] = [box(2, 'Issued')]
    sync(doc, {'opening_project': 'P', 'opening_status_param': 'Status'}, registry)
    assert issued.ids == [2]
    assert hidden.ids == []


def test_preview_unhides_through_existing_element_api_helper():
    class IdList(list):
        @property
        def Count(self):
            return len(self)
        def Add(self, v):
            self.append(v)
    class Generic:
        def __class_getitem__(cls, _):
            return IdList
    elements = [NS(Id=i, IsHidden=lambda view, h=h: h) for i, h in [(1, True), (2, False)]]
    shown = []
    view = NS(UnhideElements=lambda ids: shown.extend(ids))
    unhide = load_function('loi_check.py', '_unhide_all', dict(
        List=Generic, ElementId=int, FilteredElementCollector=lambda _: Collector(elements)))
    unhide(None, view)
    assert shown == [1]
    tree = ast.parse((ROOT / 'lib/lowlife/opening_tasks_focus.py').read_text(encoding='utf-8'))
    assert not any(isinstance(n, ast.Attribute) and n.attr == 'GetHiddenElementIds' for n in ast.walk(tree))
    for name in ('structures_view',):
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
        assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_unhide_all'
                   for n in ast.walk(fn))


def test_register_failure_does_not_discard_created_views():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_views.py').read_text(encoding='utf-8'))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='build')
    start=next(i for i,n in enumerate(build.body) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='schedule_tx')
    end=next(i for i,n in enumerate(build.body[start:],start) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Attribute) and n.value.func.attr=='save_registry')
    events=[]
    class Tx:
        def __init__(self,doc):pass
        def Start(self):events.append('start')
        def RollBack(self):events.append('rollback')
        def Dispose(self):events.append('dispose')
    managed={'P/view':'view'}
    def broken(*args):
        managed['P/register']='rolled-back'
        raise ValueError('unsupported field')
    output=['existing view']
    messages=[]
    scope=dict(SubTransaction=Tx,doc=None,managed=managed,settings={},drafts=[],registry={},
               build_register=broken,output=output,forms=NS(alert=messages.append),tr=lambda ru,en=None:en or ru)
    exec(compile(ast.Module(body=build.body[start:end],type_ignores=[]),'register-rollback','exec'),scope)
    assert events==['start','rollback','dispose']
    assert managed=={'P/view':'view'} and output==['existing view']
    assert len(messages)==1 and 'unsupported field' in messages[0]


def test_preview_isolation_queries_only_crop_and_never_converts_whole_view():
    calls=[]
    class Id(int):
        InvalidElementId=-1
    class V:
        Id=100
        UniqueId='view'
        Category=object()
    view=V()
    view.IsTemporaryHideIsolateActive=lambda: True
    view.DisableTemporaryViewMode=lambda mode: calls.append(('reset',mode))
    view.UnhideElements=lambda ids: calls.append(('show',ids))
    elements=[NS(Id=eid,Category=object(),CanBeHidden=lambda v: True) for eid in (1,2,3,4,5)]
    class SpatialCollector(Collector):
        def WherePasses(self, region):
            assert region==('near','far')
            calls.append(('region',region))
            return self
    doc=NS(GetElement=lambda eid: NS(Id=eid,IsHidden=lambda view: eid==1))
    scope=dict(ElementId=Id, List=Lists, View=V,
               TemporaryViewMode=NS(TemporaryHideIsolate='temporary'),
               boxes=NS(_id_int=int), _keep_with_nested=lambda doc, ids: ids | {4,100},
               BoundingBoxIntersectsFilter=lambda outline: outline, Outline=lambda a,b: (a,b),
               FilteredElementCollector=lambda doc: SpatialCollector(elements+[view]),
               _hide_by_filter=lambda doc,view,ids,name: calls.append(('hide',ids)))
    isolate=load_function('opening_tasks_visibility.py','isolate_preview',scope)
    isolate(doc,view,[NS(Id=i) for i in (1,2,3)],NS(Min='near',Max='far'))
    assert calls==[('show',[1]),('reset','temporary'),('region',('near','far')),('hide',[5])]
    # No IsolateElementsTemporary/Convert... method exists on the fake view.


def test_control_visibility_isolates_boxes_and_preserves_structures_only_on_plans():
    class V:
        Id = 100
        UniqueId = 'control'
        Category = NS(Id=1)
        def CanBeHidden(self, view):
            raise AssertionError('must never inspect a view for hiding')
    elements = [NS(Id=eid, Category=NS(Id=cat), CanBeHidden=lambda v: True)
                for eid, cat in [(1, 1), (2, 1), (3, 2), (4, 3), (5, 4)]]
    hidden, categories = [], []
    annotation_modes=[]
    queries=[]
    view = V()
    def collect(doc):
        queries.append(doc)
        return Collector(elements+[view])
    class Id(int):
        InvalidElementId=-1
    scope = dict(ElementId=Id, View=V, List=Lists,
                 ElementMulticategoryFilter=lambda ids: ids, DisplayStyle=NS(ShadingWithEdges=1), RevitLinkInstance=object,
                 transparent_structures=lambda *a: None,
                 BuiltInCategory=NS(OST_RvtLinks=4,OST_TextNotes=8),
                 boxes=NS(_id_int=int), structural_categories=lambda: {2},
                 _keep_with_nested=lambda doc, ids: ids,
                 _hide_other_categories=lambda doc, v, ids, **kw: (categories.append(ids),annotation_modes.append(kw["include_annotations"])),
                 _hide_by_filter=lambda doc, v, ids, name: hidden.append(ids),
                 FilteredElementCollector=collect)
    configure = load_function('opening_tasks_visibility.py', 'configure', scope)
    cache={}
    configure(None, view, [elements[0]],cache=cache)
    assert categories[-1] == {1,8}
    assert hidden[-1] == [2]  # unrelated family in the box category
    configure(None, view, [elements[0]], structures=True,cache=cache)
    assert categories[-1] == {1, 2, 4, 8}  # boxes, structures, links; no MEP category
    assert hidden[-1] == [2]
    assert view.ViewTemplateId == -1
    assert len(queries)==2  # one category snapshot plus one native link query
    assert annotation_modes==[True,True]



def test_coordination_plans_show_both_disciplines_for_either_recipient():
    from lowlife import tray_boxes_core
    class Id(int):
        InvalidElementId = -1
    class Plan:
        Id = 101
        UniqueId = 'plan'
        def HideElements(self, ids):
            self.hidden.update(ids)
        def UnhideElements(self, ids):
            self.hidden.difference_update(ids)

    def link(key, title):
        return NS(Id=key, UniqueId=str(key), CanBeHidden=lambda v: True,
                  IsHidden=lambda v: key in v.hidden,
                  GetLinkDocument=lambda: NS(Title=title) if title else None)

    links = [link(10, 'Проект-АР_1'), link(11, 'Building-KR_2'),
             link(12, 'АР_Корпус-2'), link(13, 'aR.rvt'), link(14, 'Проект-КР'),
             link(15, 'Parking-ОВ'), link(16, None), link(17, 'Custom host')]
    cats, faded = [], []
    scope = dict(ElementId=Id, View=Plan, List=Lists, ElementMulticategoryFilter=lambda ids: ids,
                 DisplayStyle=NS(ShadingWithEdges=1, Wireframe=2), RevitLinkInstance=object,
                 transparent_structures=lambda doc,v,ls,*args: faded.append({l.Id for l in ls}),
                 BuiltInCategory=NS(OST_Walls=2,OST_Floors=3,OST_RvtLinks=4,OST_Roofs=5,
                                    OST_StructuralColumns=6,OST_StructuralFraming=7,OST_TextNotes=8,OST_Columns=9),
                 boxes=NS(_id_int=int), structural_categories=lambda: {2,3,5,6,7},
                 is_architecture_or_structure_model=tray_boxes_core.is_architecture_or_structure_model,
                 _keep_with_nested=lambda doc, ids: ids,
                 _hide_other_categories=lambda doc,v,ids,**kw: cats.append(ids),
                 _hide_by_filter=lambda *a: None, FilteredElementCollector=lambda doc: Collector())
    configure=load_function('opening_tasks_visibility.py','configure',scope)
    cache={'links':links}
    for selected in ({'10'}, {'11'}, {'17'}, set()):
        v=Plan()
        v.hidden={10,11,12,13,14,17}
        configure(None,v,[box(1,'Draft')],structures=True,cache=cache,source_ids=selected)
        assert v.DisplayStyle == 2
        expected={10,11,12,13,14} | set(map(int,selected))
        assert faded[-1]==expected
        assert v.hidden==set(range(10,18))-expected
        assert cats[-1]==set(range(1,10))
        assert len(selected)<=1


def test_transparent_structure_context_keeps_box_and_existing_graphics():
    changed=[]
    class Graphics:
        line_color='retained'
        def SetSurfaceTransparency(self, value):
            self.transparency=value
    view=NS(CanCategoryBeHidden=lambda cid: True,
            GetCategoryOverrides=lambda cid: Graphics(),
            SetCategoryOverrides=lambda cid, ogs: changed.append(('category',cid,ogs)),
            GetElementOverrides=lambda eid: Graphics(),
            SetElementOverrides=lambda eid, ogs: changed.append(('element',eid,ogs)))
    scope=dict(ElementId=int, structural_categories=lambda: {1,2}, STRUCTURE_TRANSPARENCY=70)
    apply=load_function('opening_tasks_visibility.py','transparent_structures',scope)
    apply(None,view,links=[NS(Id=10)])
    assert {(kind,eid) for kind,eid,ogs in changed}=={('category',1),('category',2),('element',10)}
    assert all(ogs.transparency==70 and ogs.line_color=='retained' for kind,eid,ogs in changed)
    # No box IDs/categories are touched and no whole-model collector is needed.


def test_general_3d_frame_uses_only_boxes_matching_its_status():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_views.py').read_text(encoding='utf-8'))
    assignments={n.targets[0].id:n for n in ast.walk(tree) if isinstance(n,ast.Assign)
                 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('framed','bounds','points')}
    condition=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='points')
    block=[assignments[name] for name in ('framed','bounds','points')]+[condition]
    a=NS(LookupParameter=lambda name:NS(AsString=lambda:'Issued'),get_BoundingBox=lambda _:['box A'])
    b=NS(LookupParameter=lambda name:NS(AsString=lambda:'Draft'),get_BoundingBox=lambda _:['box B'])
    frames=[]
    view=NS(SetSectionBox=frames.append)
    scope=dict(instances=[a,b],status='Issued',settings={'opening_status_param':'Status'},
               api=NS(boxes=NS(_box_points=lambda bound:bound,ft=lambda mm:mm)),
               projected_box=lambda points,frame,pad:(points,pad),Transform=NS(Identity='world'),view=view)
    exec(compile(ast.Module(body=block,type_ignores=[]),'frame','exec'),scope)
    assert frames==[(['box A'],500)] and view.IsSectionBoxActive
    scope['status']=None
    exec(compile(ast.Module(body=block,type_ignores=[]),'frame','exec'),scope)
    assert frames[-1]==(['box A','box B'],500)
