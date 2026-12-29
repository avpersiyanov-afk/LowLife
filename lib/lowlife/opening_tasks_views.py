# -*- coding: utf-8 -*-
"""Managed local VIS control views, itemized schedules and parameter filters."""
from System.Collections.Generic import List
from Autodesk.Revit.DB import (Color, ElementId, ElementParameterFilter, FamilyInstance,
    FillPatternElement, FilteredElementCollector, LogicalAndFilter, ElementFilter,
    OverrideGraphicSettings, ParameterFilterElement, ParameterFilterRuleFactory,
    ParameterFilterUtilities, SelectionFilterElement, FilterElement, SubTransaction,
    ScheduleFilter, ScheduleFilterType, StorageType, Level, View, ViewPlan, PlanViewPlane, PlanViewRange, View3D, ViewFamily, ViewFamilyType, ViewSchedule, Transform)
from lowlife.dialogs import Forms
from pyrevit import revit, script
forms = Forms()
from lowlife.i18n import source_text, tr
from lowlife.opening_tasks_names import safe_name
from lowlife.opening_tasks_visibility import configure
from lowlife.loi_check import _selection_filter
from lowlife import opening_tasks_storage as store
from lowlife import opening_tasks_revit as api
from lowlife import opening_tasks_settings as cfg

STATUSES = [(source_text(u'Черновик'),(130,130,130)),(source_text(u'Выдано'),(45,165,80)),
            (source_text(u'Изменено после выдачи'),(240,140,40)),(source_text(u'Отозвано'),(220,55,55))]
REQUIRED_KEYS = ['opening_status_param','opening_json_param']
KEYS = ['opening_status_param','opening_issue_param','opening_revision_param','opening_date_param','opening_json_param']


def unique_name(doc, base):
    from Autodesk.Revit.DB import View
    base = safe_name(base)
    names = set(v.Name for v in FilteredElementCollector(doc).OfClass(View))
    name, i = base, 1
    while name in names:
        i += 1
        name = base + u' ({})'.format(i)
    return name


def box_style(rgb, solid):
    color = Color(*rgb)
    style = OverrideGraphicSettings().SetProjectionLineColor(color).SetCutLineColor(color).SetSurfaceTransparency(0)
    if solid:
        style.SetSurfaceForegroundPatternId(solid).SetSurfaceForegroundPatternColor(color).SetSurfaceForegroundPatternVisible(True)
        style.SetCutForegroundPatternId(solid).SetCutForegroundPatternColor(color).SetCutForegroundPatternVisible(True)
    return style


def set_plan_range(plan, level, top, cut, bottom):
    vr = plan.GetViewRange()
    for plane, offset in [(PlanViewPlane.TopClipPlane, top), (PlanViewPlane.CutPlane, cut),
                          (PlanViewPlane.BottomClipPlane, bottom), (PlanViewPlane.ViewDepthPlane, bottom)]:
        vr.SetLevelId(plane, level.Id)
        vr.SetOffset(plane, offset)
    plan.SetViewRange(vr)


