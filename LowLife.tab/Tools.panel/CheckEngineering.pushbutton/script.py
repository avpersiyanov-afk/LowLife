# -*- coding: utf-8 -*-
__title__ = u"Проверка\nсопоставлений"
__persistentengine__ = True

from pyrevit import revit
from lowlife.engineering_ui import run

run(revit.doc, 'CheckEngineering', __shiftclick__)
