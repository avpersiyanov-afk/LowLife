# -*- coding: utf-8 -*-
"""
Кнопка «Фильтр выбора» (FilterSelection.panel/CategoryFilterSelect):
выделение элементов на активном виде, ограниченное отмеченными
категориями.

Обычный клик — run(): сразу запускает интерактивный выбор по категориям,
сохранённым в прошлый раз, без диалога. Shift+клик — configure(): чек-лист
категорий активного вида, отмеченное сохраняется на следующий обычный
клик. Тот же приём Shift+клика, что у
export_rename.configure()/RenameExportFiles.pushbutton.

Настройки — обычный JSON-файл в
%APPDATA%\\pyRevit\\LowLifeFilterSelection_settings.json (тот же подход,
что у scs_settings.py/export_rename.py — не pyrevit.script.get_config()).
Хранятся ИМЕНА категорий, а не ElementId: Id пользовательских категорий
не гарантированно совпадает между документами, а имя обычно стабильно.
"""

from lowlife.element_ids import id_value
try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


from Autodesk.Revit.DB import ElementId
from lowlife.i18n import tr
from System.Collections.Generic import List

from lowlife.dialogs import Forms
forms = Forms()
from lowlife import select_list

from lowlife.selection import list_view_categories, pick_elements_by_categories
from lowlife import settings_core

SETTINGS_FILE_NAME = "LowLifeFilterSelection_settings.json"

DEFAULTS = {
    # имена категорий, отмеченных в прошлый раз (Shift+клик, configure())
    "category_names": [],
}


_STORE = settings_core.JsonStore(SETTINGS_FILE_NAME, u"фильтра выбора")
_settings_file_path = _STORE.path
_read_all = _STORE.read
_write_all = _STORE.write


def load_config():
    """Настройки из JSON-файла поверх :data:`DEFAULTS`."""
    cfg = dict(DEFAULTS)
    saved = _read_all()
    if isinstance(saved, dict) and isinstance(saved.get("category_names"), list):
        cfg["category_names"] = [unicode(n) for n in saved["category_names"]
                                  if unicode(n).strip()]
    return cfg


def save_config(cfg):
    data = _read_all()
    if not isinstance(data, dict):
        data = {}
    data["category_names"] = list(cfg.get("category_names") or [])
    return _write_all(data)


def resolve_category_ids(doc, names):
    """Имена категорий -> набор int (Category.Id.IntegerValue), какие
    нашлись в этом документе. Регистр не важен."""
    wanted = set(unicode(n).lower() for n in names)
    ids = set()
    for cat in doc.Settings.Categories:
        try:
            nm = cat.Name
        except Exception:
            continue
        if nm and nm.lower() in wanted:
            ids.add(id_value(cat.Id))
    return ids


def configure(doc, view):
    """
    Shift+клик: чек-лист категорий активного вида, предвыбор — то, что
    отмечено сейчас. Сохраняет отметку в файл настроек; отмена
    (Esc/крестик) ничего не меняет.
    """
    options = list_view_categories(doc, view)
    if not options:
        forms.alert(
            tr(u"На активном виде нет модельных элементов, по которым можно "
            u"настроить фильтр выбора."),
            title=tr(u"Фильтр выбора"),
            exitscript=True
        )

    saved_lower = set(n.lower() for n in load_config()["category_names"])

    items = [forms.TemplateListItem(o, checked=(o.sort_name in saved_lower))
             for o in options]

    chosen = select_list.SelectFromList.show(
        items,
        title=tr(u"Категории для фильтра выбора (можно несколько)"),
        settings_window=True, button_name=tr(u"Сохранить"),
        multiselect=True
    )

    if chosen is None:
        # окно закрыли крестиком/Esc — настройки не трогаем
        return

    names = [o.raw_name for o in chosen]
    save_config({"category_names": names})

    if names:
        forms.alert(
            tr(u"Сохранено. Обычный клик по кнопке теперь сразу выделяет "
            u"элементы категорий:\n{}").format(u", ".join(sorted(names))),
            title=tr(u"Фильтр выбора")
        )
    else:
        forms.alert(
            tr(u"Список категорий очищен — обычный клик по кнопке снова "
            u"попросит настроить фильтр (Shift+клик)."),
            title=tr(u"Фильтр выбора")
        )


def run(doc, uidoc, view):
    """
    Обычный клик: сразу интерактивный выбор по категориям из настроек,
    без диалога. Если список пуст или ни одна из сохранённых категорий не
    нашлась в этом документе — просит настроить (Shift+клик) и
    останавливает скрипт.
    """
    names = load_config()["category_names"]
    if not names:
        forms.alert(
            tr(u"Категории для фильтра выбора ещё не настроены. Нажмите "
            u"кнопку с зажатым Shift, отметьте нужные категории и "
            u"сохраните — дальше обычный клик будет сразу выделять по "
            u"ним, без вопросов."),
            title=tr(u"Фильтр выбора"),
            exitscript=True
        )

    category_ids = resolve_category_ids(doc, names)
    if not category_ids:
        forms.alert(
            tr(u"Ни одна из сохранённых категорий ({}) не найдена в этом "
            u"документе. Настройте список заново — Shift+клик по "
            u"кнопке.").format(u", ".join(names)),
            title=tr(u"Фильтр выбора"),
            exitscript=True
        )

    try:
        elements = pick_elements_by_categories(uidoc, doc, category_ids)

        # Явно фиксируем выбор как текущее выделение Revit, чтобы оно
        # осталось активным (подсветка, панель «Свойства») после завершения
        # инструмента — сами по себе результаты PickObjects этого не
        # гарантируют.
        ids = List[ElementId]()
        for el in elements:
            ids.Add(el.Id)
        uidoc.Selection.SetElementIds(ids)
    except Exception:
        # ВРЕМЕННО (диагностика 2026-09-15): если тут что-то падает, Revit
        # молча оставляет «сырое» выделение PickObjects как есть — снаружи
        # это выглядит как «фильтр не сработал, выделилось всё подряд».
        # Показываем traceback, чтобы увидеть причину, а не гадать вслепую.
        import traceback
        forms.alert(
            tr(u"Фильтр споткнулся на отборе/фиксации выделения — поэтому, "
            u"похоже, осталось «сырое» выделение без фильтра. Текст "
            u"ошибки ниже, перешлите его, пожалуйста:\n\n{}").format(
                traceback.format_exc()),
            title=tr(u"Фильтр выбора — диагностика")
        )
        raise
