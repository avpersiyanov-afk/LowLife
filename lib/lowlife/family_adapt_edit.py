# -*- coding: utf-8 -*-
"""Edits confined to standalone Revit family documents."""
import os
from contextlib import contextmanager
from Autodesk.Revit import DB
from lowlife.i18n import tr
from lowlife.element_ids import id_value
from lowlife.family_adapt_core import template_candidates, parameter_state


@contextmanager
def edit(fd):
    if not fd.IsFamilyDocument:
        raise ValueError(tr(u"Требуется документ семейства.", u"A family document is required."))
    tx = DB.Transaction(fd, tr(u"Адаптация семейств", u"Adapt families"))
    try:
        tx.Start()
        yield
        if tx.Commit() != DB.TransactionStatus.Committed:
            raise ValueError(tr(u"Revit отменил изменения.", u"Revit rolled back the changes."))
    finally:
        if tx.GetStatus() == DB.TransactionStatus.Started:
            tx.RollBack()
        tx.Dispose()


def build_line(fd, detail):
    category = DB.BuiltInCategory.OST_DetailComponents if detail else DB.BuiltInCategory.OST_GenericModel
    placement = DB.FamilyPlacementType.CurveBasedDetail if detail else DB.FamilyPlacementType.CurveBased
    owner = fd.OwnerFamily
    if owner.FamilyPlacementType != placement or id_value(owner.FamilyCategory.Id) != int(category):
        raise ValueError(tr(u"Выберите линейный шаблон требуемой категории.",
                            u"Select a line-based template of the required category."))
    bases = [c for c in DB.FilteredElementCollector(fd).OfClass(DB.CurveElement)
             if isinstance(c, DB.ModelCurve) and c.IsReferenceLine and isinstance(c.GeometryCurve, DB.Line)]
    if len(bases) != 1:
        raise ValueError(tr(u"В шаблоне нужна одна опорная линия.", u"Template requires one reference line."))
    base = bases[0]
    axis = base.GeometryCurve
    view = next(v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan)
                if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate)
    planes = list(DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane))
    fm = fd.FamilyManager
    length = fm.get_Parameter(DB.BuiltInParameter.FAMILY_LINE_LENGTH_PARAM)
    original = fm.CurrentType.AsDouble(length)
    with edit(fd):
        curve = DB.Line.CreateBound(axis.GetEndPoint(0), axis.GetEndPoint(1))
        factory = fd.FamilyCreate
        item = (factory.NewDetailCurve(view, curve) if detail else
                factory.NewModelCurve(curve, base.SketchPlane))
        fd.Regenerate()
        for i in (0, 1):
            point = axis.GetEndPoint(i)
            matches = [r for r in planes if abs(r.GetPlane().Normal.DotProduct(axis.Direction)) > .99999
                       and abs((r.BubbleEnd - point).DotProduct(axis.Direction)) < 1e-6]
            if len(matches) != 1:
                raise ValueError(tr(u"Не определены границы линии.", u"Cannot identify line boundaries."))
            factory.NewAlignment(view, matches[0].GetReference(), item.GeometryCurve.GetEndPointReference(i))
        for value in (original * 1.5, original):
            fm.Set(length, value)
            fd.Regenerate()
            if abs(item.GeometryCurve.Length - value) > 1e-6:
                raise ValueError(tr(u"Длина линии не следует за опорами.", u"Line length does not follow references."))
    return item


def save_copy(fd, name, note, source=None):
    from pyrevit import forms
    from lowlife.family_catalog import _safe_filename
    path = forms.save_file(file_ext='rfa', default_name=_safe_filename(name) + u".rfa",
                           title=tr(u"Новый файл семейства", u"New family file"))
    if not path:
        return
    if os.path.exists(path):
        raise ValueError(tr(u"Файл уже существует. Выберите новое имя.", u"File exists. Choose a new name."))
    if source:
        from System.IO import File
        File.Copy(source, path, False)
    else:
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = False
        fd.SaveAs(path, options)
    forms.alert(tr(u"Семейство сохранено. Исходный проект не изменён.\n{}\n{}",
                   u"Family saved. Source project unchanged.\n{}\n{}").format(path, note))
    return True


