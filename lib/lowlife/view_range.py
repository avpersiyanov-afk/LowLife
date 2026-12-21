# -*- coding: utf-8 -*-
"""
Выравнивание секущего диапазона планов — тело кнопки «Секущий диапазон»
(Tools.panel/AlignViewRange).

Диапазон задаётся так:
  - низ и глубина вида — уровень плана, смещение 0;
  - секущая плоскость — уровень плана, смещение 1200 мм (если до следующего
    этажа меньше 1400 мм — 900 мм);
  - верх — следующий этаж, смещение -200 мм.

Следующий этаж ищется так же, как верх подрезки у «Разреза по семейству»:
family_section.level_above по шаблону имени уровня (тот же корпус, другой
этаж, основной уровень этажа без комментария). Шаблон — из своих настроек
кнопки (view_range_settings, Shift+клик). Если выше уровней нет — верх
«Неограниченно».

Планы потолков пропускаются (у них диапазон смотрит вверх, смысл другой);
планы, у которых диапазон задаёт шаблон вида, — тоже, с пояснением: Revit
не даст изменить диапазон такого вида.
"""

from lowlife.element_ids import id_value
try:
    unicode  # noqa: F821 — IronPython/Python 2
except NameError:  # Python 3
    unicode = str


from Autodesk.Revit.DB import (
    BuiltInParameter, ElementId, PlanViewPlane, PlanViewRange, ViewPlan,
    ViewType
)
from lowlife.i18n import tr

from lowlife import family_section, geometry

MM_IN_FOOT = 304.8

BOTTOM_OFFSET_MM = 0.0
CUT_OFFSET_MM = 1200.0
# Низкий этаж (до уровня выше меньше LOW_FLOOR_MM) — секущая плоскость ниже.
LOW_FLOOR_MM = 1400.0
LOW_CUT_OFFSET_MM = 900.0
TOP_OFFSET_MM = -200.0

_SUPPORTED_TYPES = (ViewType.FloorPlan, ViewType.EngineeringPlan, ViewType.AreaPlan)


class RangeResult(object):
    """Итог по одному виду: error — причина пропуска (или None)."""

    def __init__(self, view):
        self.view = view
        self.top_level = None
        self.error = None
        self.cut_mm = None
        self.note = None

    def view_name(self):
        try:
            return self.view.Name
        except Exception:
            return unicode(id_value(self.view.Id))


def is_plan(view):
    """План, к которому применимо выравнивание (не шаблон, не потолок)."""
    return (isinstance(view, ViewPlan) and not view.IsTemplate
            and view.ViewType in _SUPPORTED_TYPES)


def _range_controlled_by_template(doc, view):
    """Имя шаблона вида, если он задаёт секущий диапазон, иначе None."""
    tid = view.ViewTemplateId
    if tid is None or tid == ElementId.InvalidElementId:
        return None
    template = doc.GetElement(tid)
    if template is None:
        return None
    range_id = ElementId(BuiltInParameter.PLAN_VIEW_RANGE)
    try:
        free = template.GetNonControlledTemplateParameterIds()
        if any(i == range_id for i in free):
            return None
    except Exception:
        pass
    try:
        return template.Name
    except Exception:
        return u"?"


def align_view_range(doc, view, level_template=None, choice=None):
    """
    Выставляет диапазон вида (внутри транзакции). Возвращает RangeResult;
    ошибка не бросается, а пишется в result.error.
    """
    result = RangeResult(view)

    level = view.GenLevel
    if level is None:
        result.error = tr(u"у вида нет уровня")
        return result

    template_name = _range_controlled_by_template(doc, view)
    if template_name is not None:
        result.error = tr(u"секущий диапазон задаёт шаблон вида «{}»").format(template_name)
        return result

    if choice is None:
        above, result.note = family_section.level_above(doc, level, level_template)
        bottom, bottom_mm, top_mm = level, BOTTOM_OFFSET_MM, TOP_OFFSET_MM
    else:
        bottom, bottom_mm, above, top_mm = choice[:4]
    result.top_level = above
    if choice and len(choice) == 6:
        cut_mm, depth_mm = choice[4:]
    else:
        cut_mm, depth_mm = cut_offset(level, above, top_mm), bottom_mm
    result.cut_mm = cut_mm
    height_mm = ((above.ProjectElevation - level.ProjectElevation) * MM_IN_FOOT
                 if above is not None else None)

    vr = view.GetViewRange()
    vr.SetLevelId(PlanViewPlane.BottomClipPlane, bottom.Id)
    vr.SetOffset(PlanViewPlane.BottomClipPlane, bottom_mm / MM_IN_FOOT)
    vr.SetLevelId(PlanViewPlane.ViewDepthPlane, bottom.Id)
    vr.SetOffset(PlanViewPlane.ViewDepthPlane, depth_mm / MM_IN_FOOT)
    vr.SetLevelId(PlanViewPlane.CutPlane, level.Id)
    vr.SetOffset(PlanViewPlane.CutPlane, cut_mm / MM_IN_FOOT)
    if above is not None:
        vr.SetLevelId(PlanViewPlane.TopClipPlane, above.Id)
        vr.SetOffset(PlanViewPlane.TopClipPlane, top_mm / MM_IN_FOOT)
    else:
        vr.SetLevelId(PlanViewPlane.TopClipPlane, PlanViewRange.Unlimited)
        vr.SetOffset(PlanViewPlane.TopClipPlane, 0.0)

    try:
        view.SetViewRange(vr)
    except Exception as ex:
        result.error = tr(u"Revit не принял диапазон: {}").format(ex)
        if height_mm is not None and height_mm + top_mm <= cut_mm:
            result.error = (tr(u"до уровня «{}» всего {:.0f} мм — секущая плоскость "
                            u"{:.0f} мм выше верха диапазона").format(
                                geometry.level_name(above), float(height_mm),
                                float(cut_mm)))
    return result


def cut_offset(level, above, top_mm=TOP_OFFSET_MM):
    if above is not None and (above.ProjectElevation - level.ProjectElevation) * MM_IN_FOOT + (top_mm if above.Id == level.Id else 0.0) < LOW_FLOOR_MM:
        return LOW_CUT_OFFSET_MM
    return CUT_OFFSET_MM
