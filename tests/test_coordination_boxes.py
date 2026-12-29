"""Manual coordination boxes remain separate from VIS drafts."""
import ast
import math
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from lowlife import tray_boxes_core as core


def test_wall_envelope_includes_slanted_faces_and_both_section_margins():
    # The upper lip is offset by 100 mm in Y relative to the lower lip.
    points = [(x, y + z * .5, z) for x in (-150, 150)
              for y in (70, 270) for z in (0, 200)]
    box = core.passage_box(core.WALL, points, (1, 0, 0), 50, 20)
    assert box.center == pytest.approx((0, 220, 100))
    assert (box.width, box.depth, box.height) == pytest.approx((400, 320, 300))
    assert box.thickness == pytest.approx(300)


def test_rotated_roof_envelope_covers_all_clipped_points_including_extrema():
    s = math.sqrt(.5)
    points = [(s*(x-y), s*(x+y), z) for x in (-2, 2)
              for y in (-1, 1) for z in (3, 5)] + [(0, 0, 8)]
    box = core.passage_box(core.FLOOR, points, (1, 1, 1), .5, .2)
    assert box.center == pytest.approx((0, 0, 5.5))
    assert (box.width, box.depth, box.height) == pytest.approx((5, 3, 5.2))
    assert box.angle() == pytest.approx(math.pi/4)


def test_empty_clipping_is_not_a_valid_box():
    with pytest.raises(ValueError):
        core.passage_box(core.WALL, [], (1, 0, 0), 50, 0)


def test_coordination_identity_ignores_vis_and_copies_and_separates_link_instances():
    data = dict(role='coordination', owner_uid='box', source_uid='route',
                host_uid='wall', host_link_uid='link1')
    key = core.coordination_key('box', data)
    assert key == ('route', 'wall', 'link1')
    assert core.coordination_key('copy', data) is None
    assert core.coordination_key('box', dict(data, role='draft')) is None
    assert core.coordination_key('box', None) is None
    assert core.coordination_key('box', dict(data,host_link_uid='link2')) != key


def test_manual_selection_accepts_horizontal_pass_through_roof_and_vertical_through_wall():
    path = Path(__file__).parents[1]/'lib/lowlife/opening_tasks_mep.py'
    cls = next(node for node in ast.parse(path.read_text(encoding="utf-8")).body
               if isinstance(node, ast.ClassDef) and node.name == 'RouteSelectionFilter')
    ns = dict(ISelectionFilter=object, boxes=NS(_id_int=int), supported=lambda el:True,
              Route=lambda el:el)
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), 'exec'), ns)
    for hosts, z in [('walls', 1.), ('floors', 0.)]:
        route = NS(Id=1, Location=NS(Curve=NS(Direction=NS(Z=z))))
        assert ns['RouteSelectionFilter'](dict(box_hosts=hosts, _coordination=True)).AllowElement(route)
        assert not ns['RouteSelectionFilter'](dict(box_hosts=hosts)).AllowElement(route)

def test_placement_box_keeps_vis_guards_but_fits_coordination_passages():
    path = Path(__file__).parents[1]/'lib/lowlife/tray_boxes.py'
    nodes = [f for f in ast.parse(path.read_text(encoding="utf-8")).body
             if isinstance(f, ast.FunctionDef) and f.name in ('placement_box','passage','needs_vertical_fit','box_for','mm','ft')]
    route = NS(Location=NS(Curve=NS(Direction=(0, 1, 0))), Width=1., Height=.5,
               section_x=(1., 0, 0), round_section=False)
    crossing = NS(kind=core.WALL, host=NS(CrossSection='Slanted'), wall_dir=(1, 0, 0),
                  center=lambda:(0,0,0), length=lambda:1.)
    def clip(route, crossing, source, options, extra, depth):
        return core.passage_box(crossing.kind, [(-.5,-1,-.25),(.5,1,.25)],
                                (1,0,0), extra, depth)
    ns = dict(core=core, _t=lambda p:p, FT_TO_MM=304.8, unicode=str,
              tr=lambda ru,en=None:en or ru, _clipped_passage=clip,
              fit_vertical_host=lambda box,*a,**kw:box)
    exec(compile(ast.Module(body=nodes,type_ignores=[]), str(path), 'exec'),ns)
    settings=dict(size_extra_mm=50, opening_increase='auto', max_wall_angle_deg=60)
    assert 'placement_box' in ns
    fit=ns['placement_box']
    with pytest.raises(ValueError):
        fit(route,crossing,settings,None,None)
    settings['_coordination']=True
    box=fit(route,crossing,settings,None,None)
    assert box.depth == pytest.approx(2)
    assert box.width * 304.8 == pytest.approx(504.8)
    assert box.height * 304.8 == pytest.approx(352.4)
    crossing.host.CrossSection='Vertical'
    route.Location.Curve.Direction=core.unit((10,1,0))
    route.section_x=core.unit((1,-10,0))
    assert fit(route,crossing,settings,None,None).depth == pytest.approx(2)
    crossing.kind=core.FLOOR
    source=NS(horizontal_host=lambda *args:False)
    box=fit(route,crossing,settings,source,None)
    assert box.height == pytest.approx(.5)
    assert box.depth * 304.8 == pytest.approx(859.6)
    # A horizontal route running inside a flat slab and a riser inside a
    # vertical wall never pass through the corresponding host faces.
    source.horizontal_host=lambda *args:True
    with pytest.raises(ValueError):
        fit(route,crossing,settings,source,None)
    crossing.kind=core.WALL
    route.Location.Curve.Direction=(0.,0.,1.)
    route.section_x=(1.,0.,0.)
    with pytest.raises(ValueError):
        fit(route,crossing,settings,source,None)
    crossing.host.CrossSection='Slanted'
    assert fit(route,crossing,settings,source,None).depth==pytest.approx(2)



