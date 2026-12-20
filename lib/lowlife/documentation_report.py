# -*- coding: utf-8 -*-
"""One immutable result snapshot for the WPF list and the Excel workbook."""

try:
    unicode
except NameError:
    unicode = str

from collections import OrderedDict, namedtuple
import re

from lowlife import documentation_registry_core as registry
from lowlife.i18n import tr


Row = namedtuple("Row", "key criterion system kit number sheet view level source link_id element_id "
                        "family type_name expected actual rule detail sheet_id comment")
Location = namedtuple("Location", "sheet view target linked can_3d")
_SYSTEMS = {"SPA": u"СПА", "SPS": u"СПС", "SOUE": u"СОУЭ", "SKS": u"СКС",
            "SKUD": u"СКУД", "SOT": u"СОТ", "SOTS": u"СОТС", "KNS": u"КНС"}
_TITLES = {key: title for key, topic, title in registry.REGISTRY}


def system_name(key, kit=u""):
    system = _SYSTEMS.get(key.split("-")[0])
    if system:
        return system
    for part in reversed(re.split(u"[^А-ЯЁ0-9]+", (kit or u"").upper())):
        if part in _SYSTEMS.values() or part in (u"СКК", u"ВСС", u"ЭОМ", u"ССМГН"):
            return part
    return tr(u"Общие", u"General")


def criterion(check):
    return tr(_TITLES[check.key]) if check.key in _TITLES else check.title


def filtered_indices(rows, key=None, kit=None, system=None, level=None, query=u""):
    terms = (query or u"").lower().split()
    return [i for i, row in enumerate(rows)
            if (key is None or row.key == key) and (kit is None or row.kit == kit)
            and (system is None or row.system == system) and (level is None or row.level == level)
            and (not terms or _matches_text(row, terms))]


def _matches_text(row, terms):
    text = u" ".join(unicode(value) for value in row if value is not None).lower()
    return all(term in text for term in terms)



def importance_levels():
    return (tr(u"Ошибка", u"Error"), tr(u"Проверить", u"Review"),
            tr(u"Недостаточно данных", u"Insufficient data"))


def finding_card(row, partial=False):
    """Shared presentation, independent of Revit and history status."""
    key = row.key
    rank = 1
    if key in ("frame", "GEN-110", "CAB-103", "SCH-103", "graphic_overlap"):
        rank = 0
    if partial or key == "GEN-105":
        rank = 2
    actions = {
        "frame": tr(u"Переместите объект внутрь рамки листа.", u"Move the object inside the sheet frame."),
        "overlap": tr(u"Сверьте графику в общей области видов до перемещения.", u"Inspect graphics in the shared area before moving views."),
        "graphic_overlap": tr(u"Проверьте область вручную. Наложение не подтверждено.", u"Inspect manually. Overlap is unconfirmed.") if partial else tr(u"Разведите пересекающуюся графику на листе.", u"Separate overlapping graphics on the sheet."),
        "GEN-105": tr(u"Сверьте принадлежность устройства и заполните комплект.", u"Check device membership and fill in the set."),
        "GEN-012": tr(u"Проверьте видимость марки и маркировку устройства на плане.", u"Check tag visibility and tag the device on the plan."),
        "GEN-106": tr(u"Проверьте комплект, границы вида и фильтры видимости.", u"Check set, crop and visibility filters."),
        "GEN-109": tr(u"Сверьте марки, обозначения и типы. Устройство и подключение могут иметь один адрес.",
                      u"Compare marks, designations and types. A connection may share the device address."),
        "GEN-110": tr(u"Восстановите привязку марки к объекту.", u"Reattach the tag to its object."),
        "CAB-101": tr(u"Проверьте путь цепи и расчёт длины.", u"Check circuit path and length calculation."),
        "CAB-102": tr(u"Проверьте, нужен ли проводник для этой цепи, и назначьте его.", u"Check whether this circuit needs a conductor and assign it if required."),
        "CAB-103": tr(u"Проверьте подключение цепи к источнику.", u"Check the circuit source connection."),
        "SCH-101": tr(u"Сверьте комплект, адрес, обозначение и тип узла с устройством.", u"Compare set, address, designation and node type with the device."),
        "SCH-103": tr(u"Сверьте количество узлов и устройств по адресу и обозначению.", u"Compare node and device counts by address and designation."),
        "legend": tr(u"Проверьте требование к легенде и её размещение.", u"Check legend requirements and placement."),
        "required_view": tr(u"Проверьте назначение листа и размещение обязательного вида.", u"Check sheet purpose and required view placement."),
    }
    action = actions.get(key, row.criterion)
    if key == "schematic":
        action = row.detail if partial else actions["SCH-101"]
    place = u" · ".join(filter(None, [row.kit, row.number, row.sheet, row.view, row.level,
                                      row.family, row.type_name, u"ID {}".format(row.element_id) if row.element_id else u""]))
    return dict(rank=rank, severity=importance_levels()[rank], place=place, action=action)


