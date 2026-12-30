# -*- coding: utf-8 -*-
"""Fetch in a worker. Only the Revit Idling callback may change the checkout."""
import hashlib
import os
from datetime import datetime

from lowlife import about, favorites, settings_core
from lowlife.i18n import N_, tr

OPTIONS = settings_core.JsonStore('LowLifeUpdates_settings.json', share=False)
LAST = settings_core.JsonStore('LowLifeUpdateStatus.json', share=False)
_STARTED = 'LowLife.updates.started'
_PENDING = 'LowLife.updates.pending'
_FETCHING = 'LowLife.updates.fetching'
_INSTALL_INTENT = 'lowlife-update-pending.json'
_MESSAGES = {
    'current': N_(u'Установлена последняя версия'),
    'updated': N_(u'LowLife обновлён'),
    'busy': N_(u'LowLife обновляется в другом процессе Revit. Повторите проверку позже.'),
    'locked': N_(u'Файлы LowLife заняты. Закройте другие сеансы Revit и повторите проверку.'),
    'local': N_(u'Обновление пропущено. Проверьте ветку main и локальные изменения.'),
    'unsupported': N_(u'Для обновлений установите LowLife из официального репозитория через pyRevit.'),
    'failed': N_(u'Не удалось проверить обновления. Проверьте подключение и журнал pyRevit.'),
    'rollback': N_(u'Обновление отменено. Восстановлена предыдущая версия.'),
    'repair': N_(u'Проверьте установку LowLife. Резервная версия сохранена в Git.'),
    'disabled': N_(u'Автообновление отключено'),
}


def status():
    data = LAST.read()
    label = _MESSAGES.get(data.get('result'))
    if not label:
        return tr(u'Обновления ещё не проверялись')
    return u'{} · {}'.format(data.get('checked', ''), tr(label))


def _official(repo):
    origin = repo.Network.Remotes['origin']
    if not origin or repo.Head.CanonicalName != 'refs/heads/main':
        return False
    url = origin.Url.rstrip('/').lower()
    return url in (about.REPO_URL.lower(), about.REPO_URL.lower() + '.git')


def _fetch(git, manual=False):
    """Only download Git objects and the official remote ref. Never pull on error."""
    from System import Array, String
    root = about.extension_root()
    if not os.path.isdir(os.path.join(root, '.git')):
        return 'unsupported'
    repo = git.get_repo(root).repo
    try:
        if not _official(repo):
            return 'local'
        intent = os.path.join(root, '.git', _INSTALL_INTENT)
        if os.path.exists(intent):
            from System.IO import IOException
            try:
                lock = _checkout_lock(root)
            except IOException:
                return 'busy'
            try:
                if not manual and os.path.exists(intent):
                    return 'repair'
            finally:
                lock.Dispose()
        before = repo.Head.Tip.Sha
        spec = 'refs/heads/main:refs/remotes/origin/main'
        git.libgit.Commands.Fetch(repo, 'origin', Array[String]([spec]),
                                  git.libgit.FetchOptions(), 'LowLife')
        target = repo.Branches['refs/remotes/origin/main'].Tip
        if before == target.Sha:
            return 'repair' if os.path.exists(intent) else 'current'
        base = repo.ObjectDatabase.FindMergeBase(repo.Head.Tip, target)
        if not base or base.Sha != before:
            return 'local'
        return before, target.Sha
    finally:
        repo.Dispose()


def _pending_target(repo, lib, old, target, intent, status):
    """Only resume an interrupted fast-forward with byte-identical Git blobs."""
    data = settings_core._read_file(intent)
    backup = repo.Branches['lowlife-backup/' + old.Sha]
    if (data.get('before') != old.Sha or not data.get('after')
            or not backup or backup.Tip.Sha != old.Sha
            or str(repo.Info.CurrentOperation) != 'None'):
        return None
    pending = repo.Lookup(data['after'], lib.ObjectType.Commit)
    if not pending or pending.Sha != data['after'] or pending.Sha == old.Sha:
        return None
    for parent, child in ((old, pending), (pending, target)):
        base = repo.ObjectDatabase.FindMergeBase(parent, child)
        if not base or base.Sha != parent.Sha:
            return None
    for change in status:
        if change.State == lib.FileStatus.Ignored:
            continue  # personal panels, caches; collisions checked by _check_paths
        if change.State != lib.FileStatus.ModifiedInWorkdir:
            return None
        entry = pending.Tree[change.FilePath]
        if not entry or not old.Tree[change.FilePath]:
            return None
        with open(os.path.join(repo.Info.WorkingDirectory, change.FilePath), 'rb') as stream:
            content = stream.read()
        # Compare the raw file (including line endings) to the Git blob ID.
        header = ('blob %d\0' % len(content)).encode('ascii')
        if hashlib.sha1(header + content).hexdigest() != entry.Target.Sha:
            return None
    return pending


def _check_paths(repo, lib, old, target):
    # Ignored files are absent from Git status. Never replace a local file
    # (including a generated personal panel) with a newly tracked path.
    for change in repo.Diff.Compare[lib.TreeChanges](old.Tree, target.Tree):
        path = os.path.join(repo.Info.WorkingDirectory, change.Path)
        if not os.path.exists(path):
            continue
        if not old.Tree[change.Path]:
            return 'local'
        # pyRevit can still have a ribbon image open during the first Idling.
        # Check all changed files before libgit2 writes even the first one.
        from System.IO import File, FileMode, FileAccess, FileShare, IOException
        try:
            File.Open(path, FileMode.Open, FileAccess.Read, getattr(FileShare, 'None')).Dispose()
        except IOException:
            return 'locked'
    for path in ('startup.py', 'LowLife.tab/bundle.yaml', 'lib/lowlife/__init__.py'):
        if not target.Tree[path]:
            return 'local'


