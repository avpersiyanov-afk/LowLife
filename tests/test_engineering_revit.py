# -*- coding: utf-8 -*-
"""Revit-free regressions for CLI lab findings."""
import sys
import importlib.util
from pathlib import Path
from types import SimpleNamespace as Obj

import pytest
from lowlife import engineering_revit as adapter


def test_connections_wait_for_regeneration(monkeypatch):
    def point(x,y,z):
        return Obj(X=x,Y=y,Z=z)
    monkeypatch.setitem(sys.modules,'clr',Obj(AddReference=lambda _:None))
    monkeypatch.setitem(sys.modules,'Autodesk.Revit.DB',Obj(ElementId=int,XYZ=point,Line=None))
    monkeypatch.setitem(sys.modules,'lowlife.params',Obj(get_string_param=None,set_schematic_address=None,set_param_any=None))
    monkeypatch.setitem(sys.modules,'lowlife.scs',Obj(safe_element_name=None))
    path=Path(adapter.__file__).with_name('skud_schematic_sync.py')
    spec=importlib.util.spec_from_file_location('lab_sync',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    events=[]
    class Doc:
        def Regenerate(self):
            events.append('regen')
        def GetElement(self,k):
            return Obj(Location=Obj(Point=point(k if events else 0,0,0)))
    mod._sync_controller_node=lambda *args:([1],point(0,0,0))
    mod._redraw_passage_point=lambda doc,view,pp,*rest:dict(element_ids=[pp['key']])
    def draw(doc,view,a,b):
        events.append((a.X,b.X))
        return 10+len(events)
    mod._make_line=draw
    points=[dict(key=k,devices=[],matched_group='test') for k in (3,5)]
    ctrl=dict(uid='controller',address='1',elevation=0,passage_points=points)
    state,_=mod.sync_schematic(Doc(),None,[ctrl],{},dict(layout_gap_ft=3))
    assert events==['regen',(1,3),(1,5)]
    assert len(state['line_ids'])==2


def test_transfer_revalidates_before_writing(monkeypatch):
    emitted=[]
    preview=[('src','dest',None,[('key','old','new')])]
    ctx=Obj(apply_text=lambda *a:emitted.append(a))
    doc=Obj(IsModifiable=True,Regenerate=lambda:None)
    monkeypatch.setattr(adapter,'transfer_batch',lambda *args:[])
    with pytest.raises(ValueError,match='stale'):
        adapter.apply_batch(doc,ctx,[],'uid',None,preview)
    assert not emitted


def test_readback_failure_aborts_entire_batch(monkeypatch):
    plan=[('a','b',None,[('label','before','after')])]
    monkeypatch.setattr(adapter,'transfer_batch',lambda *args:plan)
    ctx=Obj(apply_text=lambda *args:1)
    target=Obj(GetParameters=lambda k:[Obj(AsString=lambda:'before')])
    doc=Obj(IsModifiable=True,Regenerate=lambda:None,GetElement=lambda k:target)
    with pytest.raises(ValueError,match='readback'):
        adapter.apply_batch(doc,ctx,[],'link',None,plan)

@pytest.mark.parametrize('inline', [True, False])
def test_sps_branch_endpoints_reach_real_rows(monkeypatch, inline):
    segments = []
    def draw(doc, view, *coords):
        segments.append(coords)
        return Obj(Id=Obj(IntegerValue=len(segments)))

    def frame(*args, **kwargs):
        return dict(x_right=10, devices={'sensor': dict(x=5, instance_id=42)}), []

    def node(point, symbol, view):
        return Obj(Id=Obj(IntegerValue=42))

    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB', Obj(XYZ=lambda *args: args))
    monkeypatch.setitem(sys.modules, 'lowlife.params', Obj(
        get_string_param=lambda el, name: 'A' if inline else 'B', set_schematic_address=lambda *args: True,
        set_param_any=lambda *args: None))
    monkeypatch.setitem(sys.modules, 'lowlife.sot_schematic', Obj(
        draw_segment=draw, draw_horizontal_line=None, delete_elements=lambda *args: None,
        MM_TO_FT=1., STEP_MM=10, TOP_LINE_MM=10, BOTTOM_LINE_MM=-10,
        HEADER_TOP_LINE_MM=20, LEVEL_SEPARATOR_OFFSET_MM=5,
        place_node_annotation=lambda *args: None, _place_room_group=frame))
    path = Path(adapter.__file__).with_name('fire_alarm_schematic.py')
    spec = importlib.util.spec_from_file_location('lab_sps', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    state = {'levels': {'L': {'rooms': {'A': {
        'devices': {'iso': {'x': 1}}, 'y': 3, 'line_ids': [1], 'branch_offset_mm': 20}}}}}
    doc = Obj(Create=Obj(NewFamilyInstance=node))
    positions = {'stale': None}
    mod.sync_isolator_satellites(doc, None, [], {'iso': [Obj(UniqueId='sensor')]},
        state, {'device': Obj(IsActive=True)}, lambda x: 'device', 'room', 'address',
        'uid', None, 5, same_room_branch_offset_mm=20, branch_placements=positions)
    assert set(positions) == {'sensor'}
    positions.update(mod.node_placement_from_state(state))
    mod.sync_loop_connections(doc, None, [], [{'branches': {'iso': ['sensor']}}], positions)
    assert segments[0][:2] == (1, 3)
    assert segments[-1][2:] == positions['sensor'][:2]
    assert all(x1 == x2 or y1 == y2 for x1, y1, x2, y2 in segments)
    assert len(segments) == (1 if inline else 3)

def test_cable_selector_per_circuit(monkeypatch):
    from lowlife.engineering_core import Catalog
    def entry(key, entity, **data):
        return dict(id=key, entity=entity, status='approved', active=True, **data)

    records = [
        entry('s','systems',code=adapter.SYSTEMS['SKUD']),
        entry('role','connection_roles',code='data'),
        entry('link','product_types',symbol='symbol',product='device'),
        entry('req','requirements'),
    ]
    for kind in ('Data', 'Security'):
        records.extend([
            entry(kind,'equipment_connections',product='device',role='role'),
            entry('guard'+kind,'connection_rules',port=kind,conditions={'circuit_system':kind}),
            entry('rule'+kind,'cable_selection_rules',port=kind,cable='wire'+kind,system='s',requirement='req'),
            entry('map'+kind,'cable_catalog_mappings',system='s',cable='wire'+kind,schedule_key=kind)])
    ctx = Obj(catalog=Catalog({r['id']:r for r in records}), facts={}, mode='approved',
              identify=lambda x:['symbol'],report=lambda *args:None)
    schedule = [Obj(Id=42,key='Data'),Obj(Id=77,key='Security')]
    import lowlife
    monkeypatch.setattr(lowlife,'wire_catalog',Obj(list_wire_catalog_rows=lambda d:schedule,
                                                    key_name=lambda row:row.key),raising=False)
    monkeypatch.setattr(adapter,'local',lambda d,t:ctx)
    monkeypatch.setattr(adapter,'connection',lambda d:dict(connection_code='data'))
    monkeypatch.setattr(adapter,'describe_type',lambda sym:{})
    device = Obj(Symbol=Obj(UniqueId='abc'))
    pick = adapter.cable_selector(None)
    assert pick(device,1,circuit=Obj(SystemType='Data')) == 42
    assert pick(device,1,circuit=Obj(SystemType='Security')) == 77
    assert pick(device,1,circuit=Obj(SystemType='Power')) is None
    assert pick(device,1,False,Obj(SystemType='Data')) is None
    assert pick(device,1) is None
    schedule.append(Obj(Id=43,key='Data'))
    assert adapter.cable_selector(None)(device,1,circuit=Obj(SystemType='Data')) is None
    monkeypatch.setattr(adapter,'connection',lambda d:{})
    assert adapter.cable_selector(None)(device,1) is None
    ctx.mode='fallback'
    assert adapter.cable_selector(None) is None
