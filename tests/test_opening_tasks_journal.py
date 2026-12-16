# -*- coding: utf-8 -*-
import copy
import pytest
from lowlife import opening_tasks_journal as j
from lowlife import opening_tasks_core as c


def registry():
    t=dict(project='P',source_model='vis',task_id='a',recipient='KR',revision=1)
    other=dict(t,project='OTHER',task_id='b')
    return dict(tasks={'a':t,'b':other},issues=[dict(id='i',tasks=[t,other])],
                receipts={'vis/a':dict(project='P',status='accepted',revisions={'vis/a':1})},
                ar_receipts={'vis/c':dict(project='P',recipient='AR',status='rejected',comment='AR')},
                decisions=[dict(project='P',status='accepted')],
                ar_decisions=[dict(project='P',recipient='AR',status='rejected')],
                confirmations=[dict(task_id='a',revision=1),dict(task_id='b',revision=1)])


def test_vis_snapshot_scopes_project_and_model_without_secrets_or_foreign_receipts():
    r=registry()
    original=copy.deepcopy(r)
    s=j.snapshot(r,'P','VIS','vis','Name',[dict(task_id='a',status='changed',record={'secret':'hidden'}),
                                         dict(task_id='b',status='issued')])
    assert set(s['tasks'])=={'a'}
    assert len(s['issues'][0]['tasks'])==1
    assert s['receipts']=={}
    assert s['decisions']==[]
    assert s['confirmations']==[dict(task_id='a',revision=1)]
    assert s['working']==[dict(task_id='a',status='changed')]
    assert r==original
    assert j.snapshot(r,'P','VIS','other','Name')['tasks']=={}


@pytest.mark.parametrize('role,key',[('KR','vis/a'),('AR','vis/c')])
def test_receiver_snapshot_is_separate_from_issuer(role,key):
    s=j.snapshot(registry(),'P',role,'model','Name')
    assert s['tasks']=={}
    assert s['issues']==[]
    assert set(s['receipts'])=={key}
    assert len(s['decisions'])==1
    assert s['confirmations']==[]


@pytest.mark.parametrize('url',[
    'http://script.google.com/macros/s/abc/exec',
    'https://example.com/macros/s/abc/exec',
    'https://script.google.com.evil/macros/s/abc/exec',
    'https://script.google.com/macros/s/abc/exec?token=secret',
    'https://script.google.com/macros/s/abc/dev',
])
def test_token_can_only_be_sent_to_deployed_google_endpoint(url):
    with pytest.raises(ValueError):j.validate_url(url)


def test_canonical_scope_and_url():
    assert j.scope_key('P','KR','model')=='{"model":"model","project":"P","role":"KR"}'
    assert j.validate_url('https://script.google.com/macros/s/abc-123_X/exec')


def test_plaintext_token_is_never_saved(monkeypatch):
    class Store:
        data={}
        def read(self):return copy.deepcopy(self.data)
        def write(self,v):
            self.data=v
            return True
    store=Store()
    monkeypatch.setattr(j,'connection_store',lambda:store)
    monkeypatch.setattr(j,'crypt',lambda text,decrypt=False:'cipher' if not decrypt else 'secret')
    j.save_connection('P','VIS','vis','https://script.google.com/macros/s/abc/exec','secret')
    assert 'secret' not in c.dumps(store.data)
    assert j.load_connection('P','VIS','vis')['token']=='secret'


def test_queue_preserves_each_release_and_reissue_without_tokens():
    data=j.snapshot(registry(),'P','VIS','vis','Name')
    items=j.enqueue([],data)
    assert j.enqueue(items,data)==items
    data['tasks']['a']['revision']=2
    items=j.enqueue(items,data)
    assert len(items)==2
    assert [c.loads(i['payload'])['tasks']['a']['revision'] for i in items]==[1,2]
    assert all('token' not in i for i in items)
    assert items[0]['id']!=items[1]['id']


