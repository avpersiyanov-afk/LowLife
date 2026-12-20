# -*- coding: utf-8 -*-
"""Ribbon commands. Read document data on the UI thread, then pass plain data only."""
try:
    unicode
except NameError:
    unicode = str

from uuid import UUID
from lowlife import engineering_revit as adapter
from lowlife.cloud_io import Transport
from lowlife.settings_core import TextSettings, TextField, ChoiceField, JsonStore
from lowlife.i18n import tr


STATUS = JsonStore('LowLifeEngineeringStatus.json', share=False)


def configure(doc):
    token=adapter.profile_token(doc)
    if not token:
        from lowlife.dialogs import Forms
        forms = Forms()
        forms.alert(tr(u"Для привязки откройте сохранённый проект без отсоединения.",
                       u"Open a saved project without detaching to configure a connection."))
        return
    group = tr(u"Подключение", u"Connection")
    label = tr(u"Инженерная база", u"Engineering database")
    fields = [TextField('url', group, 'URL', default='http://127.0.0.1:8765'),
              TextField('project', group, tr(u"UUID проекта",u"Project UUID")),
              TextField('model', group, tr(u"UUID модели",u"Model UUID")),
              TextField('system', group, tr(u"Код системы",u"System code"),default=u'СКУД'),
              TextField('connection_code',group,tr(u"Код роли подключения СКУД",u"Access control connection role code")),
              ChoiceField('auto_sync',group,tr(u"При открытии",u"On open"),
                          [('off',tr(u"Вручную",u"Manual")),('on',tr(u"Обновлять",u"Update"))])]
    modes = [('legacy',tr(u"Локальные настройки",u"Local settings")),
             ('compare',tr(u"Сравнение",u"Compare")),
             ('fallback',tr(u"База с резервом",u"Database with fallback")),
             ('approved',tr(u"Утверждённые правила",u"Approved rules"))]
    from lowlife.engineering_core import PROFILE_FIELDS
    fields.append(TextField('profile_code',group,tr(u"Код профиля проекта",u"Project profile code")))
    for key in ['SCS','SKUD','SOT','SPS','documentation','tags','legends','checks','cables']+sorted(PROFILE_FIELDS):
        fields.append(ChoiceField(key,label,key,modes))
    dialog = TextSettings('LowLifeEngineering_settings.json',label,label,label,fields,height=700)
    dialog.store=adapter.profile_store(doc)
    values=dialog.get_settings_interactive()
    if values and doc and not doc.IsFamilyDocument:
        dialog.store.update(dict(document=unicode(doc.ProjectInformation.UniqueId),scope_token=token))
    return values


def background(cfg, payload=None):
    from pnotes.core import run_detached
    def work():
        try:
            if payload is None:
                data=adapter.Cache(cfg['url'],cfg['project']).sync()
                message=u'v{} · {} UTC'.format(data['number'],data['updated'])
            else:
                url=cfg['url'].rstrip('/')+'/api/v1/scan?project='+str(UUID(cfg['project']))+'&model='+str(UUID(cfg['model']))
                result=Transport().windows_json(url,payload)
                message=unicode(result)
        except Exception as exc:
            message=unicode(exc)
        STATUS.write(dict(message=message),notify=False)
        return 1,0
    run_detached('lowlife_engineering_'+cfg['project']+('sync' if payload is None else 'scan'),work)


def on_open(doc):
    cfg=adapter.connection(doc)
    if cfg.get('auto_sync')=='on' and adapter.matches_document(doc,cfg):
        background(cfg)


def check_action():
    from lowlife.select_list import CommandSwitchWindow
    audit=tr(u"Проверить модель",u"Check model")
    write=tr(u"Передать параметры выбранным узлам",u"Transfer to selected nodes")
    labels=tr(u"Сверить текст выбранных марок",u"Check selected tag labels")
    kit=tr(u"Проверить комплектность решения",u"Check solution completeness")
    cables=tr(u"Проверить подбор кабеля",u"Review cable selection")
    action_type=CommandSwitchWindow.show([audit,labels,kit,cables,write],message=tr(
        u"Проверка не изменяет модель. Передача требует подтверждения.",
        u"Checking is read-only. Transfer requires confirmation."))
    return {audit:'audit',labels:'labels',kit:'kit',cables:'cables',write:'write'}.get(action_type)


def select_label_field(doc,cfg,data,tool):
    from lowlife.select_list import SelectFromList
    from lowlife.param_autocomplete import collect_parameter_names
    names=adapter.Context(cfg,data,'compare',tool).bound_names() if data else {}
    if names:
        choices=sorted(set(names.values()))
        title=tr(u"Параметр экземпляра из выпуска",u"Instance parameter from release")
    else:
        choices=collect_parameter_names(doc,include_links=False)
        title=tr(u"Сверка без выпуска — параметр модели",u"Offline check — model parameter")
    return SelectFromList.show(choices,multiselect=False,title=title)


