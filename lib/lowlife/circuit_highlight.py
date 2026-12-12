# -*- coding: utf-8 -*-
"""
Подсветка на активном виде элементов с электрическими коннекторами, у
которых ещё нет ни одной электрической цепи (кнопка «Подсветить без
цепи» на CircuitsDelete.panel).

Подсветка — это OverrideGraphicSettings вида, а не блокировка/изменение
самих элементов, поэтому она не мешает тут же создавать цепи как через
другие кнопки LowLife, так и штатной командой Revit «Создать электрическую
цепь». Как только у подсвеченного элемента появляется цепь, оверрайд с
него снимается сам — без повторного запуска кнопки: см.
install_idling_watch (подписка на UIApplication.Idling, как в
route_preview.schedule_preview_cleanup — Idling, а не DocumentChanged,
потому что события DocumentChanged срабатывают ещё внутри чужой
транзакции и менять документ оттуда небезопасно/может зациклиться, а
Idling — специально безопасный момент между действиями пользователя).
"""

from lowlife.element_ids import id_value
from lowlife.i18n import tr
from Autodesk.Revit.DB import (
    BuiltInCategory, Color, FilteredElementCollector, FillPatternElement,
    Transaction, TransactionStatus
)
from pyrevit import script

from lowlife.electrical_circuits import count_electrical_connectors

HIGHLIGHT_COLOR = Color(255, 0, 0)
LINE_WEIGHT = 6

# Электрооборудование (панели/изоляторы) в этом проекте всегда ИСТОЧНИК
# цепи (system.SelectPanel), а не её член — GetElectricalSystems() на
# панели пуст, даже когда от неё заведено много цепей, поэтому панели
# исключаются из кандидатов, иначе подсвечивались бы всегда.
# Обобщённые модели (линии проводки и т.п., см. fire_alarm_wire_marks) —
# не устройства, подсвечивать их не нужно, даже если у семейства случайно
# есть электрический коннектор.
_EXCLUDED_CATEGORY_IDS = set([
    int(BuiltInCategory.OST_ElectricalEquipment),
    int(BuiltInCategory.OST_GenericModel),
])

_HIGHLIGHT_KEY = "LowLife_CircuitHighlight_ByView_v2"
_IDLING_KEY = "LowLife_CircuitHighlight_Idling_v2"


def _highlighted_views():
    """Список по документам и видам, общий для обычного клика, Shift и Idling."""
    # pyRevit может запускать Shift-клик в отдельном движке, где импорты
    # и глобальные переменные модуля создаются заново.
    views = script.get_envvar(_HIGHLIGHT_KEY)
    if views is None:
        views = {}
        script.set_envvar(_HIGHLIGHT_KEY, views)
    return views


def _doc_key(doc):
    return doc.GetHashCode()


def has_circuit(el):
    mep_model = getattr(el, "MEPModel", None)
    if mep_model is None:
        return False
    try:
        return len(list(mep_model.GetElectricalSystems())) > 0
    except:
        return False


def _find_solid_fill_pattern_id(doc):
    try:
        for p in FilteredElementCollector(doc).OfClass(FillPatternElement):
            try:
                if p.GetFillPattern().IsSolidFill:
                    return p.Id
            except:
                continue
    except:
        pass
    return None


def _highlight_fields(solid_id):
    fields = {}
    for prefix in ("Projection", "Cut"):
        fields[prefix + "LineColor"] = HIGHLIGHT_COLOR
        fields[prefix + "LineWeight"] = LINE_WEIGHT
    if solid_id is not None:
        for prefix in ("SurfaceForeground", "CutForeground"):
            fields[prefix + "PatternId"] = solid_id
            fields[prefix + "PatternColor"] = HIGHLIGHT_COLOR
            fields[prefix + "PatternVisible"] = True
    return fields


def _field(settings, name):
    return getattr(settings, ("Is" if name.endswith("Visible") else "") + name)


def _matches(current, expected):
    if isinstance(expected, Color):
        return (current.IsValid and current.Red == expected.Red
                and current.Green == expected.Green and current.Blue == expected.Blue)
    return current == expected


def collect_elements_without_circuit(doc, view):
    """Элементы вида с электрическими коннекторами, но без цепи."""
    candidates = FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType().ToElements()

    result = []
    for el in candidates:
        try:
            if el.Category is not None and id_value(el.Category.Id) in _EXCLUDED_CATEGORY_IDS:
                continue
            if count_electrical_connectors(el) > 0 and not has_circuit(el):
                result.append(el)
        except:
            continue

    return result


def _restore(view, eid, snapshot):
    # Only undo fields that still have our values. Keep subsequent manual edits.
    current = view.GetElementOverrides(eid)
    original, applied = snapshot
    for name in sorted(applied):
        if _matches(_field(current, name), applied[name]):
            getattr(current, "Set" + name)(original[name])
    view.SetElementOverrides(eid, current)


def _update(doc, view, mark, automatic, title):
    views = _highlighted_views()
    key = (_doc_key(doc), view.Id)
    pending = dict(views.get(key, {}))
    restore = []
    for eid in list(pending):
        el = doc.GetElement(eid)
        if el is None:
            del pending[eid]
        elif not automatic or has_circuit(el):
            restore.append(eid)
    candidates = collect_elements_without_circuit(doc, view) if mark else []
    if restore or candidates:
        transaction = Transaction(doc, title)
        transaction.Start()
        try:
            for eid in restore:
                _restore(view, eid, pending[eid])
                del pending[eid]
            if candidates:
                fields = _highlight_fields(_find_solid_fill_pattern_id(doc))
                for el in candidates:
                    settings = view.GetElementOverrides(el.Id)
                    original = dict((name, _field(settings, name)) for name in fields)
                    for name in sorted(fields):
                        getattr(settings, "Set" + name)(fields[name])
                    view.SetElementOverrides(el.Id, settings)
                    pending[el.Id] = (original, fields)
            if transaction.Commit() != TransactionStatus.Committed:
                raise RuntimeError(title)
        except Exception:
            if transaction.GetStatus() == TransactionStatus.Started:
                transaction.RollBack()
            raise
    if pending:
        views[key] = pending
    else:
        views.pop(key, None)
    return len(pending) if mark else len(restore)


def highlight_elements_without_circuit(doc, view):
    return _update(doc, view, True, False, tr(u"Подсветить элементы без цепи"))


def clear_highlight(doc, view):
    return _update(doc, view, False, False, tr(u"Снять подсветку без цепи"))


def _recheck_and_clear(doc):
    views = _highlighted_views()
    for key in list(views):
        if key[0] != _doc_key(doc):
            continue
        view = doc.GetElement(key[1])
        if view is None:
            views.pop(key, None)
        else:
            _update(doc, view, False, True, tr(u"Снять подсветку без цепи"))


def install_idling_watch(uiapp):
    """
    Подписывается на UIApplication.Idling один раз за сеанс Revit.
    Каждый тик, пока есть что
    перепроверять, снимает подсветку с элементов, у которых уже появилась
    цепь.
    """
    if script.get_envvar(_IDLING_KEY):
        return

    def _on_idling(sender, args):
        if not _highlighted_views():
            return

        doc = sender.ActiveUIDocument.Document if sender.ActiveUIDocument else None
        if doc is None:
            return

        try:
            _recheck_and_clear(doc)
        except Exception:
            script.get_logger().debug("Circuit highlight cleanup failed", exc_info=True)

    try:
        uiapp.Idling += _on_idling
        script.set_envvar(_IDLING_KEY, True)
    except:
        pass