def test_queue_preserves_a_return_to_an_earlier_pending_snapshot():
    first = j.snapshot(registry(), 'P', 'KR', 'kr', 'A')
    second = dict(first, model_title='B')
    items = j.enqueue(j.enqueue(j.enqueue([], first), second), first)
    assert len(items) == 3
    assert j.enqueue(items, first) == items
    assert len({item['payload'] for item in items}) == 3
    repeated = c.loads(items[-1]['payload'])
    assert repeated.pop('publication_id') == items[-1]['id']
    assert repeated == first


def test_queue_preserves_return_after_each_acknowledgement():
    from contextlib import nullcontext

    class Store:
        data = {'items': []}
        def read(self, **kwargs):
            return copy.deepcopy(self.data)
        def write(self, value, notify=True):
            self.data = copy.deepcopy(value)
            return True

    store = Store()
    first = j.snapshot(registry(), 'P', 'KR', 'kr', 'A')
    published = []
    for data in (first, dict(first, model_title='B'), first):
        store.data['items'] = j.enqueue(store.data['items'], data)
        item = store.data['items'][0]
        assert c.loads(item['payload'])['publication_id'] == item['id']
        sent, blocked = j.drain_pending(store, lambda i: published.append(i['payload']), nullcontext)
        assert sent == [item['id']] and not blocked
        assert store.data['items'] == []
    assert len(set(published)) == 3
    assert [c.loads(p)['model_title'] for p in published] == ['A', 'B', 'A']


def test_failed_revision_blocks_later_revisions_but_not_other_models():
    data=j.snapshot(registry(),'P','VIS','vis','Name')
    items=j.enqueue([],data)
    data['tasks']['a']['revision']=2
    items=j.enqueue(items,data)
    other=j.snapshot(registry(),'P','KR','kr','KR')
    items=j.enqueue(items,other)
    attempts=[]
    def send(item):
        attempts.append(item['id'])
        if item['scope']['role']=='VIS':
            raise IOError('offline')
    sent,blocked=j.deliver(items,send)
    assert attempts==[items[0]['id'],items[2]['id']]
    assert sent==[items[2]['id']]
    assert len(blocked)==1
    retry=[]
    sent,blocked=j.deliver(items[:2],lambda i:retry.append(i['id']))
    assert retry==[items[0]['id'],items[1]['id']]
    assert sent==retry and not blocked


def test_manual_publish_is_removed_from_manifest():
    from lowlife import opening_tasks_manifest as m
    for role in ('VIS','KR','AR'):
        with pytest.raises(ValueError):m.validate_action(role,'journal')


def test_background_drain_keeps_failed_items_and_concurrent_additions():
    from contextlib import nullcontext
    data=j.snapshot(registry(),'P','VIS','vis','Name')
    first=j.enqueue([],data)[0]
    second=dict(first,id='next')
    class Store:
        data={'items':[first]}
        def read(self, **kwargs):return copy.deepcopy(self.data)
        def write(self,value,notify=True):
            assert notify is False
            self.data=copy.deepcopy(value)
            return True
    store=Store()
    sent,blocked=j.drain_pending(store,lambda item:(_ for _ in ()).throw(IOError('offline')),nullcontext)
    assert sent==[] and blocked
    assert store.data['items']==[first]
    def success(item):
        store.data['items'].append(second)
    sent,blocked=j.drain_pending(store,success,nullcontext)
    assert sent==[first['id']] and not blocked
    assert store.data['items']==[second]


def test_failed_background_acknowledgement_leaves_item_for_idempotent_retry():
    from contextlib import nullcontext
    item=j.enqueue([],j.snapshot(registry(),'P','VIS','vis','Name'))[0]
    class Store:
        def read(self, **kwargs):return {'items':[item]}
        def write(self,value,notify=True):
            assert notify is False
            return False
    store=Store()
    calls=[]
    for _ in range(2):
        with pytest.raises(IOError):
            j.drain_pending(store,lambda i:calls.append(i['id']),nullcontext)
    assert calls==[item['id'],item['id']]
    assert store.read()['items']==[item]


