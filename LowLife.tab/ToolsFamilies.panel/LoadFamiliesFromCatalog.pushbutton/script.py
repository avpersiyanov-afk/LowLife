# -*- coding: utf-8 -*-
__title__ = u"Менеджер\nсемейств"
__doc__ = u"Загрузка, сравнение и обновление семейств. Shift+клик открывает настройки."
__author__ = "Pipers"

from pyrevit import revit, script
from lowlife.family_manager import run

run(revit.doc, script.get_output())