def build(doc, settings):
    drafts = []
    for e in FilteredElementCollector(doc).OfClass(FamilyInstance):
        data=api.metadata(e)
        if data and data.get('owner_uid')==e.UniqueId and data.get('project',settings['opening_project'])==settings['opening_project']:
            drafts.append(e)
    if not drafts:
        raise ValueError(tr(u'В модели нет боксов заданий ВИС.',u'No VIS task boxes in the model.'))
    registry = store.registry(doc)
    managed = registry.setdefault('control_views',{})
    groups = {}
    for inst in drafts:
        groups.setdefault(inst.Category.Id,[]).append(inst)
    solid = next((p.Id for p in FilteredElementCollector(doc).OfClass(FillPatternElement)
                  if p.GetFillPattern().IsSolidFill),None)
    vft = next((t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
                if t.ViewFamily == ViewFamily.ThreeDimensional),None)
    if vft is None:
        raise ValueError(tr(u'Не найден тип 3D-вида.',u'No 3D view type.'))
    output = []
    visibility_cache={}
    def existing(key, cls):
        el = doc.GetElement(managed[key]) if key in managed else None
        if el is not None and not isinstance(el,cls):
            raise ValueError(tr(u'Неверный тип сохранённого объекта контроля.',u'Invalid stored control object type.'))
        return el
    def remember(key, el):
        managed[key] = el.UniqueId
        return el
    for category, instances in groups.items():
        ids = {}
        for key in KEYS:
            if key not in REQUIRED_KEYS and not settings.get(key):
                continue
            for inst in instances:
                param = inst.LookupParameter(settings[key])
                if param is None or param.StorageType != StorageType.String:
                    raise ValueError(tr(u'Нужен текстовый параметр экземпляра: {}',u'Text instance parameter required: {}').format(settings[key]))
                if key in ids and ids[key] != param.Id:
                    raise ValueError(tr(u'Одно имя параметра соответствует разным определениям: {}',u'Parameter name maps to different definitions: {}').format(settings[key]))
                ids[key] = param.Id
        prefix = u'LowLife | {} | {}'.format(settings['opening_project'],instances[0].Category.Name)
        root = settings['opening_project'] + '/' + str(api.boxes._id_int(category))
        categories=List[ElementId]([category])
        filterable=set(ParameterFilterUtilities.GetFilterableParametersInCommon(doc,categories))
        use_parameters=all(ids[key] in filterable for key in REQUIRED_KEYS)
        def pf(key, label, status=None, invert=False):
            f = existing(root+key,FilterElement)
            name=safe_name(prefix,120)+u' - '+safe_name(label,50)+u' - '+api.core.guid()[:8]
            # Existing selection filters remain selections; replacing a filter
            # would detach it from views where users have already applied it.
            if not use_parameters or isinstance(f,SelectionFilterElement):
                if f is not None and not isinstance(f,SelectionFilterElement):
                    doc.Delete(f.Id)
                    f=None
                if f is None:
                    f=remember(root+key,_selection_filter(doc,name))
                selected=[inst.Id for inst in instances if status is None or
                          ((inst.LookupParameter(settings['opening_status_param']).AsString()==status) != invert)]
                f.SetElementIds(List[ElementId](selected))
            else:
                rules=[ElementParameterFilter(ParameterFilterRuleFactory.CreateContainsRule(ids['opening_json_param'],'task_id'))]
                if status is not None:
                    rule=ParameterFilterRuleFactory.CreateEqualsRule(ids['opening_status_param'],status)
                    rules.append(ElementParameterFilter(rule,invert))
                rule_filter=LogicalAndFilter(List[ElementFilter](rules)) if len(rules)>1 else rules[0]
                if f is None:
                    f=remember(root+key,ParameterFilterElement.Create(doc,name,categories,rule_filter))
                else:
                    f.SetElementFilter(rule_filter)
            return f
        colors = []
        for index,(status,rgb) in enumerate(STATUSES):
            f = pf('/color/'+str(index),status,status)
            ogs = box_style(rgb, solid)
            colors.append((f,ogs))
        for index,status in enumerate([None]+[s for s,rgb in STATUSES]):
            key = root+'/view/'+str(index)
            view = existing(key,View3D)
            if view is None:
                view = remember(key,View3D.CreateIsometric(doc,vft.Id))
                view.Name = unique_name(doc,prefix+u' | '+(status or u'Все задания'))
            configure(doc,view,instances,cache=visibility_cache)
            from lowlife.opening_tasks_kr_views import projected_box
            framed=[inst for inst in instances if status is None or
                    inst.LookupParameter(settings['opening_status_param']).AsString()==status]
            bounds=[inst.get_BoundingBox(None) for inst in framed]
            points=[point for bound in bounds if bound is not None for point in api.boxes._box_points(bound)]
            if points:
                view.SetSectionBox(projected_box(points,Transform.Identity,api.boxes.ft(500)))
                view.IsSectionBoxActive=True
            for f,ogs in colors:
                if not view.IsFilterApplied(f.Id):
                    view.AddFilter(f.Id)
                view.SetFilterOverrides(f.Id,ogs)
                view.SetFilterVisibility(f.Id,True)
            if status is not None:
                hidden = pf('/hide/'+str(index),u'Скрыть остальные: '+status,status,True)
                if not view.IsFilterApplied(hidden.Id):
                    view.AddFilter(hidden.Id)
                view.SetFilterVisibility(hidden.Id,False)
            output.append(view)
        plan_type = next((t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
                          if t.ViewFamily==ViewFamily.FloorPlan),None)
        if plan_type is not None:
            levels=sorted(FilteredElementCollector(doc).OfClass(Level),key=lambda l:l.ProjectElevation)
            for i,level in enumerate(levels):
                key=root+'/plan/'+level.UniqueId
                plan=existing(key,ViewPlan)
                if plan is None:
                    plan=remember(key,ViewPlan.Create(doc,plan_type.Id,level.Id))
                    plan.Name=unique_name(doc,prefix+u' | План | '+level.Name)
                # Full storey visibility; normal plan cut plane at 1.2 m.
                top=max(1201.0,api.boxes.mm(levels[i+1].ProjectElevation-level.ProjectElevation)) if i+1<len(levels) else 4000.0
                set_plan_range(plan, level, api.boxes.ft(top), api.boxes.ft(1200), 0.0)
                configure(doc,plan,instances,structures=True,cache=visibility_cache)
                for f,ogs in colors:
                    if not plan.IsFilterApplied(f.Id):
                        plan.AddFilter(f.Id)
                    plan.SetFilterOverrides(f.Id,ogs)
                    plan.SetFilterVisibility(f.Id,True)
                from lowlife.coordination_plans import control_legend
                anchors=[inst for inst in instances if inst.LevelId==level.Id]
                control_legend(doc,plan,anchors,dict(STATUSES),[(k,tr(k)) for k,_ in STATUSES])
                output.append(plan)
    from lowlife.opening_tasks_schedule import build as build_register
    schedule_tx=SubTransaction(doc)
    schedule_tx.Start()
    old_managed=dict(managed)
    try:
        schedule=build_register(doc,settings,drafts,registry)
        schedule_tx.Commit()
        output.append(schedule)
    except Exception as ex:
        schedule_tx.RollBack()
        managed.clear()
        managed.update(old_managed)
        forms.alert(tr(u'Виды контроля созданы. Сводный реестр боксов не создан: {}',
                       u'Control views created. Consolidated box register was not created: {}').format(ex))
    finally:
        schedule_tx.Dispose()
    store.save_registry(doc,registry)
    from lowlife.opening_tasks_remark_views import sync
    doc.Regenerate()
    feedback=api.recipient_feedback(doc,settings['opening_project'],registry=registry)
    rows=[]
    for inst in drafts:
        data=api.metadata(inst)
        row=dict(uid=inst.UniqueId,sizes='',displacement='',status='')
        row.update(feedback.get(api.core.task_key(dict(source_model=data['source_model'],task_id=data['task_id'])),{}))
        rows.append(row)
    try:
        sync(doc,settings['opening_project'],rows,registry)
    except Exception as ex:
        import traceback
        forms.alert(tr(u'Виды созданы, но подписи замечаний не обновлены: {}',
                       u'Views were created, but remark labels were not updated: {}').format(ex),expanded=traceback.format_exc())
    return output


