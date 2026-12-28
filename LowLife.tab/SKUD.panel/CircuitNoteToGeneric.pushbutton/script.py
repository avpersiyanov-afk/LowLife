# -*- coding: utf-8 -*-
__title__ = u"Примечания\nцепей"

from pyrevit import EXEC_PARAMS
from lowlife.skud_security import run

run("notes", configure=EXEC_PARAMS.config_mode)
