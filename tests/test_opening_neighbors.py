"""Final-envelope neighbor-wall check without Revit assemblies."""
import ast

import pytest
from pathlib import Path
from types import SimpleNamespace as NS

ROOT=Path(__file__).parents[1]


def function(name,scope):
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_neighbors.py').read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'neighbors','exec'),scope)
    return scope[name]


def test_neighbor_wall_check_excludes_own_host_and_touching_and_caches_solids():
    bodies,disposed,loaded=[],[],[]
    walls=[NS(UniqueId=name) for name in ('host','neighbor','touch')]
    class Collector(list):
        def OfCategory(self, category):return self
        def WhereElementIsNotElementType(self):return self
        def WherePasses(self, region):
            assert region=='bounds'
            return self
    link=NS(UniqueId='selected-link',GetLinkDocument=lambda:'KR')
    doc=NS(GetElement=lambda uid:link)
    def body(g):
        assert g=='actual final enlarged geometry in link coordinates'
        value=NS(GetBoundingBox=lambda:'bounds',Dispose=lambda:disposed.append('body'))
        bodies.append(value);return value
    def solids(wall,options):
        loaded.append(wall.UniqueId)
        return [wall.UniqueId]
    def intersect(body,solid,operation):
        return NS(Volume=2 if solid=='neighbor' else 0,Dispose=lambda:disposed.append(solid))
    def source(doc,link):
        cache={}
        def cached(el,options):
            if el.UniqueId not in cache:
                cache[el.UniqueId]=solids(el,options)
            return cache[el.UniqueId]
        return NS(link=link,solids=cached,hosts=lambda cats,region:Collector(walls).WherePasses(region))
    scope=dict(Options=lambda:None, core=NS(WALL='wall',FLOOR='floor'), api=NS(metadata=lambda el:dict(owner_uid=el.UniqueId,host_link_uid='link',host_uid='host'),
                  host_geometry=lambda *a:'actual final enlarged geometry in link coordinates'),
               boxes=NS(_outline=lambda b:b,_box_points=lambda b:b,_Source=source,ft=lambda n:n),
               envelope_solid=body, BoundingBoxIntersectsFilter=lambda b:b,
               FilteredElementCollector=lambda doc:Collector(walls),BuiltInCategory=NS(OST_Walls='walls',OST_Floors=2,OST_Roofs=3),
               BooleanOperationsUtils=NS(ExecuteBooleanOperation=intersect),
               BooleanOperationsType=NS(Intersect='intersection'),unicode=str,tr=lambda ru,en=None:en or ru)
    function('overlaps_volume',scope)
    function('neighbor_hits',scope)
    function('check_sources',scope)
    check=function('check',scope)
    boxes=[NS(UniqueId='box1'),NS(UniqueId='box2')]
    matches,errors=check(doc,boxes)
    assert not errors
    assert [wall.UniqueId for inst,link,group in matches for wall in group]==['neighbor','neighbor']
    assert loaded==['neighbor','touch']  # cached across boxes; own host never loaded
    assert disposed.count('body')==2 and disposed.count('neighbor')==2 and disposed.count('touch')==2
    # Unloaded links are explicitly unchecked, not reported as no collisions.
    link.GetLinkDocument=lambda:None
    matches,errors=check(doc,boxes)
    assert matches==[] and len(errors)==2


