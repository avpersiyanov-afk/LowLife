# -*- coding: utf-8 -*-
"""Тесты для lowlife.panel_themes — темы ленты (комбобокс «Тема» на
панели LowLife)."""

import os
import sys
import types

import pytest

from lowlife import panel_themes

TAB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "LowLife.tab")
_BUTTON_KINDS = ("pushbutton", "pulldown", "splitbutton", "splitpushbutton",
                 "smartbutton", "linkbutton", "urlbutton", "combobox", "stack")


def _registered():
    return set(ref for refs in panel_themes.THEMES.values() for ref in refs)


def test_every_button_of_a_themed_panel_is_registered():
    # кнопку, забытую в THEMES, apply_theme прячет при любой теме
    refs = _registered()
    missing = []
    for panel in sorted(set(p for p, _ in refs)):
        folder = os.path.join(TAB, panel + ".panel")
        for name in os.listdir(folder):
            base, _dot, kind = name.rpartition(".")
            if kind in _BUTTON_KINDS and (panel, base) not in refs:
                missing.append((panel, base))
    assert missing == []


def test_every_registered_button_exists():
    stale = [(p, b) for p, b in _registered()
             if not any(os.path.isdir(os.path.join(TAB, p + ".panel", b + "." + k))
                        for k in _BUTTON_KINDS)]
    assert stale == []


def test_theme_names_match_combobox_members():
    with open(os.path.join(TAB, "_Themes.panel", "ThemeSelector.combobox", "bundle.yaml"),
              encoding="utf-8") as f:
        text = f.read().split("members_en:")[0]  # английские подписи — отдельный блок (lowlife.ribbon_language)
        ids = [line.split(":", 1)[1].strip() for line in text.splitlines() if line.strip().startswith("- id:")]
    assert sorted(ids) == sorted(panel_themes.THEMES)
    assert sorted(panel_themes.THEME_NAMES) == sorted(panel_themes.THEMES)


@pytest.fixture
def appdata(tmpdir, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmpdir))
    monkeypatch.setattr(panel_themes, "_STORE", None)
    return tmpdir


class Event(list):
    def __iadd__(self, handler):
        self.append(handler)
        return self

    def __isub__(self, handler):
        self.remove(handler)
        return self


@pytest.fixture
def startup(appdata, monkeypatch):
    import lowlife

    app = types.SimpleNamespace(Idling=Event(), ready=False)
    calls = []
    commands = types.SimpleNamespace(
        waiting_for_host=lambda sender: not app.ready,
        switch=lambda sender, enabled, remember, theme: calls.append(
            ('window', enabled, remember, theme)))
    monkeypatch.setattr(lowlife, 'command_pane', commands, raising=False)
    monkeypatch.setattr(panel_themes, 'restore_theme',
                        lambda sender, name: calls.append(('ribbon', name)))
    panel_themes.save_selected('SCS')
    return app, calls


@pytest.mark.parametrize('enabled', [True, False])
def test_ready_window_or_ribbon_restored_on_first_idle(startup, enabled):
    app, calls = startup
    app.ready = enabled
    panel_themes.save_window(enabled)
    panel_themes.restore_on_idle(app)
    app.Idling[0](app, None)
    assert not app.Idling
    assert calls == ([('window', True, False, 'SCS')] if enabled else [('ribbon', 'SCS')])


@pytest.mark.parametrize('keep_window', [True, False])
def test_window_waits_for_revit_pane_without_blocking_ribbon(startup, keep_window):
    app, calls = startup
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[0]
    idle(app, None)
    idle(app, None)
    assert calls == [('ribbon', 'SCS')]
    assert app.Idling == [idle]

    # Changes made on the ribbon while waiting take precedence over startup.
    panel_themes.save_selected('ACS')
    panel_themes.save_window(keep_window)
    app.ready = True
    idle(app, None)
    idle(app, None)  # Some pyRevit engines can still invoke the old delegate.
    assert not app.Idling
    assert calls[1:] == ([('window', True, False, 'ACS')] if keep_window else [])


