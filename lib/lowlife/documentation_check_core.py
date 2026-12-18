# -*- coding: utf-8 -*-
"""Rules for sheet numbering and the two-column document register."""

try:
    basestring
except NameError:
    basestring = str

from collections import Counter, defaultdict, namedtuple
import re

from lowlife.i18n import N_, tr
from lowlife.element_ids import id_value
from lowlife.link_datums_core import natural_key


CheckOption = namedtuple("CheckOption", "key title required")
EXTRA_IDS = frozenset(("GEN-101", "GEN-103", "GEN-105", "GEN-106", "GEN-108", "GEN-109",
                       "GEN-110", "GEN-111", "SCH-101", "SCH-103"))
CAB_IDS = frozenset(("CAB-101", "CAB-102", "CAB-103"))
OPT_IN_CHECKS = CAB_IDS | EXTRA_IDS | frozenset(("register", "explication_content", "graphic_overlap"))
ParameterRule = namedtuple("ParameterRule", "name scope parameter operation expected sheet_filter")


def extra_options():
    labels = {
        "CAB-101": tr(u"Нулевая длина цепи", u"Zero circuit length"),
        "CAB-102": tr(u"Не назначен проводник", u"Missing conductor"),
        "CAB-103": tr(u"Цепь без источника", u"Circuit without source"),
        "GEN-101": tr(u"Устройства одного типа в одной точке", u"Same device type at the same point"),
        "GEN-103": tr(u"Проверить привязку уровня по высоте", u"Review level by elevation"),
        "GEN-105": tr(u"Нет комплекта у оборудования на плане", u"Plan device without a set"),
        "GEN-106": tr(u"Оборудование не видно на планах комплекта", u"Device missing on set plans"),
        "GEN-108": tr(u"Пустые спецификации", u"Empty schedules"),
        "GEN-109": tr(u"Повтор марки или адреса в комплекте", u"Repeated mark or address in set"),
        "GEN-110": tr(u"Марки без объекта", u"Orphan tags"),
        "GEN-111": tr(u"Вопросительный знак в марке", u"Question mark in tag"),
        "SCH-101": tr(u"Устройство без узла схемы", u"Device without diagram node"),
        "SCH-103": tr(u"Количество устройств и узлов", u"Device and node counts"),
    }
    for key in sorted(labels):
        required = ("audit_device_match_param",) if key.startswith("SCH") else ()
        if key == "GEN-109":
            required = ("device_address_param",)
        yield CheckOption(key, u"{} · {}".format(key, labels[key]), required)


def placement_checks():
    """Checks using shared sheet placements or the Excel register."""
    return (
        CheckOption("frame", tr(u"Виды в границах рамки", u"Views inside the frame"),
                    ("titleblock_token",)),
        CheckOption("overlap", tr(u"Пересечения габаритов на листе", u"Sheet bounds overlaps"), ()),
        CheckOption("graphic_overlap", tr(u"Фактические наложения графики", u"Actual graphics overlaps"), ()),
        CheckOption("required_view", tr(u"Обязательный вид", u"Required view"), ("view_prefix",)),
        CheckOption("legend", tr(u"Обязательная легенда", u"Required legend"), ("legend_token",)),
        CheckOption("explication", tr(u"Экспликация на листах с планами", u"Room schedule on plan sheets"),
                    ("explication_token",)),
        CheckOption("explication_content", tr(u"Сверка экспликации с планом", u"Compare room schedule with plan"),
                    ("explication_token",)),
        CheckOption("room_tags", tr(u"Марки помещений на планах", u"Room tags on plans"),
                    ("room_tag_token",)),
        CheckOption("schematic", tr(u"Сопоставление узлов схемы с устройствами",
                                    u"Match schematic nodes to devices"),
                    ("audit_device_match_param",)),
        CheckOption("register", tr(u"Количество и имена листов по Excel", u"Sheet counts and names from Excel"), ()),
    )


