# -*- coding: utf-8 -*-
"""Multi-document workflow with real issue, receive, discussion and summary logic."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import PropertyMock

import pytest

from lowlife import opening_tasks_core as core
from lowlife import opening_tasks_feedback as feedback
from lowlife import opening_tasks_journal as journal
from lowlife import opening_tasks_parts as parts
from lowlife import opening_tasks_review as review
from lowlife import opening_tasks_settings as settings
from lowlife import opening_tasks_summary as summary


class Model:
    def __init__(self, identity):
        self.Title = identity
        self.IsWorkshared = True
        self.WorksharingCentralGUID = identity
        self.ProjectInformation = NS(UniqueId='shared-template', Number='')
        self.Application = NS(Username='Reviewer')
        self.data = core.empty_registry()
        self.links = []

    def link(self, other):
        self.links.append(NS(GetLinkDocument=lambda:other, Name='Link'))


def adapter():
    path = Path(__file__).parents[1]/'lib/lowlife/opening_tasks_revit.py'
    methods = {'incoming','recipient_feedback','project_review','remove_withdrawn'}
    tree = ast.parse(path.read_text(encoding='utf-8'))
    body = [node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in methods]
    ns = dict(core=core, unicode=str, tr=lambda ru,en=None:ru,
              FilteredElementCollector=lambda doc:NS(OfClass=lambda cls:doc.links), RevitLinkInstance=object,
              store=NS(model_id=core.model_id,registry=lambda doc:doc.data,
                       save_registry=lambda doc,data:setattr(doc,'data',data)),
              now=lambda:'06', windows_user=lambda:'Test')
    exec(compile(ast.Module(body=body,type_ignores=[]),str(path),'exec'),ns)
    return NS(**ns)


def draft(source,target,role):
    return dict(task_id='task',source_model=core.model_id(source),source_uid='route',owner_uid='box',
                recipient=role, geometry=dict(host_model=core.model_id(target),host_uid='wall',kind='wall',
                x_dir=[1,0,0],center_mm=[0,0,1500],size_mm=[300,250,450]))


@pytest.mark.parametrize('role',['KR','AR'])
def test_linked_review_separates_template_copies_and_revisions(role):
    api=adapter()
    vis,host,other=Model('source'),Model('host'),Model('other')
    for model in (host,other):
        model.link(vis)
    vis.link(other)
    vis.link(host)
    vis.link(host)
    vis.link(None)
    box=draft(vis,host,role)
    vis.data,records=core.issue(vis.data,[box],'P','ВК','Инженер','01',role)
    assert api.incoming(other,'P',role)==[]
    assert api.incoming(host,'P','KR' if role=='AR' else 'AR')==[]
    assert api.incoming(host,'Q',role)==[]
    incoming=api.incoming(host,'P',role)
    assert [r for r,link in incoming]==records
    tid=core.task_key(records[0])
    for actor,model,action,text,when in [(role,host,'comment','Уточните высоту','02'),
                                         ('VIS',vis,'comment','450 мм','03'),
                                         (role,host,'agreed','','04'),
                                         (role,host,'comment','Проверено','05')]:
        review.record_review(model.data,records,'P',actor,core.model_id(model),action,text,actor,when,'Test')
    assert len(vis.data['issues'])==1
    assert len(core.receipts(host.data,role))==1
    assert core.receipts(host.data,role)[tid]['status']=='agreed'
    answer=api.recipient_feedback(vis,'P')[tid]
    assert answer['review_state']=='agreed'
    assert len(answer['history'])==5
    assert 'Уточните высоту' in review.history_text(answer['history'])
    assert 'Проверено' in answer['discussion']
    snap=journal.snapshot(host.data,'P',role,core.model_id(host),'Model')
    assert len(snap['comments'])==2
    assert not journal.snapshot(host.data,'P',role,'other','Model')['comments']
    rows,missing,models=api.project_review(vis,'P')
    assert len(rows)==1 and len(missing)==1 and models==3
    assert summary.groups(rows)[1][0]==('ВК',role,'')
    assert summary.counts(rows)==[1,0,1,0,0,0,0,0,0,0]
    box['geometry']['size_mm'][0]+=100
    vis.data,updated=core.issue(vis.data,[box],'P','ВК','Engineer','06',role)
    assert api.recipient_feedback(vis,'P')[tid]['review_state']=='outdated'
    with pytest.raises(ValueError):
        review.record_review(vis.data,records,'P','VIS',core.model_id(vis),'comment','old','User','07','')
    assert len(vis.data['comments'])==1
    vis.data,withdrawn=core.withdraw(vis.data,['task'],'Engineer','08')
    assert api.recipient_feedback(vis,'P')[tid]['review_state']=='withdraw_pending'
    for _ in range(2):
        api.remove_withdrawn(host,withdrawn,dict(opening_recipient=role,opening_project='P'))
    assert api.recipient_feedback(vis,'P')[tid]['review_state']=='withdrawn'
    assert len(host.data['decisions' if role=='KR' else 'ar_decisions'])==2


def test_discussion_cannot_silently_change_decisions_or_openings():
    vis,host=Model('vis'),Model('host')
    vis.data,records=core.issue(vis.data,[draft(vis,host,'KR')],'P','ВК','Author','01')
    task=records[0]
    key=core.task_key(task)
    accepted=dict(status='accepted',opening_uid='existing',revisions={key:1})
    host.data['receipts'][key]=accepted
    def write(action,text,role='KR'):
        review.record_review(host.data,records,'P',role,core.model_id(host),action,text,'User','02','')
    write('comment','Всё в порядке')
    for args in [('agreed',''),('comment','  '),('comment','foreign','AR'),('agreed','','VIS')]:
        with pytest.raises(ValueError):
            write(*args)
    assert host.data['receipts'][key] is accepted
    assert feedback.evaluate(task,accepted)=='accepted'
    assert len(host.data['comments'])==1


def test_model_keys_and_project_fallback_are_scoped(monkeypatch,tmp_path):
    monkeypatch.setenv('APPDATA',str(tmp_path))
    a,b=Model('a'),Model('b')
    local=Model('a')
    assert core.model_id(a)==core.model_id(local)!=core.model_id(b)
    parts.store().write({'projects':{core.model_id(a):'P'}})
    assert settings.project_code(local,{})=='P'
    assert settings.project_code(b,{})==''
    assert parts.require_choice('P','')==''
    local.ProjectInformation.Number='Q'
    assert settings.project_code(local,{})=='Q'
    a.IsWorkshared=b.IsWorkshared=False
    a.PathName='C:/Models/ВИС.rvt'
    b.PathName='C:/Models/АР.rvt'
    assert core.model_id(a)!=core.model_id(b)
    assert 'Models' not in core.model_id(a)


def test_file_central_matches_local_and_link_without_reading_server_guid(monkeypatch):
    class FileModel(Model):
        def GetWorksharingCentralModelPath(self):
            return NS(ServerPath=False, path=self.central)

    local, link, other = FileModel('local'), FileModel('link'), FileModel('other')
    local.PathName = 'C:/Local/ОВ_user.rvt'
    link.PathName = 'S:/Models/ОВ.rvt'
    other.PathName = 'C:/Local/КР_user.rvt'
    local.central = 'S:/Models/ОВ.rvt'
    link.central = 's:/models/ОВ.rvt'
    other.central = 'S:/Models/КР.rvt'
    utils = NS(ConvertModelPathToUserVisiblePath=lambda central: central.path)
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB', NS(ModelPathUtils=utils))
    guid = PropertyMock(side_effect=RuntimeError('An internal error has occurred.'))
    monkeypatch.setattr(FileModel, 'WorksharingCentralGUID', guid, raising=False)
    key = core.model_id(local)
    assert key.startswith('file-') and 'Models' not in key
    assert key == core.model_id(link) != core.model_id(other)
    guid.assert_not_called()
    from lowlife.model_paths import model_path
    assert model_path(local) == local.central
    local.IsWorkshared = False
    assert model_path(local) == local.PathName


def test_unavailable_central_guid_falls_back_to_saved_file_or_project(monkeypatch):
    model = Model('unavailable')
    model.PathName = 'C:/Models/ВИС.rvt'
    monkeypatch.setattr(Model, 'WorksharingCentralGUID',
                        PropertyMock(side_effect=RuntimeError('An internal error has occurred.')),
                        raising=False)
    assert core.model_id(model).startswith('file-')
    model.PathName = ''
    assert core.model_id(model) == model.ProjectInformation.UniqueId


def test_server_guid_still_takes_priority_over_local_path():
    model = Model('DEADBEEF')
    model.PathName = 'C:/Local/ВИС.rvt'
    model.GetWorksharingCentralModelPath = lambda: NS(ServerPath=True)
    assert core.model_id(model) == 'central-deadbeef'


def test_legacy_withdrawal_uses_receipt_only_when_receiver_is_unambiguous():
    api=adapter()
    vis,host,other=Model('source'),Model('a'),Model('b')
    vis.link(host)
    vis.link(other)
    host.link(vis)
    other.link(vis)
    box=draft(vis,host,'KR')
    box['source_model']=vis.ProjectInformation.UniqueId
    box['geometry']['host_model']=host.ProjectInformation.UniqueId
    vis.data,records=core.issue(vis.data,[box],'P','ВК','User','01')
    key=core.task_key(records[0])
    assert not api.incoming(host,'P')
    host.data['receipts'][key]=dict(project='P',revisions={key:1},status='rejected')
    vis.data,withdrawn=core.withdraw(vis.data,['task'],'User','02')
    assert len(api.incoming(host,'P'))==1
    assert not api.incoming(other,'P')
    api.remove_withdrawn(host,withdrawn,dict(opening_project='P'))
    assert api.recipient_feedback(vis,'P')[key]['review_state']=='withdrawn'
    other.data['receipts'][key]=host.data['receipts'][key]
    assert api.recipient_feedback(vis,'P')[key]['review_state']=='unavailable'


def test_withdrawal_before_any_review_is_acknowledged_without_geometry():
    api=adapter()
    vis,host=Model('source'),Model('target')
    vis.link(host)
    vis.data,records=core.issue(vis.data,[draft(vis,host,'AR')],'P','ВК','User','01','AR')
    vis.data,withdrawn=core.withdraw(vis.data,['task'],'User','02')
    api.remove_withdrawn(host,withdrawn,dict(opening_project='P',opening_recipient='AR'))
    assert api.recipient_feedback(vis,'P')[core.task_key(records[0])]['review_state']=='withdrawn'