def test_logical_envelope_respects_rotation_and_final_dimensions():
    class Point:
        def __init__(self,x,y,z):self.X,self.Y,self.Z=x,y,z
        def Add(self,p):return Point(self.X+p.X,self.Y+p.Y,self.Z+p.Z)
        def Subtract(self,p):return Point(self.X-p.X,self.Y-p.Y,self.Z-p.Z)
        def Multiply(self,n):return Point(self.X*n,self.Y*n,self.Z*n)
    Point.BasisZ=Point(0,0,1)
    class Loop(list):
        def Append(self,line):self.append(line)
    class Generic:
        def __class_getitem__(cls,t):return list
    scope=dict(XYZ=Point,CurveLoop=Loop,List=Generic,
               boxes=NS(_xyz=lambda values:Point(*values),ft=lambda n:n),
               Line=NS(CreateBound=lambda a,b:(a,b)),
               GeometryCreationUtilities=NS(CreateExtrusionGeometry=lambda loops,axis,height:(loops,axis,height)))
    function('envelope_loop',scope)
    solid=function('envelope_solid',scope)
    loops,axis,height=solid(dict(center_mm=[10,20,30],x_dir=[0,1,0],size_mm=[400,200,300]))
    points=[a for a,b in loops[0]]
    assert (min(p.X for p in points),max(p.X for p in points))==(-90,110)
    assert (min(p.Y for p in points),max(p.Y for p in points))==(-180,220)
    assert {p.Z for p in points}=={-120}
    assert height==300 and axis is Point.BasisZ


@pytest.mark.parametrize('volume, minimum, expected', [
    (0.0, 0.0, False), (0.25, 0.0, True), (0.25, 0.5, False), (None, 0, None)])
def test_retry_intersection_on_scaled_copies(volume, minimum, expected):
    disposed, attempts = [], []
    first = NS(ComputeCentroid=lambda: NS(Negate=lambda: -7))
    second = object()

    def copy_solid(source, transform):
        return NS(source=source, transform=transform, Dispose=lambda: disposed.append(source))

    def intersect(a, b, operation):
        attempts.append(operation)
        if a is first or volume is None:
            raise RuntimeError('boolean failed')
        assert a.source is first and b.source is second
        assert a.transform is b.transform and a.transform.origin == -7
        return NS(Volume=volume * a.transform.factor ** 3,
                  Dispose=lambda: disposed.append('intersection'))

    scope = dict(InvalidOperationException=RuntimeError,
                 BooleanOperationsUtils=NS(ExecuteBooleanOperation=intersect),
                 BooleanOperationsType=NS(Intersect='intersect'),
                 Transform=NS(CreateTranslation=lambda origin: NS(
                     ScaleBasisAndOrigin=lambda factor: NS(origin=origin, factor=factor))),
                 SolidUtils=NS(CreateTransformed=copy_solid))
    overlap = function('overlaps_volume', scope)
    with pytest.raises(RuntimeError):
        overlap(first, second)
    assert len(attempts) == 1
    if expected is None:
        with pytest.raises(RuntimeError):
            overlap(first, second, minimum, retry_scaled=True)
    else:
        assert overlap(first, second, minimum, retry_scaled=True) is expected
        assert 'intersection' in disposed
    assert len(attempts) == 3
    assert disposed.count(first) == disposed.count(second) == 1


def test_move_excludes_only_own_routes_and_their_insulation_in_local_model():
    items = [NS(UniqueId=k) for k in ('box','a','b','other')]
    items.extend([NS(UniqueId='ins_a',HostElementId=1), NS(UniqueId='ins_other',HostElementId=3)])
    doc = NS(GetElement=lambda eid:items[eid])
    own = {'box','a','b'}
    others = function('_other_routes',{})
    local = list(others(NS(link=None,doc=doc),items,own))
    assert [i.UniqueId for i in local] == ['other','ins_other']
    assert list(others(NS(link='link',doc=doc),items,own)) == items
    items[3].DesignOption=NS(IsPrimary=False)
    assert not list(others(NS(link=None,doc=doc),items,own))