def route_copy(doc, add=False):
    from lowlife import route_lines_settings as routes
    from lowlife.select_list import SelectFromList
    settings = routes.get_settings_silent()
    options = [(tr(u"Без привязки к панели", u"No panel filter"), None)]
    options.extend((tr(label), key) for key, label, _ in routes.PANELS)
    selected = SelectFromList.show([label for label, _ in options],
                                   title=tr(u"Панель линий трассы", u"Route line panel"))
    if not selected:
        return
    panel = dict(options)[selected]
    if add:
        from pyrevit import forms
        family, created = load_route(doc, panel, settings)
        from lowlife.scs import safe_element_name
        message = (tr(u"В проект добавлены четыре типа трасс. Семейство «{}».",
                      u"Four route types added in family '{}'.") if created else
                   tr(u"Семейство «{}» уже загружено.", u"Family '{}' already loaded."))
        forms.alert(message.format(safe_element_name(family)))
        return
    name, path, mapping = route_source(panel, settings)
    note = tr(u"Загрузите RFA. Выберите тип линии в трубе, в коробе или в лотке. Проверьте фильтр имени трассы.",
              u"Load the RFA. Choose conduit, trunking or tray and check the route name filter.")
    if all(k == v for k, v in mapping.items()):
        return save_copy(None, name, note, source=path)
    fd = doc.Application.OpenDocumentFile(path)
    try:
        rename_route_types(fd, mapping)
        return save_copy(fd, name, note)
    finally:
        fd.Close(False)


def route_source(panel, settings):
    from lowlife import route_lines_settings as routes
    from lowlife.family_adapt_core import route_filename
    from lowlife.scs_settings import _read_all
    panel_filter = settings.get(routes.family_key(panel)) if panel else None
    # A project default for data lines must not be added to other disciplines.
    name = route_filename(dict.get(_read_all(), 'family_filter'), panel_filter)
    path = os.path.join(os.path.dirname(__file__), 'assets', 'LL_Route.rfa')
    if not os.path.isfile(path):
        raise ValueError(tr(u"В установке LL отсутствует LL_Route.rfa. Обновите расширение.",
                            u"LL_Route.rfa is missing. Update the extension."))
    mapping = {}
    for key, _, default in routes.ROLES:
        mapping[default] = (settings.get(routes.type_key(panel, key)) or default) if panel else default
    if len(set(v.lower() for v in mapping.values())) != len(mapping):
        raise ValueError(tr(u"В настройках панели совпадают имена типов.", u"Duplicate type names in panel settings."))
    return name, path, mapping


def rename_route_types(fd, mapping):
    if all(k == v for k, v in mapping.items()):
        return
    fm = fd.FamilyManager
    original = fm.CurrentType
    pairs = [(t, mapping[t.Name]) for t in fm.Types]
    with edit(fd):
        for i, (t, _) in enumerate(pairs):
            fm.CurrentType = t
            fm.RenameCurrentType(u"__LL_{}".format(i))
        for t, target in pairs:
            fm.CurrentType = t
            fm.RenameCurrentType(target)
        fm.CurrentType = original


def load_route(doc, panel, settings):
    """Import a uniquely named copy without touching any existing family."""
    import tempfile
    from System.IO import File
    from lowlife.family_catalog import _safe_filename, project_family_names, find_family_by_name
    from lowlife.room_explication_core import unique_name
    from lowlife.scs import safe_element_name
    name, path, mapping = route_source(panel, settings)
    name = _safe_filename(name)
    existing = project_family_names(doc)
    expected = set(mapping.values())
    checked = set()
    existing_case = set(x.lower() for x in existing)
    candidate = name
    while candidate.lower() in existing_case:
        family = find_family_by_name(doc, candidate)
        if family and family.FamilyPlacementType == DB.FamilyPlacementType.CurveBased and (
                id_value(family.FamilyCategory.Id) == int(DB.BuiltInCategory.OST_GenericModel)):
            types = [doc.GetElement(i) for i in family.GetFamilySymbolIds()]
            if expected.issubset(set(safe_element_name(t) for t in types)):
                return family, False
        checked.add(candidate)
        candidate = unique_name(name, checked)
    folder = tempfile.mkdtemp(prefix='LL_Route_')
    target = os.path.join(folder, candidate + u'.rfa')
    try:
        File.Copy(path, target, False)
        fd = doc.Application.OpenDocumentFile(target)
        try:
            rename_route_types(fd, mapping)
            family = fd.LoadFamily(doc)
            if not family:
                raise ValueError(tr(u"Revit не загрузил семейство трасс.", u"Revit could not load the route family."))
            return family, True
        finally:
            fd.Close(False)
    finally:
        if os.path.isfile(target):
            os.remove(target)
        os.rmdir(folder)


