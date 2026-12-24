# -*- coding: utf-8 -*-
"""Экспорт текущего или выбранных видов и листов. Shift+клик — настройки."""
__title__ = u"Экспорт\nвидов и листов"

from pyrevit import EXEC_PARAMS, revit

from lowlife.view_export import run

run(revit.doc, config_mode=bool(EXEC_PARAMS.config_mode))
