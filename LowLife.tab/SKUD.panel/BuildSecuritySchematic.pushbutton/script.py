# -*- coding: utf-8 -*-
__title__ = u"Схема\nСКУД"

from pyrevit import EXEC_PARAMS
from lowlife.skud_security import run

run("drawing", configure=EXEC_PARAMS.config_mode)
