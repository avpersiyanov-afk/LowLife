# -*- coding: utf-8 -*-
"""Пересчитать отметки низа от уровня и нуля проекта."""
__title__ = u"Обновить\nотметки"

from pyrevit import revit
from lowlife.bottom_elevations import run

run(revit.doc, revit.uidoc, bool(__shiftclick__))
