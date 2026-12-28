# -*- coding: utf-8 -*-
"""«Мои панели» — чистая логика без Revit API (тесты: tests/test_favorites_core.py).

Пользователь собирает свои панели из кнопок LowLife. Настройки — список панелей по порядку:

    {"panels": [{"title": "Мои цепи", "buttons": [{"panel": "SCS", "path": ["PlaceRouteNodes"]}, ...]}]}

Кнопка запоминается по папкам (`panel` — папка панели, `path` — папки от панели до кнопки, как в
`ribbon_catalog.list_buttons()`), а не по подписи: подписи меняются, папки — нет.

Свои панели — обычные панели pyRevit: `favorites.py` раскладывает их по папкам-ячейкам
`LowLife.tab/MyPanel1.panel` … `MyPanel{MAX_PANELS}.panel` (в git их нет — `.gitignore`; ячейки
перечислены в `layout:` вкладки, без этого pyRevit панель не создаёт), в каждой — копии папок
исходных кнопок. Окно настройки — `favorites_ui.py`.
"""
from lowlife.i18n import tr

try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str

# Ячейки своих панелей: папки SLOT_PREFIX + номер (1…MAX_PANELS) в LowLife.tab, по порядку панелей.
SLOT_PREFIX = u"MyPanel"
MAX_PANELS = 8
# Папка копии кнопки — папки исходной через BUTTON_SEP («SCS-PlaceRouteNodes»; в именах папок LowLife
# дефиса нет — проверяет тест): разные кнопки с одним именем папки на одной панели не столкнутся,
# а статистика запусков по ней узнаёт исходную кнопку.
BUTTON_SEP = u"-"
MAX_TITLE = 40
# Кнопки (папка панели, папка кнопки), которые на свои панели не кладутся: «Создать мою панель» — это
# окно настройки самих своих панелей.
EXCLUDED_BUTTONS = ((u"_Themes", u"MyPanels"),)
# Панели, которых больше нет: «Favorites» — прежнее место кнопки «Создать мою панель».
EXCLUDED_PANELS = (u"Favorites",)


def _excluded(panel, path):
    return panel in EXCLUDED_PANELS or is_slot(panel) or (panel, path[-1] if path else u"") in EXCLUDED_BUTTONS


def can_add(entry_or_ref):
    """Можно ли положить кнопку на свою панель (entry из ribbon_catalog или ссылка из настроек)."""
    return not _excluded(entry_or_ref[u"panel"], list(entry_or_ref[u"path"]))


def _text(value):
    return u" ".join(unicode(value or u"").split())


def button_ref(entry):
    """{'panel', 'path'} кнопки из ribbon_catalog.list_buttons() — то, что хранится в настройках."""
    return {u"panel": unicode(entry[u"panel"]), u"path": [unicode(p) for p in entry[u"path"]]}


def button_key(ref):
    """Строка-ключ кнопки: «SCS/PlaceRouteNodes» (через выпадающий список — «Panel/List/Button»)."""
    return u"/".join([ref[u"panel"]] + list(ref[u"path"]))


def _clean_ref(raw):
    if not isinstance(raw, dict):
        return None
    panel = _text(raw.get(u"panel"))
    path = [_text(p) for p in (raw.get(u"path") or []) if _text(p)]
    if panel == u"ToolsFamilies" and path == [u"UpdateFamiliesFromCatalog"]:
        path = [u"LoadFamiliesFromCatalog"]
    if not panel or not path or _excluded(panel, path):
        return None
    return {u"panel": panel, u"path": path}


def normalize(data):
    """Настройки в каноническом виде: пустые подписи и кнопки отброшены, повторы убраны."""
    panels, titles = [], set()
    raw_panels = (data or {}).get(u"panels") if isinstance(data, dict) else None
    for raw in raw_panels or []:
        if not isinstance(raw, dict):
            continue
        title = _text(raw.get(u"title"))[:MAX_TITLE]
        if not title or title.lower() in titles:
            continue
        titles.add(title.lower())
        buttons, keys = [], set()
        for raw_ref in raw.get(u"buttons") or []:
            ref = _clean_ref(raw_ref)
            if ref is not None and button_key(ref) not in keys:
                keys.add(button_key(ref))
                buttons.append(ref)
        panels.append({u"title": title, u"buttons": buttons})
    return {u"panels": panels}


def slot_name(index):
    """Папка (без .panel) ячейки для панели номер index (с нуля)."""
    return u"{}{}".format(SLOT_PREFIX, index + 1)


def is_slot(folder_name):
    """Папка панели — ячейка своих панелей (MyPanel3), а не панель LowLife."""
    name = unicode(folder_name or u"")
    return name.startswith(SLOT_PREFIX) and name[len(SLOT_PREFIX):].isdigit()


def button_folder(ref):
    """Имя папки (без расширения) копии кнопки на своей панели."""
    return BUTTON_SEP.join([ref[u"panel"]] + list(ref[u"path"]))


