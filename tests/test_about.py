# -*- coding: utf-8 -*-
"""Тесты для lowlife.about — версия расширения из файлов .git."""

import io
import os
import sys
from types import ModuleType

from lowlife import about

SHA = u"1b96ac0a1b2c3d4e5f60718293a4b5c6d7e8f901"


def _write(root, rel, text):
    path = os.path.join(root, ".git", *rel.split("/"))
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_main_status_git_refs():
    header = u"001e# service=git-upload-pack\n0000"
    other = u"f" * 40
    refs = header + u"003f" + other + u" refs/heads/main-2\n"
    main = u"003d" + SHA + u" refs/heads/main\n"
    assert u"актуальна" in about.main_status(("main", SHA), refs + main + u"0000")
    assert u"отличается от main @ 1b96ac0" in about.main_status(
        ("main", other), header + main + u"0000")
    for data in (refs + u"0000", main, header + main[:-2], header + main.replace(SHA, other + "0")):
        assert u"Не удалось" in about.main_status(("main", SHA), data)


def test_main_status():
    response = {"object": {"type": "commit", "sha": SHA}}
    assert u"актуальна" in about.main_status((None, SHA), response)
    assert u"отличается от main @ 1b96ac0" in about.main_status(
        ("main", SHA[:-1] + "2"), response)
    assert u"неизвестен" in about.main_status(None, response)
    for data in (None, {}, {"object": {"type": "commit", "sha": "short"}}):
        assert u"Не удалось" in about.main_status(("main", SHA), data)


def test_no_git_dir(tmpdir):
    assert about.git_revision(str(tmpdir)) is None
    assert about.version_text(str(tmpdir)) == u"неизвестна"
    assert about.change_date_text(str(tmpdir)) == u"неизвестна"


def test_change_date_uses_local_commit_time_and_closes_repo(tmpdir, monkeypatch):
    root = str(tmpdir)
    _write(root, "HEAD", SHA)
    package = ModuleType("pyrevit")
    utils = ModuleType("pyrevit.coreutils")
    package.coreutils = utils
    monkeypatch.setitem(sys.modules, "pyrevit", package)
    monkeypatch.setitem(sys.modules, "pyrevit.coreutils", utils)
    repo = ModuleType("repo")
    closed = []
    utils.git = utils
    utils.get_repo = lambda path: utils
    utils.repo = repo
    repo.Dispose = lambda: closed.append(True)
    repo.Head = repo.Tip = repo.Committer = repo.When = repo.LocalDateTime = repo
    repo.ToString = lambda fmt: {u"dd.MM.yyyy HH':'mm": u"16.12.2026 21:36"}[fmt]
    assert about.change_date_text(root) == u"16.12.2026 21:36"
    repo.Tip = None
    assert about.change_date_text(root) == u"неизвестна"
    assert closed == [True, True]


def test_loose_branch_ref(tmpdir):
    _write(str(tmpdir), "HEAD", u"ref: refs/heads/main\n")
    _write(str(tmpdir), "refs/heads/main", SHA + u"\n")
    assert about.git_revision(str(tmpdir)) == (u"main", SHA)
    assert about.version_text(str(tmpdir)) == u"main @ 1b96ac0"


def test_packed_ref(tmpdir):
    _write(str(tmpdir), "HEAD", u"ref: refs/heads/main\n")
    _write(str(tmpdir), "packed-refs",
           u"# pack-refs with: peeled fully-peeled sorted\n" + SHA + u" refs/heads/main\n")
    assert about.git_revision(str(tmpdir)) == (u"main", SHA)


def test_detached_head(tmpdir):
    _write(str(tmpdir), "HEAD", SHA + u"\n")
    assert about.version_text(str(tmpdir)) == u"1b96ac0"


def test_missing_ref(tmpdir):
    _write(str(tmpdir), "HEAD", u"ref: refs/heads/gone\n")
    assert about.git_revision(str(tmpdir)) is None


def test_extension_root_is_repo_root():
    root = about.extension_root()
    assert os.path.isdir(os.path.join(root, "LowLife.tab"))


def test_wordmark_letters_spell_lowlife():
    assert about.wordmark_plain_text() == u"LowLiFe"


def test_wordmark_transforms_match_artwork():
    ops = dict((i, op) for i, (_, op, _) in enumerate(about.WORDMARK_LETTERS))
    assert ops[0] == "mirror_x"          # ⅃
    assert ops[3] == "mirror_x_rot180"   # Γ — та же ⅃, повёрнутая на 180°, как в логотипе
    assert ops[5] == 135                 # повёрнутая F
    for i in (1, 2, 4, 6):
        assert ops[i] is None


def test_only_life_l_is_accent():
    accents = [ch for ch, _, accent in about.WORDMARK_LETTERS if accent]
    assert accents == [u"L"]
    assert about.WORDMARK_LETTERS[3][2] is True


def test_revit_version_text():
    assert about.revit_version_text(u"2024") == u"2024 (основная рабочая версия)"
    assert about.revit_version_text(2026) == u"2026 (поддерживается)"
    assert about.revit_version_text(u"2022") == u"2022 (должно работать, отдельно не проверялось)"
    assert about.revit_version_text(u"2021") == u"2021 (не поддерживается)"
    assert about.revit_version_text(u"2027") == u"2027 (не проверялось)"
    assert about.revit_version_text(None) == u"неизвестна"


def test_revit_support_summary():
    text = about.revit_support_summary()
    assert u"2024 — основная рабочая версия" in text
    assert u"2025–2026 — поддерживается" in text


def test_about_fits_content_without_a_fixed_scroll_region():
    from xml.etree import ElementTree
    path = os.path.join(about.extension_root(), 'LowLife.tab', '_Themes.panel',
                        'Actions.stack', 'About.pushbutton', 'about.xaml')
    root = ElementTree.parse(path).getroot()
    assert root.get('SizeToContent') == 'Height'
    assert not any(node.tag.endswith('}ScrollViewer') or node.get('MaxHeight')
                   for node in root.iter())
    names = {node.get('{http://schemas.microsoft.com/winfx/2006/xaml}Name')
             for node in root.iter()}
    assert {'main_tb', 'update_status', 'check_btn', 'usage_cb', 'close_btn'} <= names
