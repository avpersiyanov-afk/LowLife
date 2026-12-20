# -*- coding: utf-8 -*-

try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


__title__ = u"Повернуть\n3D вид"
__doc__ = (
    u"Укажите прямой элемент в модели или связи, чтобы повернуть открытый 3D вид "
    u"и включённую рамку. На плане укажите лоток для обновления стандартного 3D вида."
)
__author__ = "Pipers"

import traceback
from lowlife.i18n import tr

from Autodesk.Revit.DB import Transaction, View3D
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.UI.Selection import ObjectType
from lowlife.dialogs import Forms
from pyrevit import revit, script
forms = Forms()

from lowlife import view_rotate

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView

TITLE = tr(u"Повернуть 3D вид")


def update_tray_view(tray):
    target_view = view_rotate.standard_3d_view(doc, view)
    if target_view is None:
        forms.alert(tr(u"В проекте нет стандартного 3D вида.",
                       u"The project has no standard 3D view."),
                    title=TITLE, exitscript=True)
    reason = view_rotate.unsupported_reason(target_view)
    if reason:
        forms.alert(reason, title=TITLE, exitscript=True)
    t = Transaction(doc, TITLE)
    t.Start()
    try:
        view_rotate.update_view_aligned_to_element(target_view, tray)
        t.Commit()
    except Exception:
        t.RollBack()
        forms.alert(tr(u"Не удалось обновить стандартный 3D вид.\n\n",
                       u"Couldn't update the standard 3D view.\n\n") + traceback.format_exc(),
                    title=TITLE, exitscript=True)
    if uidoc.ActiveView.Id != target_view.Id:
        uidoc.ActiveView = target_view


def align(direction):
    t = Transaction(doc, TITLE)
    t.Start()
    try:
        view_rotate.align_view(view, direction)
        t.Commit()
    except Exception:
        t.RollBack()
        forms.alert(tr(u"Не удалось повернуть вид.\n\n") + traceback.format_exc(),
                    title=TITLE, exitscript=True)
    uidoc.RefreshActiveView()


in_3d = isinstance(view, View3D)
if in_3d:
    reason = view_rotate.unsupported_reason(view)
    if reason:
        forms.alert(reason, title=TITLE, exitscript=True)
    pick_type = ObjectType.PointOnElement
    prompt = tr(u"Выберите прямой элемент в модели или связи (Esc — отмена)",
                u"Pick a straight element in the model or a link (Esc to cancel)")
else:
    pick_type = ObjectType.Element
    prompt = tr(u"Выберите прямой кабельный лоток (Esc — отмена)",
                u"Pick a straight cable tray (Esc to cancel)")

try:
    ref = uidoc.Selection.PickObject(
        pick_type, view_rotate.make_pick_filter(doc, trays_only=not in_3d), prompt)
except OperationCanceledException:
    script.exit()

if in_3d:
    try:
        direction, _name = view_rotate.picked_direction(doc, ref)
    except ValueError as err:
        forms.alert(unicode(err), title=TITLE, exitscript=True)
    align(direction)
else:
    update_tray_view(doc.GetElement(ref.ElementId))
