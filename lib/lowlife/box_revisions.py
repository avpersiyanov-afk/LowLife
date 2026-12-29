# -*- coding: utf-8 -*-
"""DWG is a record of the reviewed plans, independent of formal VIS publication."""
from lowlife import opening_tasks_core as core
from lowlife.i18n import tr


def route_stamp(routes):
    from lowlife.json_snapshot_common import xyz_mm
    from lowlife.tray_boxes import mm
    result={}
    for route in routes:
        axis=route.Location.Curve
        ends=sorted(xyz_mm(axis.GetEndPoint(n)) for n in (0,1))
        result[route.UniqueId]=ends+[round(mm(route.Width),1),round(mm(route.Height),1)]
    return result


def compare(before, current):
    """Stable task IDs in VIS, original box UIDs in manual mode. No implicit withdrawals."""
    for key in sorted(set(before).union(current)):
        old,new=before.get(key),current.get(key)
        if not new:
            yield 'removed',old,None
        elif not old:
            yield 'new',None,new
        else:
            kinds=core.change_kinds(old,new)
            if (kinds or old['position']!=new['position'] or old.get('host_link_uid')!=new.get('host_link_uid')
                    or old.get('routes')!=new.get('routes') or new.get('stale')):
                yield ('moved' if 'moved' in kinds else 'changed'),old,new


def revision_scope(plans):
    """Match across floors, retain vacated plans, never infer a withdrawal."""
    before={}
    current={}
    for plan,info,items in plans:
        for index,records in ((before,info.get('baseline',{}).get('items',{})),(current,items)):
            if set(index).intersection(records):
                raise ValueError(tr(u'Задание повторяется на нескольких планах. Проверьте комплект.',
                                    u'A task occurs on multiple plans. Check the selection.'))
            index.update(records)
    result=[]
    for plan,info,items in plans:
        prior=info.get('baseline',{}).get('items',{})
        changes=[]
        keys=set()
        for key,new in sorted(items.items()):
            old=before.get(key)
            diff=list(compare({key:old} if old else {},{key:new}))
            if not diff and key not in prior:
                diff=[('changed',old,new)]
            if diff:
                keys.add(key)
                changes.extend(diff)
        if changes or set(prior).difference(items):
            result.append((plan,changes,keys))
    return result,{key:before[key] for key in set(before).difference(current)}


def current_routes(doc,data):
    from lowlife import opening_tasks_mep as mep
    try:
        elements=[doc.GetElement(k) for k in core.source_ids(data)]
        if data.get('recipient','KR')=='KR' and not all(core.in_primary_model(el) for el in elements):
            return {}
        return route_stamp([mep.Route(el) for el in elements])
    except Exception:
        return {}


def snapshot_item(inst,data,routes,stale):
    """VIS-local representation used at official issue and when reviewing a plan."""
    from lowlife import opening_tasks_revit as api
    from lowlife.tray_boxes import _id_int
    return dict(geometry=api.host_geometry(inst,data,None),status='issued',
                position=data.get('coord_position') or data.get('task_id',''),
                id=int(_id_int(inst.Id)),owner_uid=inst.UniqueId,source_uid=data['source_uid'],
                source_uids=core.source_ids(data),level=data.get('level'),object_part=data.get('object_part',''),
                host_link_uid=data['host_link_uid'],routes=routes,stale=stale)


def snapshot(doc,plan,info):
    from lowlife import opening_tasks_storage as store
    current={}
    for uid in info['members']:
        inst=doc.GetElement(uid)
        if inst is None:
            continue
        data=store.read(inst)
        if not data or data.get('owner_uid')!=uid:
            raise ValueError(tr(u'Проверьте привязки боксов на плане {}.',u'Check box ownership on plan {}.').format(plan.Name))
        link=doc.GetElement(data['host_link_uid']) if data['host_link_uid'] else None
        src=link.GetLinkDocument() if link else doc
        stale=bool((data['host_link_uid'] and not link) or not src or not src.GetElement(data['host_uid']))
        routes=current_routes(doc,data)
        stale=stale or not routes or routes!=data.get('route_stamp')
        key=data.get('task_id') or uid
        if key in current:
            raise ValueError(tr(u'Повторяется идентификатор задания.',u'Duplicate task identity.'))
        current[key]=snapshot_item(inst,data,routes,stale)
    return current


