# -*- coding: utf-8 -*-
import pytest
from lowlife import box_report


def test_binding_exposes_only_current_targets_and_keeps_link_identity():
    from lowlife.box_report_sync import targets
    row=dict(id=42,box_uid='box',state='conflict',routes={'91':[]},blockers=['blocked'])
    removed=dict(id=43,box_uid='old',state='removed')
    page=dict(plan_uid='coord',items=[row,removed],obstacles={'blocked':dict(link_uid='kr',uid='wall')})
    actions,reverse=targets([page],lambda link,num:'route' if (link,num)==('',91) else None)
    assert actions[row['nav']['box']]==('coord','box','','','box')
    assert actions[row['nav']['routes']['91']]==('coord','box','','','route')
    assert actions[row['nav']['blockers']['blocked']]==('coord','box','','kr','wall')
    assert reverse=={'box':row['nav']['box']}
    assert 'nav' not in removed


def test_linked_boxes_are_not_confused_with_local_boxes_and_offline_rows():
    from lowlife.box_report_sync import targets
    row=dict(box_uid='box',link_uid='vis',state='new',routes={'2':[]})
    legacy=dict(id=8,state='clear')
    actions,reverse=targets([dict(items=[row,legacy],plan_uid='kr-plan')],lambda link,num:None)
    assert list(actions.values())==[('kr-plan','box','vis','vis','box')]
    assert reverse=={} and not row['nav']['routes'] and 'nav' not in legacy


@pytest.mark.parametrize('method,origin,path,expected',[
    ('GET','null','/token/1',None),('POST','https://foreign.invalid','/token/1',None),
    ('POST','null','/other/1',None),('POST','null','/token/2',None),
    ('POST','null','/token/1?file=x',None),('POST','null','/token/1','1'),
    ('POST','null','/token/state','state')])
def test_local_report_accepts_only_registered_commands(method,origin,path,expected):
    from lowlife.box_report_sync import command
    assert command(method,origin,path,'/token/',{'1':object()})==expected


def test_offline_report_keeps_navigation_when_revit_is_absent():
    html=box_report.render('Offline',[],[])
    assert 'id="sync"' in html and 'dblclick' in html
    assert '127.0.0.1' not in html

def test_missing_link_does_not_select_same_id_from_host(monkeypatch):
    from lowlife.box_report_sync import _item
    from types import SimpleNamespace as NS
    import sys
    monkeypatch.setitem(sys.modules,'lowlife.linked_elements',NS(Item=lambda el,doc,link:(el,doc,link)))
    local=NS(GetElement=lambda key:'local' if key=='same' else None)
    assert _item(local,'missing','same') is None
    assert _item(local,'','same')==('local',local,None)
    link=NS(GetLinkDocument=lambda:None)
    assert _item(NS(GetElement=lambda key:link),'vis','same') is None
