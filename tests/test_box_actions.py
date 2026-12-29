# -*- coding: utf-8 -*-
import pytest
from lowlife import tray_boxes_core as core
from lowlife.level_views_core import level_tokens


def test_only_requested_real_clashes_can_move_and_opening_takes_priority():
    for kind in (core.WALL,core.FLOOR):
        data=dict(kind=kind)
        for hit in ('wall','floor'):
            assert core.can_relocate('move',data,True,[hit])
            assert not core.can_relocate('move',data,False,[hit])
            assert not core.can_relocate('move',dict(data,opening_warning='door'),True,[hit])
            assert not core.can_relocate('move',dict(data,host_category='roof'),True,[hit])
            for action in ('place','kr','report'):
                assert not core.can_relocate(action,data,True,[hit])
        assert not core.can_relocate('move',data,True,['beam','roof'])
        assert not core.can_relocate('move',data,True,[])


def test_view_masks_separate_and_support_level_and_discipline_tokens():
    tokens=level_tokens('L2',3200)
    cfg=dict(opening_discipline='MEP',opening_recipient='KR',box_task_mask=u'{Дисциплина}_{Получатель}_{Уровень}')
    assert core.box_plan_name(cfg,'VIS-KR',tokens,True)=='MEP_KR_L2'
    assert core.box_plan_name(cfg,'VIS-KR',tokens,False)==u'LowLife - Координация - VIS-KR - L2'
    assert core.box_plan_name({},'VIS-KR',tokens,True)!=core.box_plan_name({},'VIS-KR',tokens,False)
    with pytest.raises(ValueError):
        core.box_plan_name(dict(box_coord_mask='{oops}'),'VIS-KR',tokens,False)


def test_compare_route_change_new_removed_and_stable_identity():
    from lowlife.box_revisions import compare
    g=dict(center_mm=[100,200,300],size_mm=[300,210,400],host_uid='slab',host_model='kr',
           kind='floor',x_dir=[1,0,0])
    a=dict(geometry=g,status='issued',position='A',routes={'pipe':[1,2]},source_uid='pipe')
    b=dict(a,geometry=dict(g,center_mm=[100,250,300]))
    assert list(compare({'k':a},{'k':a}))==[]
    assert list(compare({'k':a},{'k':b}))==[('moved',a,b)]
    resized=dict(a,geometry=dict(g,size_mm=[500,210,400]))
    assert list(compare({'k':a},{'k':resized}))==[('changed',a,resized)]
    for update in (dict(routes={'pipe':[1,3]}),dict(position='B'),dict(host_link_uid='other'),dict(stale=True)):
        assert list(compare({'k':a},{'k':dict(a,**update)}))[0][0]=='changed'
    assert list(compare({'k':a},{'m':b}))==[('removed',a,None),('new',None,b)]


def test_issued_revision_is_compared_to_its_own_part_of_merged_receipt():
    from lowlife.opening_coordination_kr import revision_state
    a=dict(source_model='a',task_id='1',revision=1,status='issued')
    b=dict(a,source_model='b')
    receipt=dict(status='accepted',revisions={'a/1':1,'b/1':1},issued_tasks=[a,b])
    assert revision_state(a,None)==('new',None)
    previous={'a/1':{1:a}}
    assert revision_state(dict(a,revision=2),None,previous)==('changed',a)
    assert revision_state(dict(a,revision=3),receipt,previous)==('changed',a)
    assert revision_state(dict(b,revision=2),None,previous)==('changed',None)
    assert revision_state(b,receipt)==('clear',None)
    assert revision_state(dict(b,revision=2),receipt)==('changed',b)
    assert revision_state(dict(a,status='withdrawn'),receipt)==('removed',a)


