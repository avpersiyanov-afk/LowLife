# -*- coding: utf-8 -*-
import copy
import math
import pytest
from lowlife import opening_tasks_core as c


def geometry(center=(0,0,1000), size=(400,200,300), kind='wall', host='wall1', axis=(1,0,0)):
    return dict(kind=kind,center_mm=list(center),size_mm=list(size),x_dir=list(axis),host_uid=host,host_model='kr1')


def draft(tid='a', g=None):
    return dict(task_id=tid,source_model='vis1',source_uid='pipe1',owner_uid='box1',geometry=g or geometry())


def issued(drafts=None, registry=None, time='t1'):
    return c.issue(registry or c.empty_registry(),drafts or [draft()],'P','OV','author',time)


def test_release_is_snapshot_and_not_live_geometry():
    original = c.empty_registry()
    d = draft()
    registry, changes = issued([d],original)
    d['geometry']['center_mm'][0] = 100
    assert not original['tasks']
    assert registry['tasks']['a']['geometry']['center_mm'][0] == 0
    registry['tasks']['a']['geometry']['center_mm'][0] = 200
    assert registry['issues'][0]['tasks'][0]['geometry']['center_mm'][0] == 0


def test_pipe_groups_follow_host_axes_and_merge_transitive_eir_before_znp():
    from lowlife.tray_boxes_core import recommended_increase_mm
    pipes=[geometry((0,y,0),(w,200,w),axis=(0,1,0))
           for y,w in [(0,155.88),(70,149.52),(140,155.88),(210,149.52)]]
    pipes.extend([geometry((0,0,500),(160,200,160),axis=(0,1,0)),
                  geometry((0,0,0),(160,200,160),host='elsewhere',axis=(0,1,0))])
    groups=c.pipe_groups(pipes)
    assert groups==[[0,1,2,3],[4],[5]]
    combined=c.merge_geometry(pipes[:4])
    assert combined['size_mm']==pytest.approx([362.70,200,155.88])
    assert combined['center_mm']==pytest.approx([0,103.41,0])
    assert recommended_increase_mm(combined['size_mm'][0])==100


def test_floor_groups_use_xy_and_keep_different_orientations_separate():
    pipes=[geometry((x,y,0),(150,150,300),'floor') for x,y in [(0,0),(80,0),(80,100),(80,300)]]
    pipes.append(geometry((0,0,0),(150,150,300),'floor',axis=(0,1,0)))
    assert c.pipe_groups(pipes)==[[0,1,2],[3],[4]]


def test_pipe_groups_do_not_bridge_levels_links_or_a_shared_edge():
    first=dict(geometry(size=(150,200,150)),level_uid='P1')
    touching=dict(first,center_mm=(150,0,1000))
    nearby=dict(first,center_mm=(320,0,1000))
    shapes=[first,touching,nearby,dict(first,level_uid='P2'),dict(first,host_model='other-link')]
    assert c.pipe_groups(shapes)==[[0],[1],[2],[3],[4]]


def test_source_membership_is_versioned_even_when_dimensions_do_not_change():
    registry,_=issued()
    grouped=dict(draft(),source_uids=['pipe1','pipe2'])
    updated,changes=issued([grouped],registry)
    assert changes[0]['revision']==2
    assert c.change_kinds(registry['tasks']['a'],changes[0])==['sources']
    assert not issued([dict(grouped,source_uids=['pipe2','pipe1'])],updated)[1]


def test_unchanged_issue_is_idempotent_and_keeps_dates():
    registry, _ = issued()
    again, changes = issued(registry=registry,time='t2')
    assert not changes
    assert again == registry


def test_changed_issue_preserves_guid_created_at_and_history():
    registry, _ = issued()
    d = draft(g=geometry(center=(5,0,1000)))
    next_registry, changes = issued([d],registry,'t2')
    assert changes[0]['task_id'] == 'a'
    assert changes[0]['revision'] == 2
    assert changes[0]['created_at'] == 't1'
    assert changes[0]['issued_at'] == 't2'
    assert len(next_registry['issues']) == 2
    assert next_registry['issues'][0]['tasks'][0]['geometry']['center_mm'][0] == 0


