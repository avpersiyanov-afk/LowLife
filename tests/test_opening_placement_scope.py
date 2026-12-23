import ast
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace as NS
from lowlife import tray_boxes_core as core

ROOT=Path(__file__).parents[1]


def placement_fixture(monkeypatch):
    """All four axes are inside the neighboring family's expanded bounds."""
    import sys
    from unittest.mock import Mock
    from lowlife import opening_tasks_core as tasks
    from lowlife import opening_levels_core
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_revit.py').read_text(encoding='utf-8'))
    methods=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('place','placement_groups')]
    monkeypatch.setitem(sys.modules,'lowlife.opening_levels',NS(assign_level=lambda *a:None))
    monkeypatch.setitem(sys.modules,'lowlife.opening_tasks_views',NS(sync_selection_filters=lambda *a:None))
    host=NS(UniqueId='wall',Category=NS(Id=1))
    crossing=NS(host=host,kind='wall')
    source=NS(UniqueId='link',GetLinkDocument=lambda:object())
    routes=[NS(UniqueId=str(i),Id=i,element=i,Category=NS(Id=1),Location=NS(Curve=NS(Direction=None))) for i in range(4)]
    doc=Mock()
    existing=NS(Id=22,UniqueId='old',data=dict(owner_uid='old',task_id='old-task',source_uid='0',
                host_uid='wall',host_link_uid='link',recipient='KR'),Location=Mock())
    existing.Location.Rotation=0
    instances=[existing]
    placer=Mock(at_bottom=False,existing=list(instances),result=NS(filter_errors=[],missing_params=set()))
    placer.level_resolver.resolve.return_value=(NS(UniqueId='level'),{})
    placer._existing_at.side_effect=lambda origin,center,candidates=None:next(iter(
        placer.existing if candidates is None else candidates),None)
    def create(*args):
        inst=NS(UniqueId=str(len(instances)),data=None)
        instances.append(inst)
        placer.existing.append(inst)
        return inst
    placer._create.side_effect=create
    def shape(r,*args):
        return core.Box('wall',(r.Id*70,0,0),(1,0,0),150,200,150,200),None
    boxes=Mock(BoxPlacer=lambda *args:placer,box_for=shape,mm=float,ft=float,
               fit_vertical_host=lambda box,*args:box,_id_int=int)
    boxes._Source.return_value=NS(link=source,doc=object())
    placer._apply_sizes.side_effect=lambda i,b:setattr(i,'sizes',dict(w=b.width,d=b.depth,h=b.height))
    store=Mock(registry=lambda doc:tasks.empty_registry(),model_id=lambda doc:'model',
               write=lambda inst,data:setattr(inst,'data',data))
    scope=dict(core=tasks,geometry=core,store=store,metadata=lambda i:i.data,boxes=boxes,unicode=str,opening_levels_core=opening_levels_core,
               FilteredElementCollector=lambda doc:NS(OfClass=lambda cls:instances),FamilyInstance=object,
               Options=NS,ViewDetailLevel=Mock(),coalesce_crossings=lambda *args:[crossing],
               SubTransaction=lambda doc:Mock(Commit=lambda:1),TransactionStatus=NS(Committed=1,Started=0),
               LocationPoint=object,ElementTransformUtils=Mock(),XYZ=Mock(),Line=Mock(),
               read_size=lambda i,k:i.sizes[k],BuiltInCategory=NS(OST_Roofs=2,OST_PipeCurves=3),host_geometry=Mock(),
               visible_issue=Mock(),tr=lambda ru,en:en)
    exec(compile(ast.Module(body=methods,type_ignores=[]),'place','exec'),scope)
    settings=dict(opening_increase='auto',opening_json_param='',box_width_param='w',
                  box_depth_param='d',box_height_param='h')
    return routes,instances,placer,lambda rr:scope['place'](doc,rr,source,None,settings,None)


