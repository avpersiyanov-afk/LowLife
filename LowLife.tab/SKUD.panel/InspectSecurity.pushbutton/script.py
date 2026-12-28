# -*- coding: utf-8 -*-
__title__ = u"Диагностика\nСКУД"

from pyrevit import EXEC_PARAMS
from lowlife.skud_security import run

run("diagnostics", configure=EXEC_PARAMS.config_mode)
