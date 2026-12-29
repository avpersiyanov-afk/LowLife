# -*- coding: utf-8 -*-
"""Versioned opening tasks. No Revit dependencies; all geometry in host-local mm."""
import copy
import json
import math
import uuid
from lowlife.i18n import tr
from lowlife.model_paths import central_model_path, model_path

VERSION = 1


def model_id(doc):
    """Local copies and links must identify the same central model."""
    path = getattr(doc, 'PathName', None)
    if getattr(doc, 'IsWorkshared', False):
        central_path = central_model_path(doc)
        # Revit 2024 can throw InternalException for file-based worksharing.
        if central_path is None or central_path.ServerPath:
            try:
                central = doc.WorksharingCentralGUID
            except Exception:
                central = None
            if central and str(central) != '00000000-0000-0000-0000-000000000000':
                return 'central-' + str(central).lower()
        if central_path is not None:
            path = model_path(doc, central_path)
    if path:
        from lowlife.engineering_revit import profile_token
        token = profile_token(doc, path)
        if token:
            return 'file-' + token
    return doc.ProjectInformation.UniqueId


def guid():
    return str(uuid.uuid4())


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def loads(text):
    value = json.loads(text)
    if not isinstance(value, dict) or value.get('schema') != VERSION:
        raise ValueError(tr(u'Версия формата задания не поддерживается',u'Unsupported opening-task schema'))
    return value


def empty_registry():
    return dict(schema=VERSION, tasks={}, issues=[], receipts={})


def validate_geometry(g):
    if g['kind'] not in ('wall', 'floor'):
        raise ValueError(tr(u'Тип конструкции не поддерживается',u'Unsupported host kind'))
    for key in ('center_mm', 'x_dir', 'size_mm'):
        if len(g[key]) != 3 or not all(not math.isnan(float(v)) and not math.isinf(float(v)) for v in g[key]):
            raise ValueError(tr(u'Некорректная геометрия задания',u'Invalid geometry'))
    if any(float(v) <= 0 for v in g['size_mm']):
        raise ValueError(tr(u'Размеры отверстия должны быть положительными',u'Opening sizes must be positive'))
    x = g['x_dir']
    if abs(x[2]) > 1e-6 or abs(math.hypot(x[0], x[1]) - 1.0) > 1e-6:
        raise ValueError(tr(u'Ось X отверстия должна быть горизонтальным единичным вектором',u'Opening must have a horizontal unit X axis'))
    if not g.get('host_uid') or not g.get('host_model'):
        raise ValueError(tr(u'Нет идентификатора конструкции',u'Missing host identity'))


def geometry_equal(a, b, tolerance_mm=0.1):
    validate_geometry(a)
    validate_geometry(b)
    if any(a[k] != b[k] for k in ('kind', 'host_uid', 'host_model')):
        return False
    return (all(abs(x-y) <= tolerance_mm for key in ('center_mm', 'size_mm') for x, y in zip(a[key], b[key]))
            and all(abs(x-y) < 1e-8 for x, y in zip(a['x_dir'], b['x_dir'])))


def in_primary_model(element):
    """The main model and each set's primary option coexist in a standard plan."""
    option = getattr(element, 'DesignOption', None)
    return option is None or option.IsPrimary


def source_ids(record):
    """Keep the original single-source format readable across revisions."""
    return sorted(set(record.get('source_uids', [])) | set([record['source_uid']]))


