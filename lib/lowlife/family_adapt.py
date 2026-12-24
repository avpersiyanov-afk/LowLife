# -*- coding: utf-8 -*-
"""Check a loaded family and repair missing ports in an independent RFA."""
from Autodesk.Revit import DB
from lowlife.family_adapt_core import SYSTEMS, missing_ports
from lowlife.i18n import tr
from lowlife import family_adapt_edit as editor
from lowlife.element_ids import id_value

try:
    unicode
except NameError:
    unicode = str


def connectors(fd):
    return [c for c in DB.FilteredElementCollector(fd).OfClass(DB.ConnectorElement)
            if c.Domain == DB.Domain.DomainElectrical]


def classes(fd):
    return sorted(unicode(c.SystemClassification) for c in connectors(fd))


def faces(fd):
    # References on copied instance geometry cannot host new connectors.
    opts = DB.Options()
    opts.ComputeReferences = True
    candidates = []
    used = [c.Origin for c in DB.FilteredElementCollector(fd).OfClass(DB.ConnectorElement)]
    for form in DB.FilteredElementCollector(fd).OfClass(DB.GenericForm):
        if not form.IsSolid:
            continue
        for solid in form.get_Geometry(opts) or []:
            if not isinstance(solid, DB.Solid) or solid.Volume <= 0:
                continue
            for face in solid.Faces:
                if not isinstance(face, DB.PlanarFace) or not face.Reference:
                    continue
                bounds = face.GetBoundingBox()
                uv = DB.UV((bounds.Min.U + bounds.Max.U)/2., (bounds.Min.V + bounds.Max.V)/2.)
                center = face.Evaluate(uv)
                if face.IsInside(uv) and not any(center.IsAlmostEqualTo(p) for p in used):
                    candidates.append((face.Area, face.Reference, center))
                    used.append(center)
    return sorted(candidates, key=lambda x: -x[0])


def repair(fd, system, target):
    before = classes(fd)
    count = missing_ports(before, system, target)
    if not count:
        return
    hosts = faces(fd)
    if len(hosts) < count:
        raise ValueError(tr(u"Недостаточно свободных плоских граней. Добавьте соединители вручную.",
                            u"Too few free planar faces. Add the connectors manually."))
    with editor.edit(fd):
        for _, ref, center in hosts[:count]:
            DB.ConnectorElement.CreateElectricalConnector(
                fd, getattr(DB.Electrical.ElectricalSystemType, system), ref)
        fd.Regenerate()
        after = classes(fd)
        if len(after) != len(before) + count or missing_ports(after, system, target):
            raise ValueError(tr(u"Проверка соединителей не пройдена.", u"Connector verification failed."))

def nested_families(fd):
    from lowlife.scs import safe_element_name
    rows = {}
    for item in DB.FilteredElementCollector(fd).OfClass(DB.FamilyInstance):
        family = item.Symbol.Family
        flag = family.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
        if flag:
            rows[u"{} [{}]".format(safe_element_name(family), id_value(family.Id))] = (
                family, bool(flag.AsInteger()))
    return rows


def report(fd, family, symbol):
    from lowlife.generic_model_lines import _is_curve_based_symbol
    from lowlife.tray_boxes import placement_supported
    from lowlife.scs import safe_element_name
    from lowlife.scs_settings import get_settings_silent as scs_settings
    from lowlife.family_adapt_edit import parameter_status
    name = safe_element_name(family)
    category = fd.OwnerFamily.FamilyCategory
    placement = fd.OwnerFamily.FamilyPlacementType
    lines = [u"{} / {} / {}".format(name, category.Name, placement)]
    actual = classes(fd)
    lines.append(tr(u"Порты родителя — {}", u"Parent ports — {}").format(u", ".join(actual) or u"—"))
    if len(set(actual)) > 1:
        lines.append(tr(u"Несколько систем. Проверьте выбор соединителя в команде цепей.",
                        u"Multiple systems. Check connector selection in the circuit command."))
    children = nested_families(fd)
    for label, (_, shared) in sorted(children.items()):
        lines.append(label + (tr(u" · общее", u" · shared") if shared else
                              tr(u" · не общее", u" · not shared")))
    if id_value(category.Id) == int(DB.BuiltInCategory.OST_GenericModel):
        if _is_curve_based_symbol(symbol):
            key = scs_settings().get('family_filter') or ''
            lines.append(tr(u"Линейная модель. Фильтр трассы СКС — {}", u"Line-based model. SCS route filter — {}").format(key or u"—"))
            if key and key not in name:
                lines.append(tr(u"Имя не содержит фильтр трассы.", u"Name does not contain the route filter."))
        else:
            lines.append(tr(u"Для трассы создайте линейную модель.", u"Create a line-based model for a route."))
    if id_value(category.Id) == int(DB.BuiltInCategory.OST_DetailComponents):
        lines.append(tr(u"УГО — точечная вставка.", u"Symbol — point placement.")
                     if placement == DB.FamilyPlacementType.ViewBased else
                     tr(u"Для точечного УГО нужен шаблон ViewBased.", u"Point symbols require ViewBased placement."))
    else:
        lines.append(tr(u"Размещение для бокса поддерживается.", u"Box placement supported.")
                     if placement_supported(symbol) else
                     tr(u"Для бокса нужен уровень или рабочая плоскость.", u"Boxes require level or work plane placement."))
        lines.extend(parameter_status(fd, control_targets()))
    return u"\n".join(lines)