def node_match_problem(kit_param, kit, match_param, value, sheet_kit, designation_param=None, designation=None):
    """None denotes an absent parameter. Empty strings denote existing blank fields."""
    reasons, actions, actual, missing = [], [], [], []
    fields = [(kit_param, kit), (match_param, value)]
    if designation_param:
        fields.append((designation_param, designation))
    for name, text in fields:
        if (text or u"").strip():
            actual.append(u"{} = «{}»".format(name, text.strip()))
            continue
        missing.append(name)
        if text is None:
            reasons.append(tr(u"У узла нет параметра «{}»", u"Node has no parameter “{}”").format(name))
            actions.append(tr(u"Проверьте имя «{}» в настройках и наличие параметра у экземпляра или типа узла.",
                              u"Check the name “{}” in settings and the node instance or type binding.").format(name))
            state = tr(u"отсутствует", u"absent")
        else:
            reasons.append(tr(u"У узла не заполнен «{}»", u"Blank node parameter “{}”").format(name))
            actions.append(tr(u"Заполните «{}» у узла тем же значением, что и у устройства в модели.",
                              u"Set “{}” on the node to the same value as on the model device.").format(name))
            state = tr(u"пусто", u"blank")
        actual.append(u"{} — {}".format(name, state))
    if kit_param in missing and sheet_kit:
        actions.append(tr(u"Комплект листа для сверки — «{}».", u"Sheet set for reference — “{}”.").format(sheet_kit))
    expected = tr(u"«{}» и «{}» заполнены и совпадают с данными устройства",
                  u"“{}” and “{}” are filled in and match the device").format(kit_param, match_param)
    if designation_param:
        expected = tr(u"«{}», «{}» и «{}» заполнены и совпадают с данными устройства",
                      u"“{}”, “{}” and “{}” are filled in and match the device").format(
                          kit_param, match_param, designation_param)
    return (u" · ".join(reasons), u" ".join(actions), expected, u" · ".join(actual), tuple(missing))


def device_match_key(kit, value, designation=None):
    """Match only non-empty parameter values within the same full sheet set."""
    kit = (kit or u"").strip()
    value = (value or u"").strip()
    if not kit or not value:
        return None
    if designation is None:
        return kit, value
    return kit, value, designation.strip()


def finding_export_row(finding):
    """Keep the original check key and IDs, independent of UI localization."""
    # Excel rounds numbers past 15 significant digits. Preserve IDs as text.
    sheet_id = str(id_value(finding.sheet.Id)) if finding.sheet is not None else None
    target_id = str(id_value(finding.target.Id)) if finding.target is not None else None
    return [finding.check_id, finding.kit, finding.number, finding.rule,
            sheet_id, target_id, finding.detail]


RULE_SCOPE_LABELS = (
    ("sheet", N_(u"Лист")),
    ("placed_view", N_(u"Размещённый вид")),
)
RULE_OPERATION_LABELS = (
    ("filled", N_(u"Заполнено")),
    ("equals", N_(u"Точно совпадает")),
    ("contains", N_(u"Содержит текст")),
    ("starts_with", N_(u"Начинается с текста")),
)


def custom_check_key(name):
    return u"custom:" + name.strip().lower()


def parameter_rule(values):
    """Normalize a saved or edited rule. Invalid rules are not runnable."""
    if not isinstance(values, dict):
        return None
    if any(not isinstance(values.get(key, u""), basestring) for key in ParameterRule._fields):
        return None
    name = (values.get("name") or u"").strip()
    scope = values.get("scope")
    operation = values.get("operation")
    expected = (values.get("expected") or u"").strip()
    if not name or scope not in dict(RULE_SCOPE_LABELS) or operation not in dict(RULE_OPERATION_LABELS):
        return None
    if operation != "filled" and not expected:
        return None
    return ParameterRule(name, scope, (values.get("parameter") or u"").strip(),
                         operation, expected, (values.get("sheet_filter") or u"").strip())