def test_process_timer_is_singleton_and_retries_without_window(monkeypatch):
    import sys
    import types
    from contextlib import nullcontext
    class Domain:
        data={}
        def GetData(self,key):return self.data.get(key)
        def SetData(self,key,value):self.data[key]=value
    domain=Domain()
    timers=[]
    def timer(callback,state,due,period):
        timers.append((callback,state,due,period))
        return object()
    monkeypatch.setitem(sys.modules,'System',types.SimpleNamespace(AppDomain=types.SimpleNamespace(CurrentDomain=domain)))
    monkeypatch.setitem(sys.modules,'System.Threading',types.SimpleNamespace(Timer=timer,TimerCallback=lambda f:f))
    monkeypatch.setattr(j,'QueueLock',lambda key:nullcontext())
    j.install_sender()
    j.install_sender()
    assert len(timers)==1
    callback,state,due,period=timers[0]
    assert due==period==60000
    attempts=[]
    monkeypatch.setattr(j,'retry_pending',lambda:attempts.append(True))
    callback(None)
    callback(None)
    assert attempts==[True,True]


def test_shared_connection_is_reused_across_models_but_not_projects_or_roles(monkeypatch):
    class Store:
        data={}
        def read(self):return copy.deepcopy(self.data)
        def write(self,value):
            self.data=value
            return True
    config=Store()
    monkeypatch.setattr(j,'connection_store',lambda:config)
    monkeypatch.setattr(j,'crypt',lambda text,decrypt=False:'shared-token' if decrypt else 'encrypted')
    url='https://script.google.com/macros/s/group/exec'
    j.save_connection('P','VIS','model1',url,'token',shared=True)
    assert j.load_connection('P','VIS','model1')['token']=='shared-token'
    assert j.load_connection('P','VIS','model2')['token']=='shared-token'
    with pytest.raises(ValueError):j.load_connection('OTHER','VIS','model2')
    with pytest.raises(ValueError):j.load_connection('P','KR','model2')


def test_windows_identity_and_queued_actor_are_preserved(monkeypatch):
    monkeypatch.setenv('USERNAME','ivanov')
    monkeypatch.setenv('USERDOMAIN','BUREAU')
    assert j.windows_user()=='BUREAU\\ivanov'
    data=j.snapshot(registry(),'P','VIS','vis','Name',revit_user='Revit Ivanov',windows_user=j.windows_user())
    item=j.enqueue([],data)[0]
    data['revit_user']='Another user'
    assert c.loads(item['payload'])['revit_user']=='Revit Ivanov'
    assert c.loads(item['payload'])['windows_user']=='BUREAU\\ivanov'


def test_global_group_connection_works_for_all_projects_and_models(monkeypatch):
    class Store:
        data={}
        def read(self):return copy.deepcopy(self.data)
        def write(self,value):
            self.data=value
            return True
    config=Store()
    monkeypatch.setattr(j,'connection_store',lambda:config)
    monkeypatch.setattr(j,'crypt',lambda text,decrypt=False:'token' if decrypt else 'encrypted')
    j.save_connection('P','VIS','model','https://script.google.com/macros/s/g/exec','token',
                      shared=True,all_projects=True)
    assert j.load_connection('P','VIS','model')['token']=='token'
    assert j.load_connection('OTHER','VIS','another-model')['token']=='token'
    with pytest.raises(ValueError):j.load_connection('OTHER','KR','another-model')


def test_saved_discipline_is_returned_with_shared_credentials(monkeypatch):
    value={'url':'https://script.google.com/macros/s/g/exec','token_dpapi':'encrypted','discipline':u'ВК'}
    monkeypatch.setattr(j,'connection_value',lambda *a:value)
    monkeypatch.setattr(j,'crypt',lambda *a:'token')
    assert j.load_connection('P','VIS','model')['discipline']==u'ВК'