def new_line(doc, detail):
    from pyrevit import forms
    if not detail:
        return route_copy(doc)
    app = doc.Application
    path = next((p for p in template_candidates(app.FamilyTemplatePath or '', True)
                 if os.path.isfile(p)), None)
    if not path:
        path = forms.pick_file(file_ext='rft', title=tr(u"Выберите линейный шаблон элемента узла",
                                                       u"Select a line-based detail item template"))
    if not path:
        return
    fd = app.NewFamilyDocument(path)
    try:
        build_line(fd, True)
        save_copy(fd, tr(u"Линия узла", u"Detail line"),
                  tr(u"Для размещения двумя точками на виде.", u"Place with two points in a view."))
    finally:
        fd.Close(False)


def parameter_plan(fd, definitions, instance):
    existing = {p.Definition.Name.lower(): p for p in fd.FamilyManager.Parameters}
    guids = {p.GUID: p for p in existing.values() if p.IsShared}
    rows = []
    for definition in definitions:
        p = existing.get(definition.Name.lower()) or guids.get(definition.GUID)
        if p and p.Definition.Name != definition.Name:
            rows.append((definition, 'conflict'))
            continue
        value = (p.GUID if p.IsShared else None, p.IsInstance) if p else None
        rows.append((definition, parameter_state(value, definition.GUID, instance)))
    return rows


def add_parameters(fd, definitions, instance, type_definitions=None):
    batches = [(definitions, instance)]
    if type_definitions:
        batches.append((type_definitions, False))
    with edit(fd):
        for items, is_instance in batches:
            for definition, state in parameter_plan(fd, items, is_instance):
                if state == 'add':
                    fd.FamilyManager.AddParameter(definition, DB.GroupTypeId.Data, is_instance)
            if any(state != 'match' for _, state in parameter_plan(fd, items, is_instance)):
                raise ValueError(tr(u"Проверьте GUID и привязку параметров.", u"Check parameter GUIDs and binding."))


def add_catalog_parameters(doc, fd, source, choice):
    """Apply the LL roles to the edited family only, never to project bindings."""
    from lowlife import fop_catalog, fop_setup
    rows = []
    conflicts = []
    for row in choice['rows']:
        if not row.Checked:
            continue
        name = row.Name.strip()
        current = fd.FamilyManager.get_Parameter(name)
        if current and not fop_setup.find_definition(source, name)[1]:
            conflicts.append(tr(u"{} — уже есть в семействе. Проверьте исходный ФОП.",
                                u"{} — already present in the family. Check the original shared file.").format(name))
        else:
            rows.append(row)
    report, todo = fop_setup.resolve_rows(doc, source, choice['group'], rows,
                                          choice['write_fop'], for_family=True)
    report.errors.extend(conflicts)
    additions = {True: [], False: []}
    for instance in (True, False):
        items = [d for row, _, d in todo if (row.spec.kind == fop_catalog.INSTANCE) == instance]
        for definition, state in parameter_plan(fd, items, instance):
            if state == 'conflict':
                report.errors.append(tr(u"{} — конфликт имени, GUID или привязки.",
                                        u"{} — name, GUID or binding conflict.").format(definition.Name))
            elif state == 'match':
                report.already.append(definition.Name)
            else:
                additions[instance].append(definition)
    if any(additions.values()):
        try:
            add_parameters(fd, additions[True], True, additions[False])
        except Exception as exc:
            report.errors.append(tr(u"Параметры семейства не добавлены. {}",
                                    u"Family parameters were not added. {}").format(exc))
        else:
            report.bound.extend(d.Name for d in additions[True] + additions[False])
    return report