def rule_matches(rule, found, value):
    """Text conditions on a model value. A missing parameter always fails."""
    if not found:
        return False
    value = (value or u"").strip()
    if rule.operation == "filled":
        return bool(value)
    if rule.operation == "equals":
        return value == rule.expected
    if rule.operation == "starts_with":
        return value.lower().startswith(rule.expected.lower())
    return contains(value, rule.expected)


def contains(value, token):
    return token.lower() in value.lower()


def excluded(name, masks):
    return any(contains(name, mask) for mask in masks)


def sheet_sort_key(row):
    return (row.kit, not bool(row.number), natural_key(row.number), natural_key(row.name))


def numbering(rows):
    """Return invalid sheets, duplicate groups and missing intervals per set."""
    numbers = defaultdict(lambda: defaultdict(list))
    invalid = []
    for row in rows:
        if not re.match(r"^[0-9]+$", row.number) or int(row.number) == 0:
            invalid.append(row)
            continue
        numbers[row.kit][int(row.number)].append(row)

    duplicates, gaps = [], []
    for kit in sorted(numbers):
        expected = 1
        for number, group in sorted(numbers[kit].items()):
            if len(group) > 1:
                duplicates.append((number, group))
            if number > expected:
                gaps.append((kit, expected, number - 1))
            expected = number + 1
    return invalid, duplicates, gaps


def kit_matches(kit, kit_filter, prefixes=u""):
    """Keep commas in set codes. Prefixes use semicolons and match the start only."""
    starts = tuple(p.strip().lower() for p in (prefixes or u"").split(u";") if p.strip())
    return contains(kit, kit_filter) and (not starts or kit.lower().startswith(starts))


def read_register(rows, masks, kit_filter, prefixes=u""):
    """Read the first two columns, with optional known column headers."""
    result = []
    first = True
    for index, row in enumerate(rows, 1):
        kit, name = [value or u"" for value in (list(row) + [None, None])[:2]]
        kit = kit.strip()
        trimmed_name = name.strip()
        if not kit and not trimmed_name:
            continue
        header = (first and kit.lower() in (u"комплект", u"sheet set", u"set")
                  and trimmed_name.lower() in (u"имя листа", u"наименование листа", u"sheet name"))
        first = False
        if header:
            continue
        if not kit or not trimmed_name:
            raise ValueError(index)
        if kit_matches(kit, kit_filter, prefixes) and not excluded(name, masks):
            result.append((kit, name))
    return result


def compare_register(model_rows, register):
    """Count each sheet name occurrence, including repeated names."""
    model = Counter((row.kit, row.name) for row in model_rows)
    expected = Counter(register)
    return model - expected, expected - model


def contains_box(frame, box, tolerance):
    return (frame[0] - tolerance <= box[0] and frame[1] - tolerance <= box[1]
            and frame[2] + tolerance >= box[2] and frame[3] + tolerance >= box[3])


_FLOOR = re.compile(
    u"(?<![^\\W_])(?:этаж|floor)\\s*(?:№\\s*)?([+-]?\\d+)(?![^\\W_]|[.,]\\d)"
    u"|(?<![^\\W_])(?<![.,])([+-]?\\d+)(?:[- ]?(?:й|ый|ой|го|ого|м|ом|му|ому))?"
    u"\\s*(?:этаж(?:а|е|у|ом)?|floor)(?![^\\W_])",
    re.IGNORECASE | re.UNICODE)
_INTEGER = re.compile(u"^[+-]?\\d+$", re.UNICODE)
_AREA = re.compile(u"^([0-9]+(?:[.,][0-9]+)?)(?:\\s*[мm](?:²|\\^?2))?$", re.IGNORECASE)
_COLUMN_NAMES = (
    ("number", (u"номер", u"№", u"room number", u"number")),
    ("name", (u"наименование", u"имя", u"название", u"room name", u"name")),
    ("area", (u"площадь", u"area")),
    ("category", (u"категория", u"кат.", u"category")),
)
_REQUIRED_ROOM_COLUMNS = {"number", "name", "area"}
_TOTAL_LABELS = (u"итого", u"всего", u"общая площадь", u"grand total", u"total")

