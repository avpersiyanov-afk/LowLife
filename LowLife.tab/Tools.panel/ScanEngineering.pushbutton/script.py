# -*- coding: utf-8 -*-
__title__ = u"Сканирование\nмодели"
__persistentengine__ = True

from pyrevit import revit
from lowlife.engineering_ui import run

run(revit.doc, 'ScanEngineering', __shiftclick__)