def share_nested(fd, child):
    from lowlife.family_catalog import make_load_options
    nested = fd.EditFamily(child)
    try:
        with edit(nested):
            flag = nested.OwnerFamily.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
            if not flag or flag.IsReadOnly or not flag.Set(1):
                raise ValueError(tr(u"Свойство «Общий» недоступно.", u"Shared flag is unavailable."))
        loaded = nested.LoadFamily(fd, make_load_options(False))
        if not loaded or not loaded.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED).AsInteger():
            raise ValueError(tr(u"Не удалось обновить вложенное семейство.", u"Could not update nested family."))
    finally:
        nested.Close(False)


def transform_geometry(fd, angle, delta):
    import math
    from System.Collections.Generic import List
    elements = list(DB.FilteredElementCollector(fd).OfClass(DB.GenericForm))
    elements.extend(DB.FilteredElementCollector(fd).OfClass(DB.FamilyInstance))
    elements.extend(c for c in DB.FilteredElementCollector(fd).OfClass(DB.CurveElement)
                    if not getattr(c, 'IsReferenceLine', False) and c.SketchPlane is not None
                    and c.SketchPlane.Id != DB.ElementId.InvalidElementId)
    # Profile curves are owned by their form. A second transform would break constraints.
    profiles = set()
    for sketch in DB.FilteredElementCollector(fd).OfClass(DB.Sketch):
        profiles.update(id_value(x) for x in sketch.GetAllElements())
    ids = List[DB.ElementId]()
    for element in elements:
        if id_value(element.Id) not in profiles:
            ids.Add(element.Id)
    if not ids.Count:
        raise ValueError(tr(u"Нет доступной геометрии.", u"No geometry available."))
    with edit(fd):
        if angle:
            axis = DB.Line.CreateBound(DB.XYZ.Zero, DB.XYZ.BasisZ)
            DB.ElementTransformUtils.RotateElements(fd, ids, axis, math.radians(angle))
        if delta.GetLength() > 0:
            DB.ElementTransformUtils.MoveElements(fd, ids, delta)
        fd.Regenerate()
        if any(fd.GetElement(i) is None for i in ids):
            raise ValueError(tr(u"Потеряны элементы геометрии.", u"Geometry elements were lost."))


def change_system(fd, connector, system):
    from lowlife.family_adapt_core import SYSTEMS
    if system not in SYSTEMS:
        raise ValueError(system)
    p = connector.get_Parameter(DB.BuiltInParameter.RBS_ELEC_CIRCUIT_TYPE)
    with edit(fd):
        if not p or p.IsReadOnly or not p.Set(int(getattr(DB.Electrical.ElectricalSystemType, system))):
            raise ValueError(tr(u"Тип системы заблокирован.", u"System type is locked."))
        fd.Regenerate()
        key = 'DataCircuit' if system == 'Data' else system
        if str(connector.SystemClassification) != key:
            raise ValueError(tr(u"Тип системы не изменён.", u"System type did not change."))


def parameter_status(fd, targets):
    rows = []
    for label, name, accepts in targets:
        p = fd.FamilyManager.get_Parameter(name)
        if not p:
            state = tr(u"нет в родительском семействе", u"missing from parent family")
        elif not accepts(p):
            state = tr(u"проверьте единицы измерения", u"check measurement units")
        elif p.IsDeterminedByFormula or p.IsReadOnly:
            state = tr(u"формула или только чтение", u"formula or read-only")
        else:
            state = tr(u"экземпляр", u"instance") if p.IsInstance else tr(u"тип", u"type")
        rows.append(u"{} · {} · {}".format(label, name, state))
    return rows