def parse_button_folder(name):
    """{'panel', 'path'} из имени папки копии или None — не копия."""
    parts = [p for p in unicode(name or u"").split(BUTTON_SEP) if p]
    if len(parts) < 2:
        return None
    return {u"panel": parts[0], u"path": parts[1:]}


def _yaml_text(text):
    return u'"{}"'.format(text.replace(u"\\", u"\\\\").replace(u'"', u'\\"'))


def panel_bundle(title, folders):
    """Текст bundle.yaml ячейки: подпись панели и порядок кнопок."""
    lines = [u"title: " + _yaml_text(title), u"layout:"]
    lines += [u"  - " + name for name in folders]
    return u"\n".join(lines) + u"\n"


def plan(data, entries):
    """Что разложить по ячейкам: [(папка ячейки, подпись, [(папка копии, entry)])], и список проблем.

    Кнопки, которых больше нет в LowLife, пропускаются (и попадают в проблемы); панели сверх
    MAX_PANELS — тоже. Пустая панель ячейку не занимает."""
    result, problems = [], []
    for panel in normalize(data)[u"panels"]:
        buttons = []
        for ref in panel[u"buttons"]:
            entry = find_entry(entries, ref)
            if entry is None:
                problems.append(tr(u"«{}»: кнопки {} больше нет в LowLife.").format(panel[u"title"], button_key(ref)))
            else:
                buttons.append((button_folder(ref), entry))
        if not buttons:
            continue
        if len(result) >= MAX_PANELS:
            problems.append(tr(u"Панель «{}» не поместилась: своих панелей не больше {}.").format(
                panel[u"title"], MAX_PANELS))
            continue
        result.append((slot_name(len(result)), panel[u"title"], buttons))
    return result, problems


def title_problem(title, other_titles, reserved=()):
    """Почему подпись панели не годится (текст) или None.

    other_titles — подписи остальных панелей избранного, reserved — подписи панелей самого LowLife
    (две панели с одной подписью на вкладке не различить)."""
    title = _text(title)
    if not title:
        return tr(u"Введите название панели.")
    if len(title) > MAX_TITLE:
        return tr(u"Название длиннее {} знаков.").format(MAX_TITLE)
    if u"%" in title:
        return tr(u"Знак «%» в названии панели нельзя: Revit им разделяет имена на ленте.")
    low = title.lower()
    if any(low == _text(t).lower() for t in other_titles):
        return tr(u"Своя панель «{}» уже есть.").format(title)
    if any(low == _text(t).lower() for t in reserved):
        return tr(u"Так называется панель LowLife — выберите другое название.")
    return None


def find_entry(entries, ref):
    """Кнопка из ribbon_catalog.list_buttons() по ссылке из настроек или None (кнопку удалили)."""
    for entry in entries:
        if entry[u"panel"] == ref[u"panel"] and list(entry[u"path"]) == list(ref[u"path"]):
            return entry
    return None


def _panel_by_title(data, title):
    key = _text(title).lower()
    return next((p for p in data[u"panels"] if p[u"title"].lower() == key), None)


def remove_button(data, title, ref):
    """Убрать одну ссылку по имени панели. Пустая панель остаётся в настройках."""
    panel = _panel_by_title(data, title)
    if panel is None:
        return False
    button = find_entry(panel[u"buttons"], ref)
    if button is None:
        return False
    panel[u"buttons"].remove(button)
    return True


def add_button(data, title, ref):
    """Новые настройки с кнопкой ref в конце панели title (панели нет — создаётся). False во втором
    значении — кнопка там уже была (или панелей уже MAX_PANELS)."""
    data = normalize(data)
    if _clean_ref(ref) is None:
        return data, False
    panel = _panel_by_title(data, title)
    if panel is None and len(data[u"panels"]) >= MAX_PANELS:
        return data, False
    if panel is None:
        panel = {u"title": _text(title), u"buttons": []}
        data[u"panels"].append(panel)
    if any(button_key(r) == button_key(ref) for r in panel[u"buttons"]):
        return data, False
    panel[u"buttons"].append(_clean_ref(ref))
    return normalize(data), True


def move(items, index, step):
    """Сдвинуть элемент списка на step позиций (на месте); новый индекс."""
    if not 0 <= index < len(items):
        return index
    new = min(max(index + step, 0), len(items) - 1)
    if new != index:
        items.insert(new, items.pop(index))
    return new


def move_to_gap(items, index, at):
    """Insert at the gap numbered before the dragged item leaves the list."""
    if at > index:
        at -= 1
    return move(items, index, at - index)


def reorder_button(data, title, source, target, after):
    """Resolve both buttons in the saved panel, including any hidden entries."""
    panel = _panel_by_title(data, title)
    if panel is None:
        return False
    buttons = panel[u"buttons"]
    item = find_entry(buttons, source)
    anchor = find_entry(buttons, target)
    if item is None or anchor is None:
        return False
    index = buttons.index(item)
    return move_to_gap(buttons, index, buttons.index(anchor) + int(after)) != index
