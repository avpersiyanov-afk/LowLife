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
        return route_stamp([mep.Route(doc.GetElement(k)) for k in core.source_ids(data)])
    except Exception:
        return {}


def snapshot(doc,plan,info):
    from lowlife import opening_tasks_storage as store, opening_tasks_revit as api
    from lowlife.tray_boxes import _id_int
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
        current[key]=dict(geometry=api.host_geometry(inst,data,None),status='issued',
                          position=data['coord_position'],id=int(_id_int(inst.Id)),owner_uid=uid,source_uid=data['source_uid'],
                          source_uids=core.source_ids(data),level=data['level'],object_part=data.get('object_part',''),
                          host_link_uid=data['host_link_uid'],routes=routes,stale=stale)
    return current


def geometry_note(current,previous):
    details=[]
    if current['center_mm']!=previous['center_mm']:
        details.append(u'ΔXYZ '+core.displacement(current['center_mm'],previous['center_mm']))
    if current['size_mm']!=previous['size_mm']:
        details.append(core.dimensions(previous['size_mm'])+u' → '+core.dimensions(current['size_mm']))
    return u' · '.join(details)


def changes_page(doc,plan,changes):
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
        item=dict(pos=row['position'],state=state,id=row['id'],size=g['size_mm'],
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
        hosts.append((dict(host_link_uid=uid,host_uid=g['host_uid']),g))
    rings,missed=box_report.context(hosts,sources)
    return dict(name=plan.Name,items=items,rings=rings)


def freeze(plans, when, folder):
    """Called in a transaction only after every requested DWG passed export checks."""
    from lowlife import opening_tasks_storage as store
    for plan,info,current in plans:
        previous=info.get('baseline',{})
        baseline=dict(version=previous.get('version',0)+1,when=when,folder=folder,items=current)
        store.write(plan,dict(info,baseline=baseline))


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
        if (actual!=set(info['members']) or len(current)!=len(info['members']) or any(r['stale'] for r in current.values())
                or any(doc.GetElement(uid) is None for uid in info['labels'])):
            raise ValueError(tr(u'План {} устарел. Проверьте трассы и повторите расстановку.',
                                u'Plan {} is stale. Check routes and repeat placement.').format(plan.Name))


def preview_revision(doc,settings,plans):
    from pyrevit import forms
    from lowlife import box_report, opening_tasks_ui as ui, opening_tasks_revit as api
    from lowlife import opening_tasks_storage as store, opening_tasks_parts as parts
    if not any(info.get('baseline') for _,info,_ in plans):
        raise ValueError(tr(u'Сначала зафиксируйте первую выгрузку DWG.',
                            u'Freeze the initial DWG export first.'))
    scope,missing=revision_scope(plans)
    if not scope:
        forms.alert(tr(u'После последней выгрузки изменений нет.',u'No changes since the last export.'))
        return [],[]
    changed={p.UniqueId:keys for p,_,keys in scope}
    affected=[row for row in plans if row[0].UniqueId in changed]
    pages=[changes_page(doc,p,changes) for p,changes,_ in scope if changes]
    warnings=[tr(u'Позиция отсутствует на планах — {}. Отзыв выполняется отдельно.',
                 u'Position missing from plans — {}. Withdraw separately.').format(r['position'])
              for r in missing.values()]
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


def issue_package(doc,settings,plans,elements,package):
    """Rollback the release and baseline together if Revit or DWG validation fails."""
    from pyrevit import DB,revit
    from lowlife import view_export, opening_tasks_revit as api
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
        view_export.export_task_dwgs(doc,[p for p,_,_ in plans],package)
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


def run(doc,settings,action):
    import os
    from datetime import datetime
    from pyrevit import DB, forms, revit
    from lowlife import select_list, view_export
    from lowlife import opening_tasks_storage as store, opening_tasks_revit as api, coordination_plans
    mode=coordination_plans.plan_mode(settings,settings.get('_coordination',False))
    options={}
    for plan in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if plan.IsTemplate:
            continue
        info=store.read(plan) or {}
        if (info.get('owner_uid')==plan.UniqueId and info.get('role')=='box_task_plan'
                and info.get('mode')==mode and (info.get('members') or info.get('baseline'))):
            options[plan.Name]=(plan,info)
    if not options:
        raise ValueError(tr(u'Сначала создайте планы заданий расстановкой боксов.',
                            u'Place boxes to create task plans first.'))
    revision=action=='box_revision'
    selected=([options[k] for k in sorted(options)] if revision else
              select_list.choose(options,tr(u'Планы заданий',u'Task plans'),True,sort_key=lambda x:x))
    if not selected:
        return
    plans=[(p,info,snapshot(doc,p,info)) for p,info in selected]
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
        view_export.export_task_dwgs(doc,[p for p,_,_ in plans],package)
        with revit.Transaction(tr(u'Зафиксировать планы заданий',u'Freeze task plans')):
            freeze(plans,api.now(),package)
        verify_baseline(plans,package)
    forms.alert(tr(u'Зафиксировано планов — {}. Файлы DWG в папке\n{}',
                   u'Frozen plans — {}. DWG folder\n{}').format(len(plans),package))
