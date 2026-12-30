# -*- coding: utf-8 -*-
"""Отметки центра экземпляра от его уровня и нуля проекта."""

from lowlife.absolute_elevation import TOL_MM, MM_IN_FOOT, height_marks
from lowlife.element_ids import id_value
from lowlife.i18n import N_, tr
from lowlife.settings_core import TextField, TextSettings
from lowlife.tray_boxes_core import position_parameter

TITLE = N_(u"Обновить отметки")
FIELDS = (("bottom_level_param", u"отметка от уровня"),
          ("bottom_zero_param", u"отметка от нуля"))
SETTINGS = TextSettings(
    "LowLifeBottomElevations_settings.json", TITLE, N_(u"Общие параметры экземпляра"),
    TITLE, [TextField(FIELDS[0][0], u"", N_(u"Отметка относительно уровня экземпляра")),
            TextField(FIELDS[1][0], u"", N_(u"Отметка относительно нуля проекта"))],
    intro=N_(u"Укажите параметры длины или расстояния. Пустое поле включает поиск по окончанию имени."))


def parameter_names(names, settings):
    result = []
    for key, suffix in FIELDS:
        name = (settings.get(key) or u"").strip()
        if name:
            result.append(name if names.count(name) == 1 else None)
        else:
            result.append(position_parameter(names, suffix))
    return tuple(result)


def elevation_values(heights, level_z, zero_z):
    """Центр общего габарита тел относительно уровня экземпляра и нуля проекта."""
    if not heights:
        raise ValueError(tr(u"Нет твёрдых тел для определения центра."))
    center = height_marks(min(heights), max(heights))[1]
    return center - level_z, center - zero_z


def changes(fields, values):
    return [(p, v) for p, v in zip(fields, values)
            if not p.HasValue or abs(p.AsDouble() - v) * MM_IN_FOOT > TOL_MM]


def mapping(doc, settings):
    from Autodesk.Revit.DB import FilteredElementCollector, SharedParameterElement

    definitions = list(FilteredElementCollector(doc).OfClass(SharedParameterElement))
    names = parameter_names([d.Name for d in definitions], settings)
    if not all(names) or names[0] == names[1]:
        raise ValueError(tr(u"Не удалось определить два разных общих параметра. Укажите их имена через Shift+клик."))
    by_name = {d.Name: d.GuidValue for d in definitions}
    return names, tuple(by_name[name] for name in names)


def collect(doc, uidoc, scope, guids, picked=None):
    from Autodesk.Revit.DB import FamilyInstance
    from lowlife.equipment_tags import elements_for_family_group
    from lowlife.tray_tags import resolve_tagged_selection

    def matches(el):
        return (isinstance(el, FamilyInstance) and not el.ViewSpecific
                and el.Category is not None
                and all(el.get_Parameter(g) is not None for g in guids))

    if scope == "tags":
        from Autodesk.Revit.DB import FilteredElementCollector, IndependentTag
        tags = FilteredElementCollector(doc, doc.ActiveView.Id).OfClass(IndependentTag)
        return resolve_tagged_selection(doc, tags, matches)
    if scope == "selection":
        if picked is None:
            picked = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
        return resolve_tagged_selection(doc, picked, matches)
    if scope not in ("view", "model"):
        raise ValueError(scope)
    view = doc.ActiveView if scope == "view" else None
    return elements_for_family_group(doc, view, matches=matches)


def family_options(elements):
    from lowlife.equipment_tags import family_group

    groups = {}
    for el in elements:
        groups.setdefault(family_group(el), []).append(el)
    return {u"{}  /  {}  ({})".format(cat, name, len(items)): items
            for (cat, name), items in groups.items()}


def pending(doc, el, guids, zero_z):
    from Autodesk.Revit.DB import StorageType
    from lowlife.absolute_elevation import solid_points
    from lowlife.geometry import get_element_level
    from lowlife.params import spec_is, worksharing_conflict

    level = get_element_level(doc, el)
    if level is None:
        raise ValueError(tr(u"Нет уровня экземпляра."))
    fields = [el.get_Parameter(g) for g in guids]
    for p in fields:
        if (p is None or p.StorageType != StorageType.Double or
                not (spec_is(p, "Distance", "distance") or spec_is(p, "Length", "length"))):
            raise ValueError(tr(u"Нужны два параметра длины или расстояния."))
    values = elevation_values([p.Z for p in solid_points(el)], level.ProjectElevation, zero_z)
    edits = changes(fields, values)
    if edits:
        if id_value(el.GroupId) != -1:
            raise ValueError(tr(u"Экземпляр входит в группу."))
        if any(p.IsReadOnly for p, value in edits):
            raise ValueError(tr(u"Параметр доступен только для чтения."))
        if worksharing_conflict(doc, el):
            raise ValueError(tr(u"Элемент занят или изменён в хранилище."))
    return edits


