# -*- coding: utf-8 -*-
"""Thin interactive workflows for VIS and structural opening tasks."""
try:
    unicode
except NameError:
    unicode = str

import traceback
from collections import OrderedDict
from Autodesk.Revit.DB import FilteredElementCollector, RevitLinkInstance
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from lowlife.dialogs import Forms
from pyrevit import revit, script
forms = Forms()
from lowlife.i18n import tr
from lowlife import select_list
from lowlife import opening_tasks_core as core
from lowlife import opening_tasks_storage as store
from lowlife import opening_tasks_revit as api
from lowlife import opening_tasks_settings as cfg
from lowlife import opening_tasks_mep as mep
from lowlife import tray_boxes as boxes


def state_label(state):
    return {
        'new':tr(u'Новое',u'New'), 'changed':tr(u'Изменено',u'Changed'),
        'agreed':tr(u'Согласовано, проём не создан',u'Agreed, opening pending'),
        'withdraw_pending':tr(u'Отзыв не отработан',u'Withdrawal pending'),
        'accepted':tr(u'Принято',u'Accepted'), 'rejected':tr(u'Замечания',u'Comments'),
        'withdrawn':tr(u'Отозвано',u'Withdrawn'),
        'missing_opening':tr(u'Отверстие удалено',u'Opening deleted'),
        'opening_modified':tr(u'Отверстие изменено вручную',u'Opening manually modified'),
        'moved':tr(u'Перемещено',u'Moved'), 'resized':tr(u'Изменены размеры',u'Resized'),
        'rotated':tr(u'Повёрнуто',u'Rotated'), 'rehosted':tr(u'Изменена конструкция',u'Host changed'),
        'level':tr(u'Уточнён уровень конструкции',u'Host level corrected'),
        'sources':tr(u'Изменён состав коммуникаций',u'Route group changed'),
        'object_part':tr(u'Назначен номер корпуса',u'Building number assigned'),
        'reissued':tr(u'Повторная выдача после отзыва',u'Reissued after withdrawal'),
    }.get(state,state)


choose = select_list.choose


def selected_elements(selection_filter=None):
    doc, uidoc = revit.doc, revit.uidoc
    result = [doc.GetElement(eid) for eid in uidoc.Selection.GetElementIds()]
    if selection_filter is not None:
        if getattr(selection_filter, 'settings', {}).get('_coordination'):
            from lowlife.tray_tags import resolve_tagged_selection
            result = resolve_tagged_selection(doc, result, selection_filter.AllowElement)
        else:
            result = [e for e in result if selection_filter.AllowElement(e)]
    if not result and selection_filter is not None:
        refs=uidoc.Selection.PickObjects(ObjectType.Element,selection_filter,
             tr(u'Выберите прямые лотки, воздуховоды, трубы или кабельные трубы',
                u'Select straight trays, ducts, pipes or conduits'))
        result=[doc.GetElement(r) for r in refs]
    elif not result:
        refs = uidoc.Selection.PickObjects(ObjectType.Element,
                tr(u'Выберите элементы текущей модели',u'Select elements in the current model'))
        result = [doc.GetElement(r) for r in refs]
    return result


def report_errors(errors):
    if not errors:
        return
    out = script.get_output()
    out.print_md(tr(u'## Пропуски и ошибки',u'## Skips and errors'))
    out.print_table([[out.linkify(eid),unicode(error)] for eid,error in errors],
                    columns=[tr(u'Элемент',u'Element'),tr(u'Причина',u'Reason')])
    out.show()


def report_placement_result(created,errors,summary=u""):
    report_errors(errors)
    details=u'\n'.join(u'ID {}: {}'.format(boxes._id_int(eid),error) for eid,error in errors)
    message=tr(u'Создано/обновлено: {}. Пропусков/ошибок: {}. Боксы ещё не выданы.',
               u'Created/updated: {}. Skips/errors: {}. Boxes are not issued yet.').format(created,len(errors))
    if summary:
        message+=u'\n'+summary
    if errors:
        message+=tr(u'\nПричины: раскройте подробности этого сообщения. Ссылки на элементы — в окне вывода.',
                    u'\nReasons: expand this message for details. Element links are in the output window.')
    forms.alert(message,expanded=details or None)


