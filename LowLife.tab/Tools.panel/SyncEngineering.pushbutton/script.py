# -*- coding: utf-8 -*-
__title__ = u"Синхронизация\nбазы"
__persistentengine__ = True

from pyrevit import revit
from lowlife.engineering_ui import run

run(revit.doc, 'SyncEngineering', __shiftclick__)
