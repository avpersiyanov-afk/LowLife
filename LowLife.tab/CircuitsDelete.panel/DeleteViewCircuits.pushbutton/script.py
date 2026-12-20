# -*- coding: utf-8 -*-

from lowlife.element_ids import id_value
__title__ = u"Удалить\nцепи на виде"
__doc__ = (
    u"Удаляет все электрические цепи, у которых хотя бы один элемент "
    u"(устройство или панель-источник) виден на активном виде.\n\n"
    u"Полезно для очистки тестовых/лишних цепей — например, оставшихся от "
    u"ручной проверки в Revit UI или от кнопки «Цепи изолятор-устройства». "
    u"Revit не даёт добавить элемент, уже состоящий в одной цепи, ещё в "
    u"одну (ошибка electComponents при построении цепей шлейфов/СКС/СКУД), "
    u"поэтому такие лишние цепи нужно сначала удалить.\n\n"
    u"Перед удалением показывает список цепей (по «Номеру цепи», если "
    u"задан) в окне вывода и спрашивает подтверждение."
)
__author__ = "Pipers"

from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory
from lowlife.i18n import tr

from lowlife.dialogs import Forms
from pyrevit import revit, script as pyrevit_script
forms = Forms()

doc = revit.doc
view = doc.ActiveView
output = pyrevit_script.get_output()


def circuit_label(circuit):
    try:
        p = circuit.LookupParameter(u"Номер цепи")
        if p and p.HasValue:
            value = p.AsString()
            if value:
                return value
    except:
        pass
    return tr(u"без номера")


try:
    visible_ids = set(
        id_value(el.Id)
        for el in FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType().ToElements()
    )
except Exception as ex:
    forms.alert(tr(u"Не удалось получить элементы активного вида: {}").format(ex), exitscript=True)

circuits = FilteredElementCollector(doc) \
    .OfCategory(BuiltInCategory.OST_ElectricalCircuit) \
    .WhereElementIsNotElementType() \
    .ToElements()

to_delete = []

for circuit in circuits:
    member_ids = set()

    try:
        for m in circuit.Elements:
            member_ids.add(id_value(m.Id))
    except:
        pass

    try:
        if circuit.BaseEquipment:
            member_ids.add(id_value(circuit.BaseEquipment.Id))
    except:
        pass

    if member_ids & visible_ids:
        to_delete.append(circuit)

if not to_delete:
    forms.alert(tr(u"На активном виде не найдено устройств, входящих в электрические цепи."), exitscript=True)

output.print_md(tr(u"### Цепи для удаления ({})").format(len(to_delete)))
for c in to_delete:
    output.print_md(u"- «{}» (ID {})".format(circuit_label(c), id_value(c.Id)))

confirmed = forms.alert(
    tr(u"Будет удалено цепей: {}\n\nПодробности — в окне вывода pyRevit.\n\nПродолжить?").format(len(to_delete)),
    ok=False, yes=True, no=True
)

if confirmed:
    deleted = 0
    errors = []

    with revit.Transaction(tr(u"Удалить цепи на виде")):
        for c in to_delete:
            try:
                doc.Delete(c.Id)
                deleted += 1
            except Exception as ex:
                errors.append(u"ID {}: {}".format(id_value(c.Id), ex))

    if errors:
        output.print_md(tr(u"### Ошибки удаления ({})").format(len(errors)))
        for line in errors:
            output.print_md(u"- {}".format(line))

    forms.alert(tr(u"Готово.\n\nУдалено цепей: {}\nОшибок: {}").format(deleted, len(errors)))