def pick_routes(settings):
    """Explicit scope, followed by the existing safe MEP selection filter."""
    from System.Collections.Generic import List
    from Autodesk.Revit.DB import (BuiltInCategory, ElementMulticategoryFilter,
                                   ElementId, BoundingBoxIntersectsFilter, LogicalOrFilter, ElementFilter)
    doc=revit.doc
    category=getattr(BuiltInCategory,'OST_VolumeOfInterest',None)
    scopes=list(FilteredElementCollector(doc).OfCategory(category).WhereElementIsNotElementType()) if category is not None else []
    settings.pop('_opening_scope_bounds',None)
    settings.pop('_opening_stage',None)
    settings.pop('_opening_level_uids',None)
    modes=OrderedDict([
        (tr(u'Автоматически · ниже 0, включая плиты 1-го этажа',u'Automatic · below 0, including first-floor slabs'),'below'),
        (tr(u'Автоматически · от 0 и выше',u'Automatic · at or above 0'),'above'),
        (tr(u'Автоматически · вся модель',u'Automatic · entire model'),'all'),
        (tr(u'По уровням',u'By levels'),'levels'),
        (tr(u'По выбору коммуникаций',u'Select routes'),'manual')])
    if scopes:
        modes[tr(u'По скопбоксам (областям видимости)',u'By scope boxes')]='scopes'
    mode=choose(modes,tr(u'Где расставить боксы?',u'Where to place boxes?'))
    if mode is None:
        return []
    if mode in ('below','above'):
        settings['_opening_stage']=mode
    if mode=='levels':
        from lowlife.level_views import document_levels
        levels=OrderedDict((level.Name,level.UniqueId) for level in document_levels(doc))
        selected=choose(levels,tr(u'Выберите уровни размещения боксов в текущей модели',
                                  u'Select box levels in the current model'),True)
        if not selected:
            return []
        settings['_opening_level_uids']=set(selected)
    selection=mep.RouteSelectionFilter(settings)
    if mode=='manual':
        return selected_elements(selection)
    categories=List[ElementId]([ElementId(getattr(BuiltInCategory,n)) for n in mep.CATEGORY_NAMES])
    collector=FilteredElementCollector(doc).WherePasses(ElementMulticategoryFilter(categories)).WhereElementIsNotElementType()
    if mode=='scopes':
        selected=choose({u'{} | {}'.format(boxes.safe_element_name(scope),boxes._id_int(scope.Id)):scope for scope in scopes},
                        tr(u'Выберите области видимости',u'Select scope boxes'),True)
        if not selected:
            return []
        bounds=[boxes.scope_bounds(scope) for scope in selected]
        settings['_opening_scope_bounds']=bounds
        regions=List[ElementFilter]([BoundingBoxIntersectsFilter(boxes._outline(boxes._box_points(b))) for b in bounds])
        collector=collector.WherePasses(LogicalOrFilter(regions))
    return [el for el in collector if selection.AllowElement(el)]


def prepare_routes(settings):
    """Review clearances and select once, without starting a transaction."""
    from lowlife import tray_boxes_result
    mode=settings.get('opening_increase','none')
    initial=None if mode=='auto' else 0 if mode=='none' else int(mode)
    apply,amount=tray_boxes_result.show(None,settings.get('size_extra_mm') or 0,revit.uidoc,
                                      preflight=True,initial_increase=initial)
    if not apply:
        return
    settings['opening_increase']='auto' if amount is None else 'none' if not amount else unicode(amount)
    raw = pick_routes(settings)
    routes, errors = [], []
    for el in raw:
        try:
            routes.append(mep.Route(el))
        except Exception as ex:
            errors.append((el.Id,unicode(ex)))
    report_errors(errors)
    return routes


def choose_placement(doc, settings):
    types = boxes.find_box_types(doc,settings)
    if not types:
        raise ValueError(tr(u'Нет подходящего семейства бокса. Проверьте настройки.',
                            u'No matching box family. Check settings.'))
    symbol = types[0][1] if len(types)==1 else choose(dict(types),tr(u'Тип бокса',u'Box type'))
    if symbol is None:
        return
    if not boxes.placement_supported(symbol):
        raise ValueError(tr(u'Нужно семейство без основы или на рабочей плоскости.',
                            u'A level-based or work-plane-based family is required.'))
    worksets = boxes.find_box_worksets(doc,settings)
    workset = None
    if doc.IsWorkshared and settings.get('box_workset_words'):
        if not worksets:
            raise ValueError(tr(u'Рабочий набор боксов не найден.',u'Box workset not found.'))
        workset = worksets[0] if len(worksets)==1 else choose({w.Name:w for w in worksets},tr(u'Рабочий набор',u'Workset'))
        if workset is None:
            return
    return symbol, workset


def place_drafts(settings_form,settings):
    """Single KR draft entry point for the VIS window and the ribbon shortcut."""
    from lowlife.engineering_revit import profile_settings
    settings = profile_settings(revit.doc,'OpeningVIS',dict(settings,opening_recipient='KR'))
    settings_form.require(settings,['opening_project','opening_discipline','opening_json_param',
                                    'opening_status_param','box_width_param','box_depth_param','box_height_param'])
    return place(settings)


