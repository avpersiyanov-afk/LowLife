# -*- coding: utf-8 -*-
__title__ = u"Зоны\nдоступа"

from pyrevit import HOST_APP, revit
from lowlife.access_zones import run

run(revit.doc, revit.uidoc, HOST_APP.uiapp)
