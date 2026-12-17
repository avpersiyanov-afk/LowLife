# -*- coding: utf-8 -*-
from pyrevit import EXEC_PARAMS, revit
from lowlife import ar_levels

__title__ = u"Проверить\nизменения АР"
__author__ = "Pipers"

ar_levels.run_command(revit.doc, revit.uidoc, compare=True, config_mode=EXEC_PARAMS.config_mode)
