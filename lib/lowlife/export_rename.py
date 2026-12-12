# -*- coding: utf-8 -*-
"""
Переименование файлов выгрузки после экспорта из Revit (ModPlus «Экспорт»
и т.п.): в имени каждого выгруженного файла заменяет одну подстроку на
другую — по умолчанию «0000» → «000».

Зачем: два листа должны идти под ОДНИМ номером, но с разными именами.
ModPlus/Revit собирает имя файла из «номер листа + имя листа», поэтому
одинаковый номер даёт конфликт имён. Обходной приём пользователя — дать
листам разные номера («0000» и «000») и после выгрузки привести «0000»
к «000», чтобы на диске оба файла отличались только именем листа.

Как это запускается:
- кнопка ``Tools.panel/RenameExportFiles`` — :func:`run_after_export`
  вручную (обычный клик) и настройки (Shift+клик, :func:`configure`);
- автоматически — ``lib/lowlife/export_watcher.py`` из ``startup.py``:
  клик по кнопке «Экспорт листов» ModPlus (ловится через
  ``Autodesk.Windows.ComponentManager.ItemExecuted``, опознание по
  :func:`command_matches` / ``trigger_substrings``) «взводит»
  переименование; закрытие модального окна экспорта или новое окно
  Проводника → :func:`rename_folder_interactive` по папке нового окна /
  ``last_folder`` / спрошенной. Ключи ``enabled`` и ``watch_explorer``;
- pyRevit-хук ``hooks/command-after-exec[<id>].py`` — не нужен (хук без
  ``[id]`` в имени эта сборка pyRevit не регистрирует; ID «Экспорта
  листов» — ``CustomCtrl_%CustomCtrl_%ModPlus%Экспорт и Импорт%mprSheetExport``).

Полуавтомат: определить папку, куда ModPlus сложил файлы, программно
нельзя (плагина в этой среде нет, его конфиг не читаем), поэтому
:func:`run_after_export` спрашивает папку — с уже подставленным прошлым
путём, подтверждается Enter'ом — и только переименовывает файлы. Ничего
в модели Revit не меняется, транзакция не нужна.

Настройки лежат в обычном JSON-файле
``%APPDATA%\\pyRevit\\LowLifeExportRename_settings.json`` — тот же подход,
что у ``scs_settings.py`` (не ``pyrevit.script.get_config()``).
"""

try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


import os
from collections import Counter
from lowlife.file_names import valid_name
from lowlife.i18n import N_, tr

from lowlife import settings_core

try:
    from pyrevit import forms
except Exception:
    forms = None


SETTINGS_FILE_NAME = "LowLifeExportRename_settings.json"

# Потолок обхода в plan_renames — чтобы случайно указанный огромный/сетевой
# корень не подвесил Revit (папка одного экспорта заведомо меньше).
MAX_WALK_DIRS = 300

DEFAULTS = {
    # «взводить» переименование по клику на кнопку экспорта ModPlus
    # (export_watcher ловит Autodesk.Windows.ComponentManager.ItemExecuted)
    "enabled": True,
    # подстроки (регистр не важен) для опознания кнопки экспорта по её
    # Id/Text/Cookie; пустой список — «взвод» по клику отключён.
    # «Экспорт листов» ModPlus: Id .../mprSheetExport
    "trigger_substrings": [u"mprsheetexport"],
    # общий выключатель авто-режима (export_watcher, startup.py): и «взвод»
    # по клику, и признаки завершения (новое окно Проводника / закрытие
    # модального окна). Имя ключа историческое. По умолчанию ВЫКЛ — только
    # кнопка «Переименование выгрузки» вручную; включается Shift+клик по
    # ней (у кого уже сохранено «да» из прежних версий — сохранённое
    # значение сильнее нового умолчания, тоже надо выключить вручную).
    "watch_explorer": False,
    # что на что менять в имени файла (меняются ВСЕ вхождения)
    "from_token": u"0000",
    "to_token": u"000",
    # какие файлы трогаем (по расширению, регистр не важен)
    "extensions": [u".dwg", u".pdf"],
    # заходить ли в подпапки выбранной папки
    "recursive": True,
    # показывать окно, если в выгрузке НЕ оказалось файлов с from_token
    # (переименовывать нечего). По умолчанию нет — тихо, только в лог.
    "notify_nothing": False,
    # корневая папка выгрузки ModPlus (стабильная): ModPlus кладёт файлы в
    # подпапку с датой-временем внутри неё. Если задана — авто-режим сам
    # находит самую свежую подпапку и переименовывает в ней, без вопросов.
    "export_root": u"",
    # последняя использованная папка выгрузки (подставляется в диалоге)
    "last_folder": u"",
    # последний идентификатор команды, на котором сработал хук
    # (справочно, для настройки триггера)
    "last_seen_command": u"",
}


