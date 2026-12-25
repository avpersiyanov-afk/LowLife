# -*- coding: utf-8 -*-
"""Install selected LL packages and resolve defaults only in the prepared project."""
import os
from System import Guid
from Autodesk.Revit import DB
from Autodesk.Revit.DB.ExtensibleStorage import Schema
from lowlife import fop_catalog as fc, json_entity, starter_catalog as catalog
from lowlife.element_ids import id_value
from lowlife.i18n import tr

SCHEMA_ID = Guid('0819fee6-05ae-43f3-9140-6c97979174ab')
ROOT = os.path.join(os.path.dirname(__file__), 'assets', 'starter')
SYSTEM_BY_FILE = {v:k for k,v in fc.SYSTEM_FILES.items()}
SYSTEM_BY_FILE.update({'LowLifeCameraFov_settings.json': 'CAMERA',
                       'LowLifeLoadNameMask_settings.json': 'LOAD_MASK',
                       'LowLifePanelNameMask_settings.json': 'PANEL_MASK',
                       'LowLifeLOICheck_settings.json': 'LOI_CHECK',
                       'LowLifeFireBoxes_settings.json': 'ENCLOSURES',
                       'LowLifeTrayBoxes_settings.json': 'BOXES',
                       'LowLifeRouteQuantities_settings.json': 'QUANTITIES',
                       'LowLifeRoomLots_settings.json': 'LOTS',
                       'LowLifeGeneric_settings.json': 'GENERIC',
                       'LowLifeSkudDoorPlacement_settings.json': 'DOOR'})


def profile(doc):
    definition = Schema.Lookup(SCHEMA_ID)
    if definition is not None and doc and not doc.IsFamilyDocument:
        return json_entity.read(doc.ProjectInformation, definition) or {}
    return {}


def project_defaults(doc, filename):
    system = SYSTEM_BY_FILE.get(filename)
    if not system:
        return {}
    saved = profile(doc)
    if system == 'CAMERA' and 'SOT' in saved.get('systems', {}):
        return dict(catalog.CAMERA)
    if system == 'DOOR' and 'SKUD' in saved.get('systems', {}):
        return catalog.door_layout()
    ids = {}
    def resolve(uid):
        el = doc.GetElement(uid) if uid else None
        return str(id_value(el.Id)) if el else None

    if system == 'ENCLOSURES' and saved.get('enclosure'):
        return dict(box_type_uid=saved['enclosure'], tray_type_uid=saved['inner_tray'],
                    inside_flag_param=catalog.INSIDE_FLAG)
    if system == 'BOXES' and saved.get('box_filter'):
        return dict(box_host_filter_param=catalog.BOX_FILTER,
                    box_position_param=DB.LabelUtils.GetLabelFor(DB.BuiltInParameter.ALL_MODEL_MARK))
    if system == 'QUANTITIES' and saved.get('complete'):
        base = catalog.defaults('SCS', {}, saved['systems']['SCS'])
        return dict(route_method_reserve_param=base['route_method_param'])
    if system == 'LOTS' and saved.get('complete'):
        return {'lot_param_name': catalog.defaults('SS1', {}, saved['systems']['SS1'])['lot_param_name']}
    if system == 'LOI_CHECK' and saved.get('complete'):
        base = catalog.defaults('SCS', {}, saved['systems']['SCS'])
        fields = [base[k] for k in ('designation_param', 'device_address_param', 'room_param_name')]
        categories = [DB.Category.GetCategory(doc, getattr(DB.BuiltInCategory, k)).Name
                      for k in (fc.DATA, fc.COMM, fc.SECURITY, fc.EQUIPMENT, fc.FIRE_DEVICES)]
        return dict(category_names=categories, labels_text=u'\n'.join(fields),
                    param_map={field:field for field in fields})
    if system in ('LOAD_MASK','PANEL_MASK') and saved.get('complete'):
        base = catalog.defaults('SCS', {}, saved['systems']['SCS'])
        prefix = 'load_name_' if system == 'LOAD_MASK' else 'panel_name_'
        return {prefix+'first_param': base['designation_param'],
                prefix+'second_param': base['device_address_param']}
    if system == 'GENERIC' and saved.get('complete'):
        wire = resolve(saved.get('cables', {}).get('SCS'))
        return {'conductor_type_id': wire} if wire else {}
    if system not in saved.get('systems', {}):
        return {}
    if system not in catalog.SOURCES:
        result = catalog.defaults(system, ids, saved['systems'][system])
        if system == 'FLOOR':
            from lowlife.geometry import get_document_levels
            result['level_values'] = {level.Name:level.Name for level in get_document_levels(doc)}
        elif system == 'SOUE_FLOOR':
            from lowlife.soue_floor_core import MOUNT_CEILING
            speaker = catalog.BY_CODE['speaker']
            result.update(catalog.SPEAKER)
            result.update(apartment_family=catalog.asset_name(speaker),
                          apartment_type=catalog.type_name(speaker), apartment_mount=MOUNT_CEILING)
        elif system == 'COMPANION':
            result.update(catalog.companion_pairs({k: resolve(saved['symbols'].get(k))
                          for k in ('actuator','damper','manual','address','control','relay')}))
        return result
    for item, detail in catalog.assets([system]):
        key = ('s_' if detail else '') + item.code
        uid = saved['symbols'].get('SKUD_'+key if item.shape == 'node' and system == 'SKUD' else key)
        symbol = doc.GetElement(uid) if uid else None
        if isinstance(symbol, DB.FamilySymbol):
            ids[key] = str(id_value(symbol.Id))
    result = catalog.defaults(system, ids, saved['systems'][system])
    if saved.get('complete'):
        if system == 'SS1':
            # Use the number of the linked entrance room. A lot is a separate field.
            number = DB.LabelUtils.GetLabelFor(DB.BuiltInParameter.ROOM_NUMBER)
            result.update(address_mask=u'СС1-A', address_letters=u'A=' + number)
        if system == 'SKUD':
            group = resolve(saved.get('group'))
            if group:
                result['passage_point_group_ids'] = [group]
        tag = resolve(saved['tags'].get('OST_DetailComponentTags'))
        draft = resolve(saved.get('draft_template'))
        if tag:
            result['node_annotation_type_id'] = tag
        if draft:
            result['view_template_id'] = draft
        wire = resolve(saved['cables'].get(system))
        if wire:
            result['conductor_type_id'] = wire
            result['schematic_category_wire_type_ids'] = {
                name: wire for name in result.get('schematic_category_type_ids', {})}
            if system in fc.FIRE:
                from lowlife.fire_alarm_circuits import DEVICE_CATEGORIES
                result['category_wire_type_ids'] = {str(int(c)):wire for c in DEVICE_CATEGORIES}
    if system in ('SCS','SKUD') + fc.FIRE:
        from lowlife import route_lines_settings as routes
        key = routes.family_key(catalog.ROUTES[system])
        value = routes.get_settings_silent()[key]
        result['family_filter' if system in ('SCS','SKUD') else 'wire_line_family_filter'] = value
    return result


