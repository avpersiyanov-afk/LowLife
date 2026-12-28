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
            for action in ('place','kr'):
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
                 opening_tasks_revit=NS(now=lambda:'now'),coordination_plans=NS(plan_mode=lambda *a:'VIS'),
                 opening_tasks_ui=NS(managed_boxes=lambda *a:(actual,{})))
    for name,value in modules.items():
        monkeypatch.setattr(lowlife,name,value,raising=False)
    monkeypatch.setitem(sys.modules,'pyrevit',NS(
        DB=NS(FilteredElementCollector=lambda doc:NS(OfClass=lambda typ:[p]),ViewPlan=object),
        forms=NS(pick_folder=lambda **kw:str(tmp_path),alert=lambda *a:None),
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
    monkeypatch.setattr(revisions,'changes_page',lambda doc,p,changes:p.Name)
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