def card_text(row, card):
    parts = [row.rule, card["place"]]
    if row.detail not in (card["action"], row.rule):
        parts.append(row.detail)
    counts = row.key == "SCH-103"
    if row.actual:
        parts.append((tr(u"На схеме", u"On diagram") if counts else tr(u"Фактически", u"Actual")) + u" · " + row.actual)
    if row.expected:
        parts.append((tr(u"В модели", u"In model") if counts else tr(u"Ожидается", u"Expected")) + u" · " + row.expected)
    parts.append(tr(u"Что сделать", u"Action") + u" · " + card["action"])
    return u"\n".join(filter(None, parts))


def result_cards(rows, items):
    return [finding_card(row, (row.key == "graphic_overlap" and item.point is None) or
                         (row.key == "schematic" and isinstance(item.field, tuple)))
            for row, item in zip(rows, items)]


def grouped_indices(indices, causes, cards):
    """Select a visible representative even when the primary row is filtered out."""
    groups = OrderedDict()
    for i in indices:
        groups.setdefault(causes[i], []).append(i)
    for cause, members in groups.items():
        members.sort(key=lambda i: (cards[i]["rank"], i+1 != cause, i))
    return sorted(groups.values(), key=lambda ids: (cards[ids[0]]["rank"], causes[ids[0]]))


def columns():
    return [
        tr(u"ID проверки", u"Check ID"), tr(u"Критерий", u"Criterion"), tr(u"Система", u"System"),
        tr(u"Комплект", u"Sheet set"), tr(u"Номер", u"Number"), tr(u"Лист", u"Sheet"),
        tr(u"Вид", u"View"), tr(u"Этаж", u"Level"), tr(u"Модель или связь", u"Model or link"),
        tr(u"ID связи", u"Link ID"), tr(u"ID элемента", u"Element ID"), tr(u"Семейство", u"Family"),
        tr(u"Тип", u"Type"), tr(u"Ожидается", u"Expected"), tr(u"Фактически", u"Actual"),
        tr(u"Замечание", u"Finding"), tr(u"Описание", u"Details"),
        tr(u"ID листа", u"Sheet ID"), tr(u"Комментарий проектировщика", u"Designer comment"),
    ]