def parameter_file(doc):
    """Use an explicitly connected file first. Fall back only in LL projects."""
    from lowlife import fop_setup as fs
    app = doc.Application
    path, source = fs.connected_file(app)
    if path or not profile(doc).get('systems'):
        return path, source
    try:
        path = os.path.join(ROOT, 'LL.txt')
        return path, fs.open_file(app, path)
    finally:
        app.SharedParametersFilename = u''


def bind(doc, rows):
    from lowlife import fop_setup as fs
    app = doc.Application
    old = fs.connected_path(app)
    try:
        source = fs.open_file(app, os.path.join(ROOT, 'LL.txt'))
        if source is None:
            raise ValueError(tr(u'Не удалось открыть встроенный ФОП LL.', u'Cannot open the LL shared parameter file.'))
        report = fs.add_and_bind(doc, app, source, 'LL', rows, False)
        issues = report.errors + report.skipped + report.warnings
        if issues or len(report.successful_keys) != len(rows):
            raise ValueError(u'\n'.join(issues) or tr(u'Привязаны не все параметры.', u'Incomplete parameter bindings.'))
        return len(report.bound)
    finally:
        app.SharedParametersFilename = old


def configure(doc, selected, rows, added):
    from lowlife.family_catalog import find_family_by_name, read_stamp
    from lowlife.scs import safe_element_name
    from lowlife.params import set_string_param
    saved = profile(doc)
    links = saved.setdefault('symbols', {})
    systems = saved.setdefault('systems', {})
    for system in fc.settings_updates(rows):
        systems[system] = [row.key for row in rows if system in row.systems]
    designation = next((r.Name for r in rows if r.key == 'designation_param'), None)
    for item, detail in selected:
        name = catalog.asset_name(item,detail)
        family = find_family_by_name(doc,name)
        expected = catalog.DETAIL if detail else item.category
        if not family or id_value(family.FamilyCategory.Id) != int(getattr(DB.BuiltInCategory,expected)):
            raise ValueError(tr(u'Неверная категория семейства {}.', u'Unexpected family category for {}.').format(name))
        symbols = [doc.GetElement(i) for i in family.GetFamilySymbolIds()]
        by_name = {safe_element_name(s): s for s in symbols}
        symbol = by_name.get(catalog.type_name(item))
        key = ('s_' if detail else '') + item.code
        if not symbol or (name not in added and links.get(key) != symbol.UniqueId and
                          os.path.normcase((read_stamp(family) or {}).get('file') or '') !=
                          os.path.normcase(os.path.join(ROOT,name+u'.rfa'))):
            raise ValueError(tr(u'Конфликт имён в проекте. Проверьте семейство {}.',
                                u'Name conflict in project. Check family {}.').format(name))
        links[key] = symbol.UniqueId
        if item.shape == 'node':
            second = by_name.get(catalog.type_name(item, 'SKUD'))
            if not second:
                raise ValueError(tr(u'В семействе {} нет типа СКУД.', u'Missing access control type in {}.').format(name))
            links['SKUD_'+key] = second.UniqueId
        if designation and not detail and item.system:
            param = symbol.LookupParameter(designation)
            if param and not param.HasValue and not set_string_param(symbol,designation,item.code.upper()):
                raise ValueError(name)
    json_entity.write(doc.ProjectInformation, json_entity.schema(SCHEMA_ID, 'LowLifeStarterV1'), saved)