@pytest.fixture
def reload_engine(monkeypatch, startup):
    """Separate module globals, same Revit process and preferences."""
    import importlib.util
    data = {}
    domain = types.SimpleNamespace(GetData=data.get, SetData=data.__setitem__)
    system = types.SimpleNamespace(AppDomain=types.SimpleNamespace(CurrentDomain=domain))
    monkeypatch.setitem(sys.modules, 'System', system)
    spec = importlib.util.spec_from_file_location('reloaded_themes', panel_themes.__file__)
    other = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(other)
    other.restore_theme = panel_themes.restore_theme
    return other


def test_disable_before_host_cancels_wait_across_engines(startup, reload_engine, monkeypatch):
    import lowlife
    app, calls = startup
    probes = []
    monkeypatch.setattr(lowlife.command_pane, 'waiting_for_host',
                        lambda sender: probes.append(app.ready) or not app.ready)
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[0]
    idle(app, None)
    assert app.Idling == [idle]
    reload_engine.save_selected('ACS')
    assert reload_engine.save_window(False)
    assert not app.Idling
    idle(app, None)  # Host still missing. A queued callback must do nothing.
    assert probes == [False]
    assert panel_themes.load_selected() == 'ACS'
    app.ready = True
    reload_engine.save_window(True)
    idle(app, None)
    assert calls == [('ribbon', 'SCS')]


@pytest.mark.parametrize('first_idle', [False, True])
def test_reload_replaces_restore_even_with_new_app(startup, reload_engine, monkeypatch, first_idle):
    app, calls = startup
    releases = []
    for engine, name in [(panel_themes, 'old'), (reload_engine, 'new')]:
        monkeypatch.setattr(engine, 'guard_window_reload',
                            lambda name=name: lambda: releases.append(name))
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    old = app.Idling[0]
    if first_idle:
        old(app, None)
    new_app = types.SimpleNamespace(Idling=Event())
    reload_engine.save_selected('ACS')
    reload_engine.restore_on_idle(new_app)
    assert not app.Idling and len(new_app.Idling) == 1
    assert releases == ['old']
    current = new_app.Idling[0]
    old(app, None)
    current(new_app, None)
    assert new_app.Idling == [current]
    reload_engine.save_selected('SOT')
    app.ready = True
    old(app, None)
    current(new_app, None)
    current(new_app, None)
    assert not new_app.Idling
    assert releases == ['old', 'new']
    initial = [('ribbon', 'SCS')] if first_idle else []
    assert calls == initial + [('ribbon', 'ACS'), ('window', True, False, 'SOT')]


def test_disable_before_first_idle_still_restores_ribbon(startup):
    app, calls = startup
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    assert panel_themes.save_window(False)
    app.Idling[0](app, None)
    assert not app.Idling and calls == [('ribbon', 'SCS')]


def test_failed_disable_keeps_wait_and_does_not_poll_json(startup, monkeypatch):
    app, calls = startup
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[0]
    idle(app, None)
    store = panel_themes._store()
    monkeypatch.setattr(store, 'update', lambda values: False)
    assert not panel_themes.save_window(False)
    reads = []
    read = store.read
    monkeypatch.setattr(store, 'read', lambda: reads.append(True) or read())
    for _ in range(10):
        idle(app, None)
    assert app.Idling == [idle] and not reads
    app.ready = True
    idle(app, None)
    assert not app.Idling
    assert calls == [('ribbon', 'SCS'), ('window', True, False, 'SCS')]


def test_active_pane_stops_wait_even_before_host(startup, monkeypatch):
    app, calls = startup
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[0]
    idle(app, None)
    monkeypatch.setattr(panel_themes, 'active_window', lambda: object())
    idle(app, None)
    assert not app.Idling and calls == [('ribbon', 'SCS')]