def issue(registry, drafts, project, discipline, author, when, recipient='KR',windows_user='',initial_only=False):
    """Explicit selected scope. Missing tasks NEVER become withdrawn implicitly."""
    validate_recipient(recipient)
    if not project.strip() or not discipline.strip():
        raise ValueError(tr(u'Заполните код проекта и дисциплину',u'Project and discipline are required'))
    result = copy.deepcopy(registry)
    seen, changes = set(), []
    issue_id = guid()
    issue_number = len(result['issues']) + 1
    next_task_number = max([r.get('task_number',0) for r in result['tasks'].values()]+[len(result['tasks'])])+1
    for draft in drafts:
        tid = draft['task_id']
        if tid in seen:
            raise ValueError(tr(u'Повторяется GUID задания',u'Duplicate task GUID'))
        seen.add(tid)
        validate_geometry(draft['geometry'])
        if draft.get('recipient',recipient)!=recipient:
            raise ValueError(tr(u'Получатель бокса не соответствует команде выдачи.',u'Box recipient does not match the issue action.'))
        old = result['tasks'].get(tid)
        if old and old.get('recipient','KR')!=recipient:
            raise ValueError(tr(u'Нельзя изменить получателя выданного задания. Создайте отдельное задание.',u'Cannot change the recipient of an issued task. Create a separate task.'))
        if old and old.get('object_part') and not draft.get('object_part',''):
            raise ValueError(tr(u'Нельзя очищать номер корпуса выданного задания.',
                                u'Cannot clear the building number of an issued task.'))
        if old and (old['source_model'] != draft['source_model'] or old['project'] != project):
            raise ValueError(tr(u'Конфликт идентификатора задания или кода проекта',u'Task identity or project conflict'))
        if old and initial_only:
            continue
        if (old and old['status'] == 'issued' and geometry_equal(old['geometry'], draft['geometry'])
                and source_ids(old) == source_ids(draft) and old['discipline'] == discipline
                and old.get('object_part','')==draft.get('object_part','')
                and old.get('level')==draft.get('level')):
            continue
        record = copy.deepcopy(draft)
        number = old.get('task_number') if old else None
        if not number:
            number = next_task_number
            next_task_number += 1
        record['task_number'] = number
        record.update(schema=VERSION, project=project, discipline=discipline, recipient=recipient, status='issued',
                      revision=old['revision']+1 if old else 1, issue_id=issue_id, issue_number=issue_number,
                      created_at=old['created_at'] if old else when, issued_at=when, author=author)
        if windows_user:
            record.update(revit_user=author,windows_user=windows_user)
        result['tasks'][tid] = record
        changes.append(record)
    if changes:
        result['issues'].append(dict(id=issue_id, author=author, at=when, action='issue', tasks=copy.deepcopy(changes)))
    return result, changes


def withdraw(registry, task_ids, author, when,windows_user='',keep_revision=False):
    result, changes = copy.deepcopy(registry), []
    for tid in set(task_ids):
        record = result['tasks'][tid]
        if record['status'] == 'withdrawn':
            continue
        if not keep_revision or record.get('recipient','KR')!='KR':
            record['revision'] += 1
        record.update(status='withdrawn', issued_at=when, author=author)
        if windows_user:
            record.update(revit_user=author,windows_user=windows_user)
        changes.append(copy.deepcopy(record))
    if changes:
        iid = guid()
        for record in changes:
            record['issue_id'] = iid
            result['tasks'][record['task_id']]['issue_id'] = iid
        result['issues'].append(dict(id=iid, author=author, at=when, action='withdraw', tasks=changes))
    return result, changes


def task_key(record):
    return record['source_model'] + '/' + record['task_id']


def task_label(discipline, number, fallback):
    return u'{}-ОТВ-{:05d}'.format(discipline,number) if number else fallback


def dimensions(values):
    return u' × '.join(u'{:.0f}'.format(float(v)) for v in values)


def displacement(current, previous):
    return u' / '.join(u'{:+.1f}'.format(float(a-b)) for a,b in zip(current,previous))


def received_task(receipt, record):
    """One discipline's issued snapshot, even for an opening shared by several tasks."""
    key = task_key(record)
    return next((t for t in (receipt or {}).get('issued_tasks', []) if task_key(t) == key), None)


def incoming_state(record, receipt, opening_exists=True):
    if record['status'] == 'withdrawn':
        return 'withdrawn'
    if not receipt:
        return 'new'
    revisions = receipt.get('revisions', {})
    if revisions.get(task_key(record)) != record['revision']:
        return 'changed'
    if receipt.get('status') == 'accepted' and not opening_exists:
        return 'missing_opening'
    return receipt['status']


def _host_axes(g):
    x = g['x_dir']
    return (x, (-x[1], x[0], 0), (0, 0, 1))