_STORE = settings_core.JsonStore(SETTINGS_FILE_NAME, u"переименования выгрузки")
_settings_file_path = _STORE.path
_read_all = _STORE.read
_write_all = _STORE.write


def load_config():
    """Настройки из JSON-файла поверх :data:`DEFAULTS`."""
    cfg = dict(DEFAULTS)
    saved = _read_all()
    if isinstance(saved, dict):
        for key in DEFAULTS:
            if key in saved:
                cfg[key] = saved[key]

    # мягкая нормализация типов на случай ручной правки файла
    if not isinstance(cfg["trigger_substrings"], list):
        cfg["trigger_substrings"] = [cfg["trigger_substrings"]]
    cfg["trigger_substrings"] = [unicode(s).strip()
                                 for s in cfg["trigger_substrings"]
                                 if unicode(s).strip()]
    if not isinstance(cfg["extensions"], list):
        cfg["extensions"] = [cfg["extensions"]]
    cfg["extensions"] = [_norm_ext(e) for e in cfg["extensions"] if _norm_ext(e)]
    cfg["enabled"] = bool(cfg["enabled"])
    cfg["watch_explorer"] = bool(cfg["watch_explorer"])
    cfg["recursive"] = bool(cfg["recursive"])
    cfg["notify_nothing"] = bool(cfg["notify_nothing"])
    cfg["from_token"] = unicode(cfg["from_token"])
    cfg["to_token"] = unicode(cfg["to_token"])
    cfg["export_root"] = unicode(cfg["export_root"] or u"")
    cfg["last_folder"] = unicode(cfg["last_folder"] or u"")
    cfg["last_seen_command"] = unicode(cfg["last_seen_command"] or u"")
    return cfg


def save_config(cfg):
    data = _read_all()
    if not isinstance(data, dict):
        data = {}
    for key in DEFAULTS:
        if key in cfg:
            data[key] = cfg[key]
    return _write_all(data)


def _norm_ext(ext):
    ext = unicode(ext or u"").strip().lower()
    if not ext:
        return u""
    if not ext.startswith(u"."):
        ext = u"." + ext
    return ext


def command_matches(command_id_text, cfg=None):
    """True, если текст идентификатора команды содержит любую из
    ``trigger_substrings`` (регистр не важен)."""
    if cfg is None:
        cfg = load_config()
    subs = cfg.get("trigger_substrings") or []
    if not subs or not command_id_text:
        return False
    low = unicode(command_id_text).lower()
    return any(s.lower() in low for s in subs)


# --- собственно переименование -------------------------------------------------