@pytest.mark.parametrize('replace', [False, True])
def test_update_inside_idling_defers_restore_until_after_reload(
        startup, reload_engine, monkeypatch, replace):
    from lowlife import ribbon_language
    app, calls = startup
    pending = []

    class BusyIdle(Event):
        def __iadd__(self, handler):
            raise RuntimeError("Can not subscribe to an event during execution of that event!")

    class External:
        def __init__(self, handler):
            self.handler = handler
            self.disposed = False

        def Raise(self):
            pending.append(self)
            return 'accepted'

        def Dispose(self):
            self.disposed = True

    api = types.SimpleNamespace(IExternalEventHandler=object,
                                ExternalEvent=types.SimpleNamespace(Create=External),
                                ExternalEventRequest=types.SimpleNamespace(Accepted='accepted'))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.UI', api)
    app.Idling = BusyIdle()
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    ribbon_language.restore_on_idle(app)
    assert len(pending) == 2 and not calls
    app.Idling = Event()
    if replace:
        reload_engine.save_selected('ACS')
        reload_engine.restore_on_idle(app)
    for event in pending:
        event.handler.Execute(app)
        assert event.disposed
    assert len(app.Idling) == 2
    app.ready = True
    monkeypatch.setattr(ribbon_language, 'apply_language', lambda **kw: calls.append('lang'))
    for handler in list(app.Idling):
        handler(app, None)
    assert not app.Idling
    assert calls == [('window', True, False, 'ACS' if replace else 'SCS'), 'lang']


def test_reload_waits_again_if_active_window_lost_its_host(startup, reload_engine, monkeypatch):
    app, calls = startup
    pane = types.SimpleNamespace(active=True)
    sys.modules['System'].AppDomain.CurrentDomain.SetData(panel_themes.WINDOW_KEY, pane)
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    app.Idling[0](app, None)
    assert not pane.active and calls == [('ribbon', 'SCS')]
    app.ready = True
    app.Idling[0](app, None)
    assert not app.Idling and calls[-1] == ('window', True, False, 'SCS')


@pytest.mark.parametrize('becomes_ready', [False, True])
def test_restore_retries_failed_show_with_ribbon_available(startup, monkeypatch, becomes_ready):
    import lowlife
    app, calls = startup
    app.ready = True
    panel_themes.save_window(True)

    def show(sender, enabled, remember, theme):
        assert enabled and not remember
        calls.append(theme)
        return becomes_ready and len(calls) == 2

    monkeypatch.setattr(lowlife.command_pane, 'switch', show)
    panel_themes.restore_on_idle(app)
    for _ in range(5):
        for callback in list(app.Idling):
            callback(app, None)
    assert not app.Idling and panel_themes.window_enabled()
    assert calls == ['SCS'] * (2 if becomes_ready else 3)


def test_reload_after_failed_subscription_releases_guard(startup, reload_engine, monkeypatch):
    app, calls = startup
    releases = []
    monkeypatch.setattr(panel_themes, 'guard_window_reload',
                        lambda: lambda: releases.append(True))
    with pytest.raises(TypeError):
        panel_themes.restore_on_idle(types.SimpleNamespace(Idling=None))
    reload_engine.restore_on_idle(app)
    app.Idling[0](app, None)
    assert releases == [True] and not app.Idling
    assert calls == [('ribbon', 'SCS')]


def test_reload_inert_delegate_after_failed_detach(startup, reload_engine):
    class StickyEvent(Event):
        def __isub__(self, handler):
            raise RuntimeError("engine retained delegate")

    app, calls = startup
    app.Idling = StickyEvent()
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    old = app.Idling[0]
    old(app, None)
    reload_engine.restore_on_idle(app)
    app.ready = True
    for _ in range(2):
        for callback in list(app.Idling):
            callback(app, None)
    assert calls == [('ribbon', 'SCS'), ('window', True, False, 'SCS')]
    assert sys.modules['System'].AppDomain.CurrentDomain.GetData(panel_themes._RESTORE_KEY) is None


