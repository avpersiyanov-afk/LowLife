# -*- coding: utf-8 -*-
__title__ = u"Компоновка\nшкафа"

from lowlife.dialogs import Forms
from pyrevit import revit
forms = Forms()
from lowlife import scs_rack
from lowlife.i18n import tr

try:
    scs_rack.run(revit.uidoc, forms, __shiftclick__)
except Exception as error:
    forms.alert(u"{}".format(error), title=tr(u"Компоновка шкафа", u"Rack layout"))
