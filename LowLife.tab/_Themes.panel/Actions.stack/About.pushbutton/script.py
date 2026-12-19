# -*- coding: utf-8 -*-
__title__ = u"О программе"
__doc__ = u"О программе: логотип, версия расширения, поддерживаемые версии Revit, таблица параметров, ссылка на репозиторий и лицензия"
__persistentengine__ = True
__author__ = "Pipers"

import os
from lowlife.i18n import tr

import clr
clr.AddReference('PresentationFramework')
clr.AddReference('PresentationCore')
clr.AddReference('WindowsBase')

from System.Diagnostics import Process, ProcessStartInfo
from System.Windows import Visibility
from lowlife import ui_theme
from lowlife.ui_theme import bitmap as _bitmap
from lowlife import panel_themes
from pyrevit import forms

from lowlife import about, background, cloud_io, ribbon_snow, updates, greeting_window, wordmark_wpf, xaml_i18n

HERE = os.path.dirname(os.path.abspath(__file__))


def _open_url(url):
    # UseShellExecute — иначе в Revit 2025+ (.NET 8) ссылка не откроется в браузере.
    info = ProcessStartInfo(url)
    info.UseShellExecute = True
    Process.Start(info)


def _revit_version():
    try:
        return __revit__.Application.VersionNumber
    except Exception:
        return None


class AboutWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, xaml_i18n.load(os.path.join(HERE, "about.xaml")), literal_string=True)
        self.logo_img.Source = _bitmap(os.path.join(HERE, "logo.png"))
        try:
            self.wordmark_img.Source = wordmark_wpf.build_image()
        except Exception:
            # Название шрифтом не собралось — показываем авторскую графику.
            self.wordmark_img.Source = _bitmap(os.path.join(
                about.extension_root(), "docs", "brand", "lowlife-wordmark.png"))
        self.tagline_tb.Text = tr(about.TAGLINE)
        self.disciplines_tb.Text = tr(about.DISCIPLINES)
        self.revision = about.git_revision()
        self.version_tb.Text = about.version_text(revision=self.revision)
        self.change_date_tb.Text = about.change_date_text()
        self.revit_tb.Text = about.revit_version_text(_revit_version())
        self.revit_support_tb.Text = about.revit_support_summary()
        self.params_link.Click += lambda s, e: _open_url(about.PARAMS_URL)
        self.repo_run.Text = about.REPO_URL
        self.repo_link.Click += lambda s, e: _open_url(about.REPO_URL)
        self.license_run.Text = tr(about.LICENSE_TEXT)
        self.license_link.Click += lambda s, e: _open_url(about.LICENSE_URL)
        self.copyright_tb.Text = about.COPYRIGHT
        self.greeting_cb.IsChecked = greeting_window.startup_enabled()
        self.greeting_cb.Checked += lambda s, e: greeting_window.set_startup_enabled(True)
        self.greeting_cb.Unchecked += lambda s, e: greeting_window.set_startup_enabled(False)
        self._init_usage()
        self.window_mode.IsChecked = panel_themes.window_enabled()
        self.ribbon_mode.IsChecked = not self.window_mode.IsChecked
        try:
            self.snow_cb.IsChecked = ribbon_snow.enabled()
            self.snow_cb.Click += self._snow
        except Exception:
            self.snow_cb.Visibility = Visibility.Collapsed
        prefs = updates.OPTIONS.read()
        self.auto_cb.IsChecked = prefs.get('enabled', True)
        self.notify_cb.IsChecked = prefs.get('notify', True)
        self.auto_cb.Click += self._save_updates
        self.notify_cb.Click += self._save_updates
        self.update_status.Text = updates.status()
        self.check_btn.Click += self._check_updates
        self.close_btn.Click += lambda s, e: self.Close()
        if self.revision:
            self.main_tb.Text = tr(u"Проверяем main на GitHub…")
            self.ContentRendered += self._check_main
        else:
            self.main_tb.Text = about.main_status(None, None)

    def _check_main(self, sender, event):
        transport = cloud_io.Transport()
        background.in_background(self, lambda: transport.get_text(about.MAIN_REF_URL),
                                 self._show_main, transport)

    def _show_main(self, response, error):
        self.main_tb.Text = about.main_status(self.revision, response)

    def _snow(self, sender, args):
        if not ribbon_snow.set_enabled(bool(sender.IsChecked)):
            sender.IsChecked = False
            forms.alert(tr(u'Снег недоступен. Проверьте сезон, эффекты Windows и файл LowLifeSnow.off.'),
                        title=u'LowLife')

    def _save_updates(self, sender, args):
        if not updates.OPTIONS.write({'enabled': bool(self.auto_cb.IsChecked),
                                      'notify': bool(self.notify_cb.IsChecked)}):
            sender.IsChecked = not sender.IsChecked

    def _check_updates(self, sender, args):
        from pyrevit import HOST_APP
        try:
            if updates.start(HOST_APP.uiapp, manual=True):
                self.Close()  # installation runs at the next idle after this command
            else:
                self.update_status.Text = tr(u'Проверка уже выполняется')
        except Exception:
            self.update_status.Text = tr(u'Не удалось запустить проверку обновлений')

    def _init_usage(self):
        # статистика запусков (pnotes/usage.py): действует сразу, без перезапуска Revit
        try:
            from pnotes import usage
            self.usage_cb.IsChecked = usage.is_enabled()
        except Exception:
            self.usage_cb.Visibility = Visibility.Collapsed
            return
        self.usage_cb.Checked += lambda s, e: _set_usage(True)
        self.usage_cb.Unchecked += lambda s, e: _set_usage(False)


def _set_usage(value):
    try:
        from pnotes import usage
        usage.set_enabled(value)
    except Exception as ex:
        forms.alert(tr(u'Не удалось сохранить настройку статистики: {}').format(ex), title=u'LowLife')


window = AboutWindow()
ui_theme.apply(window, banner=False).ShowDialog()
enabled = bool(window.window_mode.IsChecked)
if enabled != panel_themes.window_enabled() or enabled != (panel_themes.active_window() is not None):
    from pyrevit import HOST_APP
    from lowlife import command_pane
    command_pane.switch(HOST_APP.uiapp, enabled)