def sync_selection_filters(doc, settings, registry=None):
    """Refresh only existing fallback filters, once per batch in a transaction."""
    registry=registry if registry is not None else store.registry(doc)
    prefix=settings['opening_project']+'/'
    filters={key:doc.GetElement(uid) for key,uid in registry.get('control_views',{}).items()
             if key.startswith(prefix) and ('/color/' in key or '/hide/' in key)}
    filters={key:f for key,f in filters.items() if isinstance(f,SelectionFilterElement)}
    if not filters:
        return
    groups={}
    for inst in FilteredElementCollector(doc).OfClass(FamilyInstance):
        data=api.metadata(inst)
        if not data or data.get('owner_uid')!=inst.UniqueId or data.get('project',settings['opening_project'])!=settings['opening_project']:
            continue
        p=inst.LookupParameter(settings['opening_status_param'])
        groups.setdefault(str(api.boxes._id_int(inst.Category.Id)),[]).append((inst.Id,p.AsString() if p else ''))
    for key,f in filters.items():
        category,kind,index=key[len(prefix):].split('/')
        status=STATUSES[int(index) if kind=='color' else int(index)-1][0]
        ids=[eid for eid,value in groups.get(category,[]) if (value==status)==(kind=='color')]
        if set(f.GetElementIds())!=set(ids):
            f.SetElementIds(List[ElementId](ids))