def test_interactive_plan_is_offline_escapes_titles_and_uses_actual_axes():
    from lowlife import box_report
    shape=box_report.outline(dict(center_mm=[10,20,30],size_mm=[6,4,8],x_dir=[0,1,0]),[1,2,3])
    assert shape==[[13,-19],[13,-25],[9,-25],[9,-19]]
    html=box_report.render('</script><img src=x>',[],[])
    assert '"old"' in html
    assert '__DATA__' not in html and '__PLAN_NAVIGATION__' not in html
    assert '</script><img' not in html and 'svg.onwheel' in html and 'onpointermove' in html

@pytest.mark.parametrize('case', ['extra', 'deleted', 'route', 'mark', 'failed', 'ok'])
def test_frozen_plan_is_updated_only_for_current_complete_package(monkeypatch,case,tmp_path):
    import sys
    from types import SimpleNamespace as NS
    from contextlib import nullcontext
    import lowlife
    from lowlife import box_revisions as revisions
    p=NS(Name='plan',IsTemplate=False,UniqueId='p')
    info=dict(role='box_task_plan',owner_uid='p',mode='VIS',members=['a'],level_uid='L',
              labels=['tag'],baseline=dict(version=3))
    record=dict(stale=case=='route')
    actual={'a':(None,'L',{})}
    if case=='extra':
        actual['b']=(None,'L',{})
    if case=='deleted':
        actual.clear()
    exported=[]
    def export(doc,plans,folder):
        exported.append(plans)
        if case=='failed':
            raise IOError('dwg')
    modules=dict(box_report=NS(),select_list=NS(choose=lambda options,*a,**kw:list(options.values())),
                 view_export=NS(export_task_dwgs=export),
                 opening_tasks_storage=NS(read=lambda plan:info,write=lambda plan,data:info.update(data)),
                 opening_tasks_revit=NS(now=lambda:'now'),coordination_plans=NS(plan_mode=lambda *a:'VIS',managed_plans=lambda doc:[(p,info)]),
                 opening_tasks_ui=NS(managed_boxes=lambda *a:(actual,{})))
    for name,value in modules.items():
        monkeypatch.setattr(lowlife,name,value,raising=False)
    monkeypatch.setitem(sys.modules,'pyrevit',NS(
        DB=NS(),forms=NS(pick_folder=lambda **kw:str(tmp_path),alert=lambda *a:None),
        revit=NS(Transaction=lambda *a:nullcontext())))
    monkeypatch.setattr(revisions,'snapshot',lambda *a:{'task':record})
    doc=NS(GetElement=lambda uid:None if case=='mark' else object())
    if case=='ok':
        revisions.run(doc,{},'box_fix')
        assert info['baseline']['version']==4 and info['baseline']['items']=={'task':record}
    else:
        with pytest.raises(IOError if case=='failed' else ValueError):
            revisions.run(doc,{},'box_fix')
        assert info['baseline']==dict(version=3)
    assert exported==([[p]] if case in ('ok','failed') else [])

def test_revision_scope_follows_identity_between_floors_and_leaves_withdrawals_explicit():
    from lowlife.box_revisions import revision_scope
    g=dict(center_mm=[1,2,3],size_mm=[300,210,400],host_uid='slab',host_model='kr',
           kind='floor',x_dir=[1,0,0])
    a=dict(geometry=g,status='issued',position='A',source_uid='pipe',id=1)
    b=dict(a,id=2,position='B')
    moved=dict(a,geometry=dict(g,center_mm=[1,2,3203]))
    source=('L1',dict(baseline=dict(items={'a':a,'gone':b})),{})
    target=('L2',{},dict(a=moved,b=b))
    other=('L3',dict(baseline=dict(items={'same':a})),dict(same=a))
    scope,missing=revision_scope([source,target,other])
    assert [p for p,_,_ in scope]==['L1','L2']
    assert [state for state,_,_ in scope[1][1]]==['moved','new']
    assert scope[1][2]=={'a','b'}
    assert scope[0][2]==set()
    assert set(missing)=={'gone'}
    assert revision_scope([other])==([],{})