def test_wait_rechecks_settings_written_outside_engine_at_readiness(startup):
    app, calls = startup
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[0]
    idle(app, None)
    assert panel_themes._store().update({'window': False})
    app.ready = True
    idle(app, None)
    assert not app.Idling and calls == [('ribbon', 'SCS')]


def test_wait_error_detaches_only_own_handler(startup, monkeypatch):
    import lowlife
    app, calls = startup
    other = object()
    app.Idling.append(other)
    panel_themes.save_window(True)
    panel_themes.restore_on_idle(app)
    idle = app.Idling[1]
    idle(app, None)

    def fail(sender):
        raise RuntimeError("host unavailable")

    monkeypatch.setattr(lowlife.command_pane, 'waiting_for_host', fail)
    idle(app, None)
    assert app.Idling == [other]
    assert calls == [('ribbon', 'SCS')]


def test_first_idle_can_hide_previously_active_pane(startup, monkeypatch):
    app, calls = startup
    monkeypatch.setattr(panel_themes, 'active_window', lambda: object())
    monkeypatch.setattr(panel_themes, 'guard_window_reload', lambda: None)
    panel_themes.save_window(False)
    panel_themes.restore_on_idle(app)
    app.Idling[0](app, None)
    assert not app.Idling and calls == [('window', False, False, 'SCS')]


def test_window_reload_keeps_only_controls_until_release(monkeypatch):
    from lowlife import ribbon_focus

    def strip(name):
        return types.SimpleNamespace(Source=types.SimpleNamespace(Id=name, Title=name),
                                     IsVisible=True, IsVisibleChanged=Event())

    class Panels(list):
        CollectionChanged = Event()

    controls, tools, added = strip('_Themes'), strip('Tools'), strip('SCS')
    panels = Panels([controls, tools])
    tab = types.SimpleNamespace(Panels=panels)
    monkeypatch.setattr(ribbon_focus, 'lowlife_tab', lambda: (None, tab))
    monkeypatch.setattr(panel_themes, 'active_window', lambda: None)
    assert panel_themes.guard_window_reload() is None
    assert tools.IsVisible
    monkeypatch.setattr(panel_themes, 'active_window', lambda: object())
    release = panel_themes.guard_window_reload()
    panels.CollectionChanged[0](panels, types.SimpleNamespace(NewItems=[added]))
    tools.IsVisible = True
    tools.IsVisibleChanged[0](tools, None)
    assert controls.IsVisible and not tools.IsVisible and not added.IsVisible
    release()
    assert not panels.CollectionChanged and not tools.IsVisibleChanged and not added.IsVisibleChanged


def test_window_mode_preserves_theme(appdata):
    assert not panel_themes.window_enabled()
    panel_themes.save_selected("SCS")
    assert panel_themes.save_window(True)
    assert panel_themes.load_selected() == "SCS"
    panel_themes.save_selected("ACS")
    assert panel_themes.window_enabled()
    assert panel_themes.save_window(False)
    assert not panel_themes.window_enabled()
    assert panel_themes.load_selected() == "ACS"


def test_command_groups_use_original_buttons_and_custom_panels():
    from lowlife import ribbon_catalog, favorites_core
    entries = ribbon_catalog.list_buttons()
    groups = panel_themes.command_groups(entries, {})
    assert [b for _, _, buttons in groups for b in buttons] == entries
    button = next(e for e in entries if e['button'] == 'PlaceRouteNodes' and e['panel'] == 'SCS')
    custom = {'panels': [{'title': 'Custom', 'buttons': [favorites_core.button_ref(button)]}]}
    mine = panel_themes.command_groups(entries, custom, panel_themes.MINE)
    assert mine[0][1:] == ('Custom', [button])
    assert all(key == '_Themes' for key, _, _ in mine[1:])
    for theme, expected in [('SCS', True), ('Settings', False)]:
        groups = panel_themes.command_groups(entries, custom, theme, button['title'])
        assert any(button in items for _, _, items in groups) == expected