def test_position_sequence_is_stable_across_partial_batches_and_host_changes():
    from lowlife.level_name_template import LevelNameTemplate, DEFAULT_TEMPLATE
    template=LevelNameTemplate(DEFAULT_TEMPLATE)
    name=u'КР_6 и 7_+4,000_Этаж 2'
    prefix=core.position_prefix(u'СС', name, template, core.WALL)
    assert prefix == u'СС-2.С.'
    assert core.position_prefix(u'СС',u'АР_1_-3,200_Этаж П1',template,core.FLOOR)==u'СС-П1.П.'
    assert core.position_prefix(u'СС',u'Этаж 1',template,core.FLOOR)==u'СС-1.П.'
    assert core.position_prefix(u'ОВиК',u'КР_1_+2,500_02',template,core.WALL)==u'ОВиК-2.С.'
    positions=core.Positions()
    positions.reserve('first',u'СС-2.С.1')
    positions.reserve('other',u'СС-2.С.4')
    assert positions.next('first',prefix)==u'СС-2.С.1'
    assert positions.next('new',prefix)==u'СС-2.С.5'
    positions.reserve('new',u'СС-2.С.5')
    assert positions.next('next',prefix)==u'СС-2.С.6'
    assert positions.next('other',u'СС-2.П.')==u'СС-2.П.1'
    assert positions.next('new',u'СС-3.С.')==u'СС-3.С.1'
    assert positions.next('new',u'ОВ-2.С.')==u'ОВ-2.С.1'


def test_position_parameter_matching_requires_unique_text_position_name():
    names=[u'Проект_Позиция_Текст',u'Проект_Позиция',u'Позиция в группе']
    assert core.position_parameter(names)==names[0]
    assert core.position_parameter(names+[u'Другая_Позиция_Текст']) is None
    assert core.position_parameter(names[1:]) is None


def test_neighbor_detection_skips_only_actual_host_and_checks_all_other_categories():
    path=Path(__file__).parents[1]/'lib/lowlife/opening_tasks_neighbors.py'
    ns=dict(boxes=NS(ft=lambda n:n),tr=lambda ru,en=None:en or ru,
            overlaps_volume=lambda a,b,*args,**kw:b=='overlap')
    nodes=[n for n in ast.parse(path.read_text(encoding="utf-8")).body
           if isinstance(n,ast.FunctionDef) and n.name=='neighbor_hits']
    assert nodes
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
    elements=[NS(UniqueId=k) for k in ('host','wall','floor','touch')]
    hits=ns['neighbor_hits']('box',elements,'host',lambda el:['touch' if el.UniqueId=='touch' else 'overlap'])
    assert [e.UniqueId for e in hits]==['wall','floor']
    assert ns['neighbor_hits']('box',elements[:1],None,lambda el:['overlap'])==elements[:1]


