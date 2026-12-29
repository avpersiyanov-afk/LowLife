import ast
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace as NS
from lowlife import tray_boxes_core as core

ROOT=Path(__file__).parents[1]


def placement_fixture(monkeypatch, spacing=70, openings=None, increase="auto", centers=None, stage=None, zero=0, selected_levels=None, other_level=None):
    """All four axes are inside the neighboring family's expanded bounds."""
    import sys
    from unittest.mock import Mock
    from lowlife import opening_tasks_core as tasks
    from lowlife import opening_levels_core, box_revisions
    monkeypatch.setattr(box_revisions,'route_stamp',lambda items:{x.UniqueId:[] for x in items})
    from lowlife.level_name_template import LevelNameTemplate, DEFAULT_TEMPLATE
    from datetime import datetime
    import lowlife
    level=NS(UniqueId='level',Name='Этаж 1',ProjectElevation=-1000)
    resolver=NS(level_template=LevelNameTemplate(DEFAULT_TEMPLATE),
                resolve=lambda c:(level,dict(box_level_uid='level')))
    if other_level:
        second=NS(host=NS(UniqueId='other-wall',Category=NS(Id=1)),kind='wall',link=None)
        resolver.resolve=lambda c:(other_level,dict(box_level_uid=other_level.UniqueId)) if c is second else (level,dict(box_level_uid=level.UniqueId))
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_revit.py').read_text(encoding='utf-8'))
    methods=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('place','placement_groups','draft_writer')]
    monkeypatch.setitem(sys.modules,'lowlife.opening_levels',NS(assign_level=lambda *a:None,Resolver=lambda d:resolver))
    monkeypatch.setitem(sys.modules,'lowlife.opening_tasks_neighbors',NS(route_warnings=lambda *args:[]))
    monkeypatch.setitem(sys.modules,'lowlife.opening_tasks_views',NS(sync_selection_filters=lambda *a:None))
    host=NS(UniqueId='wall',Category=NS(Id=1))
    crossing=NS(host=host,kind='wall')
    source=NS(UniqueId='link',GetLinkDocument=lambda:object())
    crossing.link=source
    if other_level:second.link=source
    routes=[NS(UniqueId=str(i),Id=i,element=i,Category=NS(Id=1),Location=NS(Curve=NS(Direction=None))) for i in range(4)]
    doc=Mock(GetElement=lambda uid:next((r for r in routes if r.UniqueId==uid),None))
    existing=NS(Id=22,UniqueId='old',data=dict(role='draft',owner_uid='old',task_id='old-task',source_uid='0',
                host_uid='wall',host_link_uid='link',recipient='KR'),Location=Mock())
    existing.Location.Rotation=0
    instances=[existing]
    placer=Mock(at_bottom=False,existing=list(instances),result=NS(filter_errors=[],missing_params=set()))
    def create(*args):
        inst=NS(UniqueId=str(len(instances)),data=None)
        instances.append(inst)
        placer.existing.append(inst)
        return inst
    placer._create.side_effect=create
    def shape(r,*args):
        center=centers[r.Id] if centers else (r.Id*spacing,0,0)
        return core.Box('wall',center,(1,0,0),150,200,150,200),None
    placer._apply_sizes.side_effect=lambda i,b:setattr(i,'sizes',dict(w=b.width,d=b.depth,h=b.height))
    store=Mock(registry=lambda doc:tasks.empty_registry(),model_id=lambda doc:'model',
               read=lambda inst:inst.data,write=lambda inst,data:setattr(inst,'data',data))
    monkeypatch.setitem(sys.modules,'lowlife.opening_tasks_storage',store)
    monkeypatch.setattr(lowlife,'coordination_plans',NS(refresh=lambda *a:None),raising=False)
    symbol=NS(Family='box',IsActive=True)
    def collect(cls):
        for item in placer.existing:
            item.Location=Mock()
            item.Symbol=symbol
        return placer.existing
    engine=ast.parse((ROOT/'lib/lowlife/tray_boxes.py').read_text(encoding='utf-8'))
    names={'run','placement_groups','Result','BoxPlacer','placement_box','in_scope','check_opening'}
    units=[n for n in engine.body if getattr(n,'name',None) in names]
    env=dict(core=core,tasks=tasks,opening_levels_core=opening_levels_core,datetime=datetime,
             _id_int=int,mm=float,ft=float,_t=lambda d:d,_xyz=lambda x:x,unicode=str,
             passage=lambda r,*a:(shape(r)[0],False),fit_vertical_host=lambda b,*a,**kw:b,
             cfg=NS(ORIGIN_BOTTOM='bottom'),safe_element_name=str,LocationPoint=object,
             FilteredElementCollector=lambda doc:NS(OfClass=collect),FamilyInstance=object,
             Options=NS,ViewDetailLevel=Mock(),_Source=lambda d,l:NS(doc=d,link=l,wall_openings=lambda *a:(openings or [],[])),
             _host_categories=lambda *a,**kw:[],tray_crossings=lambda *a:[crossing,second] if other_level else [crossing],
             coalesce_crossings=lambda r,c:c,SubTransaction=lambda doc:Mock(Commit=lambda:1),
             TransactionStatus=NS(Committed=1,Started=0),tr=lambda ru,en:en,
             BuiltInCategory=NS(OST_Roofs=2,OST_PipeCurves=3))
    exec(compile(ast.Module(body=units,type_ignores=[]),'tray_boxes','exec'),env)
    cls=env['BoxPlacer']
    cls._create=placer._create
    cls._align=Mock()
    cls._set_host_filter=Mock()
    cls._existing_at=lambda self,*a:next(iter(self.existing),None)
    cls.apply_geometry=lambda self,i,b,l:placer._apply_sizes(i,b)
    boxes=NS(run=env['run'])
    scope=dict(core=tasks,store=store,boxes=boxes,host_geometry=Mock(),
               visible_issue=Mock(),tr=lambda ru,en:en)
    exec(compile(ast.Module(body=methods,type_ignores=[]),'place','exec'),scope)
    settings=dict(opening_increase=increase,opening_json_param='',box_width_param='w',
                  box_depth_param='d',box_height_param='h')
    settings.update(box_family_words='box',opening_discipline='СС',_opening_stage=stage,_opening_zero_mm=zero)
    if selected_levels is not None:settings['_opening_level_uids']=selected_levels
    def place(rr):
        result=scope['place'](doc,rr,source,symbol,settings,None)
        return result.entries,[(r.Id,msg) for r,c,msg in result.failed]
    return routes,instances,placer,place