@pytest.mark.parametrize('case',['ok','export_error','registry_error','unexpected_revision'])
def test_release_and_baseline_rollback_together_on_failed_revision(monkeypatch,case):
    import lowlife
    import sys
    from types import SimpleNamespace as NS
    from contextlib import nullcontext
    from lowlife import box_revisions as revisions
    events=[]
    saved={}
    class Group:
        def __init__(self,*args):
            self.status=None

        def Start(self):
            self.status=1

        def GetStatus(self):
            return self.status

        def RollBack(self):
            saved.clear()
            events.append('rolled back')

        def Assimilate(self):
            events.append('committed')
            self.status=2
            return self.status

        def Dispose(self):
            events.append('closed')

    def publish(doc,elements,settings):
        events.append('issue')
        return elements if case!='unexpected_revision' else []

    def export(doc,plans,folder):
        assert plans==['L2'] and folder=='folder'
        events.append('export')
        if case=='export_error':
            raise IOError('dwg')

    def save(p,data):
        events.append('baseline')
        if case!='registry_error':
            saved.update(data)

    monkeypatch.setitem(sys.modules,'pyrevit',NS(
        DB=NS(TransactionGroup=Group,TransactionStatus=NS(Started=1,Committed=2)),
        revit=NS(Transaction=lambda *a:nullcontext())))
    for name,value in dict(opening_tasks_storage=NS(read=lambda plan:saved,write=save),
                           view_export=NS(export_task_dwgs=export),
                           opening_tasks_revit=NS(publish=publish,now=lambda:'now')).items():
        monkeypatch.setattr(lowlife,name,value,raising=False)
    args=(None,{},[('L2',dict(baseline=dict(version=1)),{'b':{}})],['b'],'folder')
    if case=='ok':
        revisions.issue_package(*args)
        assert events==['issue','baseline','export','committed','closed']
        assert saved['baseline']['version']==2
    else:
        with pytest.raises(IOError if case=='export_error' else ValueError):
            revisions.issue_package(*args)
        assert events[-2:]==['rolled back','closed'] and not saved
        if case!='export_error':
            assert 'export' not in events

@pytest.mark.parametrize('confirmed',[True,False])
def test_revision_preview_reviews_only_affected_plans_before_confirmation(monkeypatch,confirmed):
    import lowlife
    import sys
    from types import SimpleNamespace as NS
    from lowlife import box_revisions as revisions
    events=[]
    doc=NS(Title='Model',GetElement=lambda uid:uid)
    info=dict(baseline=dict(items={},version=1),members=['b','c'],labels=[],level_uid='L2')
    plans=[(NS(Name='One',UniqueId='p1'),dict(baseline=dict(items={},version=1)),{}),
           (NS(Name='Two',UniqueId='p2'),info,{'b':dict(owner_uid='b',stale=False),'c':dict(owner_uid='c',stale=False)})]

    def show(title,pages,warnings):
        events.append('preview')
        assert pages==['Two'] and not warnings

    def confirm(text,**kwargs):
        events.append('confirm')
        assert 'Two' in text and 'One' not in text
        return confirmed

    monkeypatch.setitem(sys.modules,'pyrevit',NS(forms=NS(alert=confirm)))
    monkeypatch.setattr(revisions,'changes_page',lambda doc,p,changes,warnings:p.Name)
    for name,value in dict(box_report=NS(show=show),
          opening_tasks_storage=NS(registry=lambda doc:dict(tasks={})),
          opening_tasks_ui=NS(managed_boxes=lambda *a:({u:(None,'L2',{}) for u in 'bc'},{}),
                              preview_issue=lambda *a:[dict(task_id='b')]),
          opening_tasks_parts=NS(require_choice=lambda *a:None),
          opening_tasks_revit=NS(prepare_drafts=lambda doc,e,c:[dict(task_id=x) for x in e])).items():
        monkeypatch.setattr(lowlife,name,value,raising=False)
    result=revisions.preview_revision(doc,dict(opening_project='project'),plans)
    assert events==['preview','confirm']
    assert result==([plans[1]],['b']) if confirmed else result==([],[])