def run(doc, action, settings=False):
    from lowlife.dialogs import Forms
    from pyrevit import script
    forms = Forms()
    from lowlife.documentation_check_settings import project_settings
    cfg=adapter.connection(doc)
    if settings:
        configure(doc)
        return
    if action=='Engineering':
        import webbrowser
        url=cfg.get('url') or 'http://127.0.0.1:8765'
        if url.startswith('https://') or url=='http://127.0.0.1:8765':
            webbrowser.open(url)
        return
    bound=cfg.get('project') and adapter.matches_document(doc,cfg)
    if action=='CheckEngineering':
        action_type=check_action()
        if not action_type:
            return
        if action_type=='labels':
            data=adapter.Cache(cfg['url'],cfg['project']).read() if bound else None
            from Autodesk.Revit.DB import IndependentTag
            from lowlife.element_ids import id_value
            from pyrevit import revit
            selected=[x for x in revit.get_selection().elements if isinstance(x,IndependentTag)]
            tool=next((k for k,v in adapter.SYSTEMS.items() if v==cfg.get('system')),None)
            if not selected:
                forms.alert(tr(u"Выберите марки на виде.",
                               u"Select tags in the view."))
                return
            name=select_label_field(doc,cfg,data,tool)
            if not name:
                return
            states={'ok':tr(u"Совпадает",u"Match"),'target':tr(u"Нет единственной цели",u"No unique target"),
                    'parameter':tr(u"Параметр отсутствует или неоднозначен",u"Missing or ambiguous field"),
                    'contains':tr(u"Входит в текст — проверить состав",u"Included in label — review composition"),
                    'different':tr(u"Отличается или пусто",u"Different or empty")}
            rows=[]
            for tag in selected:
                try:
                    expected,actual,status=adapter.label_values(doc,tag,name)
                    rows.append([id_value(tag.Id),expected or u'',actual,states[status]])
                except Exception as exc:
                    rows.append([id_value(tag.Id),u'',u'',unicode(exc)])
            script.get_output().print_table(table_data=rows,columns=[
                'ID',name,tr(u"Текст марки",u"Label"),tr(u"Результат",u"Result")])
            return
    if not bound:
        configure(doc)
        return
    if action=='SyncEngineering':
        last=STATUS.read().get('message','—')
        background(cfg)
        forms.alert(tr(u"Обновление запущено. Предыдущий результат",u"Update started. Previous result")+u'\n'+last)
        return
    if action=='ScanEngineering':
        from lowlife.select_list import CommandSwitchWindow
        scan_label=tr(u"Сканирование модели",u"Scan model")
        export_label=tr(u"Экспорт настроек исходной модели",u"Export source model settings")
        selection=CommandSwitchWindow.show([scan_label,export_label],message=tr(
            u"Экспорт разрешает старые ID только для исходного документа.",
            u"Only export from the original document for legacy IDs."))
        if not selection:
            return
        if selection==export_label:
            if not cfg.get('model'):
                raise ValueError('UUID')
            payload=adapter.migration_preview(doc,cfg)
            print(dict((k,len(v)) for k,v in payload.items()))
            export_json(payload,'engineering-import.json')
            return
    data=adapter.Cache(cfg['url'],cfg['project']).read()
    if not data:
        forms.alert(tr(u"Сначала обновите базу",u"Sync the database first"))
        return
    if action=='CheckEngineering':
        if action_type=='cables':
            check_cables(doc,cfg,data)
            return
        if action_type=='kit':
            check_solution(doc,cfg,data)
            return
        if action_type=='write':
            transfer_selected(doc,cfg,data)
            return
    ctx=adapter.Context(cfg,data,'compare','scan')
    designation=project_settings(doc.Title).get_settings_silent().get('designation_param')
    report=adapter.scan(doc,designation,parameters=action=='ScanEngineering')
    pending, summary=[],[]
    for item in report['types']:
        ids=ctx.identify(item)
        if len(ids)!=1:
            pending.append(dict((k,item[k]) for k in ('unique_id','name','family','category','used')))
            continue
        result=ctx.decisions(ids[0],designation=item['designation'])
        summary.append([item['family'],item['name'],result['state'],u', '.join(
            u'{} · {} · {}'.format(x['code'],x['source'],x.get('priority')) for x in result['matches'])])
    out=script.get_output()
    print((data['number'],data['updated'],len(report['types']),len(report['schedules']),len(report['pairs'])))
    if action=='CheckEngineering':
        from pyrevit import revit
        from lowlife.params import get_string_param
        for element in revit.get_selection().elements:
            if not getattr(element,'Symbol',None):
                continue
            ids=ctx.identify(adapter.describe_type(element.Symbol))
            if len(ids)!=1:
                continue
            code=get_string_param(element.Symbol,designation) if designation else None
            decision=ctx.decisions(ids[0],designation=code)
            if decision['selected']:
                changes=ctx.preview_values(decision['selected']['id'],element)
                if changes:
                    out.print_table(table_data=changes,columns=['Target','Preview'])
    if summary:
        out.print_table(table_data=summary,columns=['Family','Type','State','Rule · Source · Priority'])
    if pending:
        columns=['family','name','category','unique_id','used']
        out.print_table(table_data=[[item[k] for k in columns] for item in pending],columns=columns)
        if action=='ScanEngineering' and cfg.get('model') and forms.alert(
                tr(u"Передать показанные неопознанные типы в виде черновиков?",u"Send the listed unknown types as drafts?"),
                yes=True,no=True):
            background(cfg,pending)

