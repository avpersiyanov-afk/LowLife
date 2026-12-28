# -*- coding: utf-8 -*-
"""Тесты для lowlife.ribbon_catalog — список панелей/кнопок для окна «Обратная связь»."""

import io
import os

from lowlife import ribbon_catalog


def _write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text)


def test_titles_and_layout_order(tmpdir):
    root = str(tmpdir)
    _write(root, "LowLife.tab/bundle.yaml", u"layout:\n  - B\n  - A\n")
    _write(root, "LowLife.tab/A.panel/bundle.yaml", u"title: Панель А\n")
    _write(root, "LowLife.tab/A.panel/One.pushbutton/bundle.yaml", u"title: Первая\ntooltip: x\n")
    _write(root, "LowLife.tab/B.panel/bundle.yaml",
           u"title: 'Панель Б'\ntooltip: t\nlayout:\n  - Zed\n  - Alpha\n")
    _write(root, "LowLife.tab/B.panel/Alpha.pushbutton/script.py",
           u'# -*- coding: utf-8 -*-\n__title__ = u"Цепи\\nшлейфов"\n')
    _write(root, "LowLife.tab/B.panel/Zed.pushbutton/bundle.yaml", u"title: >-\n  Длинная\n  подпись\n")
    _write(root, "LowLife.tab/B.panel/Extra.pushbutton/script.py", u"pass\n")
    assert ribbon_catalog.list_panels(root) == [
        (u"Панель Б", [u"Длинная подпись", u"Цепи шлейфов"]),  # Extra нет в layout — pyRevit её не строит
        (u"Панель А", [u"Первая"]),
    ]


def test_localized_panel_list_preserves_original_order_and_values(tmpdir):
    root = str(tmpdir)
    _write(root, 'LowLife.tab/A.panel/bundle.yaml', u'title: Панель\ntitle_en: Panel\n')
    _write(root, 'LowLife.tab/A.panel/Actions.stack/One.pushbutton/bundle.yaml',
           u'title: Первая\ntitle_en: First\n')
    _write(root, 'LowLife.tab/A.panel/Actions.stack/Two.pushbutton/bundle.yaml', u'title: Вторая\n')
    raw = ribbon_catalog.list_panels(root)
    assert raw == [(u'Панель', [u'Первая', u'Вторая'])]
    assert ribbon_catalog.list_panels(root, lang='en') == [(u'Panel', [u'First', u'Вторая'])]
    assert ribbon_catalog.list_panels(root) == raw


def test_stack_expanded_and_empty_panel_skipped(tmpdir):
    root = str(tmpdir)
    _write(root, "LowLife.tab/_Themes.panel/Theme.combobox/bundle.yaml", u"title: Тема\n")
    _write(root, "LowLife.tab/S.panel/Group.stack/X.pushbutton/bundle.yaml", u"title: Икс\n")
    _write(root, "LowLife.tab/S.panel/Group.stack/Y.pushbutton/bundle.yaml", u"title: Игрек\n")
    _write(root, "LowLife.tab/Empty.panel/bundle.yaml", u"title: Пусто\n")
    assert ribbon_catalog.list_panels(root) == [
        (u"Themes", [u"Тема"]),
        (u"S", [u"Икс", u"Игрек"]),
    ]


def test_skud_panel_starts_with_five_access_point_commands():
    buttons = ribbon_catalog.list_buttons()
    skud = [b for b in buttons if b["panel"] == "SKUD"]
    assert [b["button"] for b in skud[:5]] == [
        "BuildSecurityCircuits", "MarkSecurityDevices", "CircuitNoteToGeneric",
        "BuildSecuritySchematic", "InspectSecurity",
    ]
    assert [b["title"] for b in skud[:5]] == [
        u"Цепи СКУД", u"Маркировка устройств СКУД", u"Примечания цепей",
        u"Схема СКУД", u"Диагностика СКУД",
    ]
    assert skud[0]["title_en"] == u"ACS circuits"
    assert len({b["button"] for b in skud}) == len(skud)
    assert any(b["panel"] == "CircuitsSKUD" and b["button"] == "BuildCircuitsSKUD"
               for b in buttons)