def write_pair(doc, edits):
    """Отказ во второй записи не должен оставлять первую отметку изменённой."""
    from Autodesk.Revit.DB import SubTransaction, TransactionStatus

    sub = SubTransaction(doc)
    sub.Start()
    try:
        for param, value in edits:
            if not param.Set(value):
                raise ValueError(tr(u"Revit отклонил запись отметки."))
        if sub.Commit() != TransactionStatus.Committed:
            raise ValueError(tr(u"Revit отклонил запись отметки."))
    finally:
        if sub.GetStatus() == TransactionStatus.Started:
            sub.RollBack()


def update(doc, elements, guids, progress=None):
    from Autodesk.Revit.DB import Transaction, TransactionStatus
    from lowlife.link_datums import project_base_z

    zero_z = project_base_z(doc, strict=True)
    updated = current = 0
    skipped = []
    tx = Transaction(doc, tr(TITLE))
    tx.Start()
    try:
        for n, el in enumerate(elements, 1):
            if progress is not None:
                progress.update_progress(n, len(elements))
                if progress.cancelled:
                    return None
            try:
                edits = pending(doc, el, guids, zero_z)
                if edits:
                    write_pair(doc, edits)
                    updated += 1
                else:
                    current += 1
            except Exception as exc:
                skipped.append((id_value(el.Id), u"{}".format(exc)))
        if tx.Commit() != TransactionStatus.Committed:
            raise ValueError(tr(u"Revit отменил пересчёт отметок."))
    finally:
        if tx.GetStatus() == TransactionStatus.Started:
            tx.RollBack()
    return updated, current, skipped


def run(doc, uidoc, settings_only=False):
    from Autodesk.Revit.Exceptions import OperationCanceledException
    from Autodesk.Revit.UI.Selection import ObjectType
    from lowlife.dialogs import Forms
    from lowlife.select_list import CommandSwitchWindow, SelectFromList

    forms = Forms()
    title = tr(TITLE)
    if settings_only:
        SETTINGS.get_settings_interactive()
        return
    if doc.IsFamilyDocument or doc.IsReadOnly:
        forms.alert(tr(u"Откройте проект с доступом на запись."), title=title)
        return
    try:
        names, guids = mapping(doc, SETTINGS.get_settings_silent())
        labels = [tr(u"Выбранные экземпляры или марки"), tr(u"По маркам активного вида"),
                  tr(u"Все на активном виде"), tr(u"Все в модели")]
        choice = CommandSwitchWindow.show(
            labels, show_filter=False,
            message=tr(u"Отметки центра от уровня экземпляра и от нуля проекта\n{}\n{}").format(*names))
        if not choice:
            return
        scope = ("selection", "tags", "view", "model")[labels.index(choice)]
        picked = None
        if scope == "selection" and not list(uidoc.Selection.GetElementIds()):
            refs = uidoc.Selection.PickObjects(
                ObjectType.Element, tr(u"Выберите экземпляры семейств или их марки"))
            picked = [doc.GetElement(r.ElementId) for r in refs]
        elements = collect(doc, uidoc, scope, guids, picked)
        if not elements:
            forms.alert(tr(u"В этой области нет экземпляров с обоими общими параметрами."), title=title)
            return
        if scope != "selection":
            groups = family_options(elements)
            chosen = SelectFromList.show(
                [forms.TemplateListItem(label, checked=True) for label in sorted(groups)],
                multiselect=True, return_all=True, width=760,
                title=tr(u"Обновить отметки · {} · {} экз.").format(choice, len(elements)),
                button_name=tr(u"Пересчитать"))
            elements = [el for item in (chosen or []) if item.state
                        for el in groups[item.unwrap()]]
            if not elements:
                return
        with forms.ProgressBar(title=title + u"  {value}/{max_value}",
                               cancellable=True, step=max(1, len(elements) // 200)) as bar:
            result = update(doc, elements, guids, bar)
    except OperationCanceledException:
        return
    except Exception as exc:
        forms.alert(u"{}".format(exc), title=title)
        return
    if result is None:
        forms.alert(tr(u"Пересчёт отменён. Изменения не сохранены."), title=title)
        return
    updated, current, skipped = result
    if skipped:
        from pyrevit import script
        script.get_output().print_table(
            table_data=skipped, columns=[u"ID", tr(u"Причина пропуска")], title=title)
    forms.alert(tr(u"Обновлено {} · Без изменений {} · Пропущено {}").format(
        updated, current, len(skipped)), title=title, warn_icon=bool(skipped))
