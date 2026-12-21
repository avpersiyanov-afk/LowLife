# -*- coding: utf-8 -*-
__title__ = u"Точки доступа\nна двери"
__doc__ = (
    u"Расставляет элементы точки доступа СКУД на двери выбранных помещений "
    u"активного вида: для каждого помещения выбирается тип точки доступа, "
    u"его состав ставится по мнемосхеме двери. Shift+клик — мнемосхема "
    u"двери и типы точек доступа."
)
__author__ = "Pipers"

import clr
from lowlife.i18n import tr

clr.AddReference('RevitAPI')
clr.AddReference('RevitAPIUI')

from lowlife.dialogs import Forms
from pyrevit import revit, script as pyrevit_script
forms = Forms()

from lowlife.geometry import get_document_levels
from lowlife import skud_door_layout as layout
from lowlife import skud_door_placement as sdp
from lowlife import skud_door_placement_settings as sdps
from lowlife.skud_door_rooms_form import show_rooms_table

doc = revit.doc
view = doc.ActiveView
output = pyrevit_script.get_output()


# ------------------------------------------------------------
# НАСТРОЙКИ И ДАННЫЕ
# ------------------------------------------------------------

settings = sdps.get_settings_silent()

# Подсветка прошлого «Показать на плане» живёт до следующего запуска кнопки.
doc_key = doc.PathName or doc.Title
old_markers = settings["preview_markers"].get(doc_key)
if old_markers:
    with revit.Transaction(tr(u"Точки доступа: убрать подсветку дверей")):
        sdp.remove_door_markers(doc, old_markers)
    sdps.save_preview_markers(doc_key, [])

access_types = sdps.require_access_types(settings)
slots = settings["slots"]

rooms = sdp.collect_rooms_with_doors(doc, view)
if not rooms:
    forms.alert(
        tr(u"На активном виде не найдено помещений — ни в текущей модели, ни в "
        u"связях (для связей нужен план этажа: помещения берутся с его уровня)."),
        exitscript=True
    )

keywords = layout.parse_keywords(settings["door_keywords_text"])
include_outside = settings["include_outside"]


def auto_of(entry):
    return sdp.door_auto_included(entry, keywords, include_outside)


type_names = [t["name"] for t in access_types]
answer = show_rooms_table(rooms, type_names, settings["room_types"], settings["room_number_param"],
                          auto_of, settings["door_overrides"])
if answer is None:
    forms.alert(tr(u"Операция отменена."), exitscript=True)

choice = answer["choice"]
overrides = answer["overrides"]
sdps.save_room_types(dict((room.key, choice.get(room.key, u"")) for room in rooms))
sdps.save_door_overrides(overrides)
active_overrides = dict((k, v) for k, v in overrides.items() if v is not None)


def door_included(entry):
    return sdp.door_included(entry, keywords, include_outside, active_overrides)


selected_rooms = [room for room in rooms if choice.get(room.key)]
if not selected_rooms:
    forms.alert(tr(u"Ни одному помещению не выбран тип точки доступа — нечего расставлять "
                u"и показывать."), exitscript=True)


# ------------------------------------------------------------
# ПОКАЗАТЬ НА ПЛАНЕ (без расстановки)
# ------------------------------------------------------------

if answer["action"] == "preview":
    if not sdp.is_plan_view(view):
        forms.alert(tr(u"Подсветка дверей рисуется только на плане этажа — откройте план "
                    u"и запустите кнопку снова. Выбор типов и дверей сохранён."), exitscript=True)
    marked = []
    seen = set()
    for room in selected_rooms:
        for entry in room.doors:
            if entry.unique_key in seen:
                continue
            seen.add(entry.unique_key)
            marked.append((entry, door_included(entry)))
    with revit.Transaction(tr(u"Точки доступа: подсветить двери")):
        marker_ids = sdp.draw_door_markers(doc, view, marked)
    sdps.save_preview_markers(doc_key, marker_ids)
    included_count = sum(1 for _e, inc in marked if inc)
    forms.alert(
        tr(u"На активном виде обведены двери помещений с выбранным типом:\n\n"
        u"зелёный — будет оснащена: {}\n"
        u"красный — исключена (фильтром или вручную): {}\n\n"
        u"Выбор типов и дверей сохранён. Подсветка уберётся при следующем "
        u"запуске кнопки — запустите её снова, чтобы поправить выбор или "
        u"расставить.").format(included_count, len(marked) - included_count),
        exitscript=True
    )

