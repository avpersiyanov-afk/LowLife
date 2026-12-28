# -*- coding: utf-8 -*-
__title__ = u"Цепи\nSecurity"

from pyrevit import EXEC_PARAMS
from lowlife.skud_security import run

run("circuits", configure=EXEC_PARAMS.config_mode)