def test_split_coordination_names_and_legacy_view_reuse():
    tokens=level_tokens('P2',0)
    cfg=dict(box_coord_mask=u'{Уровень}')
    assert core.box_plan_name(cfg,'VIS',tokens,False,'wall')==u'P2 - Стены'
    assert core.box_plan_name(cfg,'VIS',tokens,False,'floor')==u'P2 - Перекрытия'
    cfg['box_coord_mask']=u'{Конструкция} {Уровень}'
    assert core.box_plan_name(cfg,'VIS',tokens,False,'floor')==u'Перекрытия P2'
    assert core.box_plan_name(cfg,'VIS',tokens,True)==core.box_plan_name({},'VIS',tokens,True)
    prior={None:'old'}
    assert list(core.coordination_sets({'floor':[1],'wall':[2]},prior))==[
        ('wall',[2],'old'),('floor',[1],None)]
    assert list(core.coordination_sets({'floor':[1]},prior))==[('floor',[1],'old')]
    assert list(core.coordination_sets({'wall':[2]},{'wall':'w','floor':'f'}))==[
        ('wall',[2],'w'),('floor',[],'f')]
    assert list(core.coordination_sets({},{}))==[]


def test_wall_join_probe_reaches_cut_face_without_expanding_opening_in_plane():
    g=dict(x_dir=(0.6,-0.8,0),center_mm=[0,0,45],size_mm=[1250,133,650])
    probe=core.wall_join_envelope(g,(-133.5,66.5))
    assert probe['center_mm']==pytest.approx([-26.8,-20.1,45])
    assert probe['size_mm']==pytest.approx([1250,201,650])
    assert g['size_mm']==[1250,133,650]
    assert core.wall_join_envelope(g,(200,400)) is None


def test_final_overlap_after_allowance_is_not_a_projection_or_a_shared_edge():
    from lowlife.opening_tasks_core import MoveTargets
    g=dict(host_link_uid='kr',host_uid='h',kind='wall',x_dir=[1,0,0],center_mm=[0,0,0],
           size_mm=[1250,133,650],owner_uid='12',position='C.12')
    second=dict(g,owner_uid='13',position='C.13',center_mm=[-750,0,136],size_mm=[350,200,350])
    targets=MoveTargets([g, second, dict(second,owner_uid='25',position='C.25',center_mm=[-750,0,-700]),
                         dict(second,owner_uid='other',host_uid='other'),
                         dict(second,owner_uid='edge',center_mm=[800,0,136])])
    assert targets.overlapping_positions(g)==['C.13']
    assert targets.overlapping_positions(dict(g,size_mm=[1100,133,500]))==[]


def test_clean_plans_use_own_mask_with_explicit_or_implicit_host_kind():
    tokens=level_tokens('P2',0)
    cfg=dict(box_task_mask=u'{ Конструкция } · {Уровень}',box_coord_mask=u'{Уровень}')
    assert core.box_plan_name(cfg,'VIS',tokens,True,'wall')==u'Стены · P2'
    assert core.box_plan_name(cfg,'VIS',tokens,True,'floor')==u'Перекрытия · P2'
    assert core.box_plan_name(cfg,'VIS',tokens,False,'wall')==u'P2 - Стены'
    assert core.box_plan_name(dict(box_task_mask='{Уровень}'),'VIS',tokens,True,'floor')==u'P2 - Перекрытия'