def geometry_note(current,previous):
    details=[]
    if current['center_mm']!=previous['center_mm']:
        details.append(u'ΔXYZ '+core.displacement(current['center_mm'],previous['center_mm']))
    if current['size_mm']!=previous['size_mm']:
        details.append(core.dimensions(previous['size_mm'])+u' → '+core.dimensions(current['size_mm']))
    return u' · '.join(details)


def changes_page(doc,plan,changes,warnings):
    from lowlife import box_report, tray_boxes as boxes, opening_tasks_ui as ui
    sources={}
    hosts=[]
    items=[]
    for state,old,new in changes:
        row=new or old
        g=row['geometry']
        reason=[]
        if old and new:
            reason=[ui.state_label(k) for k in core.change_kinds(old,new)]
            if old['position']!=new['position']:
                reason.append(tr(u'Прежняя позиция — {}',u'Previous position — {}').format(old['position']))
            if old.get('host_link_uid')!=new.get('host_link_uid'):
                reason.append(tr(u'Сменилась связь конструкции',u'Host link changed'))
            if old.get('routes')!=new.get('routes'):
                reason.append(tr(u'Коммуникации изменились',u'Routes changed'))
        if row.get('stale'):
            reason.append(tr(u'Проверить трассу и повторить расстановку',u'Check the route and place boxes again'))
        item=dict(pos=row['position'],box_uid=row.get('owner_uid'),state=state,id=row['id'],size=g['size_mm'],
                  z=g['center_mm'][2],shape=box_report.outline(g),note=u'\n'.join(reason))
        if old and new:
            item['old']=box_report.outline(old['geometry'])
            item['note']+=u'\n'+geometry_note(g,old['geometry'])
        items.append(item)
        uid=row['host_link_uid']
        link=doc.GetElement(uid) if uid else None
        model=link.GetLinkDocument() if link else doc
        if model and uid not in sources:
            sources[uid]=boxes._Source(model,link)
        hosts.append((dict(host_link_uid=uid,host_uid=g['host_uid'],level=row.get('level')),g,item))
    from lowlife import coordination_plans
    owners=set(item.get('box_uid') for item in items if item['state']!='removed')
    coord=next((v.UniqueId for v,d in coordination_plans.managed_plans(doc)
                if d.get('role')=='coord_plan' and owners and owners.issubset(d.get('members',[]))),None)
    return dict(name=plan.Name,plan_uid=coord,items=items,**box_report.context(hosts,sources,doc,warnings))


def freeze(plans, when, folder):
    """Called in a transaction only after every requested DWG passed export checks."""
    from lowlife import opening_tasks_storage as store
    for plan,info,current in plans:
        original = info.get('_original', info)
        previous = original.get('baseline', {})
        baseline = dict(version=previous.get('version',0)+1,when=when,folder=folder,items=current)
        if '_stage' in info:
            stage = info['_stage']
            history = dict(previous.get('stages', {}))
            other = 'above' if stage == 'below' else 'below'
            items = dict(previous.get('items', {}))
            for key in info['baseline'].get('items', {}):
                items.pop(key,None)
            if items and other not in history:
                history[other] = {k:previous.get(k) for k in ('version','when','folder')}
            history[stage] = dict(version=baseline['version'],when=when,folder=folder)
            items.update(current)
            baseline.update(items=items,stages=history)
        elif info.get('_excluded'):
            items = dict(previous.get('items',{}))
            for key in info['baseline'].get('items',{}):
                items.pop(key,None)
            items.update(current)
            baseline['items'] = items
        store.write(plan,dict(original,baseline=baseline))