def test_department_is_discovered_from_token_without_user_role_or_discipline(monkeypatch):
    captured=[]
    def request(connection,action,payload,track=False):
        captured.append((action,payload,track))
        return dict(department=u'ОВиК',role='VIS',credential_scope='group',sheet_url='sheet')
    monkeypatch.setattr(j,'request',request)
    value=j.discover_connection('https://script.google.com/macros/s/d/exec','secret',track=True)
    assert captured==[('connect',{},True)]
    assert value['department']==value['discipline']==u'ОВиК'
    with pytest.raises(ValueError):
        j.discover_connection('https://script.google.com/macros/s/d/exec','secret',role='KR')


def test_discovery_rejects_unknown_department_and_legacy_scope_mismatch(monkeypatch):
    response=dict(department=u'ВК',role='VIS',credential_scope='project_group',project='P')
    monkeypatch.setattr(j,'request',lambda *a,**kw:dict(response))
    url='https://script.google.com/macros/s/d/exec'
    assert j.discover_connection(url,'token',role='VIS',project='P')['department']==u'ВК'
    with pytest.raises(ValueError):j.discover_connection(url,'token',role='VIS',project='OTHER')
    response.update(department='UNKNOWN')
    with pytest.raises(ValueError):j.discover_connection(url,'token')


@pytest.fixture
def local_queue(monkeypatch, tmp_path):
    import sys
    from contextlib import nullcontext
    from types import SimpleNamespace
    from lowlife.settings_core import JsonStore

    class Domain(dict):
        GetData = dict.get
        SetData = dict.__setitem__

    domain = Domain()
    monkeypatch.setitem(sys.modules, 'System',
                        SimpleNamespace(AppDomain=SimpleNamespace(CurrentDomain=domain)))
    monkeypatch.setattr(j, 'QueueLock', lambda key: nullcontext())
    store = JsonStore('pending.json', share=False, atomic=True)
    monkeypatch.setattr(store, 'path', lambda: str(tmp_path / 'pending.json'))
    monkeypatch.setattr(j, 'queue_store', lambda: store)
    return store, domain


def test_status_counts_only_the_exact_local_scope(local_queue, monkeypatch):
    store, _ = local_queue
    assert j.queue_status('Объект', 'VIS', 'model') == (0, 0)
    items = []
    for project, role, model, title in (
            ('Объект', 'VIS', 'model', 'v1'),
            ('Объект', 'VIS', 'model', 'v2'),
            ('Объект', 'KR', 'model', 'v3'),
            ('Объект', 'VIS', 'other', 'v4'),
            ('Другой объект', 'VIS', 'model', 'v5')):
        items = j.enqueue(items, j.snapshot(registry(), project, role, model, title))
    assert store.write({'items': items}, notify=False)
    before = open(store.path(), 'rb').read()

    def unexpected(*args, **kwargs):
        pytest.fail('A local status check cannot trigger delivery or mutate the queue')

    monkeypatch.setattr(j, 'retry_pending', unexpected)
    monkeypatch.setattr(j, 'request', unexpected)
    monkeypatch.setattr(store, 'write', unexpected)
    assert j.queue_status('Объект', 'VIS', 'model') == (2, 0)
    assert j.queue_status('Объект', 'AR', 'model') == (0, 0)
    assert open(store.path(), 'rb').read() == before


def test_queue_and_delivery_use_distinct_named_mutexes():
    queue = j.QueueLock(j._QUEUE_LOCK)
    delivery = j.QueueLock(j._SEND_LOCK)
    assert queue.cross_process and delivery.cross_process
    assert queue.key != delivery.key


@pytest.mark.parametrize('bad_queue', ['', '{', '{}', '[]', '{"items":null}', '{"items":[{}]}'])
def test_unreadable_queue_is_not_reported_as_empty(local_queue, bad_queue):
    store, _ = local_queue
    with open(store.path(), 'w', encoding='utf-8') as file:
        file.write(bad_queue)
    assert j.queue_status('P', 'VIS', 'model') == (None, 0)


