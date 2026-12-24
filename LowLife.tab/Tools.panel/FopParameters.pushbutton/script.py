# -*- coding: utf-8 -*-
__title__ = u"Адаптация\nдля LL"
__doc__ = u"Параметры проекта и семейств, проверка и исправление семейств, трассы с УГО. Shift+клик открывает параметры проекта."
__author__ = "Pipers"

from pyrevit import revit
from lowlife.family_adapt import run

run(revit.doc, revit.uidoc, project_parameters=bool(__shiftclick__), uiapp=__revit__)
