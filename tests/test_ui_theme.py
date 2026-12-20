# -*- coding: utf-8 -*-
"""Theme selection without importing WPF; native rendering is checked in Revit."""
import sys
from types import ModuleType

import pytest

from lowlife import ui_theme


@pytest.mark.parametrize('revit_theme', ['Dark', 'Light'])
def test_revit_theme_has_priority_over_windows(monkeypatch, revit_theme):
    for name in ('pyrevit', 'pyrevit.revit', 'pyrevit.revit.ui'):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    sys.modules['pyrevit.revit.ui'].get_current_theme = lambda: revit_theme
    registry = ModuleType('winreg')

    def unexpected_registry_access(*args):
        pytest.fail('Windows preference must not override Revit')

    registry.OpenKey = unexpected_registry_access
    monkeypatch.setitem(sys.modules, 'winreg', registry)
    assert ui_theme.current_theme() == revit_theme.lower()


@pytest.mark.parametrize('windows_light, expected', [(0, 'dark'), (1, 'light')])
def test_standalone_uses_windows_app_theme_and_closes_registry(monkeypatch, windows_light, expected):
    monkeypatch.setitem(sys.modules, 'pyrevit', None)
    registry = ModuleType('winreg')
    registry.HKEY_CURRENT_USER = object()
    handle, closed = object(), []
    registry.OpenKey = lambda root, path: handle
    registry.QueryValueEx = lambda key, name: (windows_light, 4)
    registry.CloseKey = closed.append
    monkeypatch.setitem(sys.modules, 'winreg', registry)
    assert ui_theme.current_theme() == expected
    assert closed == [handle]


def test_missing_windows_preference_has_safe_light_fallback(monkeypatch):
    monkeypatch.setitem(sys.modules, 'pyrevit', None)
    registry = ModuleType('winreg')
    registry.HKEY_CURRENT_USER = object()

    def missing_key(*args):
        raise OSError('not available')

    registry.OpenKey = missing_key
    monkeypatch.setitem(sys.modules, 'winreg', registry)
    assert ui_theme.current_theme() == 'light'


@pytest.mark.parametrize('skin', ['light', 'dark'])
def test_command_and_settings_share_styles_and_named_controls(skin):
    import io
    import os
    from xml.etree import ElementTree
    path = os.path.join(os.path.dirname(ui_theme.RESOURCE_PATH), 'command_pane.xaml')
    with io.open(path, encoding='utf-8') as stream:
        source = stream.read()
    for key, colour in ui_theme.PALETTES[skin].items():
        source = source.replace('@' + key + '@', colour)
    assert '@' not in source
    page = ElementTree.fromstring(source)
    x = '{http://schemas.microsoft.com/winfx/2006/xaml}'
    names = {node.get(x + 'Name') for node in page.iter()}
    assert {'banner', 'brand', 'tagline', 'count', 'searchBar', 'search', 'clear', 'label'} <= names
    assert {'Section', 'Command'} <= {node.get(x + 'Key') for node in page.iter()}


@pytest.mark.parametrize('cancel', [True, False])
def test_export_settings_round_trip(monkeypatch, cancel):
    from lowlife import export_rename as export
    from lowlife.settings_core import TextSettings

    saved = []
    config = dict(export.DEFAULTS, trigger_substrings=[u'Экспорт', u'PDF'],
                  extensions=['.pdf'], from_token=u' X ', to_token=u'',
                  last_seen_command=u'last', last_folder=u'folder')

    def edit(editor, values, allow_transfer):
        assert not allow_transfer
        if cancel:
            return None
        text = {field.key: field.display(values[field.key]) for field in editor.fields}
        text['extensions'] = 'PDF, dwg, '
        text['recursive'] = next(f for f in editor.fields if f.key == 'recursive').display(True)
        parsed, errors = editor.parse_form(text)
        assert not errors
        return parsed

    monkeypatch.setattr(export, 'forms', object())
    monkeypatch.setattr(export, 'load_config', lambda: dict(config))
    monkeypatch.setattr(export, 'save_config', saved.append)
    monkeypatch.setattr(TextSettings, 'show_settings_form', edit)
    export.configure()
    assert saved == ([] if cancel else [dict(config, recursive=True, extensions=['.pdf', '.dwg'])])


@pytest.mark.parametrize('caption, role', [
    (u'Запустить', 'primary'), (u'Выбрать', 'primary'), (u'Создать общую цепь', 'primary'),
    (u' Apply ', 'primary'), (u'Удалить', 'danger'), (u'Cancel', 'neutral'),
    (u'Импорт', 'transfer'), (u'Настройки', 'secondary'),
])
def test_command_button_roles_survive_ironpython_source_encoding(monkeypatch, caption, role):
    from lowlife import i18n
    monkeypatch.setattr(i18n, '_LATIN1_SOURCE', True)
    assert ui_theme.button_role(caption) == role
    assert ui_theme.button_role(caption.encode('utf-8').decode('latin-1')) == role


def test_window_palette_covers_dynamic_brushes():
    import io
    import os
    import re
    from xml.etree import ElementTree
    root = os.path.dirname(os.path.dirname(os.path.dirname(ui_theme.RESOURCE_PATH)))
    paths = [os.path.join(folder, name)
             for folder, _, names in os.walk(root)
             for name in names if name.endswith('.xaml')]
    assert ui_theme.RESOURCE_PATH in paths
    for path in paths:
        with io.open(path, encoding='utf-8') as stream:
            source = stream.read()
        ElementTree.fromstring(source)
        keys = set(re.findall(r'{DynamicResource LowLife\.(\w+)}', source))
        for palette in ui_theme.PALETTES.values():
            assert not (keys - set(palette) - {'CornerRadius'})


@pytest.mark.parametrize('answer, flags, expected', [
    (True, {}, True),
    (False, dict(yes=True, no=True, ok=False), False),
    (None, dict(cancel=True), False),
    (u'Б', dict(options=[u'А', u'Б']), u'Б'),
    (True, dict(retry=True, ok=False), True),
])
def test_local_dialog_answers(monkeypatch, answer, flags, expected):
    from lowlife import dialogs
    from types import SimpleNamespace
    api = ModuleType('pyrevit.forms')
    api.WPFWindow = object
    monkeypatch.setitem(sys.modules, 'pyrevit', SimpleNamespace(forms=api))
    window = SimpleNamespace(Tag=answer, ShowDialog=lambda: None)
    monkeypatch.setattr(dialogs, '_message', lambda *args: window)
    forms = dialogs.Forms()
    assert forms.alert('test', **flags) == expected
    assert not hasattr(api, 'alert')
    if not expected or not flags:
        with pytest.raises(SystemExit):
            forms.alert('test', exitscript=True, **flags)
    else:
        assert forms.alert('test', exitscript=True, **flags) == expected


def test_local_dialog_choices_preserve_option_values():
    from lowlife import dialogs
    assert dialogs._choices(True, False, False, False, False, ['A', 'B']) == [
        ('A', 'A'), ('B', 'B')]
    choices = dialogs._choices(True, False, True, True, False, None)
    assert [value for label, value in choices] == [False, True]


def test_brand_caption_in_both_languages(monkeypatch):
    from lowlife import about, i18n
    monkeypatch.setattr(i18n, 'current', lambda: i18n.RU)
    assert i18n.tr(about.TAGLINE) == u'Проектировать слаботочку теперь не так больно'
    monkeypatch.setattr(i18n, 'current', lambda: i18n.EN)
    assert i18n.tr(about.TAGLINE) == 'Making low-voltage design suck less.'
