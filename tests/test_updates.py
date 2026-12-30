"""Revit-free tests of the exact Git and idle decisions used on startup."""
import json
import sys
from types import SimpleNamespace as Obj
from unittest.mock import Mock

import pytest

from lowlife import updates as u


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    old = Obj(Sha='old', Tree={'config.json': None})
    new = Obj(Sha='new', Tree={'startup.py': True, 'LowLife.tab/bundle.yaml': True,
                               'lib/lowlife/__init__.py': True})
    head = Obj(CanonicalName='refs/heads/main', Tip=old)
    branches = Mock()
    branches.__getitem__ = Mock(side_effect=lambda key: Obj(Tip=new) if key == 'refs/remotes/origin/main' else None)
    compare = {tuple: lambda a, b: [Obj(Path='config.json')]}
    repo = Obj(Network=Obj(Remotes={'origin': Obj(Url=u.about.REPO_URL + '.git')}),
               Branches=branches, Head=head, Info=Obj(WorkingDirectory=str(tmp_path)),
               ObjectDatabase=Obj(FindMergeBase=lambda a, b: old),
               RetrieveStatus=Mock(return_value=Obj(IsDirty=False)),
               Diff=Obj(Compare=compare), Dispose=Mock(),
               Merge=Mock(side_effect=lambda target, *_: setattr(head, 'Tip', target)),
               Reset=Mock(side_effect=lambda mode, target: setattr(head, 'Tip', target)))
    lib = Obj(StatusOptions=Obj, TreeChanges=tuple, MergeOptions=Obj,
              FastForwardStrategy=Obj(FastForwardOnly='ff'), ResetMode=Obj(Hard='hard'),
              FetchOptions=Obj, Commands=Obj(Fetch=Mock()))
    monkeypatch.setattr(u.favorites, 'reload_pyrevit', Mock())
    monkeypatch.setattr(u.about, 'extension_root', lambda: str(tmp_path))
    (tmp_path / '.git').mkdir()
    monkeypatch.setitem(sys.modules, 'System', Obj(Array={str: list}, String=str))
    return repo, lib


def test_fetch_only_main_and_never_checkout_on_worker(checkout):
    repo, lib = checkout
    git = Obj(get_repo=lambda root: Obj(repo=repo), libgit=lib)
    assert u._fetch(git) == ('old', 'new')
    assert lib.Commands.Fetch.call_args[0][2] == ['refs/heads/main:refs/remotes/origin/main']
    repo.Merge.assert_not_called()
    repo.ObjectDatabase.FindMergeBase = lambda a, b: None
    assert u._fetch(git) == 'local'
    repo.Head.Tip = repo.Branches['refs/remotes/origin/main'].Tip
    assert u._fetch(git) == 'current'
    repo.Network.Remotes['origin'].Url += '.example.org'
    assert u._fetch(git) == 'local'
    assert lib.Commands.Fetch.call_count == 3


@pytest.mark.parametrize('reason', ['branch', 'dirty', 'ignored', 'remote', 'stale', 'missing'])
def test_preserve_local_checkout(checkout, reason, tmp_path):
    repo, lib = checkout
    if reason == 'branch':
        repo.Head.CanonicalName = 'refs/heads/dev'
    elif reason == 'dirty':
        repo.RetrieveStatus.return_value.IsDirty = True
    elif reason == 'ignored':
        (tmp_path / 'config.json').write_text('personal')
    elif reason == 'remote':
        repo.Network.Remotes['origin'].Url = 'https://example.org/LowLife'
    elif reason == 'stale':
        repo.Head.Tip.Sha = 'changed'
    else:
        repo.Branches['refs/remotes/origin/main'].Tip.Tree['startup.py'] = None
    assert u._install(repo, lib, ('old', 'new'), None) == 'local'
    repo.Merge.assert_not_called()
    repo.Reset.assert_not_called()


def test_fast_forward_backup_and_reload(checkout):
    repo, lib = checkout
    old = repo.Head.Tip
    assert u._install(repo, lib, ('old', 'new'), None) == 'updated'
    repo.Branches.Add.assert_called_once_with('lowlife-backup/old', old)
    assert repo.Merge.call_args[0][2].FastForwardStrategy == 'ff'
    assert repo.Head.Tip.Sha == 'new'
    u.favorites.reload_pyrevit.assert_called_once()