def test_failed_enqueue_stays_visible_after_success_and_does_not_leak_scope(local_queue, monkeypatch):
    import sys
    from types import SimpleNamespace

    store, domain = local_queue
    settings = {'opening_project': u'Проект'}
    doc = object()
    window = SimpleNamespace(role='VIS', document=doc)
    monkeypatch.setitem(sys.modules, 'lowlife.opening_tasks_storage',
                        SimpleNamespace(model_id=lambda value: 'model'))
    monkeypatch.setattr(j, 'capture', lambda w, s: j.snapshot(registry(), s['opening_project'],
                                                            w.role, 'model', 'Test'))
    starts = []
    monkeypatch.setattr(j, 'retry_pending', lambda w: starts.append(w))
    write = store.write
    monkeypatch.setattr(store, 'write', lambda value, notify: False)
    with pytest.raises(ValueError):
        j.auto_publish(window, settings)
    assert not starts
    assert j.queue_status(u'Проект', 'VIS', 'model') == (0, 1)
    assert j.queue_status(u'Другой проект', 'VIS', 'model') == (0, 0)
    assert j.queue_status(u'Проект', 'KR', 'model') == (0, 0)
    assert j.queue_status(u'Проект', 'VIS', 'other') == (0, 0)
    monkeypatch.setattr(store, 'write', write)
    j.auto_publish(SimpleNamespace(role='VIS', document=doc), settings)
    assert len(starts) == 1
    assert j.queue_status(u'Проект', 'VIS', 'model') == (1, 1)
    domain.clear()  # a new Revit process loses the counter, not the persisted queue
    assert j.queue_status(u'Проект', 'VIS', 'model') == (1, 0)


def test_status_dialog_does_not_claim_delivery(monkeypatch):
    import sys
    from types import SimpleNamespace

    messages = []
    monkeypatch.setitem(sys.modules, 'pyrevit', SimpleNamespace(
        forms=SimpleNamespace(alert=lambda message, **kw: messages.append((message, kw)))))
    monkeypatch.setitem(sys.modules, 'lowlife.opening_tasks_storage',
                        SimpleNamespace(model_id=lambda doc: 'model'))
    monkeypatch.setattr(j, 'tr', lambda ru, en: ru)

    def status(project, role, model):
        assert (project, role, model) == ('P', 'KR', 'model')
        return 0, 2

    monkeypatch.setattr(j, 'queue_status', status)
    j.show_status(object(), 'KR', 'P')
    message, kw = messages[0]
    assert kw['title'] == u'Состояние отправки'
    assert u'Нет записей в локальной очереди' in message
    assert u'за сеанс Revit: 2' in message
    assert u'не подтверждает доставку' in message


@pytest.mark.parametrize('bad_entry', ['no_payload', 'bad_json', 'foreign_scope', 'no_id', 'duplicate_id'])
def test_queue_rejects_unsendable_entries_without_touching_file(local_queue, bad_entry):
    from contextlib import nullcontext
    from pathlib import Path

    store, _ = local_queue
    item = j.enqueue([], j.snapshot(registry(), 'P', 'VIS', 'vis', 'A'))[0]
    items = [item]
    if bad_entry == 'no_payload':
        del item['payload']
    elif bad_entry == 'bad_json':
        item['payload'] = '{broken'
    elif bad_entry == 'foreign_scope':
        item['scope']['model'] = 'another'
    elif bad_entry == 'no_id':
        del item['id']
    else:
        items.append(copy.deepcopy(item))
    assert store.write({'items': items}, notify=False)
    path = Path(store.path())
    initial = path.read_bytes()
    assert j.queue_status('P', 'VIS', 'vis') == (None, 0)
    with pytest.raises(ValueError):
        j.drain_pending(store, lambda item: pytest.fail('Must not send malformed data'), nullcontext)
    assert path.read_bytes() == initial


