# -*- coding: utf-8 -*-
"""Выгружает выбранные виды и листы в DWG и PDF по настройкам Revit."""
__title__ = u"Экспорт\nвидов"

from pyrevit import revit

from lowlife.view_export import run

run(revit.doc)