def run(config_mode=False):
    settings_form = cfg.make('VIS',revit.doc)
    if config_mode:
        settings_form.get_settings_interactive()
        return
    settings = cfg.for_document(settings_form.get_settings_silent(),revit.doc)
    settings_form.require(settings,['opening_project']+REQUIRED_KEYS)
    try:
        with revit.Transaction(tr(u'Контроль заданий ВИС',u'VIS task control')):
            views = build(revit.doc,settings)
        out = script.get_output()
        for view in views:
            out.print_md(u'- {}: {}'.format(view.Name,out.linkify(view.Id)))
        forms.alert(tr(u'Созданы/обновлены виды и спецификации: {}. Серый — черновик, зелёный — выдано, оранжевый — изменено, красный — отозвано.',
                       u'Views/schedules created or updated: {}. Gray: draft; green: issued; orange: changed; red: withdrawn.').format(len(views)))
    except Exception as ex:
        forms.alert(tr(u'Создание контроля отменено: {}',u'Control setup rolled back: {}').format(ex))


def show_remark_group(uidoc,project,selected,rows):
    """Resolve the whole remark, including rows hidden by the current filters."""
    from lowlife import coordination_plans, select_list
    groups=set(row.get('remark_group_id') for row in selected)
    if len(groups)!=1 or not next(iter(groups)):
        raise ValueError(tr(u'Выберите строку одного группового замечания.',u'Select a row from one group remark.'))
    gid=next(iter(groups))
    members=[row for row in rows if row.get('remark_group_id')==gid]
    options={}
    covered=set()
    for plan,subset in coordination_plans.vis_plan_members(uidoc.Document,members):
        key=u'{}  ·  {}'.format(plan.Name,len(subset))
        options[key]=(plan,subset)
        covered.update(row['uid'] for row in subset)
    if not options:
        raise ValueError(tr(u'Боксы группы не найдены на координационных планах ВИС–КР. Обновите планы.',
                            u'Group boxes were not found on VIS–KR coordination plans. Refresh the plans.'))
    missing=len(members)-len(covered)
    if missing:
        forms.alert(tr(u'Боксов группы без координационного плана или удалённых из модели — {}.',
                       u'Group boxes deleted or missing from coordination plans — {}.').format(missing))
    if len(options)>1:
        choice=select_list.SelectFromList.show(sorted(options),multiselect=False,
            title=tr(u'План группы замечания и количество боксов',u'Remark group plan and box count'))
        if not choice:
            return
        plan,subset=options[choice]
    else:
        plan,subset=next(iter(options.values()))
    highlight(uidoc,'VIS',project,subset,coordination=True,plan_uid=plan.UniqueId)