def test_publish_preserves_an_existing_broken_queue(local_queue, monkeypatch):
    import sys
    from pathlib import Path
    from types import SimpleNamespace

    store, _ = local_queue
    path = Path(store.path())
    invalid = b'{"items": [{"interrupted"'
    path.write_bytes(invalid)
    monkeypatch.setitem(sys.modules, 'lowlife.opening_tasks_storage',
                        SimpleNamespace(model_id=lambda value: 'vis'))
    monkeypatch.setattr(j, 'capture', lambda *args: pytest.fail('Must not capture over broken data'))
    monkeypatch.setattr(j, 'retry_pending', lambda *args: pytest.fail('Must not start sender'))
    with pytest.raises(ValueError):
        j.auto_publish(SimpleNamespace(role='VIS', document=object()), {'opening_project': 'P'})
    assert path.read_bytes() == invalid
    assert j.queue_status('P', 'VIS', 'vis') == (None, 1)


@pytest.mark.parametrize('failure_point', ['stage', 'replace'])
def test_failed_ack_keeps_previous_file_and_unsent_snapshot(local_queue, monkeypatch, failure_point):
    from contextlib import nullcontext
    from pathlib import Path
    from lowlife import settings_core

    store, _ = local_queue
    a, b = [j.enqueue([], j.snapshot(registry(), 'P', 'VIS', 'vis', name))[0] for name in ('A', 'B')]
    assert store.write({'items': [a, b]}, notify=False)
    path = Path(store.path())
    initial = path.read_bytes()
    calls = []

    def fail(source, data):
        staged = Path(source)
        assert staged.parent == path.parent and staged != path
        if failure_point == 'stage':
            staged.write_bytes(b'{"partially written":')
            return False
        assert staged.stat().st_size
        raise OSError('injected replace failure')

    monkeypatch.setattr(settings_core, '_write_file' if failure_point == 'stage' else '_replace_file', fail)

    def send(item):
        calls.append(item['id'])
        if item['id'] == b['id']:
            raise IOError('offline')

    with pytest.raises(IOError):
        j.drain_pending(store, send, nullcontext)
    assert calls == [a['id'], b['id']]
    assert path.read_bytes() == initial
    assert j.queue_status('P', 'VIS', 'vis') == (2, 0)
    assert list(path.parent.iterdir()) == [path]


def test_successful_ack_removes_only_delivered_snapshot(local_queue):
    from contextlib import nullcontext

    store, _ = local_queue
    a, b, added = [j.enqueue([], j.snapshot(registry(), 'P', 'VIS', 'vis', name))[0]
                   for name in ('A', 'B', 'C')]
    assert store.write({'items': [a, b]}, notify=False)

    def send(item):
        if item['id'] == a['id']:
            assert store.write({'items': [a, b, added]}, notify=False)
        else:
            raise IOError('offline')

    sent, blocked = j.drain_pending(store, send, nullcontext)
    assert sent == [a['id']] and blocked
    assert store.read()['items'] == [b, added]
    assert j.queue_status('P', 'VIS', 'vis') == (2, 0)


def test_atomic_file_replacement_uses_dotnet_on_windows_without_os_replace(monkeypatch):
    import sys
    from types import SimpleNamespace
    from lowlife import settings_core

    calls = []
    file_api = SimpleNamespace(Exists=lambda dst: dst == 'existing',
                               Replace=lambda *args: calls.append(('replace', args)),
                               Move=lambda *args: calls.append(('move', args)))
    monkeypatch.setitem(sys.modules, 'System.IO', SimpleNamespace(File=file_api))
    with monkeypatch.context() as patch:
        patch.delattr(settings_core.os, 'replace')
        patch.setattr(settings_core.os, 'name', 'nt')
        settings_core._replace_file('staged', 'existing')
        settings_core._replace_file('staged', 'missing')
    assert calls == [('replace', ('staged', 'existing', None)), ('move', ('staged', 'missing'))]