def plan_renames(folder, cfg=None):
    """Список ``(src_path, dst_path, status)`` для файлов в ``folder``.

    ``status``:
      - ``"ok"``       — можно переименовать;
      - ``"collision"``  — целевое имя уже занято другим файлом, пропуск.

    Файлы без ``from_token`` в имени и с неподходящим расширением в список
    не попадают. При ``cfg["recursive"]`` обходятся и подпапки.
    """
    if cfg is None:
        cfg = load_config()

    frm = cfg["from_token"]
    to = cfg["to_token"]
    exts = cfg["extensions"]
    recursive = cfg["recursive"]

    plans = []
    if not frm or frm == to:
        return plans
    if not folder or not os.path.isdir(folder):
        return plans

    if recursive:
        walk = os.walk(folder)
    else:
        walk = [(folder, [], [n for n in os.listdir(folder)
                              if os.path.isfile(os.path.join(folder, n))])]

    # Предохранитель: не зависнуть на огромной (тем более сетевой) папке,
    # если folder оказался не той папкой запуска, а целым корнем выгрузки.
    seen_dirs = 0
    for root, _dirs, files in walk:
        seen_dirs += 1
        if seen_dirs > MAX_WALK_DIRS:
            raise ValueError(tr(u"Обход прерван после {} папок. Выберите папку меньшего размера.").format(MAX_WALK_DIRS))
        occupied = set(n.lower() for n in files + _dirs)
        for name in files:
            stem, ext = os.path.splitext(name)
            if exts and ext.lower() not in exts:
                continue
            if frm not in name:
                continue
            new_name = name.replace(frm, to)
            if new_name == name:
                continue
            if not valid_name(new_name):
                raise ValueError(tr(u"Недопустимое имя файла: {}").format(new_name))
            src = os.path.join(root, name)
            dst = os.path.join(root, new_name)
            if new_name.lower() in occupied or os.path.exists(dst):
                plans.append((src, dst, "collision"))
            else:
                plans.append((src, dst, "ok"))

    targets = Counter(dst.lower() for _, dst, _status in plans)
    plans = [(src, dst, "collision" if targets[dst.lower()] > 1 else status)
             for src, dst, status in plans]
    plans.sort(key=lambda p: p[0].lower())
    return plans


def apply_renames(plans):
    """Переименовывает пары со статусом ``"ok"``.

    Возвращает ``(renamed, errors)`` — число успешных и список
    ``(src, dst, message)``.
    """
    renamed = 0
    errors = []
    for src, dst, status in plans:
        if status != "ok":
            continue
        try:
            if os.path.exists(dst):
                raise OSError(dst)
            os.rename(src, dst)
            renamed += 1
        except Exception as exc:
            errors.append((src, dst, unicode(exc)))
    return renamed, errors


# --- интерактивные сценарии ---------------------------------------------------

def _toast(msg, title=N_(u"Переименование выгрузки")):
    if forms is None:
        return
    try:
        forms.toast(msg, title=tr(title))
    except Exception:
        try:
            forms.alert(msg, title=title)
        except Exception:
            pass


def _ask_folder(cfg):
    """Папка выгрузки: подтвердить прошлую (Enter) или выбрать другую."""
    last = cfg.get("last_folder") or u""
    if forms is None:
        return last if last and os.path.isdir(last) else None

    if last and os.path.isdir(last):
        choice = forms.alert(
            tr(u"Папка выгрузки:\n{}\n\n"
            u"Переименовать в ней «{}» → «{}»?").format(
                last, cfg["from_token"], cfg["to_token"]),
            title=tr(u"Переименование выгрузки"),
            options=[tr(u"Да, эта папка"), tr(u"Выбрать другую…"), tr(u"Отмена")],
        )
        if choice == tr(u"Да, эта папка"):
            return last
        if choice == tr(u"Выбрать другую…"):
            pass
        else:
            return None

    try:
        picked = forms.pick_folder(title=tr(u"Папка, куда ModPlus сложил файлы"))
    except TypeError:
        picked = forms.pick_folder()

    if picked and os.path.isdir(picked):
        return picked
    return None


