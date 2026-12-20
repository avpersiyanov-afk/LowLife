# -*- coding: utf-8 -*-
"""Shift+клик по кнопке «Расстановка РМ, АМ, МДУ» — настройка пар расстановки."""

from lowlife.dialogs import Forms
from pyrevit import revit
forms = Forms()
from lowlife.i18n import tr

from lowlife import companion_placement_settings as cps

doc = revit.doc

settings = cps.get_settings_interactive(doc)

if settings is None:
    forms.alert(tr(u"Операция отменена."), exitscript=True)

forms.alert(tr(u"Настройки «Расстановка РМ, АМ, МДУ» сохранены."))
