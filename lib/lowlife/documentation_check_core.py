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
ParameterRule = namedtuple("ParameterRule", "name scope parameter operation expected sheet_filter")


def placement_checks():
    """Checks using shared sheet placements or the Excel register."""
    return (
        CheckOption("frame", tr(u"Виды в границах рамки", u"Views inside the frame"),
                    ("titleblock_token",)),
        CheckOption("required_view", tr(u"Обязательный вид", u"Required view"), ("view_prefix",)),
        CheckOption("legend", tr(u"Обязательная легенда", u"Required legend"), ("legend_token",)),
        CheckOption("explication", tr(u"Экспликация на листах с планами", u"Room schedule on plan sheets"),
                    ("explication_token",)),
        CheckOption("room_tags", tr(u"Марки помещений на планах", u"Room tags on plans"),
                    ("room_tag_token",)),
        CheckOption("schematic", tr(u"Сопоставление узлов схемы с устройствами",
                                    u"Match schematic nodes to devices"),
                    ("audit_device_match_param",)),
        CheckOption("register", tr(u"Количество и имена листов по Excel", u"Sheet counts and names from Excel"), ()),
    )


def device_match_key(kit, value):
    """Match only non-empty parameter values within the same full sheet set."""
    kit = (kit or u"").strip()
    value = (value or u"").strip()
    return (kit, value) if kit and value else None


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


def read_register(rows, masks, kit_filter):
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
        if contains(kit, kit_filter) and not excluded(name, masks):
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
