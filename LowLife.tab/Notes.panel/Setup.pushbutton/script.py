# -*- coding: utf-8 -*-
from lowlife.dialogs import Forms
forms = Forms()
from lowlife.i18n import tr
from pnotes import ui

uidoc = __revit__.ActiveUIDocument
if uidoc is None or uidoc.Document.IsFamilyDocument:
    forms.alert(tr(u'Откройте модель проекта — настройка анализирует её «Сведения о проекте».'))
else:
    ui.run_setup(uidoc.Document)