def _host_ranges(g, axes):
    center = [sum(p*q for p,q in zip(g['center_mm'], ax)) for ax in axes]
    width, depth, height = g['size_mm']
    x, y, _ = _host_axes(g)
    if tuple(x) == tuple(axes[0]):
        return [(v-size/2.0,v+size/2.0) for v,size in zip(center,g['size_mm'])]
    # A rotated rectangle projects both its width and depth onto each axis.
    spans = [abs(x[0]*ax[0]+x[1]*ax[1])*width +
             abs(y[0]*ax[0]+y[1]*ax[1])*depth for ax in axes[:2]]
    return [(v-size/2.0,v+size/2.0) for v,size in zip(center,spans+[height])]


def _intersects(first, second, include_height=False):
    """Separating axes for two upright oriented envelopes in the same frame."""
    count = 3 if include_height else 2
    for axes in (_host_axes(first), _host_axes(second)):
        for a,b in zip(_host_ranges(first,axes)[:count], _host_ranges(second,axes)[:count]):
            if min(a[1],b[1])-max(a[0],b[0]) <= 1e-6:
                return False
    return True


def opening_rect(g, other):
    """Peer bounds in the passage plane, relative to the center of g (mm)."""
    axes = _host_axes(g)
    spans = _host_ranges(other,axes)
    k = 2 if g['kind']=='wall' else 1
    x,y = [sum(v*a for v,a in zip(g['center_mm'],axes[i])) for i in (0,k)]
    l,r = spans[0]
    b,t = spans[k]
    return (l-x,b-y,r-x,t-y)


class MoveTargets(object):
    """Model-space reservations from other plans plus accepted moves on this plan."""
    def __init__(self, previous):
        from lowlife.slab_marks_core import BoxGrid
        self.grid = BoxGrid()
        self.current = []
        for g in previous:
            self.grid.add(g,self._bounds(g))

    def _bounds(self, g, pad=0):
        (l,r),(b,t),_ = _host_ranges(g, ((1,0,0),(0,1,0),(0,0,1)))
        return l-pad,b-pad,r+pad,t+pad

    def reserve(self, g):
        self.grid.add(g,self._bounds(g))
        self.current.append(g)

    def _others(self, g, pad):
        for other in self.grid.overlapping(self._bounds(g,pad)):
            if other['owner_uid'] != g['owner_uid']:
                same = (other['host_link_uid']==g['host_link_uid'] and
                        other['host_uid']==g['host_uid'])
                yield other,same

    def overlapping_positions(self, g):
        """Actual final envelopes on this host, not just overlapping plan projections."""
        return sorted(other['position'] for other,same in self._others(g,0)
                      if same and _intersects(g,other,include_height=True))

    def blocker(self, g, rules=None):
        gap = rules.minimum_gap if rules else 0
        for other,same in self._others(g,gap):
            if _intersects(g,other,include_height=True):
                return other['position']
            if same and rules and rules.peer_gap(opening_rect(g,other)) < gap-1e-6:
                return other['position']
        return None

    def edges(self, g, rules=None):
        """Add exact alternatives at nearby target edges, including narrow slots."""
        radius = rules.search_radius() if rules else 1000
        if rules and rules.ends:
            radius = max(radius,abs(rules.ends[0]),abs(rules.ends[1]))
        for other,same in self._others(g,radius+max(g['size_mm'])):
            if same:
                gap = rules.minimum_gap if rules else 0
                l,b,r,t = opening_rect(g,other)
                yield l-gap,b-gap,r+gap,t+gap


def pipe_groups(geometries, rotate_floors=False, volumes=False):
    """Connected EIR footprints, or true 3D intersections for already sized boxes."""
    from lowlife.parking_marks_core import group_boxes
    buckets = {}
    for i,g in enumerate(geometries):
        axes = _host_axes(g)
        rotated = volumes or (rotate_floors and g['kind'] == 'floor')
        orientation = None if rotated else tuple(round(v,7) for v in axes[0])
        key = (g['host_model'],g['host_uid'],None if volumes else g.get('level_uid'),g['kind'],orientation)
        spans = _host_ranges(g, ((1,0,0),(0,1,0),(0,0,1)) if rotated else axes)
        a,b = spans[0],spans[2 if g['kind']=='wall' and not volumes else 1]
        buckets.setdefault(key,[]).append((i,(a[0],b[0],a[1],b[1])))
    groups = []
    for key, items in buckets.items():
        def intersects(i, j):
            first, second = geometries[items[i][0]], geometries[items[j][0]]
            if volumes and first.get('level_uid') != second.get('level_uid'):
                # Different mapped plans can share an exact structural elevation.
                z1,z2 = first.get('elevation_mm'),second.get('elevation_mm')
                if z1 is None or z2 is None or abs(z1-z2)>1e-6:
                    return False
            return _intersects(first,second,include_height=volumes)
        for indices in group_boxes([rect for _,rect in items],tol=-1e-6,
                                   intersects=intersects if volumes or key[-1] is None else None):
            groups.append([items[j][0] for j in indices])
    return sorted(groups)