def export_json(payload,name):
    from lowlife.dialogs import Forms
    forms = Forms()
    from lowlife.cloud_io import dumps_ascii
    import os
    path=forms.save_file(file_ext='json',default_name=name)
    if path:
        body=dumps_ascii(payload,indent=2).encode('ascii')
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_BINARY),'wb') as stream:
            stream.write(body)

def transfer_selected(doc,cfg,data):
    """Explicit forward-only command. A failed operation cancels the entire selection."""
    from lowlife.dialogs import Forms
    from pyrevit import revit, script
    forms = Forms()
    from Autodesk.Revit.DB import Transaction,TransactionStatus
    from lowlife import scs_settings,skud_settings,sot_settings,fire_alarm_settings
    from lowlife.element_ids import id_value
    tool=next((k for k,v in adapter.SYSTEMS.items() if v==cfg.get('system')),None)
    if not tool or cfg.get(tool)!='approved' or not cfg.get('model') or (
            data['rows'].get(cfg['model'],{}).get('project')!=cfg['project']):
        forms.alert(tr(u"Нужны связанная модель и режим утверждённых правил выбранной системы.",
                       u"Bind the model and select approved rules for the current system."))
        return
    ctx=adapter.Context(cfg,data,'approved',tool)
    previous=fire_alarm_settings._current_system
    try:
        if tool=='SPS':
            fire_alarm_settings.set_system(tool)
        module=dict(SCS=scs_settings,SKUD=skud_settings,SOT=sot_settings,SPS=fire_alarm_settings)[tool]
        settings=adapter.parameter_settings(doc,tool,module.get_settings_silent())
    finally:
        fire_alarm_settings.set_system(previous)
    uid_name=settings.get('device_uid_param_name')
    designation=settings.get('designation_param')
    nodes=list(revit.get_selection().elements)
    title=tr(u"Передача параметров на схему",u"Transfer parameters to diagram")
    try:
        preview=adapter.transfer_batch(doc,ctx,nodes,uid_name,designation)
        if not preview:
            forms.alert(tr(u"Нет изменений. Выберите связанные узлы на чертёжном виде.",
                           u"No changes. Select linked nodes in a drafting view."))
            return
        lines=[[int(id_value(doc.GetElement(node).Id)),name,old,new]
               for source,node,code,changes in preview for name,old,new in changes]
        script.get_output().print_table(table_data=lines,columns=['ID','Parameter','Before','After'])
        if not forms.alert(tr(u"Записать {} значений в выбранные узлы схемы? Выпуск {}.",
                              u"Write {} values to selected diagram nodes? Release {}.").format(
                                  len(lines),ctx.version),yes=True,no=True,title=title):
            return
        transaction=Transaction(doc,title)
        try:
            transaction.Start()
            count=adapter.apply_batch(doc,ctx,nodes,uid_name,designation,preview)
            if transaction.Commit()!=TransactionStatus.Committed:
                raise RuntimeError('transaction not committed')
        finally:
            if transaction.GetStatus()==TransactionStatus.Started:
                transaction.RollBack()
            transaction.Dispose()
    except Exception as exc:
        forms.alert(tr(u"Передача отменена. {}",u"Transfer cancelled. {}").format(exc))
        return
    forms.alert(tr(u"Записано значений — {}",u"Values written — {}").format(count))



