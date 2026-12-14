# -*- coding: utf-8 -*-
"""Fetch in a worker. Only the Revit Idling callback may change the checkout."""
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


def _fetch(git):
    """Only download Git objects and the official remote ref. Never pull on error."""
    from System import Array, String
    root = about.extension_root()
    if not os.path.isdir(os.path.join(root, '.git')):
        return 'unsupported'
    repo = git.get_repo(root).repo
    try:
        if not _official(repo):
            return 'local'
        if os.path.exists(os.path.join(root, '.git', _INSTALL_INTENT)):
            from System.IO import IOException
            try:
                lock = _checkout_lock(root)
            except IOException:
                return 'busy'
            try:
                if os.path.exists(os.path.join(root, '.git', _INSTALL_INTENT)):
                    return 'repair'
            finally:
                lock.Dispose()
        before = repo.Head.Tip.Sha
        spec = 'refs/heads/main:refs/remotes/origin/main'
        git.libgit.Commands.Fetch(repo, 'origin', Array[String]([spec]),
                                  git.libgit.FetchOptions(), 'LowLife')
        target = repo.Branches['refs/remotes/origin/main'].Tip
        if before == target.Sha:
            return 'current'
        base = repo.ObjectDatabase.FindMergeBase(repo.Head.Tip, target)
        if not base or base.Sha != before:
            return 'local'
        return before, target.Sha
    finally:
        repo.Dispose()


def _install(repo, lib, revisions, signature):
    """Revalidate both ends after the worker hands control back to Revit."""
    before, after = revisions
    intent = os.path.join(repo.Info.WorkingDirectory, '.git', _INSTALL_INTENT)
    if os.path.exists(intent):
        return 'repair'
    if not _official(repo):
        return 'local'
    old = repo.Head.Tip
    target = repo.Branches['refs/remotes/origin/main'].Tip
    if (old.Sha, target.Sha) != (before, after):
        return 'local'
    if repo.RetrieveStatus(lib.StatusOptions()).IsDirty:
        return 'local'
    # Ignored files are absent from Git status. Never replace a local file
    # (including a generated personal panel) with a newly tracked path.
    for change in repo.Diff.Compare[lib.TreeChanges](old.Tree, target.Tree):
        if not old.Tree[change.Path] and os.path.exists(
                os.path.join(repo.Info.WorkingDirectory, change.Path)):
            return 'local'
    for path in ('startup.py', 'LowLife.tab/bundle.yaml', 'lib/lowlife/__init__.py'):
        if not target.Tree[path]:
            return 'local'

    options = lib.MergeOptions()
    options.FastForwardStrategy = lib.FastForwardStrategy.FastForwardOnly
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


def _apply(git, revisions):
    from System import DateTimeOffset
    root = about.extension_root()
    lock = _checkout_lock(root)
    try:
        repo = git.get_repo(root).repo
        try:
            signature = git.libgit.Signature('LowLife', 'updates@localhost', DateTimeOffset.Now)
            return _install(repo, git.libgit, revisions, signature)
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
            result.append(_fetch(git))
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
        if outcome == 'busy':
            return
        prefs = {}
        try:
            prefs = OPTIONS.read(strict=True)
            if isinstance(outcome, tuple):
                if manual or prefs.get('enabled', True):
                    outcome = _apply(git, outcome)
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