RoomTable = namedtuple("RoomTable", "title columns rooms")
RoomDifference = namedtuple("RoomDifference", "kind number field expected actual")


def floor_number(value):
    """A signed floor number in a heading, or a standalone floor value."""
    text = re.sub(u"[−–‑‐]", u"-", (value or u"").strip())
    if _INTEGER.match(text):
        return int(text)
    numbers = {int(first or second) for first, second in _FLOOR.findall(text)}
    return next(iter(numbers)) if len(numbers) == 1 else None


def read_room_table(header, body, column_aliases=None):
    """Read the rendered title, columns and room data of a Revit schedule."""
    header = list(header)
    table_rows = header + list(body)
    aliases = {caption.strip().lower(): key for key, caption in (column_aliases or {}).items() if caption}
    title = []
    for row_index, row in enumerate(table_rows):
        columns = {}
        for column, value in enumerate(row):
            caption = (value or u"").strip().lower()
            if caption in aliases:
                columns.setdefault(aliases[caption], column)
                continue
            if caption.startswith((u"№ п/п", u"№ п.п.")):
                continue
            for key, names in _COLUMN_NAMES:
                if any(caption == name or caption.startswith(name + u" ") or
                       caption.startswith(name + u",") for name in names):
                    columns.setdefault(key, column)
        if _REQUIRED_ROOM_COLUMNS.issubset(columns):
            break
        if row_index < len(header):
            title.extend(cell.strip() for cell in row if cell and cell.strip())
    else:
        return RoomTable(u" · ".join(title), {}, [])

    rooms = []
    for row in table_rows[row_index + 1:]:
        values = {key: (row[i] or u"").strip() if i < len(row) else u"" for key, i in columns.items()}
        number = values["number"]
        if (not number or not any(values.get(key) for key in ("name", "area", "category"))
                or any(values[key].lower().startswith(_TOTAL_LABELS) for key in ("number", "name"))):
            continue
        rooms.append(values)
    return RoomTable(u" · ".join(title), columns, rooms)


def _area_m2(value):
    if value is None:
        return None, 0.0
    text = u"{}".format(value).strip().replace(u"\xa0", u" ").replace(u"\u202f", u" ")
    text = re.sub(r"(?<=\d) +(?=\d)", "", text)
    match = _AREA.match(text)
    if not match:
        return None, 0.0
    number = match.group(1).replace(u",", u".")
    decimals = len(number.partition(u".")[2])
    return float(number), 0.5 * (10.0 ** -decimals)


def compare_room_table(model_rooms, table_rooms, area_tolerance, compare_category=False):
    """Compare by room number. Ambiguous numbers are reported without pairing rows."""
    model, table = defaultdict(list), defaultdict(list)
    for rows, index in ((model_rooms, model), (table_rooms, table)):
        for room in rows:
            number = (room.get("number") or u"").strip()
            if number:
                index[number].append(room)
    for number in sorted(set(model) | set(table), key=natural_key):
        expected, actual = model.get(number, ()), table.get(number, ())
        if len(expected) > 1:
            yield RoomDifference("duplicate_model", number, None, len(expected), None)
        if len(actual) > 1:
            yield RoomDifference("duplicate_table", number, None, None, len(actual))
        if not actual:
            yield RoomDifference("missing", number, None, expected[0].get("name"), None)
        elif not expected:
            yield RoomDifference("extra", number, None, None, actual[0].get("name"))
        elif len(expected) == len(actual) == 1:
            expected, actual = expected[0], actual[0]
            fields = ("name", "category") if compare_category else ("name",)
            for field in fields:
                a = u" ".join((expected.get(field) or u"").split())
                b = u" ".join((actual.get(field) or u"").split())
                if a != b:
                    yield RoomDifference("value", number, field, a, b)
            a, _ = _area_m2(expected.get("area_m2"))
            b, rounding = _area_m2(actual.get("area"))
            if a is None or b is None or abs(a - b) > max(area_tolerance, rounding) + 1e-9:
                yield RoomDifference("value", number, "area", expected.get("area_m2"), actual.get("area"))