def task_sets(grouped, existing, empty_kind=None):
    """Split the mixed plan once, retaining the previous DWG snapshot for each task."""
    from lowlife import tray_boxes_core as boxes
    if not grouped and empty_kind and None in existing:
        existing = {empty_kind:existing[None]}
    legacy = existing.get(None)
    baseline = legacy[1].get('baseline') if legacy else None
    result = []
    for kind, rows, found in boxes.coordination_sets(grouped, existing):
        if baseline and len(grouped) > 1:
            plan, info = found or (None, {})
            items = {key:item for key,item in baseline['items'].items()
                     if item['geometry']['kind'] == kind}
            found = (plan, dict(info, baseline=dict(baseline, items=items)))
        result.append((kind, rows, found))
    return result


def validate_plans(doc,settings,plans):
    from lowlife import opening_tasks_ui
    eligible,_=opening_tasks_ui.managed_boxes(doc,settings)
    for plan,info,current in plans:
        actual={uid for uid,(_,level,data) in eligible.items() if level==info['level_uid']
                and (not info.get('kind') or data['kind']==info['kind'])}
        if (actual!=set(info['members']) or len(current)+len(info.get('_excluded',{}))!=len(info['members']) or any(r['stale'] for r in current.values())
                or any(doc.GetElement(uid) is None for uid in info['labels'])):
            raise ValueError(tr(u'План {} устарел. Проверьте трассы и повторите расстановку.',
                                u'Plan {} is stale. Check routes and repeat placement.').format(plan.Name))


def preview_revision(doc,settings,plans):
    from pyrevit import forms
    from lowlife import box_report, opening_tasks_ui as ui, opening_tasks_revit as api
    from lowlife import opening_tasks_storage as store, opening_tasks_parts as parts
    if not any(info.get('baseline') for _,info,_ in plans):
        if settings.get('_issue_revision'):
            raise ValueError(tr(u'Сначала выдайте задания ВИС–КР для выбранного этапа.',
                                u'Issue VIS–KR tasks for this stage first.'))
        raise ValueError(tr(u'Сначала зафиксируйте первую выгрузку DWG.',
                            u'Freeze the initial DWG export first.'))
    scope,missing=revision_scope(plans)
    if not scope:
        forms.alert(tr(u'После последней выдачи изменений нет.',u'No changes since the last issue.')
                    if settings.get('_issue_revision') else
                    tr(u'После последней выгрузки изменений нет.',u'No changes since the last export.'))
        return [],[]
    changed={p.UniqueId:keys for p,_,keys in scope}
    affected=[row for row in plans if row[0].UniqueId in changed]
    warnings=[tr(u'Позиция отсутствует на планах — {}. Отзыв выполняется отдельно.',
                 u'Position missing from plans — {}. Withdraw separately.').format(r['position'])
              for r in missing.values()]
    pages=[changes_page(doc,p,changes,warnings) for p,changes,_ in scope if changes]
    title=tr(u'Ревизия задания',u'Task revision')
    box_report.show(doc.Title+u' · '+title,pages,warnings)
    validate_plans(doc,settings,affected)
    manual=settings.get('_coordination',False)
    elements=[]
    if not manual:
        registry=store.registry(doc)['tasks']
        if any(registry.get(key,{}).get('status')=='issued' for key in missing):
            raise ValueError(tr(u'Восстановите отсутствующие боксы или отзовите их задания перед выдачей ревизии.',
                                u'Restore missing boxes or withdraw their tasks before issuing a revision.'))
        for p,info,current in affected:
            for key in sorted(changed[p.UniqueId]):
                if registry.get(key,{}).get('status')=='withdrawn':
                    raise ValueError(tr(u'В плане есть изменённое отозванное задание. Проверьте позицию {}.',
                                        u'Changed task was withdrawn. Check position {}.').format(current[key]['position']))
                elements.append(doc.GetElement(current[key]['owner_uid']))
        if elements:
            parts.require_choice(settings['opening_project'],settings.get('opening_object_part',''))
            drafts=api.prepare_drafts(doc,elements,settings)
            to_issue={r['task_id'] for r in ui.preview_issue(doc,drafts,settings)}
            elements=[e for e,d in zip(elements,drafts) if d['task_id'] in to_issue]
    states=[state for _,changes,_ in scope for state,_,_ in changes]
    question=tr(u'Новых — {}. Перенесённых — {}. Изменённых — {}.\n',
                u'New — {}. Moved — {}. Changed — {}.\n').format(
                    states.count('new'),states.count('moved'),states.count('changed'))
    if not manual:
        question+=tr(u'К выдаче КР — {}. Отзывов автоматически не будет.\n',
                     u'Tasks to issue to KR — {}. No automatic withdrawals.\n').format(len(elements))
    question+=tr(u'Зафиксировать ревизию и выгрузить DWG этих планов?',
                 u'Freeze the revision and export these plans to DWG?')
    if not forms.alert(question+u'\n\n'+u'\n'.join(p.Name for p,_,_ in affected),title=title,yes=True,no=True):
        return [],[]
    return affected,elements


