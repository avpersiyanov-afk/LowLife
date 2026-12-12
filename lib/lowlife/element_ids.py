# -*- coding: utf-8 -*-
"""Revit 2024+ uses Int64. Never evaluate IntegerValue as a default argument."""


def id_value(element_id):
    if element_id is None:
        return None
    try:
        return int(element_id.Value)
    except AttributeError:
        return int(element_id.IntegerValue)