def test_post_znp_overlap_merges_once_and_preserves_every_source(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch, spacing=165)
    entries,errors=place(routes[::-1])
    assert not errors and len(entries)==len(instances)==1
    assert instances[0].data['source_uids']==['0','1','2','3']
    assert instances[0].data['task_id']=='old-task'
    assert instances[0].sizes==dict(w=695,d=200,h=200)
    entries,errors=place(routes)
    assert not errors and instances[0].sizes==dict(w=695,d=200,h=200)


def test_post_znp_merged_corner_reaches_originally_disjoint_box(monkeypatch):
    centers=[(0,0,0),(180,0,180),(355,0,-120),(1000,0,0)]
    routes,instances,placer,place=placement_fixture(monkeypatch, centers=centers, increase='50')
    entries,errors=place(routes)
    assert not errors and len(entries)==2
    assert instances[0].data['source_uids']==['0','1','2']
    assert instances[0].sizes==dict(w=555,d=200,h=500)
    assert instances[1].sizes==dict(w=200,d=200,h=200)


def test_touching_final_faces_keep_independent_drafts_and_manual_boxes_still_block(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch, spacing=200)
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
    assert not entries and 'all routes' in errors[0][1]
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
    functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('place','prepare_routes')]
    for fn in functions:
        fn.body=[n for n in fn.body if not isinstance(n,ast.ImportFrom)]
    def fail(*args):raise AssertionError('must not proceed after cancelling the scheme')
    scope=dict(parts=NS(require_choice=lambda *a:None),revit=NS(doc=None,uidoc=None),
               tray_boxes_result=NS(show=lambda *a,**kw:(False,0)),pick_routes=fail)
    exec(compile(ast.Module(body=functions,type_ignores=[]),'place','exec'),scope)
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
    tree=ast.parse((ROOT/'lib/lowlife/tray_boxes.py').read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='in_scope')
    class Outline:
        def __init__(self,lo,hi):self.lo,self.hi=lo,hi
        def Contains(self,p,tol):return all(a-tol<=v<=b+tol for a,v,b in zip(self.lo,p,self.hi))
    bound=NS(Min=(0,0,0),Max=(10,10,10),Transform=NS(Inverse=NS(OfPoint=lambda p:p)))
    scope=dict(Outline=Outline,_xyz=lambda p:p)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'scope','exec'),scope)
    settings={'_opening_scope_bounds':[bound]}
    assert scope['in_scope'](NS(center=(5,5,5)),settings)
    assert not scope['in_scope'](NS(center=(50,5,5)),settings)
    assert scope['in_scope'](NS(center=(50,5,5)),{})
    # Global bounding rectangle of a rotated scope contains points outside its edges.
    from math import sqrt
    bound.Transform.Inverse.OfPoint=lambda p:((p[0]+p[1])/sqrt(2),(p[1]-p[0])/sqrt(2),p[2])
    assert not scope['in_scope'](NS(center=(6,1,5)),settings)
    assert scope['in_scope'](NS(center=(0,7,5)),settings)