def test_selected_scope_does_not_withdraw_unselected_or_deleted_boxes():
    registry,_ = issued([draft('a'),draft('b')])
    result,changes = issued([draft('a')],registry)
    assert not changes
    assert result['tasks']['b']['status'] == 'issued'


def test_explicit_withdrawal_preserves_geometry_and_history():
    registry,_ = issued()
    withdrawn, changes = c.withdraw(registry,['a'],'who','t2')
    record = withdrawn['tasks']['a']
    assert record['status']=='withdrawn' and record['revision']==2
    assert record['geometry']==registry['tasks']['a']['geometry']
    assert registry['tasks']['a']['status']=='issued'
    assert withdrawn['issues'][0]['tasks'][0]['status']=='issued'
    repeat,changes=c.withdraw(withdrawn,['a'],'who','t3')
    assert not changes and repeat==withdrawn
    reissued,changes=issued(registry=withdrawn,time='t4')
    assert changes[0]['revision']==3 and changes[0]['status']=='issued'


def test_duplicate_guid_and_identity_conflicts_fail_before_publication():
    with pytest.raises(ValueError):
        issued([draft(),draft()])
    registry,_=issued()
    d=draft();d['source_model']='other'
    with pytest.raises(ValueError):
        issued([d],registry)
    with pytest.raises(ValueError):
        c.issue(registry,[draft()],'another-project','OV','who','t2')


def test_geometry_tolerance_and_orientation():
    assert c.geometry_equal(geometry(),geometry(center=(0.05,0,1000)))
    assert not c.geometry_equal(geometry(),geometry(center=(0.2,0,1000)))
    assert not c.geometry_equal(geometry(),geometry(axis=(0,1,0)))
    assert not c.geometry_equal(geometry(),geometry(host='wall2'))


@pytest.mark.parametrize('g',[
    geometry(size=(0,200,300)),geometry(size=(-1,200,300)),
    geometry(center=(float('nan'),0,0)),geometry(size=(float('inf'),1,1)),
    geometry(axis=(0,0,1)),geometry(axis=(2,0,0)),geometry(kind='beam'),
])
def test_invalid_geometry_rejected(g):
    with pytest.raises(ValueError):
        issued([draft(g=g)])


def test_merge_same_host_contains_all_boxes_and_keeps_height():
    merged=c.merge_geometry([geometry(),geometry(center=(500,0,1100))])
    assert merged['size_mm']==[900,200,400]
    assert merged['center_mm']==[250,0,1050]
    assert merged['host_uid']=='wall1'


def test_merge_in_rotated_host_frame():
    axis=(math.sqrt(.5),math.sqrt(.5),0)
    g=geometry(axis=axis)
    h=geometry(center=(500*axis[0],500*axis[1],1000),axis=axis)
    result=c.merge_geometry([g,h])
    assert result['size_mm']==pytest.approx([900,200,300])
    assert result['center_mm']==pytest.approx([250*axis[0],250*axis[1],1000])


def test_merge_floor_depth_and_incompatible_hosts():
    result=c.merge_geometry([geometry(kind='floor'),geometry(kind='floor',center=(0,500,1000))])
    assert result['size_mm']==[400,700,300]
    for other in [geometry(host='other'),geometry(kind='floor'),geometry(axis=(0,1,0))]:
        with pytest.raises(ValueError):
            c.merge_geometry([geometry(),other])


def test_receipt_is_revision_specific_and_deleted_opening_requires_review():
    registry,_=issued();r=registry['tasks']['a'];key=c.task_key(r)
    receipt=dict(status='accepted',revisions={key:1})
    assert c.incoming_state(r,None)=='new'
    assert c.incoming_state(r,receipt)=='accepted'
    assert c.incoming_state(r,receipt,False)=='missing_opening'
    changed=copy.deepcopy(r);changed['revision']=2
    assert c.incoming_state(changed,receipt)=='changed'
    changed['status']='withdrawn'
    assert c.incoming_state(changed,receipt)=='withdrawn'


