# -*- coding: utf-8 -*-
"""Немодальное окно. Чтение при смене выбора, запись только через ExternalEvent."""

import os

from Autodesk.Revit.UI import ExternalEvent, ExternalEventRequest, IExternalEventHandler
from System.Windows import Visibility
from lowlife import absolute_elevation as ae, ui_theme, xaml_i18n
from lowlife.element_ids import id_value
from lowlife.i18n import is_en, tr
from lowlife.link_datums_core import format_mm
from lowlife.opening_tasks_core import guid
from lowlife.scs import safe_element_name

_CURRENT = None


def _number(value, decimals):
    text = format_mm(value, decimals)
    return text.replace(u",", u".") if is_en() else text


class ApplyElevation(IExternalEventHandler):
    __namespace__ = "LowLife.Elevation_" + guid().replace("-", "")

    def __init__(self, dialog):
        self.dialog = dialog

    def GetName(self):
        return "LowLife Absolute Elevation"

    def Execute(self, uiapp):
        w = self.dialog
        if w.closed or not w.pending:
            return
        message = None
        try:
            ae.apply_request(uiapp.ActiveUIDocument, w.document, *w.pending)
            message = tr(u"Отметка изменена.")
        except Exception as exc:
            message = u"{}".format(exc)
        finally:
            w.pending = None
            w.window.IsEnabled = True
            w.dirty = True
            w.follow(uiapp, None)
            if w.uid and not w.blocked:
                w.preview.Text = message


class ElevationDialog(object):
    def __init__(self, uidoc):
        self.document = uidoc.Document
        self.uid = self.pending = self.delta = None
        self.active = False
        self.dirty = True
        self.closed = False
        self.window = xaml_i18n.load_window(
            os.path.join(os.path.dirname(__file__), "xaml", "absolute_elevation.xaml"), uidoc)
        find = self.window.FindName
        self.box = find("targetBox")
        self.preview = find("preview")
        self.apply = find("applyButton")
        keys = ("top", "center", "bottom")
        self.refs = [find(k + "Ref") for k in keys]
        self.now = [find(k + "Now") for k in keys]
        self.after = [find(k + "Next") for k in keys]
        self.box.TextChanged += self.refresh
        for radio in self.refs:
            radio.Checked += self.refresh
        self.apply.Click += self.accept
        find("closeButton").Click += lambda *_: self.window.Close()
        ui_theme.apply(self.window)
        self.handler = ApplyElevation(self)
        self.event = ExternalEvent.Create(self.handler)
        self.window.Closed += self.close
        uiapp = uidoc.Application
        self.idle_handler = self.follow
        self.change_handler = self.changed
        uiapp.Idling += self.idle_handler
        uiapp.Application.DocumentChanged += self.change_handler
        self.follow(uiapp, None)

    def close(self, *_):
        # Idling снимает подписки в контексте Revit, включая закрытие с отложенным ОК.
        global _CURRENT
        self.closed = True
        if _CURRENT is self:
            _CURRENT = None

    def changed(self, sender, args):
        if not self.closed and args.GetDocument() == self.document:
            self.dirty = True

    def follow(self, uiapp, args):
        if not self.closed and not self.document.IsValidObject:
            self.window.Close()
        if self.closed:
            uiapp.Idling -= self.idle_handler
            uiapp.Application.DocumentChanged -= self.change_handler
            self.event.Dispose()
            return
        if self.pending:
            return
        try:
            uidoc = uiapp.ActiveUIDocument
            active = uidoc is not None and uidoc.Document == self.document
            instance = ae.selected(uidoc) if active else None
            uid = instance.UniqueId if instance is not None else None
            if not self.dirty and uid == self.uid and active == self.active:
                return
            self.dirty = False
            self.active = active
            self.uid = uid
            if instance is None:
                self.clear(tr(u"Выберите один модельный экземпляр семейства в текущем проекте.")
                           if active else tr(u"Вернитесь в модель, для которой открыто окно."))
                return
            self.marks, self.fallback = ae.measure(self.document, instance)
            self.blocked = ae.blocked_reason(self.document, instance)
            find = self.window.FindName
            find("familyLabel").Text = u"{} \u00b7 {} \u00b7 ID {}".format(
                safe_element_name(instance.Symbol.Family), safe_element_name(instance.Symbol),
                id_value(instance.Id))
            find("siteLabel").Text = tr(u"Общие координаты · {}").format(
                self.document.ActiveProjectLocation.Name)
            find("fallbackHint").Visibility = (Visibility.Visible if self.fallback
                                               else Visibility.Collapsed)
            for label, value in zip(self.now, self.marks):
                label.Text = _number(value / 1000.0, 3)
            self.box.IsEnabled = not self.blocked
            self.box.Clear()
            self.refresh()
        except Exception as exc:
            self.clear(u"{}".format(exc))

    def clear(self, message):
        self.blocked = message
        self.box.IsEnabled = False
        self.box.Clear()
        self.window.FindName("familyLabel").Text = tr(ae.TITLE)
        self.window.FindName("siteLabel").Text = u""
        self.window.FindName("fallbackHint").Visibility = Visibility.Collapsed
        for label in self.now:
            label.Text = u"\u2014"
        self.refresh()

    def refresh(self, *_):
        self.delta = None
        message = self.blocked or tr(u"Введите отметку в метрах, например 126,500.")
        if not self.blocked and self.box.Text.strip():
            index = next(i for i, radio in enumerate(self.refs) if radio.IsChecked)
            try:
                self.delta = ae.shift_mm(self.marks, index, self.box.Text)
                message = tr(u"Сдвиг по вертикали  {} мм").format(
                    (u"+" if self.delta > ae.TOL_MM else u"") + _number(self.delta, 2))
            except ValueError as exc:
                message = u"{}".format(exc)
        self.preview.Text = message
        self.apply.IsEnabled = self.delta is not None and abs(self.delta) > ae.TOL_MM
        for index, label in enumerate(self.after):
            label.Text = (u"\u2014" if self.delta is None else
                          _number((self.marks[index] + self.delta) / 1000.0, 3))

    def accept(self, *_):
        if not self.apply.IsEnabled or self.pending or self.closed:
            return
        self.pending = (self.uid, self.delta, (self.marks, self.fallback))
        self.window.IsEnabled = False
        try:
            if self.event.Raise() != ExternalEventRequest.Accepted:
                raise ValueError(tr(u"Revit занят. Повторите попытку."))
        except Exception as exc:
            self.pending = None
            self.window.IsEnabled = True
            self.preview.Text = u"{}".format(exc)


def show(uidoc):
    global _CURRENT
    if _CURRENT is not None:
        if _CURRENT.document == uidoc.Document:
            ui_theme.activate_window(_CURRENT.window)
            return
        _CURRENT.window.Close()
    dialog = ElevationDialog(uidoc)
    _CURRENT = dialog
    try:
        dialog.window.Show()
    except Exception:
        dialog.close()
        raise