def test_real_extension_lists_feedback_button():
    panels = dict(ribbon_catalog.list_panels())
    assert u"О программе" in panels[u"LowLife"]
    assert u"Обратная связь" in panels[u"LowLife"]
    assert all(buttons for buttons in panels.values())


def test_lowlife_stack_buttons_have_explicit_captions():
    root = os.path.join(ribbon_catalog.extension_root(), u"LowLife.tab", u"_Themes.panel")
    stacks = {
        u"Actions.stack": (u"About.pushbutton", u"Search.pushbutton", u"MyPanels.pushbutton"),
        u"Help.stack": (u"Feedback.pushbutton", u"Language.pushbutton"),
    }
    for stack, names in stacks.items():
        layout = ribbon_catalog.read_bundle(os.path.join(root, stack))[1]
        assert len(layout) <= 3  # Revit AddStackedItems supports at most three items.
        for name in names:
            bundle = ribbon_catalog.raw_bundle_text(os.path.join(root, stack, name))
            assert bundle[u"title"]


def _entry(title, panel_title=u"П", tooltip=u"", path=(u"B",)):
    return {u"panel": u"P", u"panel_title": panel_title, u"button": path[-1], u"path": list(path),
            u"title": title, u"tooltip": tooltip}


def test_list_buttons_fields_pulldown_and_combobox(tmpdir):
    root = str(tmpdir)
    _write(root, "LowLife.tab/A.panel/bundle.yaml", u"title: Панель А\n")
    _write(root, "LowLife.tab/A.panel/One.pushbutton/bundle.yaml",
           u"title: Первая\ntooltip: |\n  Строка один\n  строка два\n")
    _write(root, "LowLife.tab/A.panel/Two.pushbutton/script.py",
           u'__title__ = u"Вторая"\n__doc__ = u"Из скрипта"\n')
    _write(root, "LowLife.tab/A.panel/More.pulldown/Inner.pushbutton/bundle.yaml", u"title: Внутри\n")
    _write(root, "LowLife.tab/A.panel/Theme.combobox/bundle.yaml", u"title: Тема\n")
    buttons = ribbon_catalog.list_buttons(root)
    assert [(b[u"title"], b[u"path"], b[u"tooltip"]) for b in buttons] == [
        (u"Внутри", [u"More", u"Inner"], u""),
        (u"Первая", [u"One"], u"Строка один строка два"),
        (u"Вторая", [u"Two"], u"Из скрипта"),
    ]
    assert all(b[u"panel"] == u"A" and b[u"panel_title"] == u"Панель А" for b in buttons)


def test_search_ranking_and_normalization():
    entries = [
        _entry(u"Длина линий", tooltip=u"считает цепи"),
        _entry(u"Цепи СКС", panel_title=u"Цепи СКС"),
        _entry(u"Лоток СБ", panel_title=u"Лестничный лоток"),
        _entry(u"Синхронизация цепей"),
        _entry(u"Счёт"),
    ]
    titles = lambda q: [e[u"title"] for e in ribbon_catalog.search(entries, q)]
    assert titles(u"") == [e[u"title"] for e in entries]
    # начало подписи → подпись → (панель) → подсказка
    assert titles(u"ЦЕПИ") == [u"Цепи СКС", u"Синхронизация цепей", u"Длина линий"]
    assert titles(u"сб лестн") == [u"Лоток СБ"]
    assert titles(u"счет") == [u"Счёт"]
    assert titles(u"wtgb crc") == [u"Цепи СКС"]  # набрано в английской раскладке
    assert titles(u"нет такого") == []


def test_search_part_of_word_and_both_layouts():
    entries = [
        _entry(u"DWG в чертёжный вид"),
        _entry(u"Синхронизация цепей"),
    ]
    titles = lambda q: [e[u"title"] for e in ribbon_catalog.search(entries, q)]
    assert titles(u"хрон") == [u"Синхронизация цепей"]  # часть слова
    assert titles(u"вцп") == [u"DWG в чертёжный вид"]  # «dwg» в русской раскладке
    assert titles(u"cby[h") == [u"Синхронизация цепей"]  # «синхр» в английской