def test_task_plan_split_keeps_previous_dwg_items_on_their_own_views():
    from lowlife.box_revisions import task_sets
    items={'w':dict(geometry=dict(kind='wall')),'s':dict(geometry=dict(kind='floor'))}
    saved=dict(baseline=dict(version=3,items=items,folder='dwg'),labels=['old'])
    grouped={'wall':['a'],'floor':['b']}
    wall,floor=list(task_sets(grouped,{None:('old',saved)}))
    assert wall[:2]==('wall',['a']) and floor[:2]==('floor',['b'])
    assert wall[2][0]=='old' and floor[2][0] is None
    assert set(wall[2][1]['baseline']['items'])=={'w'}
    assert set(floor[2][1]['baseline']['items'])=={'s'}
    assert floor[2][1]['baseline']['version']==3 and not floor[2][1].get('labels')
    assert set(saved['baseline']['items'])=={'s','w'}
    assert list(task_sets({'floor':['a']},{None:('old',saved)}))[0][2]==('old',saved)
    assert list(task_sets({}, {None:('old',{})},'floor'))==[('floor',[],('old',{}))]


def test_validate_export_checks_only_the_kind_on_each_task_plan(monkeypatch):
    from lowlife import box_revisions
    from types import SimpleNamespace as NS
    import lowlife
    eligible={'w':(None,'L1',dict(kind='wall')),'f':(None,'L1',dict(kind='floor'))}
    monkeypatch.setattr(lowlife,'opening_tasks_ui',NS(managed_boxes=lambda *a:(eligible,{})),raising=False)
    plan=NS(Name='Test')
    info=dict(level_uid='L1',kind='wall',members=['w'],labels=[])
    box_revisions.validate_plans(None,{},[(plan,info,{'w':dict(stale=False)})])
    with pytest.raises(ValueError):
        box_revisions.validate_plans(None,{},[(plan,dict(info,kind='floor'),{'w':dict(stale=False)})])


def test_route_outlines_use_link_frame_and_keep_all_group_members(monkeypatch):
    from lowlife import box_report
    from types import SimpleNamespace as NS
    import lowlife
    import sys
    options=NS(Options=NS,ViewDetailLevel=NS(Fine=1))
    monkeypatch.setitem(sys.modules,'pyrevit.api',NS(DB=options))
    def solids(route,opts):
        assert opts.DetailLevel==1
        points=[NS(X=route.Id+x,Y=y) for x,y in [(0,0),(2,0),(2,2),(0,2),(1,1)]]
        return [NS(Edges=[NS(Tessellate=lambda:points)])]
    monkeypatch.setattr(lowlife,'tray_boxes',NS(_solids=solids,mm=float,_id_int=int),raising=False)
    doc=NS(GetElement=lambda k:NS(Id=int(k)))
    link=NS(OfPoint=lambda p:NS(X=p.X+10,Y=p.Y+3))
    errors=[]
    data=dict(source_uid='1',source_uids=['1','2','missing'])
    routes=box_report.route_outlines(doc,data,errors,'box',link)
    assert set(routes)=={'1','2'}
    assert set(routes['1'])=={(11,-3),(11,-5),(13,-3),(13,-5)}
    assert len(errors)==1 and 'missing' in errors[0]
    html=box_report.render('Test',[dict(name='floor',items=[dict(routes=routes)])],[])
    assert 'Object.keys(r.routes' in html and 'class:\'route\'' in html


def test_hidden_design_option_uses_projection_only_for_hidden_routes(monkeypatch):
    import ast
    import sys
    from types import SimpleNamespace as NS
    from pathlib import Path
    from lowlife import box_report
    source=(Path(__file__).parents[1]/'lib/lowlife/coordination_plans.py').read_text('utf8')
    fn=next(n for n in ast.parse(source).body if getattr(n,'name',None)=='show_hidden_routes')
    visible=NS(Id=1,UniqueId='main')
    hidden=NS(Id=2,UniqueId='option')
    collector=NS(WhereElementIsNotElementType=lambda:[visible])
    scope=dict(FilteredElementCollector=lambda *a:collector,boxes=NS(_id_int=int),
               route_lines=lambda doc,plan,outlines,color:list(outlines),PROJECTED_COLOR='teal')
    exec(compile(ast.Module(body=[fn],type_ignores=[]),'plans','exec'),scope)
    monkeypatch.setitem(sys.modules,'lowlife.opening_tasks_mep',NS(supported=lambda e:True))
    monkeypatch.setattr(box_report,'route_outlines',lambda doc,d,w,n:{k:[] for k in d['source_uids']})
    plan=NS(Id=42,Name='Coord')
    doc=NS(Regenerate=lambda:None)
    assert scope['show_hidden_routes'](doc,plan,[visible])==([],[])
    assert scope['show_hidden_routes'](doc,plan,[visible,hidden])==(['option'],['option'])