def _install(repo, lib, revisions, signature, manual=False):
    """Revalidate both ends after the worker hands control back to Revit."""
    before, after = revisions
    intent = os.path.join(repo.Info.WorkingDirectory, '.git', _INSTALL_INTENT)
    if not _official(repo):
        return 'local'
    old = repo.Head.Tip
    target = repo.Branches['refs/remotes/origin/main'].Tip
    if (old.Sha, target.Sha) != (before, after):
        return 'local'
    status = repo.RetrieveStatus(lib.StatusOptions())
    pending = None
    if os.path.exists(intent):
        if not manual:
            return 'repair'
        pending = _pending_target(repo, lib, old, target, intent, status)
        if not pending:
            return 'repair'
    elif status.IsDirty:
        return 'local'

    options = lib.MergeOptions()
    options.FastForwardStrategy = lib.FastForwardStrategy.FastForwardOnly
    if pending and pending.Sha != after:
        # main moved on. Finish the recorded step before touching newer files.
        issue = (_check_paths(repo, lib, old, pending)
                 or _check_paths(repo, lib, pending, target))
        if issue:
            return issue
        try:
            repo.Merge(pending, signature, options)
        except Exception:
            return 'repair'
        old = repo.Head.Tip
        if old.Sha != pending.Sha or repo.RetrieveStatus(lib.StatusOptions()).IsDirty:
            return 'repair'
        try:
            os.remove(intent)
        except OSError:
            return 'repair'
        before = old.Sha
        revisions = (before, after)
    issue = _check_paths(repo, lib, old, target)
    if issue:
        return issue
    backup = 'lowlife-backup/' + old.Sha
    existing = repo.Branches[backup]
    if existing is None:
        repo.Branches.Add(backup, old)
    elif existing.Tip.Sha != before:
        return 'local'
    if not settings_core._write_file_atomically(intent, {'before': before, 'after': after}):
        return 'failed'
    try:
        repo.Merge(target, signature, options)
        if repo.Head.Tip.Sha != after:
            raise RuntimeError('Unexpected HEAD')
        favorites.reload_pyrevit()
        outcome = 'updated'
    except Exception:
        # Never discard edits made while pyRevit was loading.
        if (not _official(repo) or repo.Head.Tip.Sha not in revisions
                or repo.RetrieveStatus(lib.StatusOptions()).IsDirty):
            return 'repair'
        if repo.Head.Tip.Sha == after:
            try:
                repo.Reset(lib.ResetMode.Hard, old)
                favorites.reload_pyrevit()
            except Exception:
                return 'repair'
        outcome = 'rollback'
    try:
        os.remove(intent)
    except OSError:
        return 'repair'
    return outcome


def _checkout_lock(root):
    from System.IO import File, FileMode, FileAccess, FileShare
    # Separate Revit processes can share the same extension directory.
    return File.Open(os.path.join(root, '.git', 'lowlife-update.lock'),
                     FileMode.OpenOrCreate, FileAccess.ReadWrite, getattr(FileShare, 'None'))


def _apply(git, revisions, manual=False):
    from System import DateTimeOffset
    root = about.extension_root()
    lock = _checkout_lock(root)
    try:
        repo = git.get_repo(root).repo
        try:
            signature = git.libgit.Signature('LowLife', 'updates@localhost', DateTimeOffset.Now)
            return _install(repo, git.libgit, revisions, signature, manual=manual)
        finally:
            repo.Dispose()
    finally:
        lock.Dispose()


def start(app, manual=False):
    """Schedule once per process, including when pyRevit reloads itself."""
    from System import AppDomain
    domain = AppDomain.CurrentDomain
    if domain.GetData(_PENDING) or (not manual and domain.GetData(_STARTED)):
        return False
    if not manual:
        domain.SetData(_STARTED, True)
        if not OPTIONS.read(strict=True).get('enabled', True):
            return False

    from pyrevit.coreutils import git
    from pyrevit import forms, script
    from pnotes.core import run_detached
    logger = script.get_logger()
    result = []

    def worker():
        try:
            result.append(_fetch(git, manual=manual))
        except Exception:
            logger.debug('LowLife fetch failed', exc_info=True)
        return 0, 0

    def on_idle(sender, args):
        if domain.GetData(_FETCHING):
            return
        app.Idling -= on_idle
        try:
            finish()
        finally:
            domain.SetData(_PENDING, None)

    def finish():
        outcome = result[0] if result else 'failed'
        if outcome == 'busy' and not manual:
            return
        prefs = {}
        try:
            prefs = OPTIONS.read(strict=True)
            if isinstance(outcome, tuple):
                if manual or prefs.get('enabled', True):
                    outcome = _apply(git, outcome, manual=manual)
                else:
                    outcome = 'disabled'
        except Exception:
            logger.debug('LowLife installation failed', exc_info=True)
            outcome = 'failed'
        LAST.write({'checked': datetime.now().strftime('%Y-%m-%d %H:%M'),
                    'result': outcome}, notify=False)
        if manual or outcome == 'repair' or (outcome == 'updated' and prefs.get('notify', True)):
            try:
                forms.toast(tr(_MESSAGES[outcome]), title='LowLife')
            except Exception:
                pass

    domain.SetData(_PENDING, True)
    try:
        run_detached(_FETCHING, worker)
        app.Idling += on_idle
    except Exception:
        domain.SetData(_PENDING, None)
        raise
    return True
