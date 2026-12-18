# -*- coding: utf-8 -*-
"""Per-project release cache. This module never touches a Revit object."""
from datetime import datetime
from uuid import UUID
from lowlife.cloud_io import Transport
from lowlife.documentation_history import digest
from lowlife.settings_core import JsonStore
from lowlife.engineering_core import Catalog


class Cache(object):
    def __init__(self, base_url, project, store=JsonStore):
        self.project = str(UUID(project))
        self.base_url = base_url.rstrip('/')
        prefix = 'LowLifeEngineering_' + digest([self.base_url, self.project])
        self.slots = [store(prefix + suffix + '.json', share=False) for suffix in ('', '_backup')]

    def read(self):
        for slot in self.slots:
            try:
                data = slot.read(strict=True, missing={})
                if data.get('project') == self.project and data['digest'] == digest(data['rows']) and data.get('check') == digest([self.project,data['number'],data['digest']]):
                    if self.project in data['rows'] and data['number'] > 0:
                        return data
            except (KeyError, ValueError, IOError, TypeError):
                continue
        return None

    def sync(self, request=None):
        request = request or Transport().windows_json
        old = self.read()
        base = old['number'] if old else 0
        path = self.base_url + '/api/v1/sync?project=' + self.project + '&base='
        delta = request(path + str(base))
        rows = dict(old['rows']) if old else {}
        for uid in delta['removed']:
            rows.pop(uid, None)
        rows.update(delta['rows'])
        if delta['base'] != base or delta['project'] != self.project or self.project not in rows:
            raise ValueError('project/base')
        if digest(rows) != delta['digest']:
            if not base:
                raise ValueError('digest')
            delta = request(path + '0')
            rows = delta['rows']
            if delta['base'] or delta['project'] != self.project or self.project not in rows or digest(rows) != delta['digest']:
                raise ValueError('digest')
        Catalog(rows)
        data = dict(project=self.project, number=delta['number'], rows=rows,
                    digest=delta['digest'], updated=datetime.utcnow().isoformat())
        data['check']=digest([self.project,data['number'],data['digest']])
        if not self.slots[1].write(old or data, notify=False):
            raise IOError('backup cache')
        if not self.slots[0].write(data, notify=False):
            raise IOError('cache')
        return data


def choose(mode, old, new, diagnostic):
    if mode == 'legacy' or new is None:
        return old
    if old != new:
        diagnostic(old, new)
    if mode == 'compare':
        return old
    if mode == 'fallback':
        return new or old
    if mode == 'approved':
        return new
    raise ValueError('mode')