def test_scope_picker_offers_existing_areas_and_filters_eligible_routes(monkeypatch):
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
    monkey_levels=NS(document_levels=lambda doc:levels)
    import sys
    monkeypatch.setitem(sys.modules,'lowlife.level_views',monkey_levels)
    levels=[NS(Name='B2',UniqueId='a'),NS(Name='B1',UniqueId='b')]
    mode=['all'];offered=[]
    def choose(options,title,multiple=False):
        if multiple and mode[0]=='levels':return list(options.values())
        if multiple:return [area]
        offered.append(list(options.values()));return mode[0]
    scope=dict(OrderedDict=OrderedDict,List=Generic,ElementId=int,ElementFilter=object,
               BuiltInCategory=NS(OST_VolumeOfInterest=9,route=1),revit=NS(doc=None),
               FilteredElementCollector=lambda doc:Collector(routes),
               ElementMulticategoryFilter=lambda cats:cats,BoundingBoxIntersectsFilter=lambda bounds:bounds,
               LogicalOrFilter=lambda regions:regions,choose=choose,tr=lambda ru,en=None:en or ru,
               mep=NS(CATEGORY_NAMES=['route'],RouteSelectionFilter=lambda settings:NS(AllowElement=lambda el:el.valid)),
               boxes=NS(safe_element_name=lambda scope:'Scope',_id_int=int,_outline=lambda b:b,_box_points=lambda b:b,
                        scope_bounds=lambda scope:scope.get_BoundingBox(None)),
               selected_elements=lambda filt:['manually selected'])
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'pick','exec'),scope)
    settings={}
    assert scope['pick_routes'](settings)==[routes[0]]
    assert {'scopes','manual','below','above','all','levels'} <= set(offered[-1])
    mode[0]='levels'
    assert scope['pick_routes'](settings)==[routes[0]]
    assert settings['_opening_level_uids']=={'a','b'}
    levels.clear()
    assert scope['pick_routes'](settings)==[]
    assert '_opening_level_uids' not in settings
    mode[0]='scopes'
    assert scope['pick_routes'](settings)==[routes[0]]
    assert settings['_opening_scope_bounds']==[bounds]
    mode[0]='below'
    assert scope['pick_routes'](settings)==[routes[0]]
    assert settings['_opening_stage']=='below' and '_opening_scope_bounds' not in settings
    mode[0]='manual';areas[:]=[]
    assert scope['pick_routes'](settings)==['manually selected']
    assert '_opening_stage' not in settings
    assert 'scopes' not in offered[-1]
    mode[0]=None
    assert scope['pick_routes']({})==[]


