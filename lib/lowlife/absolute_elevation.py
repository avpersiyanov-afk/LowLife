# -*- coding: utf-8 -*-
"""Геодезические отметки одного экземпляра. Порядок значений — верх, центр, низ."""

import math

from lowlife.element_ids import id_value
from lowlife.i18n import N_, tr
from lowlife.level_views_core import MM_IN_FOOT
from lowlife.settings_core import NumberField

TITLE = N_(u"Абсолютная отметка")
TARGET = NumberField("target_m", u"", N_(u"Новая отметка, м"))
TOL_MM = 0.01


def height_marks(bottom, top):
    """Верх, середина высоты и низ в исходной системе координат."""
    return top, (top + bottom) / 2.0, bottom


def shared_marks(location, points):
    """Переводим крайние точки из внутренних координат в общие только один раз."""
    if not points:
        raise ValueError(tr(u"Не удалось определить габариты семейства."))
    ends = (min(points, key=lambda p: p.Z), max(points, key=lambda p: p.Z))
    bottom, top = [location.GetProjectPosition(p).Elevation * MM_IN_FOOT for p in ends]
    return height_marks(bottom, top)


def solid_points(instance):
    """Углы габаритов твёрдых тел в координатах модели, без условных линий."""
    from lowlife.equipment_tags_links import bbox_points
    from lowlife.loi_fill import get_element_solids

    return [p for solid in get_element_solids(instance)
            for p in bbox_points(solid.GetBoundingBox())]


def measure(doc, instance):
    """Тела исключают условные линии. Для семейства без тел явно отмечаем резерв."""
    from lowlife.equipment_tags_links import bbox_points

    points = solid_points(instance)
    fallback = not points
    if fallback:
        box = instance.get_BoundingBox(None)
        if box is not None:
            points = bbox_points(box)
    return shared_marks(doc.ActiveProjectLocation, points), fallback


def shift_mm(marks, index, text):
    target, error = TARGET.parse(text)
    if error or math.isnan(target) or math.isinf(target * 1000.0):
        raise ValueError(tr(u"Введите отметку в метрах, например 126,500."))
    return target * 1000.0 - marks[index]


def check_move(before, after, delta):
    if any(abs(new - old - delta) > TOL_MM for old, new in zip(before, after)):
        raise ValueError(tr(u"Отметки после перемещения расходятся с расчётом. Проверьте основу и зависимости."))


def blocked_reason(doc, instance):
    if doc.IsReadOnly:
        return tr(u"Документ открыт только для чтения.")
    if instance.Pinned:
        return tr(u"Семейство закреплено. Для перемещения снимите закрепление.")
    if id_value(instance.GroupId) != -1 or instance.SuperComponent is not None:
        return tr(u"Элемент входит в группу или вложен в семейство. Доступен только просмотр.")
    return None


def move(doc, instance, delta, preview):
    """Меняем Z одной транзакцией. Привязка может ограничить фактический сдвиг."""
    from Autodesk.Revit.DB import Transaction, TransactionStatus, XYZ
    from lowlife.slab_marks import ft, shift_instance_z

    if abs(delta) <= TOL_MM:
        return
    reason = blocked_reason(doc, instance)
    if reason:
        raise ValueError(reason)
    before, fallback = measure(doc, instance)
    if (before, fallback) != preview:
        raise ValueError(tr(u"Отметки изменились. Проверьте обновлённые значения и повторите ввод."))
    origin = instance.GetTransform().Origin
    tx = Transaction(doc, tr(TITLE))
    tx.Start()
    try:
        error = shift_instance_z(doc, instance, ft(delta))
        if error is not None:
            raise ValueError(error)
        doc.Regenerate()
        after, now_fallback = measure(doc, instance)
        check_move(before, after, delta)
        expected = origin.Add(XYZ(0, 0, ft(delta)))
        if fallback != now_fallback or instance.GetTransform().Origin.DistanceTo(expected) > ft(TOL_MM):
            raise ValueError(tr(u"Основа или зависимости мешают переместить семейство строго по вертикали."))
        if tx.Commit() != TransactionStatus.Committed:
            raise ValueError(tr(u"Revit не применил перемещение."))
    except Exception:
        if tx.GetStatus() == TransactionStatus.Started:
            tx.RollBack()
        raise


def selected(uidoc):
    from Autodesk.Revit.DB import FamilyInstance
    from lowlife.selection import get_single_selection
    instance = get_single_selection(uidoc.Document, uidoc, silent=True)
    if isinstance(instance, FamilyInstance) and not instance.ViewSpecific:
        return instance
    return None


def apply_request(uidoc, document, uid, delta, preview):
    """Revalidate the target when Revit executes the queued OK click."""
    if uidoc is None or uidoc.Document != document:
        raise ValueError(tr(u"Вернитесь в модель, для которой открыто окно."))
    instance = selected(uidoc)
    if instance is None or instance.UniqueId != uid:
        raise ValueError(tr(u"Выбор изменился. Повторите ввод для нужного семейства."))
    move(document, instance, delta, preview)