def test_selected_theme_is_remembered(appdata):
    assert panel_themes.load_selected() is None
    panel_themes.save_selected(u"КНК")
    assert panel_themes.load_selected() == u"КНК"
    panel_themes.save_selected(u"нет такой")  # не тема — не сохраняется
    assert panel_themes.load_selected() == u"КНК"


def test_mine_theme_leaves_only_lowlife_and_user_panels():
    # «Моя панель»: все панели LowLife спрятаны (кнопок в теме нет), панели вне THEMES — тоже,
    # кроме панели LowLife со списком тем; ячейки своих панелей пользователя не трогаются
    assert panel_themes.THEMES[panel_themes.MINE] == []
    other = dict(panel_themes._other_panels())
    assert u"_Themes" not in other  # «LowLife» видна всегда
    assert dict(panel_themes._always_visible_panels()) == {u"_Themes": u"LowLife"}
    assert u"Favorites" not in other  # «Создать мою панель» — на панели LowLife
    assert not any(name.startswith(u"MyPanel") for name in other)
    themed = set(p for refs in panel_themes.THEMES.values() for p, _ in refs)
    on_disk = set(n[:-len(".panel")] for n in os.listdir(TAB) if n.endswith(".panel"))
    assert on_disk - themed - set(other) <= set(panel_themes.ALWAYS_VISIBLE) | set(
        n for n in on_disk if n.startswith(u"MyPanel"))


def _layout(folder):
    from lowlife import ribbon_catalog
    return ribbon_catalog.read_bundle(folder)[1]


def test_every_panel_is_in_the_tab_layout():
    # панель, которой нет в layout: вкладки, pyRevit не строит вовсе
    listed = set(_layout(TAB))
    on_disk = set(n[:-len(".panel")] for n in os.listdir(TAB) if n.endswith(".panel"))
    assert sorted(on_disk - listed) == []
    themed = set(p for refs in panel_themes.THEMES.values() for p, _ in refs)
    assert sorted(themed - listed) == []


def test_every_button_is_in_its_container_layout():
    # то же для кнопок внутри панели/стека со своим layout:
    missing = []
    for root, dirs, _files in os.walk(TAB):
        layout = _layout(root) if root != TAB else None
        if not layout:
            continue
        for name in dirs:
            base, _dot, kind = name.rpartition(".")
            if kind in _BUTTON_KINDS and base not in layout:
                missing.append(os.path.relpath(os.path.join(root, name), TAB))
    assert missing == []


def test_legacy_panel_names_match_ribbon_titles():
    assert panel_themes._ribbon_name(u"SCS") == u"СКС"
    assert panel_themes._ribbon_name(u"ToolsCables") == u"Кабели"
    assert panel_themes._ribbon_name(u"LOI") == u"Заполнение LOI"


def test_favorite_panels_are_discovered_separately(tmpdir):
    root = str(tmpdir)
    folder = os.path.join(root, "LowLife.tab", "MyPanel1.panel")
    os.makedirs(folder)
    with open(os.path.join(folder, "bundle.yaml"), "w", encoding="utf-8") as f:
        f.write('title: "My custom panel"\n')
    assert panel_themes._favorite_panels(root) == [(u"MyPanel1", u"My custom panel")]