def hide_excluded(doc, plan, info):
    """Temporarily hide excluded instances, their nested parts and generated marks."""
    from System.Collections.Generic import List
    from pyrevit import DB
    from lowlife import equipment_tags, loi_check
    from lowlife.element_ids import id_value
    excluded = info['_excluded']
    ids = {r['id'] for r in excluded.values()}
    positions = {r['position']:r['id'] for r in excluded.values()}
    hidden = loi_check._keep_with_nested(doc, ids)
    marked = set()
    for uid in info['labels']:
        label = doc.GetElement(uid)
        if isinstance(label, DB.IndependentTag):
            owners = set(equipment_tags.tagged_local_ids(label))
            key = next(iter(owners)) if len(owners)==1 else None
        elif isinstance(label, DB.TextNote):
            key = positions.get(label.Text.strip())
        else:
            continue
        if key in ids:
            hidden.add(id_value(label.Id))
            marked.add(key)
    if marked != ids or len(positions) != len(ids):
        raise ValueError(tr(u'Проверьте марки на плане {}. Не удалось разделить этапы.',
                            u'Check marks on plan {}. Could not separate stages.').format(plan.Name))
    elements = [doc.GetElement(DB.ElementId(key)) for key in hidden]
    change = [e.Id for e in elements if not e.IsHidden(plan)]
    if change:
        plan.HideElements(List[DB.ElementId](change))
    return elements


def export_plans(doc, plans, package):
    """Keep the original plan names and restore full visibility even on export failure."""
    from pyrevit import DB, revit
    from lowlife import view_export
    views = [plan for plan,_,_ in plans]
    mixed = [(plan,info) for plan,info,_ in plans if info.get('_excluded')]
    if not mixed:
        return view_export.export_task_dwgs(doc,views,package)
    title = tr(u'Видимость этапа выдачи DWG',u'DWG issue stage visibility')
    group = DB.TransactionGroup(doc,title)
    group.Start()
    try:
        with revit.Transaction(title):
            hidden = [(plan,hide_excluded(doc,plan,info)) for plan,info in mixed]
        for plan,elements in hidden:
            if any(not e.IsHidden(plan) for e in elements):
                raise ValueError(tr(u'Не удалось скрыть другой этап на плане {}.',
                                    u'Could not hide the other stage on plan {}.').format(plan.Name))
        view_export.export_task_dwgs(doc,views,package)
    finally:
        if group.GetStatus()==DB.TransactionStatus.Started:
            group.RollBack()
        group.Dispose()