def test_plan_members_keep_untouched_neighbors_on_same_level_and_clear_old_level():
    a,b,c = NS(UniqueId='a'),NS(UniqueId='b'),NS(UniqueId='c')
    managed = [(a,dict(coord_position='A', level=dict(box_level_uid='new'))),
               (b,dict(coord_position='B', level=dict(box_level_uid='new'))),
               (c,dict(coord_position='C', level=dict(box_level_uid='elsewhere')))]
    groups = core.plan_members(managed + [managed[0]], {'new','old'})
    assert set(groups)=={'new','old'}
    assert groups['old']==[]
    assert [inst.UniqueId for inst,data in groups['new']]==['a','b']


def test_shared_neighbor_check_handles_rotated_links_and_excludes_only_own_instance():
    path=Path(__file__).parents[1]/'lib/lowlife/opening_tasks_neighbors.py'
    visited=[]
    class Source:
        def __init__(self,uid):self.link=uid
        def hosts(self,categories,region):
            visited.append((self.link,region))
            return [NS(UniqueId='own'), NS(UniqueId='floor')]
        def solids(self,*args):return [1]
    ns=dict(core=core,boxes=NS(ft=lambda n:n,_outline=lambda p:p,_box_points=lambda b:b),
            api=NS(host_geometry=lambda el,data,link:link),
            envelope_solid=lambda g:NS(GetBoundingBox=lambda:g,Dispose=lambda:None),
            BuiltInCategory=NS(OST_Walls=1,OST_Floors=2,OST_Roofs=3),
            overlaps_volume=lambda *a,**kw:True, unicode=str)
    nodes=[n for n in ast.parse(path.read_text(encoding="utf-8")).body
           if isinstance(n,ast.FunctionDef) and n.name in ('neighbor_hits','check_sources')]
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
    hits,errors=ns['check_sources'](NS(Id=1),dict(host_uid='own',host_link_uid='a'),
                                    dict(a=Source('a'),b=Source('b')),None)
    assert not errors
    assert visited==[('a','a'),('b','b')]
    assert [(link,[e.UniqueId for e in elements]) for _,link,elements in hits]==[
        ('a',['floor']), ('b',['own','floor'])]


def test_neighbor_hits_keep_known_conflicts_when_another_host_has_no_solid():
    path=Path(__file__).parents[1]/'lib/lowlife/opening_tasks_neighbors.py'
    ns=dict(boxes=NS(ft=float),tr=lambda ru,en:en,overlaps_volume=lambda *a,**kw:True)
    nodes=[n for n in ast.parse(path.read_text(encoding="utf-8")).body
           if isinstance(n,ast.FunctionDef) and n.name=='neighbor_hits']
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
    bad,wall=NS(UniqueId='bad'),NS(UniqueId='wall')
    errors=[]
    assert ns['neighbor_hits']('box',[bad,wall],None,lambda el:[] if el==bad else [1],
                               errors.append)==[wall]
    assert len(errors)==1 and 'bad' in str(errors[0])


def test_plan_tag_setting_is_separate_for_manual_and_vis(tmp_path, monkeypatch):
    from lowlife import opening_tasks_settings, tray_boxes_settings as cfg
    monkeypatch.setenv('APPDATA', str(tmp_path))
    manual=cfg._make_settings([])
    vis=opening_tasks_settings.make('VIS')
    for form in (manual, vis):
        assert form.get_settings_silent()['box_plan_tag']==''
    manual.save_values(dict(box_plan_tag='Family: Type A'))
    vis.save_values(dict(box_plan_tag='Family: Type B'))
    assert cfg._make_settings([]).get_settings_silent()['box_plan_tag']=='Family: Type A'
    assert opening_tasks_settings.make('VIS').get_settings_silent()['box_plan_tag']=='Family: Type B'
    for role in ('AR','KR'):
        assert 'box_plan_tag' not in opening_tasks_settings.make(role).get_settings_silent()


def test_plan_tag_dropdown_deduplicates_and_preserves_unloaded_selection(monkeypatch):
    import lowlife
    from lowlife import tray_boxes_settings as cfg, settings_core
    a,b=NS(Id=1),NS(Id=2)
    selected='Missing: A'
    calls=[]
    def types(doc,category):
        calls.append(category.Id)
        return ['Shared: X','Family: '+str(category.Id)]
    monkeypatch.setattr(lowlife,'tray_boxes', NS(find_box_types=lambda doc,values:[
        ('t',NS(Category=cat)) for cat in [a,a,b]], _id_int=int), raising=False)
    monkeypatch.setattr(lowlife,'equipment_tags',NS(tag_types_for_category=types,
                                                  tag_type_label=lambda t:t), raising=False)
    monkeypatch.setattr(settings_core.TextSettings,'show_settings_form',
        lambda self,values,allow_transfer:next(f for f in self.fields if f.key=='box_plan_tag'))
    form=cfg._make_settings([],doc=object())
    assert not calls
    field=form.show_settings_form(dict(box_plan_tag=selected))
    assert sorted(calls)==[1,2]
    assert [v for v,label in field.choices]==['','Family: 1','Family: 2','Shared: X',selected]
    for value,label in field.choices:
        assert field.parse(field.display(value))==(value,None)
    assert field.display(selected)!=field.display('')