def test_json_roundtrip_schema_and_nonfinite_values():
    registry,_=issued()
    assert c.loads(c.dumps(registry))==registry
    with pytest.raises(ValueError):
        c.loads('{"schema":2}')
    with pytest.raises(ValueError):
        c.dumps(dict(schema=1,value=float('nan')))


def test_change_report_distinguishes_movement_and_size():
    registry,_=issued();old=registry['tasks']['a']
    new=copy.deepcopy(old)
    new['geometry']['center_mm'][1]+=5
    assert c.change_kinds(old,new)==['moved']
    new['geometry']['size_mm'][0]+=100
    assert c.change_kinds(old,new)==['moved','resized']
    assert c.change_kinds(None,new)==['new']


def test_human_numbers_are_unique_and_stable_across_revisions():
    registry,changes=issued([draft('a'),draft('b')])
    assert [r['task_number'] for r in changes]==[1,2]
    changed=draft('a',geometry(center=(10,0,1000)))
    updated,changes=issued([changed,draft('c')],registry,'t2')
    assert [r['task_number'] for r in changes]==[1,3]
    assert updated['tasks']['b']['task_number']==2


def test_issue_and_withdraw_keep_actor_identity_in_event_snapshots():
    r,changes=c.issue(c.empty_registry(),[draft()],'P','OV','Revit-user','t1',windows_user='DOMAIN\\first')
    assert r['issues'][0]['tasks'][0]['revit_user']=='Revit-user'
    assert r['issues'][0]['tasks'][0]['windows_user']=='DOMAIN\\first'
    r,changes=c.withdraw(r,['a'],'Other-Revit','t2',windows_user='DOMAIN\\second')
    assert changes[0]['windows_user']=='DOMAIN\\second'
    assert r['issues'][0]['tasks'][0]['windows_user']=='DOMAIN\\first'


def test_mixed_floor_passages_project_rotated_sections_and_require_real_overlap():
    d=math.sqrt(.5)
    a=geometry((0,0,0),(300,40,200),'floor',axis=(d,d,0))
    b=geometry((0,0,0),(80,200,200),'floor',axis=(0,-1,0))
    distant=geometry((-95,95,0),(10,10,200),'floor')
    assert c.pipe_groups([a,b,distant],rotate_floors=True)==[[0,1],[2]]
    result=c.merge_geometry([a,b],rotate_floors=True)
    assert result['size_mm']==pytest.approx([300,280*d,200])
    assert result['center_mm']==pytest.approx([0,0,0])
    assert c.pipe_groups([a,distant],rotate_floors=True)==[[0],[1]]
    with pytest.raises(ValueError):
        c.merge_geometry([a,b])


def test_move_targets_compare_full_rotated_volumes_across_hosts_and_modes():
    d=math.sqrt(.5)
    first=dict(geometry((0,0,0),(300,40,200),'floor',axis=(d,d,0)),
               owner_uid='one',position='A-1',host_link_uid='L1')
    moves=c.MoveTargets([])
    moves.reserve(first)
    def other(x,y,z):
        return dict(geometry((x,y,z),(10,10,200),host='another'),
                    owner_uid='two',position='B-1',host_link_uid='L2')
    assert moves.blocker(other(95,95,199))=='A-1'
    assert moves.blocker(other(-95,95,0)) is None  # only world bounds overlap
    assert moves.blocker(other(0,0,200)) is None  # touching by height
    assert moves.blocker(dict(first,owner_uid='two'))=='A-1'
    saved=c.loads(c.dumps(dict(schema=1,targets=moves.current)))['targets']
    refreshed=c.MoveTargets(saved)
    assert refreshed.current==[]
    assert refreshed.blocker(first) is None
    assert refreshed.blocker(other(0,0,0))=='A-1'