def trial_circuits(fd, panel_fd=None):
    """Load isolated copies, build independent circuits and discard the project."""
    from System.Collections.Generic import List
    from lowlife.companion_placement import create_companion_instance
    from lowlife.electrical_circuits import electrical_system_types, create_circuit, _try_create
    from lowlife.family_adapt_core import SYSTEMS
    from lowlife.scs import safe_element_name
    project = fd.Application.NewProjectDocument(DB.UnitSystem.Metric)
    rows = []
    try:
        device = fd.LoadFamily(project)
        panel = panel_fd.LoadFamily(project) if panel_fd else None
        for type_id in device.GetFamilySymbolIds():
            symbol = project.GetElement(type_id)
            title = safe_element_name(symbol)
            tx = DB.Transaction(project, u"LowLife")
            try:
                tx.Start()
                level = DB.Level.Create(project, 0.)
                item = create_companion_instance(project, symbol, DB.XYZ.Zero, None, level)
                if not item:
                    raise ValueError(tr(u"Нужна основа для размещения.", u"Placement requires a host."))
                source = None
                if panel:
                    panel_type = project.GetElement(next(iter(panel.GetFamilySymbolIds())))
                    source = create_companion_instance(project, panel_type, DB.XYZ(10., 0., 0.), None, level)
                    if not source:
                        raise ValueError(tr(u"Панель не размещена.", u"Could not place panel."))
                    title += u" / " + safe_element_name(panel_type)
                project.Regenerate()
                types = [s for s in electrical_system_types(item) if str(s) in SYSTEMS]
                ids = List[DB.ElementId]()
                ids.Add(item.Id)
                if not types:
                    rows.append(title + tr(u" · нет слаботочных портов", u" · no low-voltage ports"))
                for system in types:
                    if source:
                        circuit, error = create_circuit(project, source, [item], str(system))
                    else:
                        circuit, error = _try_create(project, ids, system, str(system))
                    project.Regenerate()
                    if not error and source and (not circuit.BaseEquipment or circuit.BaseEquipment.Id != source.Id):
                        error = tr(u"Источник не назначен.", u"Source not assigned.")
                    rows.append(u"{} · {} · {}".format(title, system, error or u"OK"))
            except Exception as exc:
                rows.append(u"{} · {}".format(title, exc))
            finally:
                if tx.GetStatus() == DB.TransactionStatus.Started:
                    tx.RollBack()
                tx.Dispose()
    finally:
        project.Close(False)
    return rows


def apply_family(project, fd, original):
    from lowlife.family_catalog import make_load_options
    if fd.OwnerFamily.FamilyCategory.Id != original.FamilyCategory.Id:
        raise ValueError(tr(u"Изменилась категория. Сохраните отдельный RFA.",
                            u"Category changed. Save a separate RFA."))
    from lowlife.scs import safe_element_name
    original_id = original.Id
    original_name = safe_element_name(original)
    category_id = original.FamilyCategory.Id
    from lowlife.companion_placement import collect_elements_by_type_ids, _electrical_systems_of
    placed = {item.Id: set(id_value(c.Id) for c in _electrical_systems_of(item))
              for item in collect_elements_by_type_ids(project, None, set(original.GetFamilySymbolIds()))
              if isinstance(item, DB.FamilyInstance)}
    group = DB.TransactionGroup(project, tr(u"Адаптация семейств", u"Adapt families"))
    try:
        group.Start()
        loaded = fd.LoadFamily(project, make_load_options(False))
        if (not loaded or safe_element_name(loaded) != original_name or
                loaded.FamilyCategory.Id != category_id or
                (loaded.Id != original_id and project.GetElement(original_id) is not None) or
                any(not project.GetElement(i) or project.GetElement(i).Symbol.Family.Id != loaded.Id for i in placed)):
            raise ValueError(tr(u"Исходное семейство не обновлено.", u"Original family was not updated."))
        for instance_id, circuits in placed.items():
            current = _electrical_systems_of(project.GetElement(instance_id))
            if not circuits.issubset(set(id_value(c.Id) for c in current)):
                raise ValueError(tr(u"Обновление нарушило связи цепей. Изменения отменены.",
                                    u"Update disconnected circuits. Changes rolled back."))
        if group.Assimilate() != DB.TransactionStatus.Committed:
            raise ValueError(tr(u"Revit отменил изменения.", u"Revit rolled back the changes."))
        return loaded.Id
    finally:
        if group.GetStatus() == DB.TransactionStatus.Started:
            group.RollBack()
        group.Dispose()