def test_mixed_routes_make_one_box_and_keep_all_source_ids(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    for i,route in enumerate(routes):
        route.Category.Id=10+i
    for selection in (routes, routes[::-1]):
        entries,errors=place(selection)
        assert not errors and len(entries)==len(instances)==1
        assert instances[0].data['task_id']=='old-task'
        assert instances[0].data['source_uids']==['0','1','2','3']
        assert instances[0].sizes==dict(w=460,d=200,h=250)
    entries,errors=place(routes[:2])
    assert not entries and len(errors)==2


def test_placement_never_shifts_for_opening_even_with_znp_and_clears_warning(monkeypatch):
    # The finished envelope starts at -125 on both axes. Moving it 50 mm is forbidden.
    cuts=[(-75,900,-900,-75,101)]
    routes,instances,placer,place=placement_fixture(monkeypatch, openings=cuts, increase='100')
    entries,errors=place(routes[:1])
    assert not errors and entries[0][3].center==(0,0,0)
    assert '101' in instances[0].data['opening_warning']
    cuts[:]=[(-125,900,-900,-125,101)]
    entries,errors=place(routes[:1])
    assert not errors and entries[0][3].center==(0,0,0)
    assert 'opening_warning' not in instances[0].data
    assert len(instances)==1


def test_placement_without_znp_leaves_offset_group_at_route(monkeypatch):
    cuts=[(-73,900,-900,-75,102)]
    routes,instances,placer,place=placement_fixture(monkeypatch, openings=cuts, increase='none')
    entries,errors=place(routes)
    assert not errors and entries[0][3].center==(105,0,0)
    assert '102' in instances[0].data['opening_warning']


def test_automatic_stage_uses_final_shared_box_at_project_zero(monkeypatch):
    centers=[(0,0,85),(0,0,115)]
    for stage,expected in [('below',0),('above',1)]:
        routes,instances,placer,place=placement_fixture(monkeypatch,centers=centers,stage=stage,zero=100)
        entries,errors=place(routes[:2])
        assert not errors and len(entries)==expected
        if expected:
            assert instances[0].data['source_uids']==['0','1']
        else:
            assert 'source_uids' not in instances[0].data


def test_secondary_route_does_not_enlarge_box_or_survive_recalculation(monkeypatch):
    routes,instances,placer,place=placement_fixture(monkeypatch)
    routes[0].DesignOption=NS(IsPrimary=False)
    routes[1].DesignOption=NS(IsPrimary=True)
    instances[0].data['source_uids']=['0','1']
    entries,errors=place(routes[:2])
    assert not errors and len(entries)==1
    assert instances[0].data['source_uid']=='1'
    assert 'source_uids' not in instances[0].data
    assert instances[0].sizes['w']==200
    assert instances[0].data['task_id']=='old-task'


def test_level_scope_checks_each_crossing_of_one_route_before_merging(monkeypatch):
    other=NS(UniqueId='upper',Name='Этаж 2',ProjectElevation=1000)
    routes,instances,placer,place=placement_fixture(monkeypatch,selected_levels={'level'},other_level=other)
    entries,errors=place(routes)
    assert not errors and len(entries)==1
    assert entries[0][1].host.UniqueId=='wall'
    assert instances[0].data['source_uids']==['0','1','2','3']
