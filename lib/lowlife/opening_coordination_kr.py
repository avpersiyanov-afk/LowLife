# -*- coding: utf-8 -*-
"""KR plan overlays of issued VIS revisions from linked models. Never cut openings here."""
from lowlife import opening_tasks_core as core
from lowlife.i18n import tr


def revision_state(record,receipt,releases=None):
    """Compare with this discipline's last accepted record, never a merged envelope."""
    key=core.task_key(record)
    state=core.incoming_state(record,receipt)
    if state=='accepted':
        return 'clear',None
    if state=='new' and record['revision']==1:
        return 'new',None
    old=core.received_task(receipt,record)
    if not old:
        history=(releases or {}).get(key,{})
        revision=(receipt or {}).get('revisions',{}).get(key,record['revision']-1)
        old=history.get(max([n for n in history if n<=revision] or [0]))
    if state=='withdrawn':
        return 'removed',old
    return ('changed' if state in ('new','changed') else 'error'),old


def _draw(doc,plan,entries,contours):
    from pyrevit import DB
    from lowlife import detector_access, equipment_tags, tag_layout as tags, tray_boxes as b
    from lowlife.coordination_plans import plan_legend, ROUTE_COLOR, route_lines
    from lowlife.ar_task_annotations import TextAnnotation
    from lowlife.opening_tasks_neighbors import envelope_loop
    palette=dict(clear=(38,105,185),changed=(231,109,0),removed=(210,37,43),
                 new=(0,140,80),error=(180,70,25),old=(139,90,187))
    frame=equipment_tags.ViewFrame(plan)
    annotation=TextAnnotation({},doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
    created=[]
    labels=[]
    palette['route']=ROUTE_COLOR
    created.extend(route_lines(doc, plan, contours, ROUTE_COLOR))
    for record,link,inst,state,previous,caption in entries:
        for key,g in [('old',previous), (state,record['geometry'])]:
            if not g:
                continue
            x,y,z=g['center_mm']
            w,d,h=g['size_mm']
            center=DB.XYZ(b.ft(x),b.ft(y),plan.GenLevel.ProjectElevation)
            outline=envelope_loop(center,b._xyz(g['x_dir']),b.ft(w),b.ft(d))
            style=DB.OverrideGraphicSettings().SetProjectionLineColor(DB.Color(*palette[key]))
            style.SetProjectionLineWeight(2 if key=='old' else 5)
            for curve in outline:
                line=detector_access._curve(doc,plan,curve,None)
                plan.SetElementOverrides(line.Id,style)
                created.append(line.UniqueId)
        note=DB.TextNote.Create(doc,plan.Id,center,caption,annotation.type_id)
        annotation.center_leaders(note)
        plan.SetElementOverrides(note.Id,style)
        created.append(note.UniqueId)
        labels.append((note,center,frame.rect_of_points([c.GetEndPoint(0) for c in outline])))
    doc.Regenerate()
    items=[]
    for i,(note,center,rect) in enumerate(labels):
        text=frame.rect(note.get_BoundingBox(plan))
        items.append(tags.TagItem(i,frame.uv(center),rect,(tags.rect_w(text),tags.rect_h(text))))
    unit=b.ft(plan.Scale)
    for placed in tags.layout(items,offset=8*unit,gap=3*unit,shelf=4*unit,cluster_dist=b.ft(3000)):
        note,center,rect=labels[placed.key]
        annotation.place(note,frame,(placed.tag_rect[0],placed.tag_rect[3]),frame.depth(center),placed)
    plan_legend(doc,plan,created,palette,[
        ('route',tr(u'Контур коммуникации ВИС',u'Linked MEP route outline')),
        ('new',tr(u'Новое задание',u'New task')),
        ('changed',tr(u'Изменённое задание',u'Changed task')),
        ('old',tr(u'Прежний контур',u'Previous outline')),
        ('clear',tr(u'Принято КР',u'Accepted by KR')),
        ('removed',tr(u'Отозвано ВИС',u'Withdrawn by VIS')),
        ('error',tr(u'Требуется проверка КР',u'KR review required'))])
    return created


def build(doc,settings,incoming,releases=None):
    from pyrevit import DB
    from lowlife import opening_tasks_storage as store, opening_tasks_views as views
    from lowlife import tray_boxes as b, tray_boxes_core as boxes, geometry
    from lowlife import level_views, level_views_settings, opening_tasks_revit as api
    from lowlife import box_report, box_revisions
    registry=store.registry(doc)
    project=settings['opening_project']
    by_level={}
    warnings=[]
    for record,link in incoming:
        g=record['geometry']
        host=doc.GetElement(g['host_uid'])
        source=(record.get('level') or {}).get('source_level_uid')
        level=doc.GetElement(source) if source else None
        if not isinstance(level,DB.Level) and host is not None:
            level=geometry.get_element_level(doc,host)
        key=core.task_key(record)
        if not isinstance(level,DB.Level):
            warnings.append(tr(u'Нет уровня для задания {}',u'Unknown level for task {}').format(key))
            continue
        receipt=registry['receipts'].get(key)
        state,old=revision_state(record,receipt,releases)
        if state=='clear':
            from lowlife.opening_tasks_ui import receipt_state
            if receipt_state(record,registry,doc)!='accepted':
                state='error'
        if receipt and receipt.get('revisions',{}).get(key,0)>record['revision']:
            warnings.append(tr(u'Устаревшая связь — {}',u'Outdated link — {}').format(link.Name))
            continue
        inst=link.GetLinkDocument().GetElement(record['owner_uid'])
        number=core.task_label(record['discipline'],record.get('task_number'),
                               u'{}-{}'.format(record['discipline'],record['task_id'][:8]))
        caption=u'{} · r{}'.format(number,record['revision'])
        previous=old.get('geometry') if old else None
        if previous and core.geometry_equal(previous,g):
            previous=None
        if state=='removed':
            caption+=tr(u' · Отозвано',u' · Withdrawn')
        elif previous:
            details=box_revisions.geometry_note(g,previous)
            if details:
                caption+=u'\r'+details
        if state!='removed':
            try:
                local=api.host_geometry(inst,store.read(inst),None)
                transform=link.GetTotalTransform()
                xyz=transform.OfPoint(b._xyz([b.ft(x) for x in local['center_mm']]))
                local.update(center_mm=[b.mm(x) for x in b._t(xyz)],
                             x_dir=list(b._t(transform.OfVector(b._xyz(local['x_dir'])))))
                if not core.geometry_equal(local,g):
                    raise ValueError()
            except Exception:
                warnings.append(tr(u'{} · Бокс связи отсутствует или отличается от выпуска. Показан выданный контур.',
                                   u'{} · Missing or changed linked box. Showing issued footprint.').format(caption))
                caption+=u' · !'
        by_level.setdefault(level.UniqueId,{}).setdefault(g['kind'],[]).append((record,link,inst,state,previous,caption))
    existing={}
    for plan in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if plan.IsTemplate:
            continue
        info=store.read(plan) or {}
        if info.get('role')=='kr_vis_plan' and info.get('owner_uid')==plan.UniqueId and info.get('project')==project:
            existing.setdefault(info['level_uid'],{})[info.get('kind')]=(plan,info)
    pages=[]
    output=[]
    cache={}
    template=level_views_settings.level_template()
    typ=level_views._plan_types(doc)[DB.ViewFamily.FloorPlan]
    sets=((uid,kind,entries,found) for uid,grouped in sorted(by_level.items())
          for kind,entries,found in boxes.coordination_sets(grouped,existing.get(uid,{})))
    for uid,kind,entries,found in sets:
        level=doc.GetElement(uid)
        plan,saved=found or (None,{})
        if plan is None:
            plan=DB.ViewPlan.Create(doc,typ.Id,level.Id)
        name=boxes.box_plan_name(settings,u'КР-ВИС',level_views.level_values(level,template),False,kind)
        if saved.get('requested_name')!=name and plan.Name!=name:
            plan.Name=views.unique_name(doc,name)
        for key in saved.get('labels',[]):
            e=doc.GetElement(key)
            if isinstance(e,(DB.TextNote,DB.DetailCurve)) and e.OwnerViewId==plan.Id:
                doc.Delete(e.Id)
        views.configure(doc,plan,[],structures=True,cache=cache,source_ids=set(e[1].UniqueId for e in entries))
        plan.Scale=50
        # Linked box categories would expose both kinds. Draw the issued outlines only.
        cid=DB.ElementId(DB.BuiltInCategory.OST_Lines)
        if plan.CanCategoryBeHidden(cid):
            plan.SetCategoryHidden(cid,False)
        lower,upper=[0.0],[b.ft(1200)]
        items=[]
        contours={}
        hosts=[]
        for record,link,inst,state,previous,caption in entries:
            g=record['geometry']
            z=b.ft(g['center_mm'][2])-level.ProjectElevation
            half=b.ft(g['size_mm'][2])/2
            lower.append(z-half)
            upper.append(z+half)
            hosts.append((dict(host_link_uid='',host_uid=g['host_uid']),g))
            item=dict(pos=caption,id=int(b._id_int(inst.Id)) if inst else record['task_id'],state=state,
                      shape=box_report.outline(g),size=g['size_mm'],z=g['center_mm'][2],note=link.Name)
            if state!='removed':
                item['routes']=box_report.route_outlines(link.GetLinkDocument(),record,warnings,
                                                         caption,link.GetTotalTransform())
                for route_id,hull in item['routes'].items():
                    contours[(link.UniqueId,route_id)]=hull
            if previous:
                item['old']=box_report.outline(previous)
            items.append(item)
        views.set_plan_range(plan,level,max(upper)+b.ft(350),max(upper)+b.ft(50),min(lower)-b.ft(100))
        doc.Regenerate()
        labels=_draw(doc,plan,entries,contours) if entries else []
        store.write(plan,dict(role='kr_vis_plan',owner_uid=plan.UniqueId,project=project,schema=1,
                              level_uid=uid,kind=kind,labels=labels,requested_name=name))
        if not entries:
            continue
        rings,missed=box_report.context(hosts,{'':b._Source(doc)})
        pages.append(dict(name=plan.Name,items=items,rings=rings))
        output.append(plan)
    return output,pages,warnings


def run(uidoc,settings):
    from pyrevit import revit, forms, script
    from lowlife import opening_tasks_revit as api,box_report
    doc=uidoc.Document
    offline=[]
    releases={}
    incoming=api.incoming(doc,settings['opening_project'],'KR',unloaded=offline,releases=releases)
    if not incoming:
        forms.alert(tr(u'В загруженных связях нет выданных заданий для этой модели КР.',
                       u'No issued tasks for this KR model in the loaded links.'))
        return
    with revit.Transaction(tr(u'Координация всех ВИС',u'Coordinate all VIS disciplines')):
        plans,pages,warnings=build(doc,settings,incoming,releases)
    out=script.get_output()
    for p in plans:
        out.print_md(u'- {} · {}'.format(p.Name,out.linkify(p.Id)))
    warnings.extend(tr(u'Связь не загружена — {}',u'Unloaded link — {}').format(name) for name in offline)
    box_report.show(doc.Title,pages,warnings)