def control_targets():
    from lowlife.tray_boxes_settings import get_settings_silent
    from lowlife.sot_fov import SETTINGS, _is_angle_param, _is_length_param
    box = get_settings_silent()
    camera = SETTINGS.get_settings_silent()
    rows = [(tr(u"Ширина бокса", u"Box width"), box.get("box_width_param"), _is_length_param),
            (tr(u"Глубина бокса", u"Box depth"), box.get("box_depth_param"), _is_length_param),
            (tr(u"Высота бокса", u"Box height"), box.get("box_height_param"), _is_length_param),
            (tr(u"Поворот камеры", u"Camera rotation"), camera.get("rotation_param_name"), _is_angle_param),
            (tr(u"Наклон камеры", u"Camera tilt"), camera.get("tilt_param_name"), _is_angle_param)]
    return [(label, name.strip(), accepts) for label, name, accepts in rows if name and name.strip()]


def map_control(fd):
    from pyrevit import forms
    from lowlife.select_list import SelectFromList
    fm = fd.FamilyManager
    targets = {u"{} · {}".format(label, name): (name, accepts)
               for label, name, accepts in control_targets() if not fm.get_Parameter(name)}
    if not targets:
        forms.alert(tr(u"Нет отсутствующих имён. Проверьте настройки боксов и зон обзора.",
                       u"No missing names. Check box and field-of-view settings."))
        return False
    key = SelectFromList.show(sorted(targets), title=tr(u"Назначение размера", u"Control purpose"))
    if not key:
        return False
    name, accepts = targets[key]
    options = {p.Definition.Name: p for p in fm.Parameters if id_value(p.Id) > 0 and not p.IsShared
               and not p.IsDeterminedByFormula and not p.IsReadOnly and accepts(p)}
    if not options:
        forms.alert(tr(u"Нет изменяемых локальных параметров нужного типа.", u"No editable local parameters of the required type."))
        return False
    old = SelectFromList.show(sorted(options), title=tr(u"Переименовать в {}", u"Rename to {}").format(name))
    if not old:
        return False
    with editor.edit(fd):
        fm.RenameParameter(options[old], name)
        if not fm.get_Parameter(name):
            raise ValueError(name)
    return True


def catalog_parameters(doc, fd):
    from lowlife import fop_catalog, fop_parameters_ui, fop_setup
    from pyrevit import forms
    cid = id_value(fd.OwnerFamily.FamilyCategory.Id)
    category = next((name for name in fop_catalog.CATEGORY_TITLES
                     if int(getattr(DB.BuiltInCategory, name)) == cid), None)
    if not category or not fop_catalog.build_rows(fop_catalog.SYSTEM_IDS, category=category):
        forms.alert(tr(u"Для этой категории нет полей в каталоге LL. Выберите параметры из ФОП вручную.",
                       u"No LL fields for this category. Select parameters manually from the shared file."))
        return False
    app = fd.Application
    old = fop_setup.connected_path(app)
    try:
        choice = fop_parameters_ui.show_dialog(app, category)
        if not choice:
            return False
        source = fop_parameters_ui.selected_file(app, choice)
        report = editor.add_catalog_parameters(doc, fd, source, choice)
    finally:
        if fop_setup.connected_path(app) != old:
            app.SharedParametersFilename = old
    lines = [tr(u"Добавлено в RFA — {}. Уже было — {}. Создано в ФОП — {}.",
                u"Added to RFA — {}. Already present — {}. Created in the shared file — {}.").format(
                    len(report.bound), len(report.already), len(report.created))]
    if report.skipped:
        lines.append(tr(u"Пропущены без записи в ФОП", u"Skipped with file writes disabled"))
        lines.extend(report.skipped)
    lines.extend(report.errors)
    if report.bound:
        lines.append(tr(u"Сохраните копию или обновите семейство в проекте.",
                        u"Save a copy or update the project family."))
    forms.alert(u"\n".join(lines))
    return bool(report.bound)


