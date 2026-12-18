# -*- coding: utf-8 -*-
__title__ = u"Инженерная\nбаза"
__persistentengine__ = True

from pyrevit import revit
from lowlife.engineering_ui import run

run(revit.doc, 'Engineering', __shiftclick__)