def tables(model, sheet_count, checks, rows, status, cards=None, causes=None):
    """Summary, all findings, per-system tabs and explicit coverage limitations."""
    from lowlife.xlsx_io import Formula
    groups = OrderedDict()
    keys = OrderedDict()
    with_findings = {row.key for row in rows}
    skipped = [[tr(u"ID проверки", u"Check ID"), tr(u"Критерий", u"Criterion"),
                tr(u"Причина или ограничение", u"Reason or limitation")]]
    for check in checks:
        system = system_name(check.key)
        if check.key not in with_findings:
            groups.setdefault(system, [])
            keys.setdefault(system, set()).add(check.key)
        if check.key in status:
            for message in status[check.key].splitlines():
                skipped.append([check.key, criterion(check), message])
    for row in rows:
        groups.setdefault(row.system, []).append(row)
        keys.setdefault(row.system, set()).add(row.key)
    summary = [[tr(u"Система", u"System"), tr(u"Проверки", u"Checks"),
                tr(u"Замечания", u"Findings"), tr(u"С ограничениями", u"Limited checks"),
                tr(u"Модель", u"Model"), tr(u"Листов в запуске", u"Sheets in run")]]
    all_title = tr(u"Все замечания", u"All findings")
    total = Formula(u"COUNTA('{}'!A:A)-1".format(all_title), len(rows))
    summary.append([tr(u"Весь запуск", u"Entire run"), len(checks), total, len(status), model, sheet_count])
    for name, items in groups.items():
        count = Formula(u"COUNTIF('{}'!C:C,A{})".format(all_title, len(summary) + 1), len(items))
        summary.append([name, len(keys[name]), count, len(keys[name].intersection(status)), model, sheet_count])
    widths = [19, 47, 15, 36, 12, 38, 40, 23, 45, 16, 17, 38, 40, 32, 32, 36, 62, 22, 40]
    header = columns()
    sheets = [(tr(u"Сводка", u"Summary"), summary, [26, 16, 17, 24, 53, 24]),
              (all_title, [header] + list(rows), widths)]
    for name, items in groups.items():
        sheets.append((name, [header] + items, widths))
    sheets.append((tr(u"Невыполненные проверки", u"Skipped checks"), skipped, [23, 50, 95]))
    if cards:
        overview = [[tr(u"Группа", u"Group"), tr(u"Важность", u"Priority"), tr(u"ID элемента", u"Element ID"),
                     tr(u"Замечание", u"Finding"), tr(u"Что сделать", u"Action")]]
        for members in grouped_indices(range(len(rows)), causes, cards):
            for i in members:
                overview.append([u"#{}".format(causes[i]), cards[i]["severity"], rows[i].element_id,
                                 rows[i].rule, cards[i]["action"]])
        sheets.append((tr(u"Группы замечаний", u"Finding groups"), overview, [14, 26, 18, 45, 80]))
    return sheets


def snapshot(doc, checks, findings, settings):
    """Resolve all Revit metadata inside the command, before opening a modeless window."""
    from Autodesk.Revit.DB import View, ViewSheet, Viewport, ScheduleSheetInstance
    from lowlife import linked_elements
    from lowlife.documentation_check_core import finding_export_row
    from lowlife.equipment_tags import id_int
    from lowlife.json_snapshot_common import safe_name
    from lowlife.loi_check import element_info, read_param

    rows, locations = [], []
    metadata = {}
    kit_name = settings.get("sheet_kit_param", u"")
    for check in checks:
        title = criterion(check)
        for f in findings.get(check.key, ()):
            key, _, number, rule, sheet_id, target_id, detail = finding_export_row(f)
            target = f.target
            el = f.linked if f.linked is not None else target
            view = f.view
            if view is None and target is not None:
                if isinstance(target, View) and not isinstance(target, ViewSheet):
                    view = target
                elif isinstance(target, Viewport):
                    view = doc.GetElement(target.ViewId)
                elif isinstance(target, ScheduleSheetInstance):
                    view = doc.GetElement(target.ScheduleId)
                elif target.ViewSpecific:
                    view = doc.GetElement(target.OwnerViewId)
            family = kind = level = kit = source = eid = link_id = u""
            can_3d = False
            if el is not None:
                link = target if f.linked is not None else None
                if link is not None:
                    link_id = unicode(target_id)
                eid = unicode(id_int(el.Id) if link is not None else target_id)
                source = safe_name(link) if link is not None else doc.Title
                pair = (link_id, eid)
                if pair not in metadata:
                    kind, family, symbol = element_info(el.Document, el)
                    model_item = not el.ViewSpecific and not isinstance(el, (View, Viewport, ScheduleSheetInstance))
                    if model_item:
                        level = linked_elements.level_name(linked_elements.Item(el, el.Document, link)) or u""
                        if kit_name:
                            kit = read_param(el.Document, el, kit_name, symbol)[1] or u""
                    metadata[pair] = family, kind, level, kit, model_item
                family, kind, level, kit, can_3d = metadata[pair]
            if not level and view is not None:
                level = safe_name(getattr(view, "GenLevel", None))
            kit = f.kit or kit
            expected = f.expected if f.expected is not None else u""
            actual = f.actual if f.actual is not None else u""
            rows.append(Row(key or check.key, title, system_name(check.key, kit), kit, number,
                            safe_name(f.sheet), safe_name(view), level, source, link_id, eid, family, kind,
                            unicode(expected), unicode(actual), rule, detail, sheet_id or u"", u""))
            locations.append(Location(f.sheet.UniqueId if f.sheet else None,
                                      view.UniqueId if view else None,
                                      target.UniqueId if target else None,
                                      f.linked.UniqueId if f.linked is not None else None, can_3d))
    return rows, locations