def test_issue_stage_scopes_mixed_and_vacated_plans_and_preserves_other_baseline(monkeypatch):
    import lowlife
    from types import SimpleNamespace as NS
    from lowlife.box_revisions import stage_plans, freeze
    def wall(uid,z):
        return dict(owner_uid=uid,geometry=dict(kind='wall',center_mm=[0,0,z]))
    a,b,c=wall('a',-70),wall('b',200),wall('c',-200)
    previous=dict(items={'B':b},version=2,folder='old')
    info=dict(members=['a','b'],baseline=previous)
    empty=dict(members=[],baseline=dict(items={'C':c}))
    plans=[('mixed',info,{'A':a,'B':b}),('old',empty,{})]
    def select(stage):
        return stage_plans(plans,None,0,lambda groups:stage)
    assert select('all')==plans
    assert not select(None)
    assert [row[2] for row in select('above')]==[{'B':b}]
    below=select('below')
    assert [row[2] for row in below]==[{'A':a},{}]
    assert not below[0][1].get('baseline')
    assert below[1][1]['baseline']['items']=={'C':c}
    saved={}
    monkeypatch.setattr(lowlife,'opening_tasks_storage',NS(write=lambda key,item:saved.update({key:item})),raising=False)
    freeze(below,'now','new')
    assert saved['mixed']['baseline']['items']=={'A':a,'B':b}
    assert saved['mixed']['members']==['a','b']
    assert saved['mixed']['baseline']['stages']['above']['folder']=='old'
    assert saved['mixed']['baseline']['stages']['below']['folder']=='new'
    assert saved['old']['baseline']['items']=={}
    assert info['baseline']==previous
    empty['baseline']['items']={'B':c}
    for stage in ('below','above'):
        with pytest.raises(ValueError):
            select(stage)
    assert select('all')==plans


@pytest.mark.parametrize('failed',[True,False])
def test_stage_export_restores_full_plan_even_on_dwg_failure(monkeypatch,failed):
    import lowlife,sys
    from types import SimpleNamespace as NS
    from contextlib import nullcontext
    from lowlife import box_revisions as br
    events=[]
    class Group:
        def Start(self): events.append('start')
        def GetStatus(self): return 1
        def RollBack(self): events.append('restore')
        def Dispose(self): events.append('dispose')
    def export(doc,views,folder):
        assert views==['mixed','full']
        events.append('export')
        if failed:
            raise IOError('dwg')
    monkeypatch.setitem(sys.modules,'pyrevit',NS(
        DB=NS(TransactionGroup=lambda *a:Group(),TransactionStatus=NS(Started=1)),
        revit=NS(Transaction=lambda *a:nullcontext())))
    monkeypatch.setattr(lowlife,'view_export',NS(export_task_dwgs=export),raising=False)
    monkeypatch.setattr(br,'hide_excluded',lambda doc,view,info:events.append(view) or [])
    plans=[('mixed',dict(_excluded={'a':{}}),{}),('full',{}, {})]
    if failed:
        with pytest.raises(IOError):
            br.export_plans(None,plans,'folder')
    else:
        br.export_plans(None,plans,'folder')
    assert events==['start','mixed','export','restore','dispose']


