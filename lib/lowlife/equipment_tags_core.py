# -*- coding: utf-8 -*-
"""Подготовка общей раскладки новых и существующих марок без Revit API."""


try:
    unicode
except NameError:
    unicode = str

from lowlife.cloud_io import dumps_ascii


def type_key(symbol):
    """Имена вместо ElementId: настройка переносится между проектами."""
    from lowlife.equipment_tags import id_int, _safe_name
    # Revit 2024+ возвращает System.Int64: IronPython JSON не считает его
    # обычным числом. Нормализуем и используем общий безопасный ASCII JSON.
    return 'text:' + dumps_ascii([int(id_int(symbol.Category.Id)),
                                 unicode(symbol.FamilyName), unicode(_safe_name(symbol))])


def group_by_type(elements):
    """Объединяем одинаковые типы из разных экземпляров связей."""
    groups = {}
    for element in elements:
        groups.setdefault(type_key(element.Symbol), []).append(element)
    return groups


def merge_existing_entries(entries, pairs, id_value):
    """Добавляет существующие марки один раз, сохраняя новые задания.

    Закреплённые марки не добавляются: Revit-часть учтёт их как препятствия.
    Несколько разных марок одного элемента сохраняются отдельно.
    """
    result = list(entries)
    seen = set(id_value(tag.Id) for _el, tag, _type in result if tag is not None)
    for el, tag in pairs:
        key = id_value(tag.Id)
        if key in seen or tag.Pinned:
            continue
        seen.add(key)
        result.append((el, tag, None))
    return result