def choose_parameters(fd):
    from pyrevit import forms
    from lowlife.fop_setup import connected_file, open_file
    old, source = connected_file(fd.Application)
    if not source:
        path = forms.pick_file(file_ext='txt', title=tr(u"Файл общих параметров", u"Shared parameter file"))
        if not path:
            return False
        try:
            source = open_file(fd.Application, path)
            if not source:
                raise ValueError(tr(u"ФОП не открывается.", u"Cannot open the shared parameter file."))
            return select_definitions(fd, source)
        finally:
            fd.Application.SharedParametersFilename = old or u""
    return select_definitions(fd, source)


def select_definitions(fd, source):
    from pyrevit import forms
    from lowlife.select_list import SelectFromList
    instance = tr(u"Экземпляр", u"Instance")
    kind = SelectFromList.show([instance, tr(u"Тип", u"Type")], title=tr(u"Привязка параметров", u"Parameter binding"))
    if not kind:
        return False
    definitions = [d for g in source.Groups for d in g.Definitions]
    plan = editor.parameter_plan(fd, definitions, kind == instance)
    available = {u"{} / {}".format(d.OwnerGroup.Name, d.Name): d for d, state in plan if state == 'add'}
    conflicts = [d.Name for d, state in plan if state == 'conflict']
    if conflicts:
        forms.alert(tr(u"Пропущены совпадения имени с другим GUID или привязкой.\n{}",
                       u"Skipped name conflicts with different GUID or binding.\n{}").format(u", ".join(conflicts)))
    if not available:
        forms.alert(tr(u"Нет доступных дополнений.", u"No additions available."))
        return False
    selected = SelectFromList.show(sorted(available), multiselect=True,
                                   title=tr(u"Добавить из ФОП", u"Add shared parameters"))
    if not selected:
        return False
    editor.add_parameters(fd, [available[k] for k in selected], kind == instance)
    return True


def adjust(fd, action):
    from pyrevit import forms
    from lowlife.select_list import SelectFromList
    from lowlife.change_clouds_core import parse_number
    from lowlife.skud_door_layout import to_float
    from lowlife.tray_section import mm_to_feet
    if action == 'control':
        return map_control(fd)
    if action == 'params':
        return choose_parameters(fd)
    if action == 'category':
        names = ('OST_CommunicationDevices', 'OST_DataDevices', 'OST_ElectricalFixtures',
                 'OST_ElectricalEquipment', 'OST_FireAlarmDevices', 'OST_SecurityDevices',
                 'OST_GenericModel')
        categories = [DB.Category.GetCategory(fd, getattr(DB.BuiltInCategory, n)) for n in names]
        options = {c.Name: c for c in categories if c and c.Id != fd.OwnerFamily.FamilyCategory.Id}
        key = SelectFromList.show(sorted(options), title=tr(
            u"Сменить категорию · проверьте марки и спецификации", u"Change category · verify tags and schedules"))
        if not key:
            return False
        before = classes(fd)
        with editor.edit(fd):
            fd.OwnerFamily.FamilyCategory = options[key]
            fd.Regenerate()
            if classes(fd) != before or fd.OwnerFamily.FamilyCategory.Id != options[key].Id:
                raise ValueError(tr(u"Смена категории затронула соединители.", u"Category change affected ports."))
        return True
    if action == 'nested':
        rows = {k: child for k, (child, shared) in nested_families(fd).items()
                if not shared and child.IsEditable}
        if not rows:
            forms.alert(tr(u"Нет доступных необщих вложений.", u"No editable non-shared nested families."))
            return False
        key = SelectFromList.show(sorted(rows), title=tr(u"Сделать общим для всех типов", u"Share across all types"))
        if not key:
            return False
        editor.share_nested(fd, rows[key])
    elif action == 'geometry':
        import math
        text = forms.ask_for_string(default=u"0 0 0 0", prompt=tr(
            u"Поворот вокруг Z в градусах, затем сдвиг X Y Z в мм через пробел. Меняется геометрия всех типов.",
            u"Z rotation in degrees then X Y Z offsets in mm, space separated. Affects geometry of all types."))
        if not text:
            return False
        values = [to_float(x, None) for x in text.split()]
        if len(values) != 4 or any(x is None or math.isnan(x) or math.isinf(x) for x in values):
            raise ValueError(tr(u"Введите четыре числа.", u"Enter four numbers."))
        if not any(values):
            return False
        editor.transform_geometry(fd, values[0], DB.XYZ(*[mm_to_feet(v) for v in values[1:]]))
    else:
        system = SelectFromList.show(list(SYSTEMS), title=tr(u"Тип системы", u"System type"))
        if not system:
            return False
        if action == 'change':
            rows = {u"{} [{}] {}".format(c.SystemClassification, id_value(c.Id), c.Origin): c
                    for c in connectors(fd) if unicode(c.SystemClassification) in set(SYSTEMS) | {'DataCircuit'}}
            if not rows:
                forms.alert(tr(u"Нет слаботочных портов.", u"No low-voltage ports."))
                return False
            key = SelectFromList.show(sorted(rows), title=tr(u"Изменить порт на {}", u"Change port to {}").format(system))
            if not key:
                return False
            editor.change_system(fd, rows[key], system)
        else:
            actual = classes(fd)
            current = actual.count('DataCircuit' if system == 'Data' else system)
            text = forms.ask_for_string(default=unicode(current + 1), prompt=tr(
                u"{} · сейчас {}. Требуемое число портов во всех типоразмерах",
                u"{} · currently {}. Required ports across all types").format(system, current))
            if not text:
                return False
            count = parse_number(text)
            if not count:
                raise ValueError(tr(u"Введите положительное целое число.", u"Enter a positive integer."))
            if current >= count:
                forms.alert(tr(u"Портов достаточно.", u"Enough ports available."))
                return False
            if not forms.alert(tr(u"Добавить {} на крупнейшие свободные грани?",
                                  u"Add {} on the largest free faces?").format(count-current),
                               yes=True, no=True, ok=False):
                return False
            repair(fd, system, count)
    return True