def test_vis_duct_neighbors_keep_independent_drafts_and_manual_boxes_still_block(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    entries,errors=place(routes)
    assert not errors
    assert len(entries)==4 and entries[0][2].data['task_id']=='old-task'
    assert len({inst.data['task_id'] for inst in instances})==4
    manual=NS(Id=501,UniqueId='manual',data=None)
    placer.existing=list(instances)+[manual]
    routes[0].UniqueId='new'
    entries,errors=place(routes[:1])
    assert not entries and len(errors)==1 and 'unmanaged' in errors[0][1]
    assert '501' in errors[0][1]


def test_empty_model_does_not_treat_first_created_box_as_unmanaged(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    instances.clear()
    placer.existing=[]
    for route in routes:
        route.Category.Id=3
    entries,errors=place(routes)
    assert not errors and len(entries)==len(instances)==1
    assert instances[0].data['source_uids']==['0','1','2','3']
    assert instances[0].sizes==dict(w=460,d=200,h=250)


def test_pipe_placement_preserves_guid_reverses_order_and_rejects_partial_update(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    for route in routes:
        route.Category.Id=3
    for selection in (routes,routes[::-1]):
        entries,errors=place(selection)
        assert not errors and len(entries)==len(instances)==1
        inst=entries[0][2]
        assert inst.data['task_id']=='old-task'
        assert inst.data['source_uids']==['0','1','2','3']
        assert inst.sizes==dict(w=460,d=200,h=250)
    entries,errors=place(routes[1:2])
    assert not entries and 'all pipes' in errors[0][1]
    assert inst.sizes['w']==460


def test_pipe_group_with_two_previous_drafts_preserves_both_for_review(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    for route in routes:
        route.Category.Id=3
    second=NS(Id=502,UniqueId='other',data=dict(instances[0].data,owner_uid='other',source_uid='1',task_id='other-task'))
    instances.append(second)
    placer.existing=list(instances)
    entries,errors=place(routes)
    assert not entries and len(errors)==4
    assert all('Multiple existing' in error for _,error in errors)
    assert all('22, 502' in error for _,error in errors)
    assert [i.data['task_id'] for i in instances]==['old-task','other-task']
    placer._apply_sizes.assert_not_called()


def test_preflight_cancel_stops_before_selection_or_model_operations():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_ui.py').read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='place')
    fn.body=[n for n in fn.body if not isinstance(n,ast.ImportFrom)]
    def fail(*args):raise AssertionError('must not proceed after cancelling the scheme')
    scope=dict(parts=NS(require_choice=lambda *a:None),revit=NS(doc=None,uidoc=None),
               tray_boxes_result=NS(show=lambda *a,**kw:(False,0)),pick_routes=fail)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'place','exec'),scope)
    scope['place'](dict(opening_project='P',opening_increase='auto',size_extra_mm=50))


def test_shared_scheme_preflight_example_uses_eir_per_side_and_znp_rule():
    tree=ast.parse((ROOT/'lib/lowlife/tray_boxes_result.py').read_text(encoding='utf-8'))
    assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='example')
    scope=dict(core=core,preflight=True,clearance_mm=50)
    exec(compile(ast.Module(body=[assignment],type_ignores=[]),'scheme','exec'),scope)
    box=scope['example']
    assert round(box.width*304.8)==500
    assert round(box.height*304.8)==300
    assert core.recommended_increase_mm(max(core.opening_sides(box))*304.8)==100


def test_scope_check_excludes_crossings_outside_selected_area():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_revit.py').read_text(encoding='utf-8'))
    assignment=next(n for n in ast.walk(tree) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='scope_bounds')
    condition=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp)
                   and isinstance(n.test.values[0],ast.Name) and n.test.values[0].id=='scope_bounds')
    append=ast.parse('accepted.append(box.center)').body[0]
    loop=ast.For(target=ast.Name(id='box',ctx=ast.Store()),iter=ast.Name(id='boxes_to_test',ctx=ast.Load()),
                 body=[assignment,condition,append],orelse=[])
    loop=ast.fix_missing_locations(loop)
    class Outline:
        def __init__(self,lo,hi):self.lo,self.hi=lo,hi
        def Contains(self,p,tol):return all(a-tol<=v<=b+tol for a,v,b in zip(self.lo,p,self.hi))
    bound=NS(Min=(0,0,0),Max=(10,10,10),Transform=NS(Inverse=NS(OfPoint=lambda p:p)))
    scope=dict(settings={'_opening_scope_bounds':[bound]},Outline=Outline,boxes=NS(_xyz=lambda p:p),
               boxes_to_test=[NS(center=(5,5,5)),NS(center=(50,5,5))],accepted=[])
    exec(compile(ast.Module(body=[loop],type_ignores=[]),'scope','exec'),scope)
    assert scope['accepted']==[(5,5,5)]


def test_scope_picker_offers_existing_areas_and_filters_eligible_routes():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_ui.py').read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='pick_routes')
    fn.body=[n for n in fn.body if not isinstance(n,ast.ImportFrom)]
    bounds=object()
    area=NS(Id=5,get_BoundingBox=lambda _:bounds)
    areas=[area]
    routes=[NS(valid=True),NS(valid=False)]
    class Collector(list):
        def OfCategory(self,category):return Collector(areas)
        def WhereElementIsNotElementType(self):return self
        def WherePasses(self,flt):return self
    class Generic:
        def __class_getitem__(cls,t):return list
    mode=['all'];offered=[]
    def choose(options,title,multiple=False):
        if multiple:return [area]
        offered.append(list(options.values()));return mode[0]
    scope=dict(OrderedDict=OrderedDict,List=Generic,ElementId=int,ElementFilter=object,
               BuiltInCategory=NS(OST_VolumeOfInterest=9,route=1),revit=NS(doc=None),
               FilteredElementCollector=lambda doc:Collector(routes),
               ElementMulticategoryFilter=lambda cats:cats,BoundingBoxIntersectsFilter=lambda bounds:bounds,
               LogicalOrFilter=lambda regions:regions,choose=choose,tr=lambda ru,en=None:en or ru,
               mep=NS(CATEGORY_NAMES=['route'],RouteSelectionFilter=lambda settings:NS(AllowElement=lambda el:el.valid)),
               boxes=NS(safe_element_name=lambda scope:'Scope',_id_int=int,_outline=lambda b:b,_box_points=lambda b:b),
               selected_elements=lambda filt:['manually selected'])
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'pick','exec'),scope)
    settings={}
    assert scope['pick_routes'](settings)==[routes[0]]
    assert 'scopes' in offered[-1]
    mode[0]='scopes'
    assert scope['pick_routes'](settings)==[routes[0]]
    assert settings['_opening_scope_bounds']==[bounds]
    mode[0]='manual';areas[:]=[]
    assert scope['pick_routes']({})==['manually selected']
    assert 'scopes' not in offered[-1]
    mode[0]=None
    assert scope['pick_routes']({})==[]
