# -*- coding: utf-8 -*-
__title__ = u"Расставить\nбоксы"
__doc__ = u"Создать или обновить черновики ВИС–КР. Shift+клик — настройки ВИС."
__author__ = "Pipers"

__persistentengine__ = True
from pyrevit import EXEC_PARAMS
from lowlife import opening_tasks_ui

opening_tasks_ui.run('VIS', bool(getattr(EXEC_PARAMS,'config_mode',False)), action='place')