def place(settings):
    from lowlife import opening_tasks_parts as parts
    parts.require_choice(settings['opening_project'],settings.get('opening_object_part',''))
    doc = revit.doc
    settings = dict(settings)
    routes = prepare_routes(settings)
    if not routes:
        return
    links = {u'{} — {}'.format(link.Name,boxes._id_int(link.Id)):link
             for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance)
             if link.GetLinkDocument() is not None}
    if not links:
        raise ValueError(tr(u'Нет загруженной связи получателя {}.',u'No loaded link for recipient {}.').format(settings.get('opening_recipient','KR')))
    link = choose(links,tr(u'Модель-получатель: {}',u'Target model: {}').format(settings.get('opening_recipient','KR')))
    if link is None:
        return
    placement = choose_placement(doc, settings)
    if not placement:
        return
    symbol, workset = placement
    with forms.ProgressBar(title=tr(u'Поиск пересечений и расстановка боксов — {value}/{max_value}',u'Finding crossings and placing boxes — {value}/{max_value}'),
                           step=max(1,len(routes)//100)) as bar:
        with revit.Transaction(tr(u'Боксы заданий ВИС',u'VIS task boxes')):
            result = api.place(doc, routes, link, symbol, settings, workset,
                               lambda i,n:bar.update_progress(i+1,n))
    entries = result.entries
    errors = [(route.Id, error) for route, crossing, error in result.failed]
    out = script.get_output()
    report_boxes(out, result)
    summary = report_coordination(out, result)
    report_placement_result(len(entries), errors, summary)


def report_boxes(out, result):
    rows = []
    for state, entries in ((tr(u'Новый', u'New'), result.created),
                           (tr(u'Обновлён', u'Updated'), result.updated),
                           (tr(u'Уже есть, без изменений', u'Existing, unchanged'), result.existing)):
        for route, crossing, inst in entries:
            members, box, position = result.by_box.get(inst.UniqueId, ([route], None, u'—'))
            size = (u'{:.1f} × {:.1f}'.format(*[float(boxes.mm(v)) for v in boxes.core.opening_sides(box)])
                    if box else u'—')
            rows.append([u', '.join(out.linkify(r.Id) for r in members), size, crossing.host_label(),
                         out.linkify(inst.Id), position, state])
    if rows:
        out.print_table(rows, columns=[tr(u'Источники',u'Sources'), tr(u'Проём, мм',u'Opening, mm'),
                                      tr(u'Конструкция',u'Host'), tr(u'Бокс',u'Box'),
                                      tr(u'Позиция',u'Position'), tr(u'Результат',u'Result')])


def report_coordination(out, result):
    if not result.touched and not getattr(result,'failed',None):
        return u''
    if result.plans:
        out.print_table([[out.linkify(plan.Id), plan.Name] for plan in result.plans],
                        columns=[tr(u'Вид',u'View'),tr(u'Координационный план',u'Coordination plan')])
    if getattr(result,'task_plans',None):
        out.print_table([[out.linkify(p.Id),p.Name] for p in result.task_plans],
                        columns=[tr(u'Вид',u'View'),tr(u'План заданий',u'Task plan')])
    if result.conflicts:
        out.print_table([[out.linkify(inst.Id), link.Name if link else tr(u'модель'),
                          u', '.join(unicode(boxes._id_int(e.Id)) for e in elements)]
                         for inst, link, elements in result.conflicts],
                        columns=[tr(u'Бокс',u'Box'),tr(u'Модель',u'Model'),
                                 tr(u'ID соседних конструкций',u'Neighboring host IDs')])
    if result.guidance:
        out.print_table([[out.linkify(eid),position,note.replace(u'\r',u' · ')]
                         for eid,position,note in result.guidance],
                        columns=[tr(u'Бокс',u'Box'),tr(u'Позиция',u'Position'),
                                 tr(u'Причина и рекомендация',u'Reason and guidance')])
    report_errors(result.warnings)
    text = tr(u'Планов — {}. Боксов с пересечениями — {}. Предупреждений — {}.',
              u'Plans — {}. Boxes with conflicts — {}. Warnings — {}.').format(
                  len(result.plans), len(set(i.UniqueId for i,link,els in result.conflicts)), len(result.warnings))
    if result.guidance:
        text += tr(u' Боксов с рекомендациями — {}.',u' Boxes with guidance — {}.').format(len(result.guidance))
    if result.opening_conflicts:
        text += tr(u' Не в створе проёма — {}.', u' Not aligned above openings — {}.').format(
            result.opening_conflicts)
    if result.text_labels:
        text += tr(u' Подписей с текстовой выноской — {}.', u' Text labels with leaders — {}.').format(result.text_labels)
    if getattr(result,'shifted',None):
        text += tr(u' Смещено — {}. Проверьте трассы.',u' Moved — {}. Check routes.').format(len(result.shifted))
    if hasattr(result,'pages'):
        try:
            from lowlife import box_report
            pages,warnings=box_report.pages_for(result)
            path=box_report.show(revit.doc.Title,pages,warnings)
            out.print_md(u'HTML · '+path)
        except Exception as exc:
            text += tr(u' Не удалось открыть HTML — {}',u' Could not open HTML — {}').format(exc)
    out.print_md(text)
    return text


def preview_issue(doc,drafts,settings):
    _,changes=core.issue(store.registry(doc),drafts,settings['opening_project'],
                         settings['opening_discipline'],doc.Application.Username,api.now(),
                         settings.get('opening_recipient','KR'),
                         initial_only=settings.get('opening_recipient','KR')=='KR' and not settings.get('_issue_revision'))
    return changes


def choose_stage(stages, title):
    """Each box or whole DWG plan contributes a set of applicable stages."""
    counts = dict(below=0, above=0, all=len(stages))
    for group in stages:
        for key in ('below', 'above'):
            if key in group:
                counts[key] += 1
    options = OrderedDict()
    for key, label in [('below', tr(u'Выдать ниже 0 · включая плиты 1-го этажа', u'Issue below 0 · include first-floor slabs')),
                       ('above', tr(u'Выдать выше 0 · остальные плиты и стены от 0,000', u'Issue above 0 · other slabs and walls at or above zero')),
                       ('all', tr(u'Оба этапа', u'Both stages'))]:
        options[u'{}  ({})'.format(label, counts[key])] = key
    unknown = sum(1 for group in stages if None in group or not group)
    if unknown:
        title += tr(u' · Без этапа — {}', u' · Unclassified — {}').format(unknown)
    choice = choose(options, title)
    if choice in ('below', 'above') and not counts[choice]:
        forms.alert(tr(u'В выбранном этапе нет заданий.',u'No tasks in the selected stage.'))
        return None
    return choice


def publish(settings, elements=None):
    from lowlife import opening_tasks_parts as parts
    parts.require_choice(settings['opening_project'],settings.get('opening_object_part',''))
    doc = revit.doc
    target=settings.get('opening_recipient','KR')
    elements = selected_elements() if elements is None else elements
    if target=='KR':
        from lowlife import opening_levels_core as levels, level_views_settings
        template = level_views_settings.level_template()
        from lowlife.link_datums import _base_z
        zero = boxes.mm(_base_z(doc))
        fresh, stages = [], []
        issued = store.registry(doc)['tasks']
        for inst in elements:
            data = api.metadata(inst)
            if not data or data.get('recipient','KR') != target:
                raise ValueError(tr(u'Выберите только боксы заданий ВИС–КР.', u'Select only VIS–KR drafts.'))
            if data['task_id'] in issued:
                continue
            geometry = api.host_geometry(inst,data,None)
            stages.append({levels.issue_stage(dict(data,geometry=geometry),template,zero)})
            fresh.append(inst)
        if len(fresh) != len(elements):
            forms.alert(tr(u'Ранее выданных заданий пропущено — {}. Для изменений используйте «Выдать ревизию задания».',
                           u'Skipped {} previously issued tasks. Use Issue task revision for changes.').format(len(elements)-len(fresh)))
        if not fresh:
            return
        stage = choose_stage(stages, tr(u'Этап выдачи ВИС–КР · черновиков', u'VIS–KR issue stage · drafts'))
        if not stage:
            return
        elements = [inst for inst,group in zip(fresh,stages) if stage=='all' or stage in group]
    drafts = api.prepare_drafts(doc,elements,settings)
    registry = store.registry(doc)
    with revit.Transaction(tr(u'Проверить статус выдачи',u'Check issue status')):
        for inst,draft in zip(elements,drafts):
            record = registry['tasks'].get(draft['task_id'])
            api.visible_issue(inst,settings,record,bool(record and record['status']=='issued' and (core.source_ids(record)!=core.source_ids(draft) or not core.geometry_equal(record['geometry'],draft['geometry']) or
                record.get('level')!=draft.get('level') or record.get('object_part','')!=draft.get('object_part',''))))
        from lowlife.opening_tasks_views import sync_selection_filters
        sync_selection_filters(doc,settings,registry)
    changes = preview_issue(doc,drafts,settings)
    if not changes:
        forms.alert(tr(u'Изменений относительно последней выдачи нет.',u'No changes since the last issue.'))
        return
    out = script.get_output()
    old_tasks = store.registry(doc)['tasks']
    out.print_table([[r['task_id'],r['revision'],u', '.join(state_label(k) for k in core.change_kinds(old_tasks.get(r['task_id']),r)),
                      unicode(r['geometry']['center_mm']),u' × '.join(u'{:.0f}'.format(float(v)) for v in r['geometry']['size_mm'])]
                     for r in changes],columns=[tr(u'Задание',u'Task'),tr(u'Ревизия',u'Revision'),tr(u'Изменения',u'Changes'),
                             tr(u'Центр в модели получателя, мм',u'Center in recipient model, mm'),tr(u'Размеры, мм',u'Sizes, mm')])
    if forms.alert(tr(u'Выдать задания получателю {}: {}? Сохраните модель и обновите связь у получателя.',
                      u'Issue tasks to {}: {}? Save the model and reload its link at the recipient.').format(target,len(changes)),yes=True,no=True):
        with revit.Transaction(tr(u'Выдать задания: {}',u'Issue tasks: {}').format(target)):
            api.publish(doc,elements,settings)


def withdraw(settings, task_ids=None):
    registry = store.registry(revit.doc)
    options = {}
    for tid,record in registry['tasks'].items():
        if record['status']=='issued' and record['project']==settings['opening_project']:
            missing = revit.doc.GetElement(record['owner_uid']) is None
            label = u'{} | r{} | {}'.format(tid,record['revision'],
                    tr(u'бокс удалён',u'box deleted') if missing else tr(u'выдано',u'issued'))
            options[label] = tid
    selected = task_ids if task_ids is not None else choose(options,tr(u'Отозвать выданные задания',u'Withdraw issued tasks'),True)
    if selected and forms.alert(tr(u'Зафиксировать отзыв выбранных заданий: {}?',u'Record withdrawal of {} selected tasks?').format(len(selected)),yes=True,no=True):
        with revit.Transaction(tr(u'Отзыв заданий',u'Withdraw tasks')):
            api.retract(revit.doc,selected,settings)


def receipt_state(record, registry, doc, recipient='KR'):
    receipt = core.receipts(registry,recipient).get(core.task_key(record))
    if record['status']=='withdrawn':
        from lowlife.opening_tasks_feedback import evaluate
        return evaluate(record,receipt)
    opening=doc.GetElement(receipt['opening_uid']) if receipt and receipt.get('opening_uid') else None
    exists=opening is not None
    if exists and not api.opening_matches(opening,receipt):
        return 'opening_modified'
    return core.incoming_state(record,receipt,exists)


def review_selection(doc, role, settings, action, rows):
    from lowlife.opening_tasks_review import record_review
    records=[row['record'] for row in rows]
    if not records or not all(records):
        raise ValueError(tr(u'Выберите выданные задания в таблице.',u'Select issued tasks in the table.'))
    project=settings['opening_project']
    if role!='VIS':
        records=current_records(doc,project,role,rows)
    if action=='comment':
        text=select_list.show_dropdown(None,title=tr(u'Комментарий',u'Comment'),
            prompt=tr(u'Заданий выбрано — {}. Решение останется прежним.',u'{} tasks selected. The decision will stay unchanged.').format(len(rows)))
        if not text:
            return
    else:
        text=''
        if not forms.alert(tr(u'Согласовать задания без создания проёмов? Выбрано — {}.',
                              u'Agree to {} tasks without creating openings?').format(len(rows)),yes=True,no=True):
            return
    with revit.Transaction(tr(u'Рассмотрение заданий',u'Task review')):
        registry=store.registry(doc)
        record_review(registry,records,project,role,store.model_id(doc),action,text,
                      doc.Application.Username,api.now(),api.windows_user())
        store.save_registry(doc,registry)


def current_records(doc,project,role,rows):
    fresh={core.task_key(r):r for r,link in api.incoming(doc,project,role)}
    receipts=core.receipts(store.registry(doc),role)
    selected=[]
    for row in rows:
        key=core.task_key(row['record'])
        record=fresh.get(key)
        if record!=row['record']:
            raise ValueError(tr(u'Выпуск изменился. Обновите список и проверьте выбор.',u'Release changed. Refresh and review the selection.'))
        if receipts.get(key,{}).get('revisions',{}).get(key,0)>record['revision']:
            raise ValueError(tr(u'Связь ВИС старее сохранённого решения. Загрузите актуальную модель ВИС.',
                                u'The VIS link predates the saved decision. Reload the current VIS model.'))
        selected.append(record)
    return selected


def kr(settings, action=None, selected=None):
    doc = revit.doc
    out = script.get_output()
    if selected is None:
        registry = store.registry(doc)
        for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
            if link.GetLinkDocument() is None:
                script.get_output().print_md(tr(u'Связь не загружена: {}. Её задания не проверены.',
                                               u'Link is unloaded: {}. Its tasks were not checked.').format(link.Name))
        incoming = api.incoming(doc,settings['opening_project'],settings.get('opening_recipient','KR'))
        if not incoming:
            forms.alert(tr(u'Нет выданных заданий для модели получателя {}. Проверьте связи и код проекта.',
                           u'No issued tasks for recipient model {}. Check links and project code.').format(settings.get('opening_recipient','KR')))
            return
        options = {}
        for record,link in incoming:
            g = record['geometry']
            receipt = core.receipts(registry,settings.get('opening_recipient','KR')).get(core.task_key(record))
            state = state_label(receipt_state(record,registry,doc,settings.get('opening_recipient','KR')))
            label = u'{} | {} | {} | r{} | {} | {} | {}'.format(link.Name,record['discipline'],record['task_id'],record['revision'],state,
                        u' × '.join(u'{:.0f}'.format(float(v)) for v in g['size_mm']),record['issued_at'])
            options[label] = record
            inst = link.GetLinkDocument().GetElement(record['owner_uid'])
            out.print_md(u'- {} | {} | {} | {}'.format(record['task_id'],state,
                           out.linkify(link.Id),out.linkify(inst.Id) if inst and link.GetLinkDocument()==doc else record['owner_uid']))
        selected = choose(options,tr(u'Входящие задания {}: выберите задания',u'Incoming {} tasks: select tasks').format(settings.get('opening_recipient','KR')),True)
    if not selected:
        return
    actions = {tr(u'Принять отдельно',u'Accept separately'):'accept',
               tr(u'Объединить и принять',u'Merge and accept'):'merge',
               tr(u'Замечание / отклонить',u'Comment / reject'):'reject',
               tr(u'Удалить отверстия отозванных заданий',u'Remove openings of withdrawn tasks'):'remove',
               tr(u'Показать конструкцию',u'Show host'):'show'}
    if action is None:
        action = choose(actions,tr(u'Действие получателя {}',u'Recipient action: {}').format(settings.get('opening_recipient','KR')))
    if action == 'show':
        host = doc.GetElement(selected[0]['geometry']['host_uid'])
        if host:
            from System.Collections.Generic import List
            from Autodesk.Revit.DB import ElementId
            revit.uidoc.Selection.SetElementIds(List[ElementId]([host.Id]))
            revit.uidoc.ShowElements(host.Id)
        return
    if action in ('reject','reject_group'):
        comment = select_list.show_dropdown(None, prompt=tr(u'Причина / замечание',u'Reason / comment'))
        if comment:
            with revit.Transaction(tr(u'Решение получателя {}',u'Recipient decision: {}').format(settings.get('opening_recipient','KR'))):
                api.reject(doc,selected,settings,comment,grouped=True)
        return
    if action == 'remove':
        if forms.alert(tr(u'Подтвердить отзыв выбранных заданий и удалить их проёмы, если они созданы?',
                          u'Acknowledge selected withdrawals and delete their openings if present?'),yes=True,no=True):
            with revit.Transaction(tr(u'Отработать отзыв',u'Process withdrawal')):
                api.remove_withdrawn(doc,selected,settings)
        return
    if action not in ('accept','merge'):
        return
    if action=='merge':
        core.common_part(selected)
        from lowlife.opening_tasks_merge_preview import show
        if not show(selected):
            return
        g = core.merge_geometry([r['geometry'] for r in selected])
        question = tr(u'Объединить в одно отверстие размером {} мм?',u'Merge into one opening sized {} mm?').format(
                       u' × '.join(u'{:.0f}'.format(float(v)) for v in g['size_mm']))
    else:
        question = tr(u'Создать/обновить отдельные отверстия: {}?',u'Create/update {} separate openings?').format(len(selected))
    question += u'\n' + tr(u'Сдвиг без изменения габарита обновляется с сохранением элемента. Замена с марками/размерами будет остановлена. Продолжить?',
                            u'Translation without size changes preserves the element. Replacement affecting tags/dimensions is blocked. Continue?')
    if not forms.alert(question,yes=True,no=True):
        return
    groups = [selected] if action=='merge' else [[r] for r in selected]
    with revit.Transaction(tr(u'Принять задания {}',u'Accept {} tasks').format(settings.get('opening_recipient','KR'))):
        for group in groups:
            opening = api.accept(doc,group,settings)
            out.print_md(tr(u'Создано отверстие: {}',u'Created opening: {}').format(out.linkify(opening.Id)))


def confirm(settings, task_ids=None):
    results = api.structural_results(revit.doc,settings['opening_project'],settings.get('opening_recipient','KR'))
    options = {u'{} | r{} | {}'.format(task['task_id'],task['revision'],receipt['opening_id']):
               (task,receipt,link) for task,receipt,link in results}
    if not options:
        forms.alert(tr(u'Нет актуальных принятых отверстий получателя {}. Обновите связи.',
                       u'No current accepted openings from recipient {}. Reload links.').format(settings.get('opening_recipient','KR')))
        return
    selected = ([value for value in options.values() if value[0]['task_id'] in task_ids]
                if task_ids is not None else choose(options,tr(u'Подтвердить результат {}',u'Confirm {} results').format(settings.get('opening_recipient','KR')),True))
    if task_ids is not None and len(selected)!=len(set(task_ids)):
        raise ValueError(tr(u'Выберите только принятые задания получателя {} с актуальными проёмами.',
                            u'Select only accepted {} tasks with current openings.').format(settings.get('opening_recipient','KR')))
    if selected and forms.alert(tr(u'Подтвердить отверстия получателя {}: {}?',u'Confirm openings from recipient {}: {}?').format(settings.get('opening_recipient','KR'),len(selected)),yes=True,no=True):
        with revit.Transaction(tr(u'Подтверждение ВИС',u'VIS confirmation')):
            api.confirm_results(revit.doc,selected,settings)


def run(role, config_mode=False, action=None):
    try:
        settings_form = cfg.make(role,revit.doc if role=='VIS' else None)
        if config_mode:
            settings_form.get_settings_interactive()
            return
        settings = cfg.for_document(settings_form.get_settings_silent(),revit.doc)
        if role=='VIS' and action!='place':
            from lowlife.engineering_revit import profile_settings
            settings=profile_settings(revit.doc,'OpeningVIS',settings)
        from lowlife import opening_tasks_parts as parts
        settings['opening_object_part']=parts.selection(settings['opening_project'],role,store.model_id(revit.doc))
        if role=='VIS' and action=='place':
            choices = parts.catalog(settings['opening_project'])
            if choices:
                part = choose({name:name for name in choices},tr(u'Корпус для боксов ВИС–КР',u'Building for VIS–KR drafts'))
                if not part:
                    return
                settings['opening_object_part'] = part
                parts.select(settings['opening_project'],role,store.model_id(revit.doc),part)
            return place_drafts(settings_form,settings)
        required = ['opening_project']
        if role=='VIS':
            required += ['opening_discipline','opening_json_param']
        settings_form.require(settings,required)
        if role in ('KR','AR'):
            settings['opening_recipient']=role
            kr(settings, action)
            return
        if action=='issue':
            settings_form.require(settings,['opening_status_param'])
            publish(settings)

        elif action=='withdraw':
            withdraw(settings)
        elif action=='confirm':
            confirm(settings)
    except OperationCanceledException:
        return
    except Exception:
        forms.alert(tr(u'Операция не завершена. Текущая транзакция отменена.\n\n{}',
                       u'Operation did not complete. The current transaction was rolled back.\n\n{}').format(traceback.format_exc()))


def delete_boxes_from_list(uidoc, rows=None):
    doc=uidoc.Document
    candidates=([doc.GetElement(row['uid']) for row in rows] if rows else
                list(FilteredElementCollector(doc).OfClass(api.FamilyInstance)))
    options={}
    for inst in candidates:
        data=api.metadata(inst) if inst is not None else None
        if rows and (not data or data.get('owner_uid')!=inst.UniqueId):
            raise ValueError(tr(u'Выберите собственные боксы текущей модели.',u'Select original boxes in the current model.'))
        if data and data.get('owner_uid')==inst.UniqueId:
            options[u'ID {} | {}'.format(boxes._id_int(inst.Id),data['task_id'])]=inst
    if not options:
        forms.alert(tr(u'Нет собственных боксов для удаления.',u'No original task boxes to delete.'))
        return
    selected=(list(options.values()) if rows else
              choose(options,tr(u'Удалить боксы — выберите из списка',u'Delete boxes — select from the list'),True))
    if not selected:
        return
    details=u', '.join(unicode(boxes._id_int(inst.Id)) for inst in selected)
    if not forms.alert(tr(u'Удалить боксы из модели: {}?\nID: {}\n\nИстория выданных заданий сохранится. Удаление не заменяет отзыв задания. Связанные с боксами марки могут быть удалены Revit.',
                          u'Delete {} boxes from the model?\nIDs: {}\n\nIssued task history remains. Deletion does not withdraw tasks. Revit may delete dependent tags.').format(len(selected),details),yes=True,no=True):
        return
    with revit.Transaction(tr(u'Удалить боксы заданий',u'Delete task boxes')):
        api.delete_boxes(doc,selected)


def change_building_from_table(uidoc, rows, settings, value=None):
    from lowlife import opening_tasks_parts as parts
    if not rows:
        raise ValueError(tr(u'Выберите строки боксов в таблице.',u'Select box rows in the table.'))
    values=parts.catalog(settings['opening_project'])
    if not values:
        raise ValueError(tr(u'Обновите номера корпусов из Google-справочника.',u'Refresh building numbers from the Google catalog.'))
    if value is None:
        value=choose({item:item for item in values},tr(u'Номер корпуса для выбранных боксов',u'Building number for selected boxes'))
    if value is None:
        return
    parts.require_choice(settings['opening_project'],value)
    elements=[uidoc.Document.GetElement(row['uid']) for row in rows]
    if any(el is None for el in elements):
        raise ValueError(tr(u'Один из боксов удалён. Обновите таблицу.',u'A box was deleted. Refresh the table.'))
    with revit.Transaction(tr(u'Изменить номер корпуса боксов',u'Change box building number')):
        api.change_building(uidoc.Document,elements,value,settings)
    parts.select(settings['opening_project'],'VIS',store.model_id(uidoc.Document),value)


def manual_action(settings):
    from lowlife.opening_tasks_manifest import actions
    options = OrderedDict([(tr(u'Расставить боксы',u'Place boxes'),'place')])
    for key,label in actions('VIS'):
        if key in ('box_kr','box_move','box_revision','box_fix'):
            options[tr(label)] = key
    action = choose(options,tr(u'Боксы и планы',u'Boxes and plans'))
    if action and action!='place':
        after_placement(settings,action)
    return action=='place'


def managed_boxes(doc, settings):
    """Original positioned boxes and floors for manual or recipient-specific actions."""
    from pyrevit import DB
    manual = settings.get('_coordination',False)
    eligible = {}
    floors = {}
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        data = store.read(inst)
        if not data or data.get('owner_uid')!=inst.UniqueId:
            continue
        if data.get('role')!=('coordination' if manual else 'draft'):
            continue
        if not manual and data.get('recipient','KR')!=settings['opening_recipient']:
            continue
        uid = (data.get('level') or {}).get('box_level_uid')
        if not uid or not data.get('coord_position'):
            continue
        level = doc.GetElement(uid)
        if level is None:
            continue
        eligible[inst.UniqueId]=(inst,uid,data)
        floors[level.Name]=uid
    return eligible,floors


def after_placement(settings, action, rows=None):
    """Separate operations, restricted to original managed boxes and their floors."""
    from pyrevit import DB
    from lowlife import coordination_plans, box_revisions
    doc = revit.doc
    manual = settings.get('_coordination',False)
    if action in ('box_revision','box_fix'):
        box_revisions.run(doc,settings,action)
        return
    selected = set(row['uid'] for row in (rows or []) if row.get('uid'))
    if not selected:
        selected = set(doc.GetElement(eid).UniqueId for eid in revit.uidoc.Selection.GetElementIds())
    eligible,floors = managed_boxes(doc,settings)
    if not eligible or (selected and not selected.intersection(eligible)):
        raise ValueError(tr(u'Выберите исходные боксы этой команды или снимите выделение для выбора этажей.',
                            u'Select original boxes of this command or clear selection to choose levels.'))
    if selected:
        chosen=selected.intersection(eligible)
        levels=set(eligible[k][1] for k in chosen)
    else:
        levels=set(choose(floors,tr(u'Этажи для обработки',u'Levels to process'),True,sort_key=lambda x:x))
        if not levels:
            return
        chosen=set(k for k in eligible if eligible[k][1] in levels)
    moving=action=='box_move'
    if moving and not manual:
        part=settings.get('opening_object_part','')
        chosen=set(k for k in chosen if eligible[k][2].get('object_part','') in ('',part))
        levels=set(eligible[k][1] for k in chosen)
        if not chosen:
            raise ValueError(tr(u'Нет боксов выбранного корпуса.',u'No boxes for this building.'))
    if moving and not forms.alert(tr(
            u'Проверить для переноса боксов — {}. Переместятся только боксы с пересечением стены или плиты. Коммуникации останутся на месте и могут выйти за габарит бокса. Продолжить?',
            u'Check {} boxes for moves? Only clashes with walls or slabs trigger moves. Routes stay in place and may fall outside the moved boxes. Continue?').format(len(chosen)),yes=True,no=True):
        return
    opts=DB.Options()
    opts.DetailLevel=DB.ViewDetailLevel.Fine
    if manual and not settings.get('coord_discipline'):
        settings=dict(settings,opening_discipline=cfg.make('VIS',doc).get_settings_silent().get('opening_discipline',''))
    with revit.Transaction(tr(u'Перенос боксов',u'Move boxes') if moving else tr(u'Проверка правил КР',u'Check KR rules')):
        placer=boxes.BoxPlacer(doc,eligible[next(iter(chosen))][0].Symbol,settings)
        placer.result.touched.update(levels)
        sources=boxes.sources(doc,settings) if manual else []
        coordination_plans.refresh(doc,placer,sources,opts,'move' if moving else 'kr',chosen)
        if moving and not manual:
            from lowlife.opening_tasks_views import sync_selection_filters
            sync_selection_filters(doc,settings)
    forms.alert(report_coordination(script.get_output(),placer.result))
