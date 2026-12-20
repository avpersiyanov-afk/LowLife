# -*- coding: utf-8 -*-
"""Данные для окна «О программе» (кнопка _Themes.panel/About — панель LowLife).

Версия расширения — коммит git, из которого pyRevit его поставил: pyRevit
ставит расширение по ссылке GitHub клонированием, так что в корне лежит
`.git`. Читаем HEAD напрямую из файлов (без git и без Revit API): ветка →
`refs/heads/<ветка>` или `packed-refs`; detached HEAD — хеш прямо в HEAD.
"""

try:
    basestring
except NameError:
    basestring = str

import io
from lowlife.i18n import N_, source_text, tr
import os
import re

REPO_URL = u"https://github.com/avpersiyanov-afk/LowLife"
MAIN_REF_URL = REPO_URL + u".git/info/refs?service=git-upload-pack"
TAGLINE = N_(u"Проектировать слаботочку теперь не так больно")
DISCIPLINES = N_(u"СКС · СКУД · СОТ · СОУЭ · СПС · СПА · КНК")
PARAMS_URL = REPO_URL + u"/blob/main/docs/parameters.md"
# Лицензия — файл LICENSE в корне репозитория; меняя её, поправьте и раздел
# «Лицензия» в README.md.
LICENSE_TEXT = N_(u"MIT — предоставляется «как есть», без гарантий")
LICENSE_URL = REPO_URL + u"/blob/main/LICENSE"
COPYRIGHT = source_text(u"© 2026 Андрей Персиянов")

# Поддерживаемые версии Revit — то же, что таблица в README.md
# («Поддерживаемые версии Revit»); меняя одно, поправьте и другое.
# (первая версия, последняя версия включительно, статус)
REVIT_SUPPORT = [
    (2024, 2024, N_(u"основная рабочая версия")),
    (2025, 2026, N_(u"поддерживается")),
    (2022, 2023, N_(u"должно работать, отдельно не проверялось")),
]
UNSUPPORTED_STATUS = N_(u"не поддерживается")
UNKNOWN_STATUS = N_(u"не проверялось")


def revit_support_summary():
    """Однострочный список поддерживаемых версий для окна."""
    parts = []
    for first, last, status in REVIT_SUPPORT:
        years = u"{}".format(first) if first == last else u"{}\u2013{}".format(first, last)
        parts.append(u"{} \u2014 {}".format(years, tr(status)))
    return u"; ".join(parts)


def revit_version_text(version):
    """«2024 (основная рабочая версия)» для номера версии Revit.

    version — строка или число (`Application.VersionNumber`), None/мусор →
    «неизвестна». Версии новее последней из таблицы — «не проверялось»,
    старее первой — «не поддерживается»."""
    try:
        year = int(u"{}".format(version).strip()[:4])
    except (TypeError, ValueError):
        return tr(u"неизвестна")
    for first, last, status in REVIT_SUPPORT:
        if first <= year <= last:
            return u"{} ({})".format(year, tr(status))
    oldest = min(first for first, _, _ in REVIT_SUPPORT)
    status = UNSUPPORTED_STATUS if year < oldest else UNKNOWN_STATUS
    return u"{} ({})".format(year, tr(status))


def extension_root():
    """Корень расширения: lib/lowlife/about.py → два уровня вверх от lib."""
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _read(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return f.read().strip()


def git_revision(root=None):
    """(ветка, полный хеш) текущего коммита или None, если .git нет/не читается.

    Ветка — None при detached HEAD."""
    git_dir = os.path.join(root or extension_root(), ".git")
    try:
        head = _read(os.path.join(git_dir, "HEAD"))
    except (IOError, OSError):
        return None
    if not head.startswith(u"ref:"):
        return (None, head) if head else None
    ref = head[len(u"ref:"):].strip()
    branch = ref[len(u"refs/heads/"):] if ref.startswith(u"refs/heads/") else ref
    try:
        return branch, _read(os.path.join(git_dir, *ref.split(u"/")))
    except (IOError, OSError):
        pass
    try:
        packed = _read(os.path.join(git_dir, "packed-refs"))
    except (IOError, OSError):
        return None
    for line in packed.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1] == ref:
            return branch, parts[0]
    return None


def main_status(revision, response):
    """Compare full commit IDs. A different HEAD may also be ahead of main."""
    obj = response.get("object") if isinstance(response, dict) else None
    sha = obj.get("sha") if isinstance(obj, dict) and obj.get("type") == "commit" else None
    # Git smart HTTP v0. The main pkt-line is 61 bytes (003d) including
    # its length prefix and LF. Ignore HEAD, tags and similarly named refs.
    header = u"001e# service=git-upload-pack\n0000"
    if (isinstance(response, basestring) and response.startswith(header)
            and response.endswith(u"0000")):
        match = re.search(r"(?m)^003d([0-9a-fA-F]{40}) refs/heads/main\n", response[len(header):])
        if match:
            sha = match.group(1)
    if not revision or not re.match(r"^[0-9a-fA-F]{40}\Z", u"{}".format(revision[1])):
        return tr(u"Локальный коммит неизвестен")
    if not re.match(r"^[0-9a-fA-F]{40}\Z", u"{}".format(sha)):
        return tr(u"Не удалось проверить main на GitHub")
    if revision[1].lower() == sha.lower():
        return tr(u"Версия актуальна · совпадает с main")
    return tr(u"Версия отличается от main @ {}").format(sha[:7])


def version_text(root=None, revision=None):
    """Строка версии для окна: «main @ 1a2b3c4» или «неизвестна»."""
    rev = revision or git_revision(root)
    if not rev:
        return tr(u"неизвестна")
    branch, sha = rev
    short = sha[:7]
    return u"{} @ {}".format(branch, short) if branch else short


def change_date_text(root=None):
    """Местное время коммита установленной версии, без запроса к GitHub."""
    root = root or extension_root()
    if os.path.isdir(os.path.join(root, ".git")):
        try:
            from pyrevit.coreutils import git
            repo = git.get_repo(root).repo
            try:
                date = repo.Head.Tip.Committer.When.LocalDateTime
                return date.ToString("dd.MM.yyyy HH':'mm")
            finally:
                repo.Dispose()
        except Exception:
            pass
    return tr(u"неизвестна")


# Название в окне «О программе» набирается шрифтом (lowlife.wordmark_wpf),
# а не картинкой. Буквы — как в авторской графике docs/brand/ и в логотипе:
# отражённая L (⅃, белая), o, w, она же, повёрнутая на 180° (Γ, оранжевая —
# как в монограмме), i, заглавная F, повёрнутая на 135° по часовой, e.
# (буква, преобразование, акцент): преобразование — None, "mirror_x",
# "mirror_x_rot180" или угол поворота в градусах (по часовой, как
# RotateTransform в WPF); акцент — красить ли букву цветом ACCENT_COLOR.
WORDMARK_LETTERS = [
    (u"L", "mirror_x", False),
    (u"o", None, False),
    (u"w", None, False),
    (u"L", "mirror_x_rot180", True),
    (u"i", None, False),
    (u"F", 135, False),
    (u"e", None, False),
]
MAIN_COLOR = u"#FFFFFF"
ACCENT_COLOR = u"#F08C28"  # оранжевый логотипа (240, 140, 40)
# Геометрический гротеск, как в графике; Segoe UI — если Century Gothic нет.
WORDMARK_FONT = u"Century Gothic, Segoe UI"


def wordmark_plain_text(letters=None):
    """Буквы названия подряд, без отражений/поворотов («LowLiFe»)."""
    return u"".join(spec[0] for spec in (letters or WORDMARK_LETTERS))