def issue_package(doc,settings,plans,elements,package):
    """Rollback the release and baseline together if Revit or DWG validation fails."""
    from pyrevit import DB,revit
    from lowlife import opening_tasks_revit as api
    title=tr(u'Выдать ревизию задания',u'Issue task revision')
    group=DB.TransactionGroup(doc,title)
    group.Start()
    try:
        with revit.Transaction(title):
            if elements:
                issued=api.publish(doc,elements,settings)
                if len(issued)!=len(elements):
                    raise ValueError(tr(u'Состав ревизии изменился. Повторите проверку.',
                                        u'Revision contents changed. Repeat the review.'))
            freeze(plans,api.now(),package)
        verify_baseline(plans,package)
        export_plans(doc,plans,package)
        if group.Assimilate()!=DB.TransactionStatus.Committed:
            raise ValueError(tr(u'Ревизия отменена. Не используйте DWG из папки {}',
                                u'Revision cancelled. Do not use DWGs from {}').format(package))
    finally:
        if group.GetStatus()==DB.TransactionStatus.Started:
            group.RollBack()
        group.Dispose()


def verify_baseline(plans,package):
    from lowlife import opening_tasks_storage as store
    if any((store.read(p) or {}).get('baseline',{}).get('folder')!=package for p,_,_ in plans):
        raise ValueError(tr(u'Не удалось записать версию планов. Проверьте доступ на запись.',
                            u'Could not save the plan baseline. Check write access.'))


def issued_plans(plans, registry, settings, doc):
    """Match this building's official VIS issues to clean views, independently of DWG."""
    part = settings.get('opening_object_part','')
    project = settings['opening_project']
    records = {key:r for key,r in registry['tasks'].items()
               if r.get('recipient','KR')=='KR' and r['project']==project
               and r.get('object_part','')==part and r['status']=='issued'}
    if not records:
        raise ValueError(tr(u'Сначала выдайте задания ВИС–КР для выбранного корпуса.',
                            u'Issue VIS–KR tasks for this building first.'))
    saved = registry.get('vis_snapshots',{})
    current = {}
    previous = {}
    for plan,info,items in plans:
        for key,row in items.items():
            current[key] = row
    for key,record in records.items():
        prior = saved.get(key)
        if not prior:
            # Older releases have only the recipient-frame geometry in the registry.
            row = current.get(key)
            if not row:
                continue
            from lowlife import opening_tasks_revit as api
            link = doc.GetElement(row['host_link_uid'])
            if link is None:
                raise ValueError(tr(u'Обновите связь КР для сравнения задания {}.',
                                    u'Reload the KR link to compare task {}.').format(key))
            prior = dict(row, geometry=api.linked_geometry(record['geometry'],link),
                         level=record.get('level'),source_uid=record['source_uid'],
                         source_uids=core.source_ids(record),object_part=part)
        level = (prior.get('level') or {}).get('box_level_uid')
        previous.setdefault((level,prior['geometry']['kind']),{})[key] = prior
    result = []
    for plan,info,items in plans:
        before = previous.pop((info['level_uid'],info.get('kind')), {})
        selected = {k:r for k,r in items.items() if r.get('object_part','')==part
                    and registry['tasks'].get(k,{}).get('status')!='withdrawn'}
        if not selected and not before:
            continue
        excluded = {k:r for k,r in items.items() if k not in selected}
        scoped = dict(info,_original=info,_excluded=excluded,baseline=dict(items=before) if before else {})
        result.append((plan,scoped,selected))
    if previous:
        raise ValueError(tr(u'Нет исходного плана выданного задания. Обновите планы перед ревизией.',
                            u'The original issued plan is missing. Refresh plans before revision.'))
    return result