def rename_folder_interactive(folder, cfg=None, source_label=None,
                              quiet_if_empty=False):
    """Показать план по готовой папке, спросить подтверждение, переименовать.

    ``source_label`` — строка для показа в диалоге (id команды / «Проводник:
    …»). ``quiet_if_empty`` — не всплывать, если переименовывать нечего
    (для авто-режимов, чтобы не мешать).

    Возвращает: ``"renamed"`` / ``"declined"`` (пользователь ответил «Нет»)
    / ``"nothing"`` (менять нечего) — авто-режимы по этому решают, стоит ли
    ещё раз соваться с той же папкой.
    """
    if cfg is None:
        cfg = load_config()
    if not folder or not os.path.isdir(folder):
        return "nothing"

    try:
        plans = plan_renames(folder, cfg)
    except ValueError as exc:
        _toast(unicode(exc))
        return "declined"
    ok = [p for p in plans if p[2] == "ok"]
    collisions = [p for p in plans if p[2] == "collision"]

    if not ok and not collisions:
        if not quiet_if_empty:
            _toast(tr(u"Файлов с «{}» в имени не найдено:\n{}").format(
                cfg["from_token"], folder))
        return "nothing"

    sample = u"\n".join(u"  {}  →  {}".format(
        os.path.basename(s), os.path.basename(d)) for s, d, _ in ok[:12])
    if len(ok) > 12:
        sample += tr(u"\n  … ещё {}").format(len(ok) - 12)

    msg = tr(u"Папка: {}\n\n").format(folder)
    if source_label:
        msg += u"{}\n\n".format(source_label)
    msg += tr(u"Переименовать «{}» → «{}» в {} файле(ах):\n{}").format(
        cfg["from_token"], cfg["to_token"], len(ok), sample or u"  —")
    if collisions:
        msg += tr(u"\n\nПропущу {} — целевое имя уже занято:\n{}").format(
            len(collisions),
            u"\n".join(u"  {}".format(os.path.basename(s))
                       for s, _d, _ in collisions[:12]))

    if not ok:
        if not quiet_if_empty:
            _toast(msg)
        return "nothing"

    if forms is not None and not forms.alert(msg, title=tr(u"Переименование выгрузки"),
                                             yes=True, no=True):
        return "declined"

    renamed, errors = apply_renames(ok)
    save_config({"last_folder": folder})

    result = tr(u"Переименовано: {}").format(renamed)
    if collisions:
        result += tr(u"\nПропущено (имя занято): {}").format(len(collisions))
    if errors:
        result += tr(u"\nОшибок: {}\n{}").format(
            len(errors),
            u"\n".join(u"  {} — {}".format(os.path.basename(s), m)
                       for s, _d, m in errors[:8]))
    _toast(result)
    return "renamed"


def run_after_export(command_id_text=None, cfg=None):
    """Основной сценарий кнопки/хука: спросить папку, показать план,
    переименовать. ``command_id_text`` — только для показа/записи."""
    if cfg is None:
        cfg = load_config()

    if command_id_text:
        save_config({"last_seen_command": unicode(command_id_text)})

    folder = _ask_folder(cfg)
    if not folder:
        return

    label = tr(u"Команда: {}").format(command_id_text) if command_id_text else None
    rename_folder_interactive(folder, cfg=cfg, source_label=label)


