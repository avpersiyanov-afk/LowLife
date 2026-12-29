# -*- coding: utf-8 -*-

__title__ = u"Абсолютная\nотметка"
__author__ = "Pipers"
__persistentengine__ = True

from pyrevit import revit
from lowlife import absolute_elevation_ui

absolute_elevation_ui.show(revit.uidoc)
