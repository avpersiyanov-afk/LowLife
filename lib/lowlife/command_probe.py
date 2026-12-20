# -*- coding: utf-8 -*-
"""
Разовый перехват идентификатора команды ленты — диагностика.

Нужен, чтобы узнать точный id кнопки «Экспорт» ModPlus: без него не
сделать хук ``hooks/command-after-exec[<id>].py``, а журналы Revit у
пользователя не пишутся.

Подписывается на ``Autodesk.Windows.ComponentManager.ItemExecuted`` — оно
срабатывает на клик по ЛЮБОЙ кнопке ленты, включая кнопки сторонних
плагинов, и даёт объект ``RibbonItem`` с его ``Id`` / ``Text`` / ``Cookie``.
Каждый пойманный элемент дописывается строкой в
``%APPDATA%\\pyRevit\\LowLifeExportRename_commands.log``; ``arm()`` перед
этим пишет строку-маркер, ``show_results()`` показывает всё, что поймано
после последнего маркера.

Событие ``ComponentManager.ItemExecuted`` статическое и живёт всё время
процесса Revit, поэтому подписка переживает перезапуск движка pyRevit
между нажатиями кнопки (в отличие от обычных python-глобалов). Ценой
возможной «висящей» подписки до перезапуска Revit — для разовой
диагностики приемлемо.
"""

try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


import os
from lowlife.i18n import tr
import io
import datetime

try:
    from lowlife.dialogs import Forms
    forms = Forms()
except Exception:
    forms = None

try:
    from lowlife import export_rename
except Exception:
    export_rename = None


LOG_NAME = "LowLifeExportRename_commands.log"
MARKER = u"=== armed "
# сколько строк писать после одного маркера, чтобы лог не пух
MAX_LINES_PER_SESSION = 60

_subscribed = False
_handler = None
_since_marker = 0


def _log_path():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(appdata, "pyRevit")
    if not os.path.isdir(folder):
        try:
            os.makedirs(folder)
        except Exception:
            pass
    return os.path.join(folder, LOG_NAME)


def _component_manager():
    import clr
    clr.AddReference("AdWindows")
    from Autodesk.Windows import ComponentManager
    return ComponentManager


def _describe(item):
    parts = []
    for attr in (u"Text", u"Id", u"Cookie", u"UID", u"GroupName"):
        try:
            v = getattr(item, attr, None)
        except Exception:
            v = None
        if v:
            parts.append(u"{}={}".format(
                attr, unicode(v).replace(u"\n", u" ").replace(u"\r", u"")))
    try:
        parts.append(u"Type={}".format(type(item).__name__))
    except Exception:
        pass
    return u" | ".join(parts) or u"(пустой элемент)"


def _append(line):
    try:
        with io.open(_log_path(), "a", encoding="utf-8") as f:
            f.write(line + u"\n")
    except Exception:
        pass


def _kick_watcher():
    """Поднять авто-режим прямо отсюда — вдруг startup.py / doc-opened не
    сработали. Возвращает строку-отчёт."""
    try:
        from lowlife import export_watcher
    except Exception as exc:
        return tr(u"export_watcher НЕ ИМПОРТИРУЕТСЯ: {}").format(exc)
    try:
        export_watcher.ensure_installed()
        return tr(u"export_watcher.ensure_installed() выполнен")
    except Exception as exc:
        return tr(u"export_watcher.ensure_installed() упал: {}").format(exc)


def arm():
    """Обычный клик по кнопке: поднять авто-режим + включить перехват."""
    global _subscribed, _handler, _since_marker

    if forms is None:
        return

    kick = _kick_watcher()

    try:
        cm = _component_manager()
    except Exception:
        forms.alert(tr(u"{}\n\nНе удалось подключить Autodesk.Windows "
                    u"(AdWindows) — перехват команд недоступен.").format(kick))
        return

    _since_marker = 0
    _append(u"{}{}".format(
        MARKER, datetime.datetime.now().strftime(u"%Y-%m-%d %H:%M:%S")))

    if not _subscribed:
        def _on_item_executed(sender, e):
            global _since_marker
            if _since_marker >= MAX_LINES_PER_SESSION:
                return
            try:
                item = e.Item
            except Exception:
                item = None
            if item is None:
                return
            _since_marker += 1
            _append(u"  {}  {}".format(
                datetime.datetime.now().strftime(u"%H:%M:%S"), _describe(item)))

        try:
            cm.ItemExecuted += _on_item_executed
        except Exception:
            forms.alert(tr(u"Не удалось подписаться на ComponentManager.ItemExecuted."))
            return
        _handler = _on_item_executed
        _subscribed = True

    forms.alert(
        tr(u"{}\n\n"
        u"Перехват команд включён.\n\n"
        u"1. Нажми «Экспорт листов» в ModPlus, доведи экспорт до конца.\n"
        u"2. Вернись сюда, нажми эту кнопку с Shift — покажу лог и статус.\n\n"
        u"Логи в {}").format(kick, os.path.dirname(_log_path())))


