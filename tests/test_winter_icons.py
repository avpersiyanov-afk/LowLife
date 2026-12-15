# -*- coding: utf-8 -*-
from datetime import date
from pathlib import Path

import pytest

from lowlife import winter_icons as winter, ribbon_language


class Button:
    Image = 'small'
    LargeImage = 'large'

    def get_rvtapi_object(self):
        return self

    def set_icon(self, path, icon_size):
        self.Image = Path(path).name
        if not Path(path).read_bytes():
            raise ValueError('decode failed')
        self.LargeImage = icon_size


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(winter.settings_core, 'settings_folder', lambda: str(tmp_path))
    monkeypatch.setattr(winter.ui_theme, 'current_theme', lambda: 'dark')
    return tmp_path


def test_cutoff_and_opt_out(folder):
    assert winter.decorator(date(2027, 1, 19))
    assert winter.decorator(date(2027, 1, 20)) is None
    assert winter.decorator(date(2027, 12, 31)) is None
    (folder / 'LowLifeWinter.off').touch()
    assert winter.decorator(date(2027, 1, 19)) is None


def test_missing_corrupt_and_themes(folder, monkeypatch):
    item = Button()
    apply = winter.decorator(date(2027, 1, 19))
    (folder / 'icon.dark.png').touch()
    (folder / 'winter.png').write_bytes(b'light')
    apply(item, str(folder))
    assert item.Image == 'small'
    dark = folder / 'winter.dark.png'
    dark.touch()
    apply(item, str(folder))
    assert (item.Image, item.LargeImage) == ('small', 'large')
    dark.write_bytes(b'dark')
    apply(item, str(folder))
    assert (item.Image, item.LargeImage) == ('winter.dark.png', 32)
    monkeypatch.setattr(winter.ui_theme, 'current_theme', lambda: 'light')
    winter.decorator(date(2027, 1, 19))(item, str(folder))
    assert item.Image == 'winter.png'
    (folder / 'icon.dark.png').unlink()
    apply(item, str(folder))
    assert item.Image == 'winter.png'


def test_assets():
    image = pytest.importorskip('PIL.Image')
    tab = Path(__file__).resolve().parents[1] / 'LowLife.tab'
    indexed = {Path(p) for _, buttons in ribbon_language.panel_index().values()
               for p in buttons.values()}
    originals = set(tab.rglob('icon*.png'))
    assert originals and {p.parent for p in originals} <= indexed
    assert set(tab.rglob('winter*.png')) == {
        p.with_name(p.name.replace('icon', 'winter')) for p in originals}
    for path in originals:
        festive = path.with_name(path.name.replace('icon', 'winter'))
        for p in (path, festive):
            with image.open(p) as im:
                assert (im.format, im.size, im.mode) == ('PNG', (96, 96), 'RGBA')
                im.verify()
        with image.open(path) as a, image.open(festive) as b:
            assert a.getchannel('A').tobytes() == b.getchannel('A').tobytes()
            assert a.tobytes() != b.tobytes()


def test_idle_failure_keeps_standard_ribbon(monkeypatch):
    class Event:
        def __iadd__(self, callback):
            self.callback = callback
            return self

        def __isub__(self, callback):
            assert self.callback is callback
            return self

    class App:
        Idling = Event()

    def fail():
        raise OSError('settings unavailable')

    calls = []
    monkeypatch.setattr(winter, 'decorator', fail)
    monkeypatch.setattr(ribbon_language, 'apply_language', lambda **kw: calls.append(kw))
    app = App()
    ribbon_language.restore_on_idle(app)
    app.Idling.callback(None, None)
    app.Idling.callback(None, None)
    assert calls == [dict(capture=True, decorate=None)]


def test_snow_options_never_replace_png(folder, monkeypatch):
    from lowlife import ribbon_snow
    monkeypatch.setattr(winter, 'in_season', lambda *args: True)
    (folder / 'winter.png').write_bytes(b'winter')
    assert not ribbon_snow.enabled()
    (folder / 'LowLifeSnow.on').touch()
    assert ribbon_snow.enabled()
    item = Button()
    winter.decorator()(item, str(folder))
    assert (item.Image, item.LargeImage) == ('winter.png', 32)
    monkeypatch.setattr(ribbon_snow, 'restart', ribbon_snow.enabled)
    assert ribbon_snow.set_enabled(False)
    assert not ribbon_snow.enabled()
    assert ribbon_snow.set_enabled(True)
    assert ribbon_snow.enabled()
    flag = folder / 'LowLifeSnow.off'
    flag.touch()
    assert not ribbon_snow.enabled()
    flag.unlink()
    monkeypatch.setattr(winter, 'in_season', lambda: False)
    assert not ribbon_snow.enabled()


