# -*- coding: utf-8 -*-
"""
Стартовый скрипт расширения — pyRevit выполняет его один раз при загрузке
(если поддерживает; на всякий случай то же самое делает
``hooks/doc-opened.py``).

Задачи:
1. включить авто-режим переименования выгрузки —
   ``lib/lowlife/export_watcher.install()``;
2. вернуть выбранную тему ленты (``panel_themes.restore_on_idle``): pyRevit
   выполняет этот файл при каждой загрузке — запуск Revit, перезагрузка,
   обновление расширения — но ДО построения ленты, а построенная лента
   показывает все кнопки. Поэтому тема включается при первом простое
   Revit. (``hooks/app-init.py`` для этого не годится: это событие Revit
   ApplicationInitialized, при перезагрузке pyRevit его нет.)
3. перевести ленту на выбранный язык (``ribbon_language.restore_on_idle``) —
   тоже при первом простое, по той же причине;
4. обновить копии кнопок на своих панелях пользователя («Мои панели»,
   ``favorites.restore_on_load``): после обновления LowLife в них должны
   быть свежие скрипты.

По первой задаче пишем след в
``%APPDATA%\\pyRevit\\LowLifeExportRename_watcher.log``, чтобы понять,
запускается ли этот файл вообще.
"""

import os
import io
import datetime


def _crumb(msg):
    try:
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        path = os.path.join(appdata, "pyRevit", "LowLifeExportRename_watcher.log")
        with io.open(path, "a", encoding="utf-8") as f:
            f.write(u"{}  startup.py: {}\n".format(
                datetime.datetime.now().strftime(u"%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


_crumb(u"файл выполняется")

try:
    from lowlife import export_watcher

    _app = None
    try:
        _app = __revit__  # noqa: F821 — pyRevit кладёт сюда UIControlledApplication
    except Exception:
        _app = None
    if _app is None:
        try:
            from pyrevit import HOST_APP
            _app = HOST_APP.uiapp
        except Exception:
            _app = None

    _crumb(u"export_watcher импортирован, _app={}".format(
        type(_app).__name__ if _app is not None else None))

    if _app is not None:
        export_watcher.install(_app)
    else:
        _crumb(u"_app is None — install не вызван")
except Exception as exc:
    _crumb(u"ОШИБКА: {}".format(exc))


# Тема ленты — отдельный try, ничего выше не задевает.
try:
    from lowlife import panel_themes as _panel_themes

    _theme_app = None
    try:
        _theme_app = __revit__  # noqa: F821 — UIControlledApplication / UIApplication
    except Exception:
        _theme_app = None
    if _theme_app is None:
        from pyrevit import HOST_APP as _theme_host
        _theme_app = _theme_host.uiapp
    if _theme_app is not None:
        _panel_themes.restore_on_idle(_theme_app)
except Exception as exc:
    _crumb(u"тема ленты: {}".format(exc))



# Restore the LowLife tab after a LowLife command returns control to Revit.
try:
    from lowlife import ribbon_focus as _ribbon_focus
    if _theme_app is not None:
        _ribbon_focus.install(_theme_app)
except Exception as exc:
    _crumb(u"LowLife ribbon focus: {}".format(exc))

# Язык ленты — отдельный try, ничего выше не задевает. Тоже при первом простое: лента ещё не построена.
try:
    from lowlife import ribbon_language as _ribbon_language

    _lang_app = None
    try:
        _lang_app = __revit__  # noqa: F821 — UIControlledApplication / UIApplication
    except Exception:
        _lang_app = None
    if _lang_app is None:
        from pyrevit import HOST_APP as _lang_host
        _lang_app = _lang_host.uiapp
    if _lang_app is not None:
        _ribbon_language.restore_on_idle(_lang_app)
except Exception as exc:
    _crumb(u"язык ленты: {}".format(exc))


# Мои панели — отдельный try, ничего выше не задевает.
try:
    from lowlife import favorites as _favorites

    _favorites.restore_on_load()
except Exception as exc:
    _crumb(u"мои панели: {}".format(exc))


# Google-журнал отверстий: тихое возобновление очереди и фоновых повторов.
try:
    from lowlife import opening_tasks_journal as _opening_journal
    _opening_journal.retry_pending()
except Exception:
    pass


try:
    from lowlife import command_pane as _commands
    from pyrevit import HOST_APP as _commands_host
    _commands.install(_commands_host.uiapp, reload=True)
except Exception as exc:
    _crumb(u'окно LowLife: {}'.format(exc))


# Панель осей/уровней регистрируется до первого открытия и остаётся немодальной.
try:
    from lowlife import datum_filter_panel as _datum_filter
    from pyrevit import HOST_APP as _datum_host
    _datum_filter.install(_datum_host.uiapp)
except Exception as exc:
    _crumb(u'фильтр осей и уровней: {}'.format(exc))


try:
    from lowlife import model_filter_panel as _model_filter
    from pyrevit import HOST_APP as _model_host
    _model_filter.install(_model_host.uiapp)
except Exception as exc:
    _crumb(u'фильтр наборов и связей: {}'.format(exc))


# Background fetch only once per Revit process, even across a pyRevit reload.
try:
    from lowlife import updates as _updates
    if _theme_app is not None:
        _updates.start(_theme_app)
except Exception as exc:
    _crumb(u'LowLife update: {}'.format(exc))
