# -*- coding: utf-8 -*-
"""Cable tray placement — shared by every "Лоток ..." button on the
Tray*.panel panels: resolve a CableTrayType by a substring in its name,
resolve a Workset by a substring in its name, switch the active workset,
then start Revit's own interactive cable tray sketch tool for that type.

Cable tray is a system family (Autodesk.Revit.DB.Electrical.CableTray),
not a loadable FamilySymbol — types are listed via
FilteredElementCollector(doc).OfClass(CableTrayType), not through
Family.GetFamilySymbolIds() (that path is for loadable families, see
scs_settings.list_generic_model_symbols).

UIDocument.PostRequestForElementTypePlacement(element_type) is the Revit
API's own way to start the correct in-canvas placement tool for a given
ElementType from an external command — it is what lets a button "call the
create cable tray command with this type already selected" without
simulating clicks in the Type Selector.

The tray type substring (one per button) and the workset keyword (shared by
all buttons) live in cable_tray_settings and are edited by Shift+click;
run_tray_button is the whole body of a button's script.py.
"""

from Autodesk.Revit import DB
from Autodesk.Revit.DB import Element, FilteredElementCollector, FilteredWorksetCollector, WorksetKind
from lowlife.i18n import tr
from Autodesk.Revit.DB.Electrical import CableTrayType
from lowlife.dialogs import Forms
from pyrevit import script
forms = Forms()

from lowlife import cable_tray_settings

DEFAULT_WORKSET_FILTER = cable_tray_settings.DEFAULT_WORKSET_FILTER


def _safe_type_name(el):
    # Element.Name.GetValue(el) avoids the ambiguous-binding error some
    # element types throw on plain el.Name under IronPython (see
    # scs_settings._safe_element_name).
    try:
        return Element.Name.GetValue(el)
    except:
        try:
            return el.Name
        except:
            return u""


def find_cable_tray_types(doc, name_filter):
    """CableTrayType elements whose name contains name_filter."""
    return [
        t for t in FilteredElementCollector(doc).OfClass(CableTrayType).ToElements()
        if name_filter in _safe_type_name(t)
    ]


def find_worksets(doc, name_filter):
    """User-created Workset objects whose name contains name_filter."""
    return [
        w for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)
        if name_filter in w.Name
    ]


def find_trays_and_fittings(doc):
    """Return every host-model cable tray and cable-tray fitting instance."""
    elements = []
    for category in (DB.BuiltInCategory.OST_CableTray,
                     DB.BuiltInCategory.OST_CableTrayFitting):
        elements.extend(
            FilteredElementCollector(doc).OfCategory(category)
            .WhereElementIsNotElementType().ToElements()
        )
    return elements


def assign_all_trays_workset(doc, workset_name):
    """Assign *workset_name* to every tray and tray fitting in the model."""
    if not workset_name or not workset_name.strip():
        raise ValueError(tr(
            u"Не задано имя рабочего набора для массового назначения.",
            u"No workset name was configured for mass assignment."
        ))
    if not doc.IsWorkshared:
        raise ValueError(tr(
            u"В проекте не включена совместная работа — рабочий набор назначить нельзя.",
            u"Worksharing is disabled, so a workset cannot be assigned."
        ))

    # Keep the actual parameter write in the existing fire-box adapter.  It
    # handles read-only/missing ELEM_PARTITION_PARAM consistently everywhere.
    from lowlife.fire_boxes import assign_workset, resolve_workset
    workset_id = resolve_workset(doc, workset_name)
    elements = find_trays_and_fittings(doc)

    transaction = DB.Transaction(doc, tr(
        u"Назначить РН лоткам", u"Assign tray workset"
    ))
    transaction.Start()
    try:
        for element in elements:
            assign_workset(element, workset_id)
        if transaction.Commit() != DB.TransactionStatus.Committed:
            raise ValueError(tr(
                u"Revit отменил назначение рабочего набора.",
                u"Revit rolled back the workset assignment."
            ))
    except Exception:
        if transaction.GetStatus() == DB.TransactionStatus.Started:
            transaction.RollBack()
        raise
    return len(elements)


def run_assign_all_trays_workset_button(doc):
    """Run the mass-assignment button using the shared tray settings."""
    try:
        from pyrevit import EXEC_PARAMS
        config_mode = bool(EXEC_PARAMS.config_mode)
    except Exception:
        config_mode = False

    if config_mode:
        edited = cable_tray_settings.get_settings_interactive()
        forms.alert(
            tr(u"Отмена, настройки не изменены.",
               u"Cancelled; settings were not changed.") if edited is None
            else tr(u"Настройки сохранены."))
        script.exit()

    settings = cable_tray_settings.get_settings_silent()
    missing = cable_tray_settings.missing(
        settings, [cable_tray_settings.ASSIGN_WORKSET_KEY]
    )
    if missing:
        forms.alert(
            tr(
                u"Не заполнена настройка рабочего набора для массового назначения:\n\n{}\n\n"
                u"Откройте настройки кнопки Shift+кликом.",
                u"The workset setting for mass assignment is empty:\n\n{}\n\n"
                u"Open the button settings with Shift+click."
            ).format(u"\n".join(missing)),
            exitscript=True
        )

    return assign_all_trays_workset(
        doc, settings[cable_tray_settings.ASSIGN_WORKSET_KEY].strip()
    )


