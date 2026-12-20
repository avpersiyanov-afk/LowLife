# -*- coding: utf-8 -*-
"""
При открытии проекта:
1. включить авто-режим переименования выгрузки (export_watcher.install) —
   надёжнее, чем startup.py, который не во всякой сборке pyRevit
   выполняется;
2. тихий мониторинг каталога семейств (см. ниже);
3. напоминания «Заметок по проекту» (pnotes, в конце файла).

Тихий мониторинг каталога семейств: если в настройках включено «проверять
актуальность при открытии» (Shift+клик по кнопке «Менеджер семейств» →
вопрос про мониторинг), быстро проверяет — не устарели ли загруженные
семейства относительно каталога — и, если да, показывает toast.
Ничего модального, ничего не меняет.

Проверка НЕ сканирует каталог: для каждого помеченного семейства берёт
путь и дату из его скрытой метки и делает один stat по файлу
(check_stale_against_catalog). Дёшево даже на сетевой библиотеке.
"""
from lowlife.i18n import tr

try:
    from lowlife.dialogs import Forms
    from pyrevit import EXEC_PARAMS
    forms = Forms()
    from lowlife import family_catalog as fc
except Exception:
    forms = None
    fc = None


def _install_export_watcher():
    try:
        from lowlife import export_watcher
    except Exception:
        return
    app = None
    try:
        from pyrevit import HOST_APP
        app = HOST_APP.uiapp
    except Exception:
        app = None
    if app is None:
        try:
            app = __revit__  # noqa: F821
        except Exception:
            app = None
    if app is not None:
        try:
            export_watcher.install(app)
        except Exception:
            pass


_install_export_watcher()


def _run():
    if fc is None or not fc.load_monitor_enabled():
        return

    try:
        doc = EXEC_PARAMS.event_args.Document
    except Exception:
        doc = None
    if doc is None:
        return
    try:
        if doc.IsFamilyDocument:
            return
    except Exception:
        return

    try:
        stale, checked, names = fc.check_stale_against_catalog(doc)
    except Exception:
        return

    if stale <= 0:
        return

    msg = tr(u"{} семейств(а) устарели относительно каталога.").format(stale)
    if names:
        msg += u"\n" + u", ".join(names[:8])
        if stale > 8:
            msg += u" …"
    msg += tr(u"\nОткройте «Менеджер семейств» → «Обновления».", u"\nOpen Family manager → Updates.")

    try:
        forms.toast(msg, title=tr(u"Каталог семейств"))
    except Exception:
        try:
            forms.alert(msg, title=tr(u"Каталог семейств"))
        except Exception:
            pass


_run()


# Заметки по проекту (Notes.panel): напоминания о сроках и назначенных мне
# заметках. Отдельный try — ошибка здесь не должна мешать открытию модели.
try:
    from pyrevit import EXEC_PARAMS as _EXEC_PARAMS
    from pnotes import ui as _pnotes_ui
    _pnotes_ui.run_open_reminders(_EXEC_PARAMS.event_args.Document)
except Exception:
    pass


# «Марки оборудования»: updater слежения выноски за УГО — запасной путь,
# если app-init.py не отработал (регистрирует, только если его ещё нет).
try:
    from pyrevit import HOST_APP as _HOST_APP
    from lowlife import tag_leader_follow as _tag_leader_follow
    _tag_leader_follow.install(_HOST_APP.uiapp)
except Exception:
    pass


# Ответы автора на «Обратную связь»: напоминание о непрочитанном ответе (без сети, по
# локальной истории) и фоновая проверка новых, если давно не проверяли. Отдельный try.
try:
    from pnotes import feedback as _feedback
    _feedback.notify_unread()
    _feedback.check_replies_detached()
except Exception:
    pass


# Google-журнал отверстий: тихое возобновление очереди и фоновых повторов.
try:
    from lowlife import opening_tasks_journal as _opening_journal
    _opening_journal.retry_pending()
except Exception:
    pass


# Access zones are inert unless enabled in the model or built for a source.
try:
    from pyrevit import HOST_APP as _access_host
    from lowlife import access_zones as _access_zones
    _access_zones.install(_access_host.uiapp)
except Exception:
    pass

try:
    from lowlife.engineering_ui import on_open
    on_open(EXEC_PARAMS.event_args.Document)
except Exception:
    pass