def test_install_keeps_interrupted_checkout_for_repair(checkout, tmp_path):
    repo, lib = checkout
    intent = tmp_path / '.git' / u._INSTALL_INTENT

    def interrupted(*args):
        assert intent.exists()
        raise KeyboardInterrupt

    repo.Merge.side_effect = interrupted
    with pytest.raises(KeyboardInterrupt):
        u._install(repo, lib, ('old', 'new'), None)
    assert intent.exists()
    repo.Merge.reset_mock()
    assert u._install(repo, lib, ('old', 'new'), None) == 'repair'
    repo.Merge.assert_not_called()
    repo.Reset.assert_not_called()


def test_failed_intent_write_prevents_install(checkout, monkeypatch):
    repo, lib = checkout
    monkeypatch.setattr(u.settings_core, '_write_file_atomically', lambda *args: False)
    assert u._install(repo, lib, ('old', 'new'), None) == 'failed'
    repo.Merge.assert_not_called()


def test_locked_file_stops_before_first_write(checkout, tmp_path, monkeypatch):
    repo, lib = checkout
    repo.Head.Tip.Tree['config.json'] = True
    (tmp_path / 'config.json').write_bytes(b'old')
    file_api = Obj(File=Obj(Open=Mock(side_effect=IOError('locked'))),
                   FileMode=Obj(Open='open'), FileAccess=Obj(Read='read'),
                   FileShare=Obj(**{'None': 0}), IOException=IOError)
    monkeypatch.setitem(sys.modules, 'System.IO', file_api)
    assert u._install(repo, lib, ('old', 'new'), None) == 'locked'
    assert not (tmp_path / '.git' / u._INSTALL_INTENT).exists()
    repo.Merge.assert_not_called()
    repo.Branches.Add.assert_not_called()


@pytest.fixture
def partial(checkout, tmp_path, monkeypatch):
    repo, lib = checkout
    lib.FileStatus = Obj(ModifiedInWorkdir='workdir', Ignored='ignored')
    lib.ObjectType = Obj(Commit='commit')
    repo.Info.CurrentOperation = 'None'
    old = repo.Head.Tip
    new = repo.Branches['refs/remotes/origin/main'].Tip
    mid = Obj(Sha='mid', Tree=dict(new.Tree, **{'config.json': None}))
    repo.Lookup = lambda sha, kind: mid if sha == 'mid' else None
    repo.ObjectDatabase.FindMergeBase = lambda a, b: a
    repo.Branches.__getitem__.side_effect = {
        'refs/remotes/origin/main': Obj(Tip=new), 'lowlife-backup/old': Obj(Tip=old)
    }.get
    intent = tmp_path / '.git' / u._INSTALL_INTENT
    intent.write_text(json.dumps({'before': 'old', 'after': 'mid'}))
    old.Tree['script.py'] = True
    # Git blob ID of b'hello\n'.
    mid.Tree['script.py'] = Obj(Target=Obj(Sha='ce013625030ba8dba906f756967f9e9ca394464a'))
    (tmp_path / 'script.py').write_bytes(b'hello\n')
    change = Obj(FilePath='script.py', State='workdir')
    dirty = [Obj(FilePath='LowLife.tab/MyPanel1.panel/', State='ignored'), change]
    repo.RetrieveStatus.side_effect = lambda _: dirty if repo.Head.Tip is old else Obj(IsDirty=False)
    monkeypatch.setitem(sys.modules, 'System.IO', Obj(IOException=IOError))
    monkeypatch.setattr(u, '_checkout_lock', lambda root: Mock())
    return repo, lib, intent, change


def test_manual_check_finishes_verified_partial_then_latest_main(partial):
    repo, lib, intent, _ = partial
    git = Obj(get_repo=lambda root: Obj(repo=repo), libgit=lib)
    assert u._fetch(git) == 'repair'
    revisions = u._fetch(git, manual=True)
    assert revisions == ('old', 'new')
    assert repo.Head.Tip.Sha == 'old'
    assert u._install(repo, lib, revisions, None, manual=True) == 'updated'
    assert [call.args[0].Sha for call in repo.Merge.call_args_list] == ['mid', 'new']
    assert repo.Head.Tip.Sha == 'new'
    assert not intent.exists()
    repo.Reset.assert_not_called()
    u.favorites.reload_pyrevit.assert_called_once()


def test_second_step_collision_leaves_original_marker_and_head(partial, tmp_path):
    repo, lib, intent, _ = partial
    (tmp_path / 'config.json').write_bytes(b'personal')
    repo.Diff.Compare[tuple] = lambda a, b: [Obj(Path='config.json')] if b is repo.Branches[
        'refs/remotes/origin/main'].Tip.Tree else []
    assert u._install(repo, lib, ('old', 'new'), None, manual=True) == 'local'
    assert repo.Head.Tip.Sha == 'old'
    assert json.loads(intent.read_text()) == {'before': 'old', 'after': 'mid'}


