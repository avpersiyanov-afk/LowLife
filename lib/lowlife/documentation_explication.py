# -*- coding: utf-8 -*-
"""Read-only comparison of placed room schedules with their source plans."""

from Autodesk.Revit.DB import SectionType, ViewPlan, ViewSchedule, ViewType

from lowlife import documentation_check_core as core
from lowlife import room_explication, room_explication_settings, schedule_excel
from lowlife.equipment_tags import id_int
from lowlife.fop_catalog import split_names
from lowlife.i18n import tr
from lowlife.link_views import safe_name
from lowlife.loi_check import read_param
from lowlife.room_explication_core import area_text


_ROOM_BUILTINS = dict(zip(("number", "name", "area"), room_explication.COLUMN_BIPS))


class ExplicationAudit(object):
    def __init__(self, doc, settings):
        self.doc = doc
        self.token = settings.get("explication_token", u"Экспликация").strip()
        self.floor_param = settings.get("explication_floor_param", u"").strip()
        self.area_tolerance = settings.get("explication_area_tolerance", 0.01)
        self.source_tokens = split_names(settings.get("explication_source_filter"))
        stored = room_explication_settings.SETTINGS.get_settings_silent()
        self.room_params = room_explication_settings.room_params(stored)
        self.column_aliases = {key: title for key, title, _ in room_explication_settings.columns(stored)}
        self.tables = {}
        self.rooms = {}

    def _plan_floor(self, plan, sheet_name=u""):
        level = plan.GenLevel
        if self.floor_param:
            for owner in (plan, level):
                if owner is not None:
                    _, text = read_param(self.doc, owner, self.floor_param)
                    number = core.floor_number(text)
                    if number is not None:
                        return number
            return None
        for text in (safe_name(level) if level is not None else u"", safe_name(plan), sheet_name):
            number = core.floor_number(text)
            if number is not None:
                return number
        return None

    def _read_table(self, schedule):
        if schedule.Id not in self.tables:
            self.tables[schedule.Id] = core.read_room_table(
                schedule_excel.rendered_rows(schedule, SectionType.Header),
                schedule_excel.rendered_rows(schedule, SectionType.Body),
                self.column_aliases)
        return self.tables[schedule.Id]

    def _room_values(self, schedule, table, plan, mark):
        sources = mark[1] if mark else ()
        params = dict(self.room_params, levels=[])
        if not mark and not schedule.Definition.IsKeySchedule:
            fields = schedule_excel._visible_fields(schedule)
            for key, index in table.columns.items():
                if index >= len(fields):
                    continue
                field = fields[index]
                parameter_id = id_int(field.ParameterId)
                if parameter_id > 0 or (key == "category" and parameter_id < -1):
                    params[key] = field.GetName()
                elif key in _ROOM_BUILTINS and parameter_id == int(_ROOM_BUILTINS[key]):
                    params[key] = u""
        key = (plan.Id, tuple(sorted((name, value) for name, value in params.items() if name != "levels")),
               tuple(sources))
        if key not in self.rooms:
            def include(label):
                return (not sources or label in sources) and (
                    not self.source_tokens or any(core.contains(label, token) for token in self.source_tokens))

            by_source, _, _ = room_explication.collect_fragment_rooms(
                self.doc, plan, params, allow_uncropped=True, source_filter=include)
            self.rooms[key] = room_explication.pick_rooms(by_source, sources)
        return self.rooms[key], bool(params.get("category") and "category" in table.columns)

    def findings(self, row, placements):
        # Avoid IronPython 2.7 generator compilation errors on comprehensions.
        results = []
        plans = [p.view for p in placements if isinstance(p.view, ViewPlan)
                 and p.view.ViewType in (ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.EngineeringPlan)]
        seen = set()
        for item in placements:
            schedule = item.view
            if (not isinstance(schedule, ViewSchedule) or schedule.Id in seen
                    or not core.contains(safe_name(schedule), self.token)):
                continue
            seen.add(schedule.Id)
            name = safe_name(schedule)
            mark = room_explication.read_mark(schedule)
            try:
                table = self._read_table(schedule)
            except Exception:
                results.append((item.element, tr(u"Шапка и строки экспликации недоступны",
                                       u"Room schedule title and rows unavailable"), name))
                continue

            title = table.title if schedule.Definition.ShowTitle else u""
            title_floor = core.floor_number(title)
            if mark:
                candidates = [plan for plan in plans if plan.UniqueId == mark[0]]
            else:
                candidates = plans
                if len(plans) > 1 and title_floor is not None:
                    candidates = [plan for plan in plans if self._plan_floor(plan) == title_floor]
            if len(candidates) != 1:
                rule = (tr(u"Исходный план экспликации не найден на листе", u"Room schedule source plan is absent")
                        if not plans or mark else tr(u"План экспликации определяется неоднозначно",
                                                     u"Room schedule plan is ambiguous"))
                results.append((item.element, rule, name))
                continue
            plan = candidates[0]
            expected_floor = self._plan_floor(plan, row.name)
            if expected_floor is None:
                results.append((item.element, tr(u"Номер этажа плана не определён", u"Plan floor number is unavailable"), safe_name(plan)))
            elif title_floor != expected_floor:
                results.append((item.element, tr(u"Этаж в шапке экспликации не совпадает с планом",
                                       u"Floor in the room schedule title differs from the plan"), tr(
                    u"{} · ожидается этаж {} · шапка: «{}»",
                    u"{} · expected floor {} · title: “{}”").format(name, expected_floor, title), dict(
                        view=plan, expected=expected_floor, actual=title)))
            if not table.columns:
                results.append((item.element, tr(u"Графы экспликации не распознаны", u"Room schedule columns not recognized"), name))
                continue
            try:
                rooms, compare_category = self._room_values(schedule, table, plan, mark)
            except Exception:
                results.append((item.element, tr(u"Данные помещений плана недоступны", u"Plan room data is unavailable"), safe_name(plan)))
                continue
            if not any((room.get("number") or u"").strip() for room in rooms):
                results.append((item.element, tr(u"На плане нет помещений с номером для сверки",
                                       u"The plan has no numbered rooms to compare"), safe_name(plan)))
                continue
            for difference in core.compare_room_table(rooms, table.rooms, self.area_tolerance, compare_category):
                rule, detail = _describe_difference(difference)
                results.append((item.element, rule, u"{} · {} · {}".format(name, difference.number, detail), dict(
                    view=plan, expected=difference.expected, actual=difference.actual)))
        return results


def _describe_difference(diff):
    if diff.kind == "duplicate_model":
        return tr(u"Повтор номера помещения на плане", u"Duplicate room number on plan"), u"× {}".format(diff.expected)
    if diff.kind == "duplicate_table":
        return tr(u"Повтор номера помещения в экспликации", u"Duplicate room number in schedule"), u"× {}".format(diff.actual)
    if diff.kind == "missing":
        return tr(u"Помещение отсутствует в экспликации", u"Room missing from schedule"), diff.expected or u""
    if diff.kind == "extra":
        return tr(u"Помещение экспликации отсутствует на плане", u"Scheduled room missing from plan"), diff.actual or u""
    fields = {
        "name": tr(u"Наименование", u"Name"), "area": tr(u"Площадь, м²", u"Area, m²"),
        "category": tr(u"Категория помещения", u"Room category"),
    }
    expected = area_text(diff.expected, 3) if diff.field == "area" else diff.expected
    detail = tr(u"{} · план: «{}» · экспликация: «{}»",
                u"{} · plan: “{}” · schedule: “{}”").format(fields[diff.field], expected or u"", diff.actual or u"")
    return tr(u"Значение помещения в экспликации отличается", u"Room value differs in schedule"), detail