def test_move_uses_other_route_solids_for_the_whole_translated_box():
    linked = NS(UniqueId='link')
    route = NS(UniqueId='route')
    calls=[]
    class Body:
        def __init__(self,g):self.g=g
        def GetBoundingBox(self):return self.g['center_mm']
        def Dispose(self):pass
    src = NS(link=linked,inverse=NS(OfVector=lambda xyz:(xyz[1],-xyz[0],xyz[2])),
             hosts=lambda cats,region: [route] if region[0]==110 else [],
             solids=lambda el,opts,strict=False:calls.append((el,strict)) or ['pipe'])
    data = dict(host_link_uid='structure',host_uid='other',source_uid='route')
    env=dict(boxes=NS(ft=lambda n:n,_outline=lambda p:p,_box_points=lambda b:b,_xyz=tuple,_t=tuple),
             BuiltInCategory=NS(OST_Walls=1,OST_Floors=2,OST_Roofs=3),
             envelope_solid=Body, overlaps_volume=lambda *a,**kw:True, unicode=str)
    for name in ('_other_routes','neighbor_hits','check_sources'):
        function(name,env)
    frames={'link':dict(center_mm=[100,0,200])}
    def check(y):
        return env['check_sources'](NS(Id=1),data,{'link':src},None,(0,y,0),frames,
                                    routes=([9],{'route'}))
    hits,errors=check(10)
    assert not errors and hits[0][1:]==(linked,[route])
    assert calls==[(route,True)]
    assert check(20)==([],[])
    assert frames['link']['center_mm']==[100,0,200]


def test_route_search_rechecks_links_beyond_margin_and_skips_unreadable_geometry():
    tree=ast.parse((ROOT/'lib/lowlife/opening_tasks_neighbors.py').read_text(encoding='utf-8'))
    node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='MoveRoutes')
    samples=[]
    def check(inst,data,near,opts,delta,frames,routes):
        samples.append(delta)
        if delta[0]==1000:
            return [],[(1,'geometry error')]
        return [(inst,None,[NS(Id=23)])],[]
    env=dict(check_sources=check,boxes=NS(_id_int=int),tr=lambda ru,en:en)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'neighbors','exec'),env)
    cls=env['MoveRoutes']
    trial=cls.__new__(cls)
    trial.own={'a'}
    trial.data=trial.frames={}
    trial.inst=trial.options=trial.anchor=trial.blocked=trial.error=None
    trial.categories=[]
    queries=[]
    def nearby(delta):
        queries.append(delta)
        return {'':1} if delta[0]<=1000 else {}
    trial._nearby=nearby
    assert not trial.clear((0,0,1))
    assert '23' in trial.blocked
    assert not trial.clear((1000,0,1))
    assert 'geometry error' in trial.error
    assert trial.clear((1001,0,1))
    assert queries==[(0,0,1),(1001,0,1)]
    assert samples==[(0,0,1),(1000,0,1)]


def test_check_all_members_and_respect_explicit_move(monkeypatch):
    import sys
    from lowlife import opening_tasks_core
    line=type('Line',(),{})
    axes=[line(),line()]
    elements={str(i):NS(Id=i,Location=NS(Curve=c)) for i,c in enumerate(axes)}
    inst=NS(Document=NS(GetElement=elements.get))
    disposed=[]
    envelope=NS(Dispose=lambda:disposed.append(1))
    g=dict(kind='wall',center_mm=[1,2,3],size_mm=[10,20,30],x_dir=[1,0,0],
           host_uid='host',host_model='model')
    scope=dict(api=NS(core=opening_tasks_core,host_geometry=lambda *a:g),Line=line,
               boxes=NS(_solids=lambda *a:['physical'],_id_int=int),
               envelope_solid=lambda g:envelope,tr=lambda ru,en:en)
    monkeypatch.setitem(sys.modules,'lowlife.loi_fill',
                        NS(curve_intersects_solid=lambda s,a:s==envelope or a==axes[0],
                           point_in_solid=None))
    check=function('route_warnings',scope)
    data=dict(source_uid='0',source_uids=['0','1'])
    assert check(inst,data,None)==['Route axis ID 1 misses the box.']
    assert disposed==[1]
    assert check(inst,dict(data,box_move=dict(after=g)),None)==[]
    assert check(inst,dict(data,box_move=dict(after=dict(g,center_mm=[100,2,3]))),None)
    del elements['1']
    assert 'missing' in check(inst,data,None)[0]


