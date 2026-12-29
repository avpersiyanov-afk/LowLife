# -*- coding: utf-8 -*-
"""Cached browser filtering; no model access and no mutation of issue history."""
from lowlife import text_search

FILTERS = ('status','discipline','level','kind','issue','recipient','result','object_part','remark_number')


def search_text(row):
    """Cache the displayed values and model identifiers after merging feedback."""
    return u' '.join(u'{}'.format(row.get(key,'')) for key in
        ('remark_number','object_part','position','number','element_id','task_id','uid','status',
         'result','comment','discussion','next_action','recipient','discipline','model','level',
         'kind','issue','date','sizes'))


def select_rows(rows, filters=None, query='', attention=False, include_removed=False):
    filters=filters or {}
    query=(query or u'').replace(u'‑',u'-').replace(u'–',u'-').replace(u'—',u'-')
    variants=text_search.query_variants(query)
    # A Latin C pasted into a Cyrillic wall mark looks identical on the plan.
    mark=text_search.normalize(query).replace(u'c',u'с')
    return [row for row in rows
            if (include_removed or not row.get('missing_box'))
            and all(not filters.get(key) or row.get(key)==filters[key] for key in FILTERS)
            and (not attention or row.get('attention',False))
            and (text_search.score(row.get('search_text',''),query,variants) is not None
                 or (row.get('position') and mark in text_search.normalize(row['position'])))]


def row_key(record, task_id):
    return (record.get('source_model','local') if record else 'local')+'/'+task_id