def test_revision_uses_issued_records_only_not_dwg_or_another_building():
    from lowlife.box_revisions import issued_plans, revision_scope
    def box(uid,z,part):
        g=dict(kind='wall',center_mm=[0,0,z],size_mm=[300,210,400],host_uid='w',host_model='kr',x_dir=[1,0,0])
        return dict(owner_uid=uid,geometry=g,level=dict(box_level_uid='L'),position=uid,
                    object_part=part,status='issued',source_uid=uid)
    first,other=box('a',-70,'P'),box('b',200,'Q')
    moved=box('a',-120,'P')
    current={'A':moved,'B':other}
    info=dict(members=['a','b'],level_uid='L',kind='wall',baseline=dict(items=current))
    settings=dict(opening_project='project',opening_object_part='P')
    plans=[('plan',info,current)]
    registry=dict(tasks={})
    with pytest.raises(ValueError):
        issued_plans(plans,registry,settings,None)
    registry['tasks']['A']=dict(first,project='project')
    registry['vis_snapshots']={'A':first}
    scoped=issued_plans(plans,registry,settings,None)
    assert scoped[0][2]=={'A':moved}
    assert scoped[0][1]['_excluded']=={'B':other}
    changes,missing=revision_scope(scoped)
    assert changes==[('plan',[('moved',first,moved)],{'A'})] and not missing
    assert info['baseline']['items']==current
    registry['vis_snapshots']['A']=moved
    assert revision_scope(issued_plans(plans,registry,settings,None))==([],{})
    registry['tasks']['B']=dict(other,project='project',object_part='P',status='withdrawn')
    current['B']=dict(other,object_part='P')
    assert set(issued_plans(plans,registry,settings,None)[0][2])=={'A'}
    current['A']=dict(moved,level=dict(box_level_uid='L2'))
    target=dict(info,level_uid='L2',members=['a'])
    moved_plans=[('vacated',dict(info,members=[]),{}),('target',target,{'A':current['A']})]
    scoped=issued_plans(moved_plans,registry,settings,None)
    assert [plan for plan,_,_ in revision_scope(scoped)[0]]==['vacated','target']


def test_secondary_option_invalidates_old_kr_plan_even_if_route_did_not_move(monkeypatch):
    import lowlife
    from lowlife import box_revisions
    from types import SimpleNamespace as NS
    duct=NS(UniqueId='duct',DesignOption=NS(IsPrimary=False))
    doc=NS(GetElement=lambda uid:duct)
    monkeypatch.setattr(lowlife,'opening_tasks_mep',NS(Route=lambda el:el),raising=False)
    monkeypatch.setattr(box_revisions,'route_stamp',lambda rr:{r.UniqueId:1 for r in rr})
    data=dict(source_uid='duct',recipient='KR')
    assert box_revisions.current_routes(doc,data)=={}
    duct.DesignOption.IsPrimary=True
    assert box_revisions.current_routes(doc,data)=={'duct':1}


def test_report_context_clips_grids_and_keeps_real_arc_segments():
    from lowlife import box_report
    grids=[dict(name='А',line=((-100,10),(100,10))),dict(name='1',path=[(10,0),(12,5),(10,10)]),
           dict(name='far',line=((-100,300),(100,300)))]
    axes=box_report.grid_paths(grids,(-20,-20,20,20))
    assert axes==[dict(name='А',points=[[-20,-10],[20,-10]]),dict(name='1',points=[[10,0],[12,-5],[10,-10]])]


def test_report_adjacent_slice_hits_slab_above_box_center():
    from lowlife import box_report
    assert box_report.section_height(-4700,550,-4550,-4300)==-4487.5
    assert box_report.section_height(3000,350,0,3200)==3000
    assert box_report.section_height(3000,350,3200,3500) is None