def test_snow_pauses_and_reuses_overlay(monkeypatch):
    from lowlife import ribbon_snow as snow
    from types import SimpleNamespace
    from unittest.mock import Mock
    tab = SimpleNamespace(Title='LowLife', Id='LowLife')
    ribbon = SimpleNamespace(ActiveTab=tab, IsVisible=True, IsArrangeValid=True)
    session = snow._Session(ribbon, None)
    boxes = [(0, 0, 32)]
    remove = Mock()
    attach = Mock(return_value=remove)
    monkeypatch.setattr(snow, '_images', lambda: [])
    monkeypatch.setattr(snow, '_boxes', lambda *args: tuple(boxes))
    monkeypatch.setattr(snow, '_attach', attach)
    session.tick(None, None)
    boxes[0] = (5, 0, 16)
    session.tick(None, None)
    attach.assert_not_called()
    for _ in range(10):
        session.tick(None, None)
    attach.assert_called_once_with(ribbon, tuple(boxes))
    session.pause()
    remove.assert_called_once()
    session.tick(None, None)
    attach.assert_called_once()
    session.tick(None, None)
    assert attach.call_count == 2
    tab.Id = tab.Title = 'Other'
    session.tick(None, None)
    assert remove.call_count == 2
    assert session.images is None


def test_snow_reload_disposes_old_session(monkeypatch):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock
    from lowlife import ribbon_snow as snow

    class Event:
        def __isub__(self, handler):
            self.removed = handler
            return self

    timer = SimpleNamespace(Tick=Event(), Stop=Mock())
    ribbon = SimpleNamespace(SizeChanged=Event())
    session = snow._Session(ribbon, timer)
    remove = Mock()
    session.remove = remove
    state = {snow._KEY: session}
    domain = SimpleNamespace(GetData=state.get, SetData=state.__setitem__)
    system = SimpleNamespace(AppDomain=SimpleNamespace(CurrentDomain=domain), TimeSpan=None)
    monkeypatch.setitem(sys.modules, 'System', system)
    monkeypatch.setattr(snow, 'enabled', lambda: False)
    snow.restart()
    snow.restart()
    timer.Stop.assert_called_once()
    remove.assert_called_once()
    assert timer.Tick.removed == session.tick
    assert ribbon.SizeChanged.removed == session.pause
    assert state[snow._KEY] is None


def test_all_panels_by_folder_name(monkeypatch):
    import sys
    from types import SimpleNamespace
    from lowlife import i18n

    class Container(list):
        def __init__(self, name, items):
            list.__init__(self, items)
            self.name = name

        def get_rvtapi_object(self):
            return self

    panels = []
    for folder, buttons in ribbon_language.panel_index().values():
        items = [Container(name, []) for name in buttons]
        panels.append(Container(Path(folder).stem, items))
    tab = Container('LowLife', panels)
    other = Container('Other', panels)
    ui = SimpleNamespace(get_pyrevit_tabs=lambda: [tab, other])
    monkeypatch.setitem(sys.modules, 'pyrevit.coreutils.ribbon',
                        SimpleNamespace(get_current_ui=lambda: ui))
    monkeypatch.setattr(ribbon_language, '_originals', dict)
    visited = []
    ribbon_language.apply_language(i18n.RU, capture=True,
                                   decorate=lambda item, folder: visited.append(Path(folder)))
    root = Path(__file__).resolve().parents[1] / 'LowLife.tab'
    expected = set(root.rglob('*.pushbutton')) | set(root.rglob('*.combobox'))
    assert set(visited) == expected
    assert len(visited) == len(expected)
    assert all((folder / 'winter.png').exists() for folder in expected)


def test_preserve_medium_icon_size(folder):
    from types import SimpleNamespace
    item = Button()
    item.LargeImage = SimpleNamespace(Width=24)
    (folder / 'winter.png').write_bytes(b'winter')
    winter.decorator(date(2027, 1, 19))(item, str(folder))
    assert item.LargeImage == 24


def test_snow_boxes_exclude_hidden_and_clipped(monkeypatch):
    import sys
    from types import SimpleNamespace
    from lowlife import ribbon_snow as snow
    monkeypatch.setitem(sys.modules, 'System.Windows', SimpleNamespace(Point=lambda x, y: (x, y)))
    ribbon = SimpleNamespace(ActualWidth=140, ActualHeight=100)

    def image(x, size, visible=True):
        return SimpleNamespace(IsVisible=visible, IsArrangeValid=True,
                               ActualWidth=size, ActualHeight=size,
                               TranslatePoint=lambda p, root: SimpleNamespace(X=x, Y=10))

    images = [image(10, 16), image(35, 32), image(70, 32, False),
              image(100, 8), image(-2, 16), image(120, 32)]
    assert snow._boxes(ribbon, images) == ((10, 10, 16), (35, 10, 32))