def test_free_end_inside_host_but_not_connected_fitting_or_surface(monkeypatch):
    import sys
    class Point(float):
        def Add(self,q):return Point(self+q)
        def Subtract(self,q):return Point(self-q)
        def Multiply(self,k):return Point(self*k)
        def DistanceTo(self,q):return abs(self-q)
    import ast
    tree=ast.parse((ROOT/'lib/lowlife/tray_boxes.py').read_text(encoding='utf-8'))
    node=next(n for n in tree.body if getattr(n,'name',None)=='open_end_inside')
    scope=dict(ft=float,_id_int=int,tr=lambda ru,en:en)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'tray_boxes','exec'),scope)
    monkeypatch.setitem(sys.modules,'lowlife.loi_fill',NS(point_in_solid=lambda s,p,t:0<p<200))
    conn=NS(Origin=Point(130),IsConnected=False)
    axis=NS(Direction=Point(1),GetEndPoint=lambda i:conn.Origin if i else Point(-400))
    route=NS(Id=23,Location=NS(Curve=axis),ConnectorManager=NS(Connectors=[conn]))
    source=NS(to_local=lambda p:p,solids=lambda *a:[1])
    check=lambda:scope['open_end_inside'](route,1,source,None,lambda p:p>0)
    assert '23' in check()
    conn.IsConnected=True
    assert not check()
    conn.IsConnected=False
    conn.Origin=Point(200)
    assert not check()


def test_slab_checks_wall_footprints_on_both_faces_including_proposed_positions():
    """4385868 in local axes. Both walls cover 63.54 mm but end flush with the slab."""
    from lowlife import tray_boxes_core as core
    cats=NS(OST_Walls=1,OST_Floors=2,OST_Roofs=3,OST_StructuralColumns=4,OST_StructuralFraming=5)
    def element(uid,category,y,lo,hi):
        return NS(UniqueId=uid,Category=NS(Id=category),limits=(y,lo,hi))
    candidates=[element('host',2,0,-4550,-4300),element('below',1,405.76,-8200,-4550),
                element('above',1,405.76,-4300,450),element('gap',1,0,-4299,0),
                element('edge',1,469.30,-4300,0),element('stacked slab',2,0,-4300,-4200)]
    class Body:
        def __init__(self,g):
            x,y,z=g['center_mm']
            w,d,h=g['size_mm']
            self.bounds=(y+d/2,z-h/2,z+h/2)
        def GetBoundingBox(self):return self.bounds
        def Dispose(self):pass
    def overlap(body,limits,*args,**kwargs):
        y,lo,hi=limits
        edge,bottom,top=body.bounds
        return edge>y and bottom<hi and top>lo
    source=NS(link='KR',inverse=None,kr=True,solids=lambda e,o:[e.limits],
              hosts=lambda types,bounds:[e for e in candidates if e.Category.Id in types])
    env=dict(core=core,boxes=NS(ft=float,_outline=tuple,_box_points=tuple,_xyz=tuple,_t=tuple,_id_int=int),
             BuiltInCategory=cats,envelope_solid=Body,overlaps_volume=overlap,unicode=str)
    for name in ('neighbor_hits','check_sources'):
        function(name,env)
    data=dict(kind='floor',host_link_uid='KR',host_uid='host')
    g=dict(data,center_mm=[0,0,-4425],size_mm=[1362.18,938.60,250])
    def check(offset=None):
        hits,errors=env['check_sources'](NS(Id=1),data,{'KR':source},None,offset,{'KR':g})
        assert not errors
        return [e.UniqueId for _,_,others in hits for e in others]
    assert check()==['below','above']
    assert check((0,-63,0))==['below','above']
    assert check((0,-64,0))==[]
    assert g['size_mm']==[1362.18,938.60,250]
    candidates[:]=[element('column',4,0,-8000,-4550),element('beam',5,0,-4300,-4000)]
    assert check()==['column','beam']
    g['host_category']='roof'
    assert check()==[]