def check_solution(doc,cfg,data):
    from lowlife.dialogs import Forms
    from pyrevit import revit, script
    forms = Forms()
    from lowlife.select_list import SelectFromList
    ctx=adapter.Context(cfg,data,'compare','scan')
    selected=list(revit.get_selection().elements)
    if not selected:
        forms.alert(tr(u"Выберите приборы одного комплекта.",u"Select devices for one solution."))
        return
    options={}
    for version in ctx.catalog.by_kind['solution_versions']:
        template=ctx.rows[version['solution']]
        if (version['active'] and template['active'] and template['status']=='approved'
                and template['system']==ctx.facts['system']):
            label=u"{} · {} · v{} · {}".format(template['code'],template['name'],
                                               version['revision'],version['code'])
            options[label]=version['id']
    if not options:
        forms.alert(tr(u"В выпуске нет решений выбранной системы.",u"No solutions for this system in the release."))
        return
    choice=SelectFromList.show(sorted(options),multiselect=False,
                               title=tr(u"Редакция решения",u"Solution revision"))
    if not choice:
        return
    try:
        report=ctx.audit_selection(doc,options[choice],selected)
    except ValueError as exc:
        forms.alert(tr(u"Проверка комплекта не выполнена. {}",u"Solution check failed. {}").format(exc))
        return
    rows=[]
    for part in report['parts']:
        path=u' / '.join(ctx.rows[x]['code'] for x in part['editions'])
        rows.append([path,ctx.rows[part['component']]['name'],
                     tr(u"Доп.",u"Optional") if part['optional'] else part['quantity'],
                     len(part['instances']),part['missing'],u', '.join(part['instances'])])
    script.get_output().print_table(table_data=rows,title=choice,columns=[
        tr(u"Редакции",u"Revisions"),tr(u"Компонент",u"Component"),tr(u"Нужно",u"Required"),
        tr(u"Найдено",u"Found"),tr(u"Недостаёт",u"Missing"),'ID'])
    print(tr(u"Выпуск {}. Недостаёт единиц оборудования — {}.",
             u"Release {}. Missing units — {}.").format(ctx.version,report['missing']))
    if report['unresolved']:
        print(tr(u"Не распознаны однозначно — {}",u"Unresolved — {}").format(u', '.join(report['unresolved'])))
    if report['unused']:
        print(tr(u"Вне состава — {}",u"Outside the solution — {}").format(u', '.join(report['unused'])))



def check_cables(doc,cfg,data):
    """Report one candidate per physical connection without changing circuit parameters."""
    from lowlife.dialogs import Forms
    from pyrevit import revit, script
    forms = Forms()
    from lowlife.element_ids import id_value
    from lowlife.name_by_mask import device_circuits
    from lowlife.select_list import SelectFromList
    ctx=adapter.Context(cfg,data,'compare','scan')
    selected=[x for x in revit.get_selection().elements if getattr(x,'Symbol',None) and not x.ViewSpecific]
    if not selected:
        forms.alert(tr(u"Выберите приборы в модели.",u"Select devices in the model."))
        return
    roles={u"{} · {}".format(x['code'],x['name']):x['id']
           for x in ctx.catalog.by_kind['connection_roles'] if x['active']}
    if not roles or not ctx.facts['system']:
        forms.alert(tr(u"Проверьте код системы и назначения подключений в выпуске.",
                       u"Check the system code and connection roles in this release."))
        return
    label=SelectFromList.show(sorted(roles),multiselect=False,
                              title=tr(u"Назначение подключения",u"Connection role"))
    if not label:
        return
    index=adapter.CableIndex(doc,ctx,ctx.facts['system'])
    states={
        'port':tr(u"Нет единственного подключения",u"No unique port"),
        'type':tr(u"Не определён тип",u"Unresolved type"),
        'product':tr(u"Не определено изделие",u"Unresolved product"),
        'none':tr(u"Нет действующего правила",u"No applicable rule"),
        'conflict':tr(u"Конфликт правил",u"Conflicting rules"),
        'schedule':tr(u"Проверьте ключ спецификации",u"Check schedule key"),
        'exact':tr(u"Подобран",u"Matched"),
        'alternatives':tr(u"Правила совпадают",u"Matching rules"),
        'multi':tr(u"Несколько нагрузок",u"Multiple loads"),
        'empty':tr(u"Нет цепи нагрузки",u"No load circuit")}
    rows=[]
    for device in selected:
        for circuit in device_circuits(device) or [None]:
            info=index.evaluate(device,roles[label],circuit)
            rule=info['selected']
            status=info['state']
            if circuit is None:
                status='empty'
            elif circuit.Elements.Size!=1:
                status='multi'
            rows.append([id_value(device.Id),id_value(circuit.Id) if circuit else '-',
                         unicode(circuit.SystemType) if circuit else '-',
                         ctx.rows[rule['cable']]['name'] if rule else '-',
                         rule['code'] if rule else '-',
                         ctx.rows[rule['requirement']]['code'] if rule else '-',
                         states.get(status,status)])
    script.get_output().print_table(table_data=rows,title=u"{} · v{}".format(label,ctx.version),
        columns=[tr(u"Прибор",u"Device"),tr(u"Цепь",u"Circuit"),tr(u"Тип цепи",u"Circuit type"),
                 tr(u"Кандидат",u"Candidate"),tr(u"Правило",u"Rule"),
                 tr(u"Требование",u"Requirement"),tr(u"Результат",u"Result")])