@pytest.mark.parametrize("use_folder_names", [True, False])
def test_switching_themes_updates_only_lowlife_panels(monkeypatch, use_folder_names):
    writes = []

    class ResizeStyles(int):
        NeverHideText = 2
        NeverCollapsePanel = 8

    original = ResizeStyles(1)
    protected = original | ResizeStyles.NeverHideText | ResizeStyles.NeverCollapsePanel
    resize_writes = []

    class Tracked(object):
        def __setattr__(self, attr, value):
            if attr in ('visible', 'IsVisible'):
                writes.append((self, value))
            if attr == 'ResizeStyle':
                resize_writes.append(self)
                value = ResizeStyles(value)
            object.__setattr__(self, attr, value)

    class AdWindowsPanel(Tracked):
        IsVisible = True
        ResizeStyle = original

    class Button(Tracked):
        def __init__(self, name):
            self.name = name
            self.visible = True

    class Panel(Tracked):
        def __init__(self, folder, title, *buttons):
            self.name = folder if use_folder_names else title
            self.visible = True
            self.adwindows = AdWindowsPanel()
            self.buttons = [Button(name) for name in buttons]

        def __iter__(self):
            return iter(self.buttons)

        def get_adwindows_object(self):
            return self.adwindows

    scs = Panel(u"SCS", u"СКС", u"PlaceRouteNodes", u"SetupParameters")
    circuits = Panel(u"CircuitsSCS", u"Цепи СКС", u"BuildCircuitsSCS")
    favorite = Panel(u"MyPanel1", u"My custom panel")
    notes = Panel(u"Notes", u"Заметки")
    controls = Panel(u"_Themes", u"LowLife")
    unrelated = Panel(u"SCS", u"СКС", u"PlaceRouteNodes")

    class Tab(object):
        def __init__(self, name, *panels):
            self.name = name
            self.visible = False
            self.panels = panels

        def __iter__(self):
            return iter(self.panels)

    other_tab = Tab(u"Other extension", unrelated)
    ll_tab = Tab(u"LowLife", scs, circuits, favorite, notes, controls)

    class UI(object):
        def get_pyrevit_tabs(self):
            return [other_tab, ll_tab]

    ribbon = types.ModuleType("pyrevit.coreutils.ribbon")
    ribbon.get_current_ui = lambda: UI()
    coreutils = types.ModuleType("pyrevit.coreutils")
    coreutils.ribbon = ribbon
    pyrevit = types.ModuleType("pyrevit")
    pyrevit.coreutils = coreutils
    monkeypatch.setitem(sys.modules, "pyrevit", pyrevit)
    monkeypatch.setitem(sys.modules, "pyrevit.coreutils", coreutils)
    monkeypatch.setitem(sys.modules, "pyrevit.coreutils.ribbon", ribbon)
    monkeypatch.setattr(panel_themes, "_favorite_panels",
                        lambda: [(u"MyPanel1", u"My custom panel")])

    panels = [scs, circuits, favorite, notes, controls, unrelated]
    for theme, visible_panels, scs_buttons in [
        (u"SCS", [scs, circuits, notes, controls, unrelated], [True, False]),
        (u"Circuits", [circuits, notes, controls, unrelated], [False, False]),
        (u"Settings", [scs, notes, controls, unrelated], [False, True]),
        (panel_themes.MINE, [favorite, controls, unrelated], [False, False]),
    ]:
        writes[:] = []
        panel_themes.apply_theme(theme)
        assert ll_tab.visible and not other_tab.visible
        # No additions before removals, including custom panels.
        assert [v for _, v in writes] == sorted(v for _, v in writes)
        writes[:] = []
        panel_themes.apply_theme(theme)
        assert not writes
        for panel in panels:
            assert panel.visible == panel.adwindows.IsVisible == (panel in visible_panels)
            assert panel.adwindows.ResizeStyle == (protected if panel is controls else original)
        assert [button.visible for button in scs.buttons] == scs_buttons
        assert circuits.buttons[0].visible == (circuits in visible_panels)
        assert unrelated.buttons[0].visible

    assert resize_writes == [controls.adwindows]
    window = types.SimpleNamespace(select_theme=lambda name: setattr(window, 'theme', name))
    monkeypatch.setattr(panel_themes, 'active_window', lambda: window)
    for name in ('SCS', panel_themes.MINE):
        panel_themes.apply_theme(name)
        assert window.theme == name
        for panel in panels:
            assert panel.visible == panel.adwindows.IsVisible == (panel in (controls, unrelated))
    monkeypatch.setattr(panel_themes, 'active_window', lambda: None)
    panel_themes.apply_theme('SCS')
    assert scs.visible and notes.visible and not favorite.visible
    for theme in panel_themes.THEMES:
        controls.adwindows.ResizeStyle = original
        panel_themes.apply_theme(theme)
        assert controls.adwindows.ResizeStyle == protected