def ensure_plan(doc):
    from lowlife.geometry import get_document_levels
    from lowlife.level_views import _plan_types
    if any(v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate
           for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)):
        return
    levels = get_document_levels(doc)
    level = min(levels, key=lambda x: abs(x.ProjectElevation)) if levels else DB.Level.Create(doc, 0.)
    plan_type = _plan_types(doc)[DB.ViewFamily.FloorPlan]
    DB.ViewPlan.Create(doc, plan_type.Id, level.Id)


def create_project(app, folder=None):
    """Build a new metric RVT without a template or an active document."""
    from System import Environment, DateTime
    if not folder:
        folder = os.path.join(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), 'LowLife')
    if not os.path.isdir(folder):
        os.makedirs(folder)
    path = os.path.join(folder, 'LL_' + DateTime.Now.ToString('yyyyMMdd_HHmmss_fff') + '.rvt')
    doc = app.NewProjectDocument(DB.UnitSystem.Metric)
    try:
        prepare(doc)
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = False
        doc.SaveAs(path, options)
    finally:
        doc.Close(False)
    return path


def prepare(doc):
    """No prompts, placement, file dialogs, worksharing changes or user settings writes."""
    return install(doc, catalog.SOURCES, setup=True, complete=True)


def install(doc, groups, setup=True, complete=False):
    """One undo step including routes, all loads, bindings and model preferences."""
    from lowlife import family_catalog as loader, route_lines_settings as routes
    from lowlife.family_adapt_edit import load_route
    groups = set(groups)
    if not groups or groups.difference(catalog.SOURCES) or doc.IsFamilyDocument or doc.IsReadOnly:
        raise ValueError(tr(u'Выберите системы в доступном для записи проекте.',
                            u'Select systems in a writable project.'))
    selected = list(catalog.assets(groups))
    present = loader.project_family_names(doc)
    known = set(n.lower() for n in present)
    names = [catalog.asset_name(item,detail) for item,detail in selected]
    added = [name for name in names if name.lower() not in known]
    jobs = []
    for name in added:
        path = os.path.join(ROOT,name+u'.rfa')
        if not os.path.isfile(path):
            raise IOError(path)
        jobs.append((loader.CatalogEntry(path,ROOT),None))
    if complete:
        if not setup or groups != set(catalog.SOURCES):
            raise ValueError(tr(u'Для полной подготовки выберите все системы.', u'Full setup requires all systems.'))
        tag_root = os.path.join(os.path.dirname(ROOT), 'tags')
        registered = profile(doc).get('tags', {})
        for category, name in catalog.TAGS:
            if name.lower() in known:
                uid = registered.get(category)
                symbol = doc.GetElement(uid) if uid else None
                if not isinstance(symbol, DB.FamilySymbol) or symbol.FamilyName != name:
                    raise ValueError(tr(u'Конфликт имён в проекте. Проверьте семейство {}.',
                                        u'Name conflict in project. Check family {}.').format(name))
            else:
                path = os.path.join(tag_root, name+u'.rfa')
                if not os.path.isfile(path):
                    raise IOError(path)
                jobs.append((loader.CatalogEntry(path, tag_root), None))
    txg = DB.TransactionGroup(doc, tr(u'Базовая библиотека LL',u'LL starter library'))
    txg.Start()
    try:
        report = loader.apply_loads(doc,jobs,present)
        if report['failed']:
            raise ValueError(u'\n'.join(u'{} — {}'.format(n,error) for n,_,error in report['failed']))
        settings = routes.get_settings_silent()
        panels = sorted(set(catalog.ROUTES[g] for g in groups))
        count = sum(int(load_route(doc,panel,settings)[1]) for panel in panels)
        bound = 0
        if setup:
            rows = catalog.parameter_rows(groups, complete)
            bound = bind(doc,rows)
            tx = DB.Transaction(doc, tr(u'Настройки базовых семейств LL',u'LL starter family settings'))
            tx.Start()
            try:
                ensure_plan(doc)
                configure(doc,selected,rows,added)
                if complete:
                    from lowlife.starter_setup import provision
                    saved = profile(doc)
                    provision(doc, saved, rows)
                    saved['box_filter'] = True
                    json_entity.write(doc.ProjectInformation, Schema.Lookup(SCHEMA_ID), saved)
                if tx.Commit() != DB.TransactionStatus.Committed:
                    raise ValueError(tr(u'Revit отменил изменения.',u'Revit rolled back the changes.'))
            finally:
                if tx.GetStatus() == DB.TransactionStatus.Started:
                    tx.RollBack()
        if txg.Assimilate() != DB.TransactionStatus.Committed:
            raise ValueError(tr(u'Revit отменил изменения.',u'Revit rolled back the changes.'))
        total = len(names) + len(panels) + (len(catalog.TAGS) if complete else 0)
        return len(jobs), count, total-len(jobs)-count, bound
    finally:
        if txg.GetStatus() == DB.TransactionStatus.Started:
            txg.RollBack()
        txg.Dispose()