def configure():
    """Окно настроек (Shift+клик по кнопке)."""
    if forms is None:
        return
    cfg = load_config()

    watch_explorer = forms.alert(
        tr(u"Сам замечать завершение экспорта ModPlus (новое окно Проводника "
        u"с папкой выгрузки / закрытие модального окна экспорта) и сразу "
        u"предлагать переименование?\n\n"
        u"Работает всю сессию Revit (startup.py). Сейчас: {}").format(
            tr(u"да") if cfg["watch_explorer"] else tr(u"нет")),
        title=tr(u"Переименование выгрузки — настройки"),
        yes=True, no=True,
    )

    enabled = forms.alert(
        tr(u"«Взводить» переименование по клику на кнопку «Экспорт листов» "
        u"ModPlus (ловится через ComponentManager.ItemExecuted)? Точнее, "
        u"чем эвристика выше; без него — только новое окно Проводника / "
        u"закрытие модального окна.\n\n"
        u"Сейчас: {}").format(tr(u"да") if cfg["enabled"] else tr(u"нет")),
        title=tr(u"Переименование выгрузки — настройки"),
        yes=True, no=True,
    )

    hint = u""
    if cfg.get("last_seen_command"):
        hint = tr(u"\n\nПоследняя пойманная кнопка:\n{}").format(cfg["last_seen_command"])
    subs = forms.ask_for_string(
        default=u", ".join(cfg["trigger_substrings"]),
        prompt=tr(u"Подстроки для опознания кнопки экспорта по её Id/Text/Cookie "
               u"(через запятую, регистр не важен). Пусто — «взвод» по клику "
               u"выключен.{}").format(hint),
        title=tr(u"Кнопка экспорта ModPlus"),
    )
    if subs is None:
        return
    trigger_substrings = [s.strip() for s in subs.split(u",") if s.strip()]

    frm = forms.ask_for_string(
        default=cfg["from_token"],
        prompt=tr(u"Что искать в имени файла:"),
        title=tr(u"Заменять"),
    )
    if frm is None:
        return
    to = forms.ask_for_string(
        default=cfg["to_token"],
        prompt=tr(u"На что заменять (меняются все вхождения):"),
        title=tr(u"Заменять"),
    )
    if to is None:
        return

    exts = forms.ask_for_string(
        default=u", ".join(cfg["extensions"]),
        prompt=tr(u"Расширения файлов через запятую (пусто — любые):"),
        title=tr(u"Файлы"),
    )
    if exts is None:
        return
    extensions = [_norm_ext(e) for e in exts.split(u",") if _norm_ext(e)]

    root = forms.ask_for_string(
        default=cfg["export_root"],
        prompt=tr(u"Корневая папка выгрузки ModPlus (та, ВНУТРИ которой ModPlus "
               u"создаёт подпапку с датой-временем). Если задать — авто-режим "
               u"сам найдёт свежую подпапку и переименует в ней без вопросов. "
               u"Пусто — будет спрашивать папку."),
        title=tr(u"Папка выгрузки"),
    )
    if root is None:
        return
    root = root.strip()

    recursive = forms.alert(
        tr(u"Заходить в подпапки выбранной папки?\n\nСейчас: {}").format(
            tr(u"да") if cfg["recursive"] else tr(u"нет")),
        title=tr(u"Подпапки"),
        yes=True, no=True,
    )

    notify_nothing = forms.alert(
        tr(u"Показывать окно, когда в выгрузке нет файлов с «{}» "
        u"(переименовывать нечего)?\n\nСейчас: {}").format(
            cfg["from_token"], tr(u"да") if cfg["notify_nothing"] else tr(u"нет")),
        title=tr(u"Пустая выгрузка"),
        yes=True, no=True,
    )

    cfg.update({
        "watch_explorer": bool(watch_explorer),
        "enabled": bool(enabled),
        "trigger_substrings": trigger_substrings,
        "from_token": frm,
        "to_token": to,
        "extensions": extensions,
        "export_root": root,
        "recursive": bool(recursive),
        "notify_nothing": bool(notify_nothing),
    })
    if save_config(cfg):
        forms.alert(
            tr(u"Сохранено.\n\nАвто-режим: {}\nВзвод по клику: {}\nТриггер: {}\n"
            u"Замена: «{}» → «{}»\nФайлы: {}\nКорень выгрузки: {}\nПодпапки: {}\n\n"
            u"Авто-режим применится после перезагрузки pyRevit (или при первом "
            u"клике по кнопке).").format(
                tr(u"да") if cfg["watch_explorer"] else tr(u"нет"),
                tr(u"да") if cfg["enabled"] else tr(u"нет"),
                u", ".join(trigger_substrings) or u"—",
                cfg["from_token"], cfg["to_token"],
                u", ".join(extensions) or tr(u"любые"),
                root or tr(u"— (спрашивать)"),
                tr(u"да") if cfg["recursive"] else tr(u"нет")),
            title=tr(u"Переименование выгрузки — настройки"),
        )
