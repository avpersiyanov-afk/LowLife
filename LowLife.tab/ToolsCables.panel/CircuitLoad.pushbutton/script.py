# -*- coding: utf-8 -*-
"""Просмотр нагрузки по панелям и цепям."""
__title__ = u"Нагрузка\nцепей"
__persistentengine__ = True

from pyrevit import revit, EXEC_PARAMS, script
from lowlife import circuit_load_settings, circuit_manager_ui

settings = circuit_load_settings.SETTINGS
if EXEC_PARAMS.config_mode:
    settings.get_settings_interactive()
    script.exit()

circuit_manager_ui.show(revit.uidoc, load_settings=settings.get_settings_silent())


