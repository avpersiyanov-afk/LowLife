# -*- coding: utf-8 -*-
"""Registered documentation algorithms shared between the API and Revit."""
from lowlife import documentation_registry_core as registry
from lowlife import documentation_check_core as core

SHEET = 'sheet.parameter'
BUILTIN = 'revit.registry'


def algorithm(code, handler, attributes):
    if handler == SHEET:
        if not isinstance(attributes,dict):
            raise ValueError('check attributes')
        values=dict(attributes,name=code)
        rule=core.parameter_rule(values)
        if rule is None or not rule.parameter:
            raise ValueError('parameter / operation / scope / expected')
        return rule
    if handler == BUILTIN and code in registry.REGISTRY_IDS:
        return None
    raise ValueError('unknown algorithm')


def eligible(catalog, facts):
    """Match only known applicable contexts. Never expand a narrow rule to the entire model."""
    excluded=set(x['rule'] for x in catalog.by_kind['check_exceptions']
                 if x['active'] and x['project']==facts.get('project'))
    scoped=set()
    allowed=set()
    for entry in catalog.by_kind['check_applicability']:
        if not entry['active']:
            continue
        scoped.add(entry['rule'])
        if all(not entry.get(k) or entry[k]==facts.get(k) for k in
               ('project','customer','system','role','class_id','family','symbol','solution','parameter')):
            allowed.add(entry['rule'])
    revisions={}
    for version in catalog.by_kind['check_versions']:
        rule=version['rule']
        if not version['active'] or rule in excluded or (rule in scoped and rule not in allowed):
            continue
        if version['revision']>revisions.get(rule,{}).get('revision',0):
            revisions[rule]=version
    result={}
    for uid,version in revisions.items():
        check=catalog.rows[uid]
        code=check['code']
        if not check['active'] or not check.get('handler'):
            continue
        if check.get('handler')==BUILTIN and code in registry.PENDING | registry.SKIPPED:
            continue
        requirement=check.get('requirement')
        if requirement and not current_requirement(catalog,requirement,facts):
            continue
        custom=algorithm(code,check['handler'],check.get('attributes'))
        key=core.custom_check_key(custom.name) if custom else code
        result[key]=(version,custom)
    return result


def current_requirement(catalog,uid,facts):
    from datetime import date
    row=catalog.rows[uid]
    day=facts.get('date') or date.today().isoformat()
    if not row['active'] or not (row.get('valid_from') or '')<=day<=(row.get('valid_to') or '9999-12-31'):
        return False
    if row.get('product') and facts.get('product')!=row['product']:
        return False
    if any(x['active'] and x['requirement']==uid and x['project']==facts.get('project')
           for x in catalog.by_kind['requirement_exceptions']):
        return False
    from lowlife.engineering_core import condition
    scopes=[x for x in catalog.by_kind['requirement_scopes'] if x['active'] and x['requirement']==uid]
    return not scopes or any(all(not x.get(k) or x[k]==facts.get(k) for k in ('project','system'))
                             and condition(x.get('conditions') or {},facts) for x in scopes)
