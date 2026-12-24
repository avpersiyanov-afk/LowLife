# -*- coding: utf-8 -*-
"""Выберите виды или листы для экспорта в DWG и PDF по настройкам Revit."""
__title__ = u"Экспорт\nвидов и листов"

from pyrevit import revit

from lowlife.view_export import run

run(revit.doc)