def test_plan_tag_requires_same_position_even_when_custom_type_has_extra_fields():
    assert core.accept_plan_tag('  СС-2.С.1 ', 'СС-2.С.1', '')
    assert not core.accept_plan_tag('Type A', 'СС-2.С.1', '')
    assert not core.accept_plan_tag('Type A', 'СС-2.С.1', 'Family: Type A')
    assert not core.accept_plan_tag('СС-2.С.12', 'СС-2.С.1', 'Family: Type A')
    assert core.accept_plan_tag('СС-2.С.1\r200 × 150', 'СС-2.С.1', 'Family: Type A')
    for blank in (None, '', '  ', ' ? ', '?\r\n?'):
        assert not core.accept_plan_tag(blank, 'СС-2.С.1', 'Family: Type A')


def test_opening_check_on_rotated_wall_is_read_only():
    box=core.Box(core.WALL,(42,90,2090),(0,1,0),200,300,200,300)
    # Check lateral and vertical misses independently and together.
    for left,top in [(0,1990),(-10,2000),(0,2000)]:
        warning=core.opening_alignment_warning(box,[(left,900,0,top,11)],1000)
        assert 'Не в створе проёма' in warning and '11' in warning
        assert box.center==(42,90,2090) and (box.width,box.depth,box.height)==(200,300,200)
    assert core.opening_alignment_warning(box,[(-10,190,0,1990,11)],1000) is None


def test_opening_distance_height_and_too_wide_fallback():
    box=core.Box(core.WALL,(0,0,2200),(1,0,0),300,200,200,200)
    for gap in (999,1000,1001):
        problem=core.opening_alignment_warning(box,[(150+gap,1550+gap,0,2000,1)],1000)
        assert bool(problem)==(gap<=1000)
    for opening in [(-100,100,0,2000,11),(-500,500,0,2350,12)]:
        problem=core.opening_alignment_warning(box,[opening],1000)
        assert str(opening[-1]) in problem
    assert core.opening_alignment_warning(box,[(-500,500,3000,5000,3)],1000) is None
    assert core.opening_alignment_warning(box,[(200,700,0,2100,1),(-400,180,0,2100,2)],1000) is None


def test_plan_guidance_never_moves_the_box_and_accounts_for_rotated_wall_and_lintel():
    b=core.Box(core.WALL,(42,90,2090),(0,1,0),200,300,200,300)
    # Left edge misses by 10 mm, bottom misses by 10 mm.
    cuts=[(0,900,0,2000,11)]
    assert core.suggest_move(b,cuts,[],lambda v: True)==(0,10,10)
    assert b.center==(42,90,2090)
    assert core.suggest_move(b,[(0,190,0,2000,11)],[],lambda v: True) is None
    assert core.suggest_move(b,cuts,[],lambda v: False) is None


def test_guidance_checks_alternatives_and_respects_both_opening_and_neighbor():
    b=core.Box(core.WALL,(0,0,2200),(1,0,0),200,300,200,300)
    # Obstacle projection is in the box frame, relative to center.
    cuts=[(-100,900,0,2100,11)]
    hits=[(-110,-500,-50,500)]
    seen=[]
    def clear(v):
        seen.append(v)
        return v[0]>=50
    move=core.suggest_move(b,cuts,hits,clear)
    assert move==(50,0,0) and move in seen
    assert core.suggest_move(b,cuts,hits,lambda v:v[0]<0) is None
    assert core.suggest_move(b,[],hits,lambda v:v[0]<0)[0]<0


def test_floor_guidance_stays_in_plan_and_checks_actual_geometry():
    b=core.Box(core.FLOOR,(0,0,0),(0,1,0),200,300,200,200)
    move=core.suggest_move(b,[],[(-500,-300,500,-120)],lambda v:v[0]<=-30)
    assert move==(-30,0,0)
    assert core.suggest_move(b,[],[(-500,-300,500,-120)],lambda v:v[2]!=0) is None