def test_report_draws_grid_and_per_box_blockers_in_shared_svg():
    from lowlife import box_report
    html=box_report.render('Plan',[dict(name='B2',items=[],rings=[],grids=[],obstacles={})],[])
    for key in ('p.grids','p.obstacles','r.blockers','grid-label','blocker','background'):
        assert key in html


def test_live_report_reads_existing_split_plans_without_placement_or_writes(monkeypatch):
    import ast
    import sys
    from pathlib import Path
    from types import SimpleNamespace as NS
    import lowlife
    from lowlife import box_report, opening_tasks_core
    path=Path(__file__).parents[1]/'lib/lowlife/coordination_plans.py'
    module=ast.parse(path.read_text(encoding='utf8'))
    methods=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in ('report_pages','_process')]
    doc=NS(GetElement=lambda uid:NS(UniqueId=uid))
    plans=[]
    def plan(uid,role,kind,members,mode='VIS-KR'):
        plans.append((NS(Name=uid,UniqueId=uid,Document=doc),
                      dict(role=role,level_uid='L',kind=kind,members=members,mode=mode)))
    plan('wall','coord_plan','wall',['a'])
    plan('floor','coord_plan','floor',['b'])
    plan('clean','box_task_plan','floor',['b'])
    plan('legacy','coord_plan',None,['a','b'])
    plan('other','coord_plan','floor',['c'],'manual')
    eligible={}
    for i,uid in enumerate('abc'):
        eligible[uid]=(NS(Id=i,UniqueId=uid,Document=doc),'L',
                       dict(kind='wall' if not i else 'floor',host_uid='host',host_link_uid='',
                            level={'box_level_uid':'L'},coord_position=uid))
    def geometry(inst,data,link):
        return dict(kind=data['kind'],host_uid='host',host_model='KR',size_mm=[100,200,300],
                    center_mm=[inst.Id*500,0,500],x_dir=[1,0,0])
    boxes=NS(Result=lambda:NS(warnings=[],failed=[],filter_errors=[],report_hits={},conflicts=[],pages=[]),
             _id_int=int,_Source=lambda doc:NS(doc=doc),ft=float,check_opening=lambda *a:('', ''))
    api=NS(host_geometry=geometry)
    nb=NS(api=api,check_sources=lambda *a:([],[]),route_warnings=lambda *a:[],
          _model_box=lambda g:NS(center=g['center_mm'],width=1,height=1))
    db=NS(Options=NS,ViewDetailLevel=NS(Fine=1))
    monkeypatch.setitem(sys.modules,'pyrevit.api',NS(DB=db))
    monkeypatch.setattr(lowlife,'opening_tasks_ui',NS(managed_boxes=lambda *a:(eligible,{})),raising=False)
    monkeypatch.setattr(lowlife,'opening_tasks_revit',api,raising=False)
    monkeypatch.setattr(lowlife,'tray_boxes',boxes,raising=False)
    monkeypatch.setattr(box_report,'context',lambda *a:{})
    monkeypatch.setattr(box_report,'route_outlines',lambda *a:[])
    ns=dict(boxes=boxes,neighbors=nb,core=core,managed_plans=lambda doc:plans,
            plan_mode=lambda *a:'VIS-KR',MoveTargets=opening_tasks_core.MoveTargets,
            BuiltInCategory=NS(OST_Walls=1,OST_Floors=2),tr=lambda ru,en:en,unicode=str)
    exec(compile(ast.Module(body=methods,type_ignores=[]),str(path),'exec'),ns)
    progress=[]
    pages,warnings=ns['report_pages'](doc,{},lambda *args:progress.append(args))
    assert [(p['plan_uid'],p['views'],p['items'][0]['box_uid']) for p in pages]==[
        ('floor',['floor','clean'],'b'),('wall',['wall'],'a')]
    assert progress[-1]==(3,3)
    assert len(warnings)==1 and 'c' in warnings[0]
    plans.clear()
    with pytest.raises(ValueError,match='No boxes'):
        ns['report_pages'](doc,{})