def run(doc, uidoc):
    from lowlife.select_list import SelectFromList
    from pyrevit import forms
    title = tr(u'Базовая библиотека LL',u'LL starter library')
    labels = [(key,tr(label)) for key,label in catalog.GROUPS if key in catalog.SOURCES]
    all_systems = tr(u'Все системы',u'All systems')
    selected = SelectFromList.show([all_systems]+[v for k,v in labels],multiselect=True,title=title)
    if not selected:
        return
    groups = [k for k,v in labels if v in selected or all_systems in selected]
    setup = tr(u'Подготовить проект с параметрами LL',u'Set up project with LL parameters')
    load = tr(u'Только загрузить семейства и трассы',u'Load families and routes only')
    choice = SelectFromList.show([setup,load],title=title)
    if not choice:
        return
    items = list(catalog.assets(groups))
    details = sum(int(s) for m,s in items)
    body = tr(u'{}\n\nМодели — {}\nУГО схем — {}\nСемейства трасс — {}\n\nОдноимённые семейства останутся в проекте.',
              u'{}\n\nModels — {}\nSchematic symbols — {}\nRoute families — {}\n\nExisting families will be kept.').format(
                  u', '.join(v for k,v in labels if k in groups),len(items)-details,details,
                  len(set(catalog.ROUTES[g] for g in groups)))
    if choice == setup:
        body += tr(u'\nЕсли нет плана этажа, LL создаст его на ближайшем к нулю уровне. Если уровней нет, добавит уровень на 0.',
                   u'\nIf no floor plan exists, LL will create one on the level closest to zero, adding a level at zero if needed.')
        body += tr(u'\nПараметры LL — {}. Подсказки типов и параметров сохранятся в проекте. Ваши настройки имеют приоритет.',
                   u'\nLL parameters — {}. Type and parameter defaults are stored in the project. Your settings take priority.').format(
                       len(catalog.parameter_rows(groups)))
    if not forms.alert(body,title=title,yes=True,no=True,ok=False):
        return
    result = install(doc,groups,choice==setup)
    message = tr(u'Добавлено моделей и УГО — {}\nДобавлено семейств трасс — {}\nУже в проекте — {}\nНовых или расширенных привязок — {}',
                   u'Models and symbols added — {}\nRoute families added — {}\nAlready present — {}\nNew or extended bindings — {}').format(*result)
    if choice != setup or uidoc.ActiveView.ViewType != DB.ViewType.FloorPlan:
        forms.alert(message,title=title)
        return
    message += tr(u'\n\nВыбрать оборудование для размещения на плане?',u'\n\nChoose equipment to place on the plan?')
    if forms.alert(message,title=title,yes=True,no=True,ok=False):
        from lowlife.route_lines import _activate_symbol
        names = {tr(catalog.GROUP_LABEL[m.group])+u' · '+m.title:m.code
                 for m,detail in items if not detail and m.system}
        selected = SelectFromList.show(sorted(names),title=title)
        if selected:
            symbol = doc.GetElement(profile(doc)['symbols'][names[selected]])
            try:
                _activate_symbol(doc, symbol)
                uidoc.PostRequestForElementTypePlacement(symbol)
            except Exception as exc:
                forms.alert(tr(u'Проект подготовлен. Не удалось начать размещение. {}',
                               u'Project prepared. Unable to start placement. {}').format(exc), title=title)