def test_kr_link_scope_and_lintel_clearance():
    for title in ('Model-КР_R24','A_KR.rvt','кр'):
        assert core.is_architecture_or_structure_model(title, structural_only=True)
    for title in ('АР','Model_AR_R24','Микрорайон','КР1',''):
        assert not core.is_architecture_or_structure_model(title, structural_only=True)
    box=core.Box(core.WALL,(0,0,2200),(1,0,0),200,300,200,300)
    cuts=[(-500,600,0,2100,1)]
    assert not core.opening_alignment_warning(box,cuts,1000)
    assert '200' in core.opening_alignment_warning(box,cuts,1000,200)
    assert not core.opening_alignment_warning(box,[(-500,600,0,1900,1)],1000,200)
    rules=core.KRRules(box)
    assert core.suggest_move(box,cuts,[],lambda v: True,rules=rules)==(-400,0,200)
    assert box.center==(0,0,2200)


def test_kr_wall_edge_rib_and_slab_constraints():
    b=core.Box(core.WALL,(0,0,0),(1,0,0),200,300,200,300)
    rules=core.KRRules(b)
    rules.ends=(-800,1500)
    rules.ribs.append((-900,-400))
    rules.soffits.append((250,lambda lo,hi: hi>-800 and lo<1500))
    assert rules.violations(0,0)
    assert rules.violations(199,-50)
    assert not rules.violations(200,-50)
    assert not rules.violations(200,150)
    assert rules.violations(1001,150)
    assert rules.violations(200,149)
    assert core.suggest_move(b,[],[],lambda v: True,rules=rules)==(550,0,-50)
    rules.ends=(-200,400)
    assert core.suggest_move(b,[],[],lambda v: True,rules=rules) is None


def test_kr_opening_spacing_and_manual_review():
    for kind,gap in [(core.WALL,200),(core.FLOOR,100)]:
        b=core.Box(kind,(0,0,0),(1,0,0),200,200,200,200)
        rules=core.KRRules(b)
        rules.peers.append((100+gap,-100,300+gap,100))
        assert not rules.violations(0,0)
        assert rules.violations(1,0)
        assert not rules.violations(1,500)
    assert core.end_clearance(200,220,False)==310
    assert core.end_clearance(350,300,True)==700
    assert core.end_clearance(210,220,False) is None
    assert core.end_clearance(200,210,False) is None


def test_slab_support_search_extends_beyond_6h_and_avoids_other_openings():
    b=core.Box(core.FLOOR,(0,0,0),(1,0,0),200,200,200,200)
    rules=core.KRRules(b)
    rules.exclusions.append((-1300,-1300,1300,1300,'zone'))
    rules.slab_thickness=200
    rules.peers.append((1350,-100,1550,100))
    assert core.suggest_move(b,[],[],lambda v:v[0]>0 and v[1]==0,rules=rules) is None
    assert core.suggest_move(b,[],[],lambda v:True,rules=rules)==(-1400,0,0)


def test_lintel_warning_references_the_opening_that_fits_width():
    b=core.Box(core.WALL,(0,0,2200),(1,0,0),200,300,200,300)
    cuts=[(-50,50,0,2100,1),(-400,600,0,2000,2)]
    assert '2)' in core.opening_alignment_warning(b,iter(cuts),1000,200)


def test_coordination_report_includes_the_plan_note_and_position():
    path=Path(__file__).parents[1]/'lib/lowlife/opening_tasks_ui.py'
    node=next(f for f in ast.parse(path.read_text('utf8')).body
              if isinstance(f,ast.FunctionDef) and f.name=='report_coordination')
    env=dict(tr=lambda ru,en:en,report_errors=lambda errors:None)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'ui','exec'),env)
    tables=[]
    output=NS(linkify=str,print_table=lambda rows,columns:tables.append(rows),print_md=lambda text:None)
    result=NS(touched=True,plans=[],warnings=[],conflicts=[],opening_conflicts=1,text_labels=0,
              guidance=[(42,'A-2.1','Outside opening span\rRight 20 mm\rRaise 225 mm')])
    summary=env['report_coordination'](output,result)
    assert tables==[[['42','A-2.1','Outside opening span · Right 20 mm · Raise 225 mm']]]
    assert 'Boxes with guidance — 1' in summary
    assert 'Not aligned above openings — 1' in summary