def trial(doc, fd, family):
    from pyrevit import forms
    from lowlife.family_catalog import _iter_loadable_families
    from lowlife.scs import safe_element_name
    from lowlife.select_list import SelectFromList
    alone = tr(u"Без панели", u"Without a panel")
    panels = {u"{} / {} [{}]".format(cat.Name, safe_element_name(f), id_value(f.Id)): f
              for f, cat in _iter_loadable_families(doc) if f.IsEditable and f.Id != family.Id}
    choice = SelectFromList.show([alone] + sorted(panels),
                                 title=tr(u"Панель · первый тип в тестовом проекте", u"Panel · first type in test project"))
    if not choice:
        return
    panel = doc.EditFamily(panels[choice]) if choice != alone else None
    try:
        rows = editor.trial_circuits(fd, panel)
        forms.alert(u"\n".join(rows), title=tr(u"Пробные цепи", u"Trial circuits"))
    finally:
        if panel:
            panel.Close(False)


def run(doc, uidoc, project_parameters=False, uiapp=None):
    from pyrevit import forms
    from lowlife.select_list import SelectFromList
    from lowlife.family_catalog import _iter_loadable_families
    from lowlife.scs import safe_element_name
    try:
        if doc is None:
            from lowlife.starter_library import create_project
            path = create_project(uiapp.Application)
            try:
                return uiapp.OpenAndActivateDocument(path)
            except Exception as exc:
                forms.alert(tr(u"Проект сохранён в {}. Revit не смог открыть файл. {}",
                               u"Project saved to {}. Revit could not open it. {}").format(path, exc))
                return
        if doc.IsFamilyDocument:
            forms.alert(tr(u"Перейдите в проект или закройте редактор семейства.",
                           u"Switch to a project or close the family editor."))
            return
        silent = tr(u"Подготовить пустой проект · все системы без диалогов",
                    u"Set up blank project · all systems without dialogs")
        starter = tr(u"Базовая библиотека · подготовить проект", u"Starter library · set up project")
        project = tr(u"Параметры проекта и ФОП", u"Project and shared parameters")
        check = tr(u"Проверить семейство", u"Check family")
        fix = tr(u"Исправить семейство", u"Repair family")
        fields = tr(u"Параметры семейства по каталогу LL", u"Family parameters from LL catalog")
        add = tr(u"Добавить трассы с УГО в проект", u"Load routes with symbols into project")
        route = tr(u"Сохранить трассы с УГО в RFA", u"Save routes with symbols to RFA")
        detail = tr(u"Создать линию узла · 2D", u"Create detail line · 2D")
        mode = project if project_parameters else SelectFromList.show(
            [silent, starter, project, fields, check, fix, add, route, detail], title=tr(u"Адаптация для LL", u"Adapt for LL"))
        if not mode:
            return
        if mode == silent:
            from lowlife.starter_library import prepare
            return prepare(doc)
        if mode == starter:
            from lowlife import starter_library
            return starter_library.run(doc, uidoc)
        if mode == project:
            from lowlife.fop_parameters_ui import run_project
            return run_project(doc)
        if mode == add:
            return editor.route_copy(doc, add=True)
        if mode in (route, detail):
            return editor.new_line(doc, mode == detail)
        ids = list(uidoc.Selection.GetElementIds())
        item = doc.GetElement(ids[0]) if len(ids) == 1 else None
        family = item.Symbol.Family if isinstance(item, DB.FamilyInstance) else None
        if not family:
            rows = {u"{} / {} [{}]".format(cat.Name, safe_element_name(f), id_value(f.Id)): f
                    for f, cat in _iter_loadable_families(doc)}
            family = rows.get(SelectFromList.show(sorted(rows), title=tr(u"Выберите семейство", u"Select a family")))
        if not family:
            return
        if not family.IsEditable:
            forms.alert(tr(u"Семейство недоступно для редактирования.", u"Family is not editable."))
            return
        name = safe_element_name(family)
        symbol = doc.GetElement(next(iter(family.GetFamilySymbolIds())))
        fd = doc.EditFamily(family)
        try:
            actions = [('add', tr(u"Добавить порты", u"Add ports")),
                       ('change', tr(u"Изменить систему порта", u"Change port system")),
                       ('catalog', fields),
                       ('params', tr(u"Выбрать вручную из ФОП", u"Select manually from shared file")),
                       ('category', tr(u"Сменить категорию модели", u"Change model category")),
                       ('control', tr(u"Привязать имя размера или угла", u"Map dimension or angle name")),
                       ('nested', tr(u"Сделать вложенное семейство общим", u"Share a nested family")),
                       ('geometry', tr(u"Повернуть или сдвинуть геометрию", u"Rotate or offset geometry")),
                       ('trial', tr(u'Пробные цепи', u'Trial circuits')),
                       ('report', check)]
            changed = False
            if mode == fields:
                changed = catalog_parameters(doc, fd)
                if not changed:
                    return
            while True:
                if mode == check:
                    if connectors(fd) and forms.alert(report(fd, family, symbol) + tr(
                            u"\nСоздать пробные цепи во временном проекте?", u"\nTest circuits in a temporary project?"),
                            title=name, yes=True, no=True, ok=False):
                        trial(doc, fd, family)
                    elif not connectors(fd):
                        forms.alert(report(fd, family, symbol), title=name)
                    return
                choices = list(actions)
                if changed:
                    choices.insert(0, ('apply', tr(u"Обновить семейство в проекте", u"Update project family")))
                    choices.insert(0, ('save', tr(u"Сохранить копию RFA", u"Save RFA copy")))
                selected = SelectFromList.show([label for _, label in choices], title=name)
                if not selected:
                    if changed and not forms.alert(tr(u"Закрыть без сохранения?", u"Discard changes?"),
                                                   yes=True, no=True, ok=False):
                        continue
                    return
                action = dict((label, key) for key, label in choices)[selected]
                try:
                    if action == 'catalog':
                        changed = catalog_parameters(doc, fd) or changed
                        continue
                    if action == 'trial':
                        trial(doc, fd, family)
                        continue
                    if action == 'apply':
                        if forms.alert(tr(
                                u"Обновить «{}» во всём проекте? Изменятся все экземпляры. Проверьте подключения и общие вложения. Отдельная копия RFA не создаётся.",
                                u"Update '{}' throughout the project? This affects all instances. Check connections and shared children. No RFA copy will be saved.").format(name),
                                yes=True, no=True, ok=False):
                            editor.apply_family(doc, fd, family)
                            forms.alert(tr(u"Семейство обновлено в проекте.", u"Project family updated."))
                            return
                        continue
                    if action == 'save':
                        if editor.save_copy(fd, name + u"_LL", tr(
                                u"Проверьте типоразмеры, соединения и спецификации в тестовом проекте.",
                                u"Check types, connections and schedules in a test project.")):
                            return
                    elif action == 'report':
                        forms.alert(report(fd, family, symbol), title=name)
                    elif adjust(fd, action):
                        changed = True
                except Exception as exc:
                    forms.alert(tr(u"Операция не выполнена. {}", u"Operation failed. {}").format(exc))
        finally:
            fd.Close(False)
    except Exception as exc:
        forms.alert(tr(u"Адаптация прервана. {}", u"Adaptation stopped. {}").format(exc))
