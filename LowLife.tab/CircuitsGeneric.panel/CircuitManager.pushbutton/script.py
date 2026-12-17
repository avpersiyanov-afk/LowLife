# -*- coding: utf-8 -*-
"""Просмотр и редактирование электрических цепей проекта."""
__title__ = u"Менеджер\nцепей"
__persistentengine__ = True

from pyrevit import revit
from lowlife import circuit_manager_ui

circuit_manager_ui.show(revit.uidoc)
