# -*- coding: utf-8 -*-
"""Rules for family definitions (including connectors already used in projects)."""

SYSTEMS = ('Data', 'FireAlarm', 'Security', 'Communication', 'Telephone',
           'Controls', 'NurseCall')


def missing_ports(classes, system, target):
    if system not in SYSTEMS or target < 1:
        raise ValueError(system)
    key = 'DataCircuit' if system == 'Data' else system
    return max(0, target - classes.count(key))


def template_candidates(folder, detail):
    import os
    filename = 'Metric {} line based.rft'.format('Detail Item' if detail else 'Generic Model')
    return [os.path.join(folder, filename),
            os.path.join(os.path.dirname(os.path.normpath(folder)), 'English', filename)]


def parameter_state(existing, guid, instance):
    if existing is None:
        return 'add'
    if existing == (guid, instance):
        return 'match'
    return 'conflict'


def route_filename(route_filter, panel_filter):
    parts = []
    for token in (route_filter, panel_filter, u"LL_Route"):
        token = (token or u"").strip()
        if token and not any(token in p for p in parts):
            parts.append(token)
    return u" ".join(parts)