def set_active_workset(doc, workset):
    doc.GetWorksetTable().SetActiveWorksetId(workset.Id)


def run_create_cable_tray_button(doc, uidoc, tray_type_filter, workset_filter=DEFAULT_WORKSET_FILTER):
    """Full flow for a "Лоток ..." button: resolve the CableTrayType and
    Workset by name filter, switch the active workset to it, and start the
    native cable tray placement tool for that type. Alerts and stops the
    script (exitscript) if the type or workset can't be resolved to exactly
    one match.
    """
    if not doc.IsWorkshared:
        forms.alert(
            tr(u"В проекте не включена совместная работа — рабочие наборы недоступны."),
            exitscript=True
        )

    tray_types = find_cable_tray_types(doc, tray_type_filter)
    if not tray_types:
        forms.alert(
            tr(u"Не найден тип лотка, содержащий «{}» в имени.\n\n"
            u"Создайте в проекте тип кабельного лотка с таким текстом в имени "
            u"или поменяйте текст в настройках кнопки (Shift+клик).").format(tray_type_filter),
            exitscript=True
        )
    if len(tray_types) > 1:
        forms.alert(
            tr(u"Найдено несколько типов лотка с «{}» в имени ({} шт.) — "
            u"уточните имена типов в проекте или текст в настройках кнопки "
            u"(Shift+клик), чтобы он совпадал ровно с одним.").format(tray_type_filter, len(tray_types)),
            exitscript=True
        )
    tray_type = tray_types[0]

    worksets = find_worksets(doc, workset_filter)
    if not worksets:
        forms.alert(
            tr(u"Не найден рабочий набор, содержащий «{}» в имени.\n\n"
            u"Создайте такой рабочий набор или поменяйте текст в настройках "
            u"кнопки (Shift+клик).").format(workset_filter),
            exitscript=True
        )
    if len(worksets) > 1:
        forms.alert(
            tr(u"Найдено несколько рабочих наборов с «{}» в имени ({} шт.) — "
            u"уточните имена рабочих наборов в проекте или текст в настройках "
            u"кнопки (Shift+клик).").format(workset_filter, len(worksets)),
            exitscript=True
        )
    workset = worksets[0]

    set_active_workset(doc, workset)

    if not hasattr(uidoc, "PostRequestForElementTypePlacement"):
        forms.alert(
            tr(u"Эта версия Revit не поддерживает запуск инструмента вставки типа "
            u"из API (UIDocument.PostRequestForElementTypePlacement).\n\n"
            u"Активный рабочий набор уже переключён на «{}» — запустите "
            u"инструмент «Лоток» вручную и выберите тип «{}».").format(
                workset.Name, _safe_type_name(tray_type)
            ),
            exitscript=True
        )

    uidoc.PostRequestForElementTypePlacement(tray_type)


def run_tray_button(doc, uidoc, panel_folder, button_folder):
    """
    Тело script.py кнопки «Лоток ...». Shift+клик — общее окно настроек
    всех кнопок лотков (cable_tray_settings); обычный клик — берёт
    сохранённые значения (или умолчания) и запускает
    run_create_cable_tray_button.
    """
    type_key = cable_tray_settings.tray_type_key(panel_folder, button_folder)

    try:
        from pyrevit import EXEC_PARAMS
        config_mode = bool(EXEC_PARAMS.config_mode)
    except Exception:
        config_mode = False

    if config_mode:
        edited = cable_tray_settings.get_settings_interactive()
        forms.alert(
            tr(u"Отменено, настройки не изменены.") if edited is None
            else tr(u"Настройки сохранены.")
        )
        script.exit()

    settings = cable_tray_settings.get_settings_silent()
    missing = cable_tray_settings.missing(settings, [type_key, cable_tray_settings.WORKSET_KEY])
    if missing:
        forms.alert(
            tr(u"Не заполнены настройки кнопки «{}»:\n\n{}\n\n"
            u"Откройте настройки лотков: Shift+клик по любой кнопке лотка.").format(
                cable_tray_settings.button_title(panel_folder, button_folder),
                u"\n".join(missing)
            ),
            exitscript=True
        )

    run_create_cable_tray_button(
        doc, uidoc,
        settings[type_key].strip(),
        settings[cable_tray_settings.WORKSET_KEY].strip(),
    )