@pytest.mark.parametrize('kind,gap',[('wall',200),('floor',100)])
def test_move_targets_keep_kr_clearance_only_on_the_same_host_instance(kind,gap):
    from lowlife import tray_boxes_core as core
    box=core.Box(kind,(0,0,1000),(1,0,0),400,200,300,200)
    rules=core.KRRules(box)
    a=dict(geometry(kind=kind),owner_uid='a',position='A',host_link_uid='link')
    moves=c.MoveTargets([a])
    b=dict(a,owner_uid='b',position='B',center_mm=[400+gap-1,0,1000])
    assert moves.blocker(b) is None
    assert moves.blocker(b,rules)=='A'
    assert moves.blocker(dict(b,host_link_uid='other'),rules) is None
    assert moves.blocker(dict(b,center_mm=[400+gap,0,1000]),rules) is None
    assert moves.blocker(dict(b,center_mm=[400,0,1000])) is None


def test_move_targets_find_another_position_and_report_exhaustion():
    from lowlife import tray_boxes_core as core
    first=dict(geometry((150,0,2225),(300,200,250)),owner_uid='a',position='A',host_link_uid='')
    b=core.Box('wall',(-100,0,2200),(1,0,0),300,200,250,200)
    second=dict(first,owner_uid='b',position='B',center_mm=list(b.center))
    moves=c.MoveTargets([first])
    def accept(delta):
        target=dict(second,center_mm=[x+d for x,d in zip(b.center,delta)])
        return not moves.blocker(target)
    cuts=[(0,300,0,2100,1)]
    assert core.suggest_move(b,cuts,[],accept,reserved=moves.edges(second))==(250,0,275)
    assert core.suggest_move(b,cuts,[],lambda v:v[2]<275 and accept(v),
                             reserved=moves.edges(second)) is None
    assert moves.current==[]
    assert first['center_mm']==[150,0,2225]


def test_final_grouping_needs_positive_volume_on_same_host_and_level():
    a=geometry()
    items=[a,geometry((399,0,1000)),geometry((0,200,1000)),geometry((0,0,1300)),
           geometry(host='other'),dict(a,level_uid='other'),dict(a,host_model='other')]
    assert c.pipe_groups(items,rotate_floors=True,volumes=True)==[[0,1],[2],[3],[4],[5],[6]]
    floor=geometry(kind='floor')
    quarter=geometry((150,0,1000),kind='floor',axis=(0,1,0))
    assert c.pipe_groups([floor,quarter,geometry((0,0,1400),kind='floor')],
                         rotate_floors=True,volumes=True)==[[0,1],[2]]


def test_sized_wall_boxes_on_arc_share_host_and_structural_elevation():
    first=dict(geometry(),level_uid='basement',elevation_mm=-650.00000000001)
    other=dict(geometry((210,0,1000),axis=(math.cos(.1),math.sin(.1),0)),
               level_uid='technical',elevation_mm=-650.)
    assert c.pipe_groups([first,other],rotate_floors=True)==[[0],[1]]
    assert c.pipe_groups([first,other],volumes=True)==[[0,1]]
    assert c.pipe_groups([first,dict(other,elevation_mm=0)],volumes=True)==[[0],[1]]
    with pytest.raises(ValueError):
        c.merge_geometry([first,other],rotate_floors=True)
    total=c.merge_geometry([first,other],rotate_floors=True,rotate_walls=True)
    assert total['size_mm'][0]>610 and total['size_mm'][1]>200
    assert total['x_dir']==first['x_dir']


def test_first_issue_skips_existing_tasks_even_if_moved():
    registry,_=issued()
    moved=draft(g=geometry(center=(20,0,500)))
    first,changes=c.issue(registry,[moved,draft('new')],'P','OV','author','t2',initial_only=True)
    assert [r['task_id'] for r in changes]==['new']
    assert first['tasks']['a']==registry['tasks']['a']
    revised,changes=issued([moved,draft('new')],first,'t3')
    assert [(r['task_id'],r['revision']) for r in changes]==[('a',2)]
    assert revised['tasks']['new']['revision']==1


def test_kr_withdrawal_changes_status_without_revising_the_opening():
    reg,_=issued()
    updated,changes=c.withdraw(reg,['a'],'engineer','t2',keep_revision=True)
    assert changes[0]['revision']==1 and changes[0]['status']=='withdrawn'
    assert updated['issues'][-1]['action']=='withdraw'
    assert updated['issues'][-1]['id']!=reg['issues'][-1]['id']
    assert c.incoming_state(changes[0],None)=='withdrawn'