def merge_geometry(geometries, rotate_floors=False, rotate_walls=False):
    """Bound a group in the first member's axes. Only placement may reorient footprints."""
    first = geometries[0]
    validate_geometry(first)
    axis = first['x_dir']
    axes = _host_axes(first)
    ranges = []
    for g in geometries:
        validate_geometry(g)
        if any(g[k] != first[k] for k in ('host_uid', 'host_model', 'kind')):
            raise ValueError(tr(u'Объединять можно только задания одной конструкции',u'Merge requires a single host'))
        rotate = rotate_floors if first['kind']=='floor' else rotate_walls
        if not rotate and any(abs(a-b)>1e-6 for a,b in zip(g['x_dir'], axis)):
            raise ValueError(tr(u'Для объединения нужна одинаковая ориентация',u'Merge requires matching orientation'))
        ranges.append(_host_ranges(g,axes))
    lo = [min(r[i][0] for r in ranges) for i in range(3)]
    hi = [max(r[i][1] for r in ranges) for i in range(3)]
    local = [(a+b)/2.0 for a,b in zip(lo,hi)]
    result = copy.deepcopy(first)
    result['center_mm'] = [sum(local[j]*axes[j][i] for j in range(3)) for i in range(3)]
    result['size_mm'] = [b-a for a,b in zip(lo,hi)]
    return result


def change_kinds(old, new, tolerance_mm=0.1):
    if old is None:
        return ['new']
    changes = []
    a,b = old['geometry'],new['geometry']
    if any(abs(x-y)>tolerance_mm for x,y in zip(a['center_mm'],b['center_mm'])):
        changes.append('moved')
    if any(abs(x-y)>tolerance_mm for x,y in zip(a['size_mm'],b['size_mm'])):
        changes.append('resized')
    if any(abs(x-y)>1e-8 for x,y in zip(a['x_dir'],b['x_dir'])):
        changes.append('rotated')
    if any(a[k]!=b[k] for k in ('host_uid','host_model','kind')):
        changes.append('rehosted')
    if old.get('level')!=new.get('level'):
        changes.append('level')
    if ('source_uids' in old or 'source_uids' in new) and source_ids(old)!=source_ids(new):
        changes.append('sources')
    if old.get('object_part','')!=new.get('object_part',''):
        changes.append('object_part')
    if old['status']=='withdrawn' and new['status']=='issued':
        changes.append('reissued')
    return changes


def translation_only(old, new, tolerance_mm=0.1):
    validate_geometry(old)
    validate_geometry(new)
    return (all(old[k]==new[k] for k in ('host_uid','host_model','kind')) and
            all(abs(a-b)<=tolerance_mm for a,b in zip(old['size_mm'],new['size_mm'])) and
            all(abs(a-b)<1e-8 for a,b in zip(old['x_dir'],new['x_dir'])))


def validate_recipient(recipient):
    if recipient not in ('KR','AR'):
        raise ValueError(tr(u'Неизвестный получатель задания: {}',u'Unknown task recipient: {}').format(recipient))
    return recipient


def receipts(registry,recipient='KR'):
    validate_recipient(recipient)
    return registry.setdefault('receipts' if recipient=='KR' else 'ar_receipts',{})


def check_recipient(records,recipient,project,model):
    validate_recipient(recipient)
    for record in records:
        if record.get('recipient','KR')!=recipient or record['project']!=project or record['geometry']['host_model']!=model:
            raise ValueError(tr(u'Задание адресовано другой роли, модели или проекту.',u'Task belongs to a different role, model or project.'))


def common_part(records):
    parts=set(r.get('object_part','') for r in records)
    if len(parts)>1:
        raise ValueError(tr(u'Нельзя объединить задания разных корпусов',u'Cannot merge tasks from different buildings'))
    return next(iter(parts)) if parts else ''