def highlight(uidoc,role,project,rows,include_previews=True,coordination=False,plan_uid=None,target=None):
    """Open an already managed graphical view and select current-model elements."""
    doc=uidoc.Document
    if coordination and role=='VIS' and not rows:
        rows=[]
        for eid in uidoc.Selection.GetElementIds():
            inst=doc.GetElement(eid)
            data=api.metadata(inst) if inst is not None else None
            if data and data.get('owner_uid')==inst.UniqueId and data.get('recipient','KR')=='KR':
                rows.append(dict(uid=inst.UniqueId))
        if not rows:
            raise ValueError(tr(u'Выберите бокс ВИС–КР в модели или строку в таблице.',
                                u'Select a VIS–KR box in the model or a task in the table.'))
    if not rows:
        raise ValueError(tr(u'Выберите строки для подсветки.',u'Select rows to highlight.'))
    registry={} if coordination and role=='VIS' else store.registry(doc)
    receipts=api.core.receipts(registry,role) if role in ('KR','AR') else {}
    elements={}
    for row in rows:
        if role=='VIS':
            uid=row['uid']
        else:
            receipt=receipts.get(row['key'],{})
            uid=receipt.get('opening_uid')
        element=doc.GetElement(uid) if uid else None
        if element is None:
            raise ValueError(tr(u'Для одной из выбранных строк нет бокса или созданного проёма в текущей модели. Обновите список.',
                                u'A selected row has no box or created opening in the current model. Refresh the list.'))
        elements[element.Id]=element
    managed=dict(registry.get('control_views' if role=='VIS' else 'kr_control_views',{}))
    if role=='VIS' and coordination:
        from lowlife import coordination_plans
        mode=coordination_plans.plan_mode({'opening_recipient':'KR'},False)
        members=set(row['uid'] for row in rows)
        for plan,data in coordination_plans.managed_plans(doc):
            if (data.get('role')=='coord_plan' and data.get('mode')==mode
                    and (not plan_uid or plan.UniqueId==plan_uid)
                    and members.issubset(data.get('members',[]))):
                managed[project+'/coord/'+plan.UniqueId]=plan.UniqueId
    elif role=='VIS' and include_previews:
        for row in rows:
            preview=registry.get('box_previews',{}).get(row['uid'])
            if preview:
                managed[project+'/preview/'+row['uid']]=preview
    views={}
    selected=set(elements)
    current=uidoc.ActiveView
    for key,uid in sorted(managed.items(),key=lambda item:item[1]!=current.UniqueId):
        if not key.startswith(project+'/'):
            continue
        view=doc.GetElement(uid)
        if not isinstance(view,View) or isinstance(view,ViewSchedule) or view.IsTemplate:
            continue
        visible=set(FilteredElementCollector(doc,view.Id).WhereElementIsNotElementType().ToElementIds())
        if selected.issubset(visible):
            views[view.UniqueId]=view
            if view.UniqueId==current.UniqueId:
                break
    if not views:
        if role=='VIS' and coordination:
            raise ValueError(tr(u'Нет общего координационного плана с выбранными боксами. Выберите боксы одного этажа и вида конструкции или обновите планы.',
                                u'No coordination plan shows all selected boxes. Select boxes on one level and host type or refresh plans.'))
        raise ValueError(tr(u'Нет созданного вида, на котором видны все выбранные элементы. Создайте виды контроля или выберите строки одного вида.',
                            u'No created view shows all selected elements. Create control views or select rows from one view.'))
    view=views.get(current.UniqueId)
    if view is None:
        if len(views)==1:
            view=next(iter(views.values()))
        else:
            from lowlife import select_list
            options={v.Name:v for v in views.values()}
            choice=select_list.SelectFromList.show(sorted(options),
                title=tr(u'Показать на созданном виде',u'Show in an existing view'),multiselect=False)
            if not choice:
                return
            view=options[choice]
    uidoc.ActiveView=view
    if target is None:
        ids=List[ElementId](list(elements))
        uidoc.Selection.SetElementIds(ids)
    else:
        from lowlife.linked_elements import select_items
        select_items(uidoc,[target])
    uidoc.RefreshActiveView()
    from lowlife.route_preview import zoom_to_fit_points
    points=[]
    for element in elements.values():
        bbox=element.get_BoundingBox(view) or element.get_BoundingBox(None)
        if bbox is not None:
            points.extend(api.boxes._box_points(bbox))
    zoom_to_fit_points(uidoc,view,points)