@pytest.mark.parametrize('reason', ['edited', 'staged', 'other', 'backup', 'history',
                                    'operation', 'bad_json', 'wrong_head'])
def test_manual_recovery_protects_unknown_state(partial, tmp_path, reason):
    repo, lib, intent, change = partial
    if reason == 'edited':
        (tmp_path / 'script.py').write_bytes(b'mine\n')
    elif reason == 'staged':
        change.State = 'index'
    elif reason == 'other':
        change.FilePath = 'config.json'
    elif reason == 'backup':
        repo.Branches.__getitem__.side_effect = {
            'refs/remotes/origin/main': repo.Branches['refs/remotes/origin/main']}.get
    elif reason == 'history':
        repo.ObjectDatabase.FindMergeBase = lambda a, b: None
    elif reason == 'operation':
        repo.Info.CurrentOperation = 'Merge'
    elif reason == 'bad_json':
        intent.write_text('{')
    else:
        intent.write_text(json.dumps({'before': 'other', 'after': 'mid'}))
    assert u._install(repo, lib, ('old', 'new'), None, manual=True) == 'repair'
    assert intent.exists()
    repo.Merge.assert_not_called()
    repo.Reset.assert_not_called()


@pytest.mark.parametrize('edited', [False, True])
def test_reload_error(checkout, edited):
    repo, lib = checkout
    repo.RetrieveStatus.side_effect = [Obj(IsDirty=False), Obj(IsDirty=edited)]
    u.favorites.reload_pyrevit.side_effect = [RuntimeError(), None]
    result = u._install(repo, lib, ('old', 'new'), None)
    if edited:
        assert result == 'repair'
        repo.Reset.assert_not_called()
    else:
        assert result == 'rollback'
        assert repo.Head.Tip.Sha == 'old'
        assert u.favorites.reload_pyrevit.call_count == 2


class Idle:
    def __iadd__(self, func):
        self.callback = func
        return self

    def __isub__(self, func):
        assert self.callback is func
        self.callback = None
        return self


def test_start_once_and_explicit_check_offline(monkeypatch, tmp_path):
    state = {}
    domain = Obj(GetData=state.get, SetData=state.__setitem__)
    app = Obj(Idling=Idle())
    forms = Obj(toast=Mock())
    monkeypatch.setitem(sys.modules, 'System', Obj(AppDomain=Obj(CurrentDomain=domain)))
    monkeypatch.setitem(sys.modules, 'pyrevit', Obj(forms=forms, script=Mock()))
    monkeypatch.setitem(sys.modules, 'pyrevit.coreutils', Obj(git=Mock()))
    monkeypatch.setitem(sys.modules, 'pnotes.core', Obj(run_detached=lambda key, fn: fn()))
    monkeypatch.setattr(u.settings_core, 'settings_folder', lambda: str(tmp_path))
    monkeypatch.setattr(u, '_fetch', Mock(side_effect=IOError()))
    monkeypatch.setattr(u, '_apply', Mock())
    assert u.start(app)
    assert not u.start(app, manual=True)
    app.Idling.callback(None, None)
    assert not u.start(app)
    assert u.LAST.read()['result'] == 'failed'
    forms.toast.assert_not_called()
    state.clear()
    u.OPTIONS.write({'enabled': False})
    assert not u.start(app)
    assert u.start(app, manual=True)
    app.Idling.callback(None, None)
    assert u._fetch.call_count == 2
    forms.toast.assert_called_once()
    u._apply.assert_not_called()
    # Turning the option off after fetch but before idle also stops installation.
    state.clear()
    u.OPTIONS.write({'enabled': True, 'notify': False})
    u._fetch.side_effect = None
    u._fetch.return_value = ('old', 'new')
    assert u.start(app)
    u.OPTIONS.update({'enabled': False})
    app.Idling.callback(None, None)
    u._apply.assert_not_called()
    assert u.LAST.read()['result'] == 'disabled'

    state.clear()
    u.OPTIONS.update({'enabled': True})
    u._apply.return_value = 'updated'
    assert u.start(app)
    app.Idling.callback(None, None)
    u._apply.assert_called_once()
    assert u.LAST.read()['result'] == 'updated'
    forms.toast.assert_called_once()  # only the earlier manual request