def _watcher_diag():
    """Сводка авто-режима переименования (export_watcher) + хвост его лога —
    чтобы понять, почему «не работает»."""
    out = []
    ew = None
    try:
        from lowlife import export_watcher as ew
    except Exception as exc:
        out.append(u"export_watcher НЕ ИМПОРТИРУЕТСЯ: {}".format(exc))

    if ew is not None:
        try:
            out.append(ew.status_text())
        except Exception as exc:
            out.append(u"export_watcher.status_text() упал: {}".format(exc))

    try:
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        p = os.path.join(appdata, "pyRevit", "LowLifeExportRename_watcher.log")
        with io.open(p, "r", encoding="utf-8") as f:
            wl = f.read().splitlines()
        out.append(u"\n--- watcher.log (последние 45 строк) ---")
        out.extend(wl[-45:] if wl else
                   [u"(лог ПУСТ — install() не отработал: ни startup.py, ни "
                    u"hooks/doc-opened.py не дописали)"])
    except Exception:
        out.append(u"\n--- watcher.log нет / не прочитать ---")
    return u"\n".join(out)


def _report_path():
    return os.path.join(os.path.dirname(_log_path()),
                        "LowLifeExportRename_report.txt")


def _emit(text):
    """Показать текст так, чтобы его можно было СКОПИРОВАТЬ: файл в блокноте
    + окно вывода pyRevit + короткий alert со ссылкой на файл."""
    path = _report_path()
    try:
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        path = None

    try:
        from pyrevit import script
        out = script.get_output()
        out.print_md(u"```\n{}\n```".format(text))
    except Exception:
        try:
            print(text)
        except Exception:
            pass

    try:
        if path:
            os.startfile(path)  # откроется в Блокноте — оттуда копируется
    except Exception:
        pass

    if forms is not None:
        if path:
            forms.alert(tr(u"Отчёт открыт в Блокноте и сохранён:\n{}\n\n"
                        u"Пришли этот файл (или его текст / скриншот).").format(path))
        else:
            forms.alert(text)


def show_results():
    """Shift+клик: пойманные команды + диагностика авто-режима."""
    if forms is None:
        return

    kick = _kick_watcher()
    path = _log_path()
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except Exception:
        lines = []

    tail = []
    for ln in reversed(lines):
        if ln.startswith(MARKER):
            break
        tail.append(ln)
    tail.reverse()
    tail = [ln for ln in tail if ln.strip()]

    parts = [kick, u""]

    if tail:
        best = None
        for ln in tail:
            low = ln.lower()
            if u"modplus" in low and (u"export" in low or u"экспорт" in low):
                best = ln
                break
        if best is None:
            for ln in tail:
                if u"modplus" in ln.lower():
                    best = ln
                    break

        parts.append(u"=== перехваченные кнопки ленты ===")
        parts.extend(tail)
        if best:
            cid = u""
            for pt in best.split(u" | "):
                if pt.strip().startswith(u"Id="):
                    cid = pt.split(u"=", 1)[1].strip()
            parts.append(u"\nПохоже на ModPlus «Экспорт»: {}".format(best))
            if cid and export_rename is not None:
                try:
                    export_rename.save_config({"last_seen_command": cid})
                except Exception:
                    pass
    else:
        parts.append(u"=== перехваченные кнопки: пусто ===")
        parts.append(u"(обычный клик по кнопке → «Экспорт листов» в ModPlus "
                     u"→ Shift+клик)")

    parts.append(u"")
    parts.append(_watcher_diag())

    _emit(u"\n".join(parts))