def stage_plans(plans, template, zero_mm, choose_stage):
    """Scope a revision to one stage without losing vacated plans or other history."""
    from lowlife.opening_levels_core import issue_stage
    tasks = {}
    groups = []
    for plan, info, current in plans:
        group = set()
        for items in (info.get('baseline', {}).get('items', {}), current):
            for key, record in items.items():
                stage = issue_stage(record, template, zero_mm)
                tasks.setdefault(key, set()).add(stage)
                group.add(stage)
        groups.append(group)
    stage = choose_stage(groups)
    if not stage:
        return []
    if stage == 'all':
        return plans
    if any(stage in group and len(group) > 1 for group in tasks.values()):
        raise ValueError(tr(u'Задание перешло между этапами. Выберите «Оба этапа» и проверьте оба положения.',
                            u'A task changed stages. Select Both stages to review both positions.'))
    selected = []
    for (plan, info, current), group in zip(plans, groups):
        if stage not in group:
            continue
        if None in group or len(current)+len(info.get('_excluded',{})) != len(info['members']):
            raise ValueError(tr(u'Не определён этап части боксов. Обновите план {}.',
                                u'Some boxes have no stage. Refresh plan {}.').format(plan.Name))
        prior = info.get('baseline', {})
        before = {k:r for k,r in prior.get('items', {}).items() if stage in tasks[k]}
        items = {k:r for k,r in current.items() if stage in tasks[k]}
        other = {k:r for k,r in current.items() if stage not in tasks[k]}
        other.update(info.get('_excluded',{}))
        history = prior.get('stages', {})
        baseline = dict(history.get(stage, prior), items=before) if before or stage in history else {}
        selected.append((plan, dict(info, baseline=baseline, _original=info.get('_original',info), _stage=stage,
                                    _excluded=other), items))
    return selected


def run(doc,settings,action):
    import os
    from datetime import datetime
    from pyrevit import forms, revit
    from lowlife import select_list
    from lowlife import opening_tasks_storage as store, opening_tasks_revit as api, coordination_plans
    mode=coordination_plans.plan_mode(settings,settings.get('_coordination',False))
    revision=action=='box_revision'
    staged = settings.get('opening_recipient')=='KR' and not settings.get('_coordination')
    options={}
    for plan,info in coordination_plans.managed_plans(doc):
        if (info.get('role')=='box_task_plan'
                and info.get('mode')==mode and (info.get('members') or info.get('baseline') or (staged and revision))):
            options[plan.Name]=(plan,info)
    if not options:
        raise ValueError(tr(u'Сначала создайте планы заданий расстановкой боксов.',
                            u'Place boxes to create task plans first.'))
    if staged:
        from lowlife import opening_tasks_ui as ui, level_views_settings, tray_boxes
        from lowlife.link_datums import _base_z
        title = (tr(u'Этап ревизии · планов', u'Revision stage · plans') if revision else
                 tr(u'Этап выгрузки DWG · планов', u'DWG export stage · plans'))
        plans = [(p,info,snapshot(doc,p,info)) for p,info in options.values()]
        if revision:
            from lowlife import opening_tasks_parts as parts
            parts.require_choice(settings['opening_project'],settings.get('opening_object_part',''))
            settings = dict(settings,_issue_revision=True)
            plans = issued_plans(plans,store.registry(doc),settings,doc)
        plans = stage_plans(plans, level_views_settings.level_template(), tray_boxes.mm(_base_z(doc)),
                            lambda groups: ui.choose_stage(groups, title))
        options = {p.Name:(p,info,current) for p,info,current in plans}
    if not options:
        return
    selected=([options[k] for k in sorted(options)] if revision else
              select_list.choose(options,tr(u'Планы заданий',u'Task plans'),True,sort_key=lambda x:x))
    if not selected:
        return
    plans=selected if staged else [(p,info,snapshot(doc,p,info)) for p,info in selected]
    if revision:
        plans,elements=preview_revision(doc,settings,plans)
        if not plans:
            return
    else:
        validate_plans(doc,settings,plans)
    folder=forms.pick_folder(title=tr(u'Папка для комплекта DWG',u'DWG package folder'))
    if not folder:
        return
    package=os.path.join(folder,datetime.now().strftime('LowLife-%Y%m%d-%H%M%S-')+core.guid()[:8])
    if revision:
        issue_package(doc,settings,plans,elements,package)
    else:
        export_plans(doc,plans,package)
        with revit.Transaction(tr(u'Зафиксировать планы заданий',u'Freeze task plans')):
            freeze(plans,api.now(),package)
        verify_baseline(plans,package)
    forms.alert(tr(u'Зафиксировано планов — {}. Файлы DWG в папке\n{}',
                   u'Frozen plans — {}. DWG folder\n{}').format(len(plans),package))
