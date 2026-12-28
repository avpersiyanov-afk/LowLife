# -*- coding: utf-8 -*-
__title__ = u"Маркировка\nустройств СКУД"

from pyrevit import EXEC_PARAMS
from lowlife.skud_security import run

run("mark", configure=EXEC_PARAMS.config_mode)