items_by_type = {}
stale_by_type = {}
for access_type in access_types:
    items, stale = layout.composition_items(access_type, slots)
    items_by_type[access_type["name"]] = items
    stale_by_type[access_type["name"]] = stale


# ------------------------------------------------------------
# РАССТАНОВКА
# ------------------------------------------------------------

sorted_levels = get_document_levels(doc)
symbols = sdp.SymbolIndex(doc)
existing = sdp.ExistingIndex(doc)
processed_doors = set()
report = []
totals = {"created": 0, "duplicate": 0, "failed": 0, "doors": 0, "shared": 0}

with revit.Transaction(tr(u"Точки доступа на двери")):
    for room in selected_rooms:
        type_name = choice[room.key]
        items = items_by_type.get(type_name) or []
        row = {"room": room, "type": type_name, "doors": 0, "created": 0, "duplicate": 0,
               "failed": 0, "shared": 0, "excluded": 0, "missing_types": set(), "failed_names": set()}

        for entry in room.doors:
            if not door_included(entry):
                row["excluded"] += 1
                continue
            if entry.unique_key in processed_doors:
                row["shared"] += 1
                continue
            processed_doors.add(entry.unique_key)
            row["doors"] += 1
            result = sdp.place_access_point(doc, entry, items, symbols, sorted_levels, existing)
            row["created"] += result["created"]
            row["duplicate"] += result["duplicate"]
            row["failed"] += result["failed"]
            row["missing_types"].update(result["missing_types"])
            row["failed_names"].update(result["failed_names"])

        for key in ("created", "duplicate", "failed", "doors", "shared"):
            totals[key] += row[key]
        report.append(row)


# ------------------------------------------------------------
# ОТЧЁТ
# ------------------------------------------------------------

output.print_md(tr(u"### Точки доступа на двери"))
for row in report:
    room = row["room"]
    title = room.display_name(settings["room_number_param"]) or tr(u"(без имени)")
    line = tr(u"- **{}** — тип «{}»: дверей обработано {}, поставлено {}, уже стояло {}, не удалось {}").format(
        title, row["type"], row["doors"], row["created"], row["duplicate"], row["failed"]
    )
    if row["excluded"]:
        line += tr(u"; дверей не оснащается (фильтр/вручную): {}").format(row["excluded"])
    if row["shared"]:
        line += tr(u"; дверей пропущено (уже обработаны с другим помещением): {}").format(row["shared"])
    if row["missing_types"]:
        line += tr(u"; **нет в проекте типоразмеров**: {}").format(u", ".join(sorted(row["missing_types"])))
    if row["failed_names"]:
        line += tr(u"; не удалось вставить: {}").format(u", ".join(sorted(row["failed_names"])))
    output.print_md(line)

used_types = set(row["type"] for row in report)
for type_name in sorted(used_types):
    stale = stale_by_type.get(type_name) or []
    if stale:
        output.print_md(
            tr(u"- Тип «{}»: пропущены места, чьё семейство убрано с места на мнемосхеме: {}").format(
                type_name, u", ".join(u"{} : {}".format(f, t) for _k, f, t in stale)
            )
        )

forms.alert(
    tr(u"Готово.\n\n"
    u"Дверей обработано: {}\n"
    u"Поставлено элементов: {}\n"
    u"Уже стояли (пропущено): {}\n"
    u"Не удалось вставить: {}\n"
    u"Дверей пропущено (общие с другим помещением): {}\n\n"
    u"Подробности — в окне вывода.").format(
        totals["doors"], totals["created"], totals["duplicate"], totals["failed"], totals["shared"]
    )
)
