# -*- coding: utf-8 -*-

__title__ = u"Правка\nсправочника"
__doc__ = u"Правка справочника кабелей и добавление новых кабелей в окне-таблице."
__author__ = "Pipers"

import traceback
from lowlife.i18n import tr

import clr
clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

from lowlife.dialogs import Forms
from pyrevit import revit, script
forms = Forms()

from lowlife.wire_catalog import apply_entries
from lowlife.wire_catalog_ui import choose_catalog, report_stats, show_edit_window

doc = revit.doc
TITLE = tr(u"Правка справочника кабелей")

ks = choose_catalog(doc, TITLE)
entries = show_edit_window(doc, ks)
if not entries:
    script.exit()

try:
    with revit.Transaction(TITLE):
        stats = apply_entries(doc, ks, entries)
    report_stats(stats, TITLE)
except Exception:
    forms.alert(tr(u"Сбой при записи:\n\n{}").format(traceback.format_exc()), title=TITLE)
