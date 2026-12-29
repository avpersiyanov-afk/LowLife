"""Highlight resolves saved view/element identities, including merged receipts."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
from lowlife import opening_tasks_core as core


class View:
    def __init__(self,uid):
        self.UniqueId=self.Id=self.Name=uid
        self.IsTemplate=False


class Schedule(View):pass


class GenericList:
    def __class_getitem__(cls,item):return list


@pytest.mark.parametrize('role',['VIS','KR','AR'])
def test_highlight_uses_created_view_and_actual_current_model_element(role,monkeypatch):
    path=Path(__file__).parents[1]/'lib/lowlife/opening_tasks_views.py'
    tree=ast.parse(path.read_text(encoding='utf-8'))
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='highlight')
    view=View('managed-view');schedule=Schedule('schedule');foreign=View('other-project')
    bbox=object()
    element=NS(Id='opening-id',get_BoundingBox=lambda view:bbox)
    zoomed=[]
    import sys
    monkeypatch.setitem(sys.modules,'lowlife.route_preview',NS(zoom_to_fit_points=lambda *args:zoomed.append(args)))
    registry={
        'control_views':{'P/view/0':view.UniqueId,'P/schedule':schedule.UniqueId,'OTHER/view/0':foreign.UniqueId},
        'kr_control_views':{'P/slab-plan/0':view.UniqueId},
        'receipts':{'source/task':{'opening_uid':'opening'}},
        'ar_receipts':{'source/task':{'opening_uid':'opening'}}}
    doc=NS(GetElement=lambda uid:{view.UniqueId:view,schedule.UniqueId:schedule,
                                 foreign.UniqueId:foreign,'opening':element}.get(uid))
    selected=[];shown=[];refreshed=[]
    uidoc=NS(Document=doc,ActiveView=View('old-view'),
             Selection=NS(SetElementIds=selected.append),ShowElements=shown.append,
             RefreshActiveView=lambda:refreshed.append(True))
    queried=[]
    def collector(doc,view_id):
        queried.append(view_id)
        return NS(WhereElementIsNotElementType=lambda:NS(ToElementIds=lambda:['opening-id']))
    ns=dict(store=NS(registry=lambda doc:registry),api=NS(core=core,boxes=NS(_box_points=lambda value:[value])),
            View=View,ViewSchedule=Schedule,FilteredElementCollector=collector,List=GenericList,
            ElementId=str,tr=lambda ru,en=None:en or ru)
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(path),'exec'),ns)
    rows=[{'uid':'opening','key':'source/task'}]
    ns['highlight'](uidoc,role,'P',rows)
    assert uidoc.ActiveView is view
    assert selected==[['opening-id']] and not shown and refreshed==[True]
    assert zoomed==[(uidoc,view,[bbox])]
    assert queried==['managed-view']
    with pytest.raises(ValueError):ns['highlight'](uidoc,role,'P',[])
    with pytest.raises(ValueError):ns['highlight'](uidoc,role,'MISSING',rows)


@pytest.mark.parametrize('from_model',[False,True])
def test_vis_control_button_uses_owned_coordination_plan_not_current_3d_or_task(monkeypatch,from_model):
    import lowlife,sys
    root=Path(__file__).parents[1]/'lib/lowlife'
    active=View('preview')
    coord=View('renamed plan')
    task=View('task')
    wrong=View('another level')
    foreign=View('other mode')
    copied=View('copy')
    box=NS(Id='id',UniqueId='uid',get_BoundingBox=lambda view:'bounds')
    views=[active,task,wrong,foreign,copied,coord]
    doc=NS(GetElement=lambda key:box if key in ('uid','id') else next(v for v in views if v.Id==key))
    selected=[]
    uidoc=NS(Document=doc,ActiveView=active,RefreshActiveView=lambda:None,
             Selection=NS(GetElementIds=lambda:['id'],SetElementIds=selected.append))
    meta=dict(role='coord_plan',mode='VIS-KR',members=['uid'],owner_uid=coord.UniqueId)
    data={coord:meta,task:dict(meta,role='box_task_plan',owner_uid=task.UniqueId),
          wrong:dict(meta,members=['different'],owner_uid=wrong.UniqueId),
          foreign:dict(meta,mode='manual',owner_uid=foreign.UniqueId),copied:meta}
    registry=dict(control_views={'P/view':active.UniqueId},box_previews={'uid':active.UniqueId})
    store=NS(registry=lambda doc:registry,read=data.get)
    queried=[]
    def collector(doc,view_id=None):
        if not view_id:
            return NS(OfClass=lambda typ:views)
        queried.append(view_id)
        return NS(WhereElementIsNotElementType=lambda:NS(ToElementIds=lambda:['id']))
    def method(name,file):
        tree=ast.parse((root/file).read_text(encoding='utf8'))
        return next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    zoomed=[]
    monkeypatch.setitem(sys.modules,'lowlife.route_preview',NS(zoom_to_fit_points=lambda *a:zoomed.append(a)))
    ns=dict(store=store,api=NS(core=core,boxes=NS(_box_points=lambda b:[b]),
            metadata=lambda el:dict(recipient='KR',owner_uid='uid')),View=View,ViewPlan=View,
            ViewSchedule=Schedule,FilteredElementCollector=collector,List=GenericList,
            ElementId=str,tr=lambda ru,en=None:en or ru)
    functions=[method('highlight','opening_tasks_views.py'),method('managed_plans','coordination_plans.py')]
    exec(compile(ast.Module(body=functions,type_ignores=[]),'views','exec'),ns)
    monkeypatch.setattr(lowlife,'coordination_plans',NS(managed_plans=ns['managed_plans'],
                        plan_mode=lambda *args:'VIS-KR'),raising=False)
    rows=[] if from_model else [{'uid':'uid'}]
    ns['highlight'](uidoc,'VIS','P',rows,coordination=True)
    assert uidoc.ActiveView is coord and queried==[coord.Id]
    assert selected==[['id']] and zoomed==[(uidoc,coord,['bounds'])]
    views.remove(coord)
    with pytest.raises(ValueError,match='coordination'):
        ns['highlight'](uidoc,'VIS','P',rows,coordination=True)


@pytest.mark.parametrize('choice,expected',[('Walls',['a','b']),('Slabs',['c']),(None,[])])
def test_remark_on_split_coordination_plans_includes_filtered_rows(monkeypatch,choice,expected):
    import lowlife
    root=Path(__file__).parents[1]/'lib/lowlife'
    plans=[(View(name),dict(role=role,mode=mode,kind=kind,members=list(ids))) for name,role,mode,kind,ids in [
        ('Walls','coord_plan','VIS-KR','wall','abdx'),('Slabs','coord_plan','VIS-KR','floor','c'),
        ('Legacy','coord_plan','VIS-KR',None,'abc'),('Task','box_task_plan','VIS-KR','wall','ab'),
        ('AR','coord_plan','VIS-AR','wall','ab')]]
    rows=[dict(uid=k,remark_group_id='G' if k!='x' else 'H',missing_box=k=='d') for k in 'abcdx']
    calls=[];alerts=[]
    def choose(labels,**kwargs):
        assert len(labels)==2
        return next((s for s in labels if choice and s.startswith(choice)),None)
    def highlight(uidoc,role,project,members,coordination,plan_uid):
        assert coordination and role=='VIS' and plan_uid==choice
        calls.extend(r['uid'] for r in members)
    ns=dict(tr=lambda ru,en:en,core=NS(WALL='wall',FLOOR='floor'),highlight=highlight,
            forms=NS(alert=alerts.append),plan_mode=lambda *args:'VIS-KR',managed_plans=lambda doc:plans)
    for filename,name in [('coordination_plans','vis_plan_members'),('opening_tasks_views','show_remark_group')]:
        tree=ast.parse((root/(filename+'.py')).read_text(encoding='utf8'))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
        exec(compile(ast.Module(body=[fn],type_ignores=[]),name,'exec'),ns)
    monkeypatch.setattr(lowlife,'coordination_plans',NS(vis_plan_members=ns['vis_plan_members']),raising=False)
    monkeypatch.setattr(lowlife,'select_list',NS(SelectFromList=NS(show=choose)),raising=False)
    ns['show_remark_group'](NS(Document=object()),'P',rows[:1],rows)
    assert calls==expected and len(alerts)==1
    with pytest.raises(ValueError):
        ns['show_remark_group'](NS(Document=object()),'P',[rows[0],rows[-1]],rows)
