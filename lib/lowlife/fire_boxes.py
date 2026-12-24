# -*- coding: utf-8 -*-
"""Revit adapter for enclosure drawing, internal tray routing and marking.

Enclosures are rectangular DuctType or CableTrayType system families.
Model-specific parameter/type names live only in per-user settings.
Every route operation is atomic: a failed fitting rolls the entire operation back.
"""
from lowlife.element_ids import id_value
from lowlife.params import worksharing_conflict
try:
    unicode
except NameError:
    unicode = str

import copy
import json
import math

from lowlife.i18n import tr
from lowlife.opening_tasks_core import guid
from lowlife import fire_boxes_core as core, fire_boxes_settings as cfg

from Autodesk.Revit import DB
from Autodesk.Revit.DB.Electrical import CableTray, CableTrayType
from Autodesk.Revit.DB.Mechanical import Duct, DuctType, MechanicalSystemType
from Autodesk.Revit.UI.Selection import ISelectionFilter, ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System import Guid, String
from System.Collections.Generic import List
from lowlife.dialogs import Forms
from pyrevit import script
forms = Forms()

SCHEMA_GUID = Guid('970ca558-37ef-49a1-8e41-d4e10e7ed6d4')
CURVE_CATS = (DB.BuiltInCategory.OST_DuctCurves, DB.BuiltInCategory.OST_CableTray)
FITTING_CATS = (DB.BuiltInCategory.OST_DuctFitting, DB.BuiltInCategory.OST_CableTrayFitting)


eid = id_value


def xyz(point):
    return DB.XYZ(*point)


def coords(point):
    return (point.X, point.Y, point.Z)


def category(element):
    return eid(element.Category.Id) if element is not None and element.Category else None


def in_categories(element, categories):
    return category(element) in [int(c) for c in categories]


def is_duct_type(element):
    return isinstance(element, DuctType)


def type_label(element):
    if element is None:
        return u''
    from lowlife.scs import safe_element_name
    name = safe_element_name(element)
    family = getattr(element, 'FamilyName', u'')
    return u'{} : {} [{}]'.format(family, name, eid(element.Id))


def type_name(element):
    return DB.Element.Name.GetValue(element) if element is not None else u''


def type_options(doc, kind):
    types = []
    if kind in ('box', 'tray'):
        types.extend(DB.FilteredElementCollector(doc).OfClass(CableTrayType).ToElements())
    if kind == 'box':
        types.extend(t for t in DB.FilteredElementCollector(doc).OfClass(DuctType)
                     if t.Shape == DB.ConnectorProfileType.Rectangular)
    if kind == 'system':
        types.extend(DB.FilteredElementCollector(doc).OfClass(MechanicalSystemType).ToElements())
    return dict((type_label(t), t) for t in types)


def workset_options(doc):
    """Persist names rather than document-local workset ids."""
    if not doc.IsWorkshared:
        return {}
    return dict((unicode(w.Name), w.Id) for w in
                DB.FilteredWorksetCollector(doc).OfKind(DB.WorksetKind.UserWorkset))


def resolve_workset(doc, name):
    if not doc.IsWorkshared:
        return None
    if not name:
        return doc.GetWorksetTable().GetActiveWorksetId()
    workset = workset_options(doc).get(name)
    if workset is None:
        raise ValueError(tr(u'Рабочий набор «{}» не найден. Выберите рабочий набор в настройках.',
                            u'Workset "{}" was not found. Select a workset in settings.').format(name))
    return workset


def assign_workset(element, workset_id):
    if workset_id is None:
        return
    parameter = element.get_Parameter(DB.BuiltInParameter.ELEM_PARTITION_PARAM)
    if (parameter is None or parameter.IsReadOnly or
            not parameter.Set(eid(workset_id))):
        raise ValueError(tr(u'Не удалось назначить рабочий набор элементу {}.',
                            u'Could not assign a workset to element {}.').format(eid(element.Id)))


def connectors(element):
    manager = getattr(element, 'ConnectorManager', None)
    if manager is None:
        model = getattr(element, 'MEPModel', None)
        manager = model.ConnectorManager if model is not None else None
    if manager is None:
        return []
    return [c for c in manager.Connectors if c.ConnectorType == DB.ConnectorType.End]


def fitting_members(fitting):
    """Revit can insert a transition directly between an elbow and a curve."""
    result, queue = {}, [fitting]
    while queue:
        element = queue.pop()
        key = eid(element.Id)
        if key in result:
            continue
        result[key] = element
        for connector in connectors(element):
            for ref in connector.AllRefs:
                if in_categories(ref.Owner, FITTING_CATS) and eid(ref.Owner.Id) not in result:
                    queue.append(ref.Owner)
    return result


def connected_curves(fitting, members=None):
    result = {}
    if members is None:
        members = fitting_members(fitting)
    for element in members.values():
        for connector in connectors(element):
            for other in connector.AllRefs:
                if in_categories(other.Owner, CURVE_CATS):
                    result[eid(other.Owner.Id)] = other.Owner
    return result


def schema():
    from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, AccessLevel
    result = Schema.Lookup(SCHEMA_GUID)
    if result is None:
        builder = SchemaBuilder(SCHEMA_GUID)
        builder.SetSchemaName('LowLifeFireEnclosure')
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.AddSimpleField('Data', String)
        result = builder.Finish()
    return result


def read_data(element):
    entity = element.GetEntity(schema())
    if not entity.IsValid():
        return None
    values = json.loads(entity.Get[String](schema().GetField('Data')))
    settings = values.get('settings')
    if (settings and settings.get('product') == 'OSK' and
            int(settings['rating']) in core.OSK_PANELS and not values.get('osk_floor_version')):
        settings['_legacy_osk_floor'] = True
    if values.get('owner_uid') != element.UniqueId:
        values.pop('tray_ids', None)  # copied enclosure, not its original contents
    return values


def write_data(element, values):
    from Autodesk.Revit.DB.ExtensibleStorage import Entity
    entity = Entity(schema())
    values = dict(values, owner_uid=element.UniqueId)
    settings = values.get('settings')
    if isinstance(settings, dict) and settings.get('product') == 'OSK':
        values['osk_floor_version'] = 0 if settings.get('_legacy_osk_floor') else 1
    if isinstance(settings, dict) and settings.get('product') == 'FIREBOX':
        # Distinguish new ATR-sized enclosures from pre-ATR metadata when
        # contents are inserted later.  The marker is internal storage only.
        values['firebox_atr_version'] = 0 if settings.get('_legacy_firebox_geometry') else 1
    entity.Set[String](schema().GetField('Data'), unicode(json.dumps(values, ensure_ascii=False)))
    element.SetEntity(entity)


def note_parameter(element, settings):
    name = settings.get('enclosure_note_param', '').strip()
    return element.LookupParameter(name) if name else element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)


def note(element, settings):
    parameter = note_parameter(element, settings)
    if parameter is None or parameter.IsReadOnly or parameter.StorageType != DB.StorageType.String:
        raise ValueError(tr(u'У элемента {} нет доступного текстового параметра примечания.',
                            u'Element {} has no writable text note parameter.').format(eid(element.Id)))
    parameter.Set(core.merge_note(parameter.AsString(), core.description(settings)))


def _inside_mark_value(parameter):
    """Return the marker in the parameter's storage type, or None if unsupported."""
    if parameter is None or parameter.IsReadOnly:
        return None
    storage = parameter.StorageType
    if storage == DB.StorageType.String:
        return u'1'
    if storage == DB.StorageType.Integer:
        return 1
    if storage != DB.StorageType.Double:
        return None
    try:
        is_number = parameter.Definition.GetDataType() == DB.SpecTypeId.Number
    except AttributeError:
        is_number = parameter.Definition.ParameterType == DB.ParameterType.Number
    return 1.0 if is_number else None


# Keep lookup tokens independent of the source encoding used by IronPython
# workspace loaders. Match the generic suffix and either word order for boxes.
_FLAG_SUFFIX = u'\u044d\u043b\u0435\u043c\u0435\u043d\u0442 \u0432 \u043e\u043a\u043a'.split()
_BOX_LABELS = (u'\u043a\u043e\u0440\u043e\u0431 \u043e\u0433\u043d\u0435\u0437\u0430\u0449\u0438\u0442\u043d\u044b\u0439', u'\u043e\u0433\u043d\u0435\u0437\u0430\u0449\u0438\u0442\u043d\u044b\u0439 \u043a\u043e\u0440\u043e\u0431')


def _choose_inside_flag(doc, checkbox=False):
    from lowlife import select_list
    from lowlife.cable_tray import find_trays_and_fittings
    from lowlife.ss1_easy_settings import is_yes_no_param

    names = set()
    seen = set()
    sampled = set()
    for element in find_trays_and_fittings(doc):
        if checkbox:
            # One representative per type for the picker. Validate every
            # instance independently before planning any writes.
            tid = element.GetTypeId()
            if tid in sampled:
                continue
            sampled.add(tid)
        for param in element.Parameters:
            name = param.Definition.Name
            if name in seen or _inside_mark_value(param) is None:
                continue
            seen.add(name)
            if not checkbox or (param.StorageType == DB.StorageType.Integer and is_yes_no_param(param)):
                names.add(name)
    if checkbox:
        matches = [name for name in names if name.lower().replace('_', ' ').split()[-3:] == _FLAG_SUFFIX]
        if len(matches) == 1:
            return matches[0]
        if not names:
            raise ValueError(tr(u'Нет доступного параметра Да/Нет у лотков и деталей.',
                                u'No writable Yes/No parameter on trays or fittings.'))
    if not names:
        forms.alert(tr(u'У лотков и соединительных деталей нет доступного для записи '
                       u'текстового, числового или логического параметра экземпляра для отметки в ОКК.',
                       u'Cable trays and fittings have no writable text, numeric or Yes/No '
                       u'instance parameter to mark them as inside an enclosure.'))
        return None
    return select_list.SelectFromList.show(
        sorted(names, key=lambda name: name.lower()), multiselect=False, min_search_chars=2,
        title=tr(u'Выберите параметр для отметки в ОКК',
                 u'Select a parameter to mark trays inside the enclosure'),
        message=tr(u'Введите не менее двух символов имени параметра.',
                   u'Enter at least two characters of the parameter name.'),
        button_name=u'OK')


def mark(element, settings, inside=True):
    name = settings.get('inside_flag_param', '').strip()
    parameter = element.LookupParameter(name) if name else None
    value = _inside_mark_value(parameter)
    if value is None:
        raise ValueError(tr(u'У элемента {} нет доступного для записи параметра отметки «{}».',
                            u'Element {} has no writable marking parameter "{}".').format(eid(element.Id), name))
    if not parameter.Set(value if inside else 0):
        raise ValueError(tr(u'Не удалось отметить элемент {}.', u'Could not mark element {}.').format(eid(element.Id)))


def size(element, width_mm, height_mm):
    is_tray = isinstance(element, CableTray)
    if height_mm is None and isinstance(element, Duct):
        pairs = [(DB.BuiltInParameter.RBS_CURVE_DIAMETER_PARAM, width_mm)]
    else:
        pairs = [(DB.BuiltInParameter.RBS_CABLETRAY_WIDTH_PARAM if is_tray else DB.BuiltInParameter.RBS_CURVE_WIDTH_PARAM, width_mm),
                 (DB.BuiltInParameter.RBS_CABLETRAY_HEIGHT_PARAM if is_tray else DB.BuiltInParameter.RBS_CURVE_HEIGHT_PARAM, height_mm)]
    for key, value in pairs:
        parameter = element.get_Parameter(key)
        if parameter is None or parameter.IsReadOnly or not parameter.Set(float(value) / 304.8):
            raise ValueError(tr(u'Не удалось задать сечение элемента {}.', u'Could not set element {} cross-section.').format(eid(element.Id)))


def dimensions(element):
    if isinstance(element, CableTray):
        return (element.Width * 304.8, element.Height * 304.8)
    return (element.get_Parameter(DB.BuiltInParameter.RBS_CURVE_WIDTH_PARAM).AsDouble() * 304.8,
            element.get_Parameter(DB.BuiltInParameter.RBS_CURVE_HEIGHT_PARAM).AsDouble() * 304.8)


def create_curve(doc, element_type, system_type, level_id, start, end, width, height):
    """Create a route segment. For round ducts pass the diameter as width and height=None."""
    if start.DistanceTo(end) < doc.Application.ShortCurveTolerance:
        raise ValueError(tr(u'Участок слишком короткий.', u'Route segment is too short.'))
    if isinstance(element_type, CableTrayType):
        result = CableTray.Create(doc, element_type.Id, start, end, level_id)
    elif isinstance(element_type, DuctType):
        if system_type is None or not isinstance(system_type, MechanicalSystemType):
            raise ValueError(tr(u'Выберите систему воздуховода в настройках.', u'Select a duct system in settings.'))
        result = Duct.Create(doc, system_type.Id, element_type.Id, level_id, start, end)
    else:
        raise ValueError(tr(u'Нужен тип воздуховода или кабельного лотка.',
                            u'Select a duct or cable tray type.'))
    size(result, width, height)
    return result


def nearest_connector(element, point):
    return min(connectors(element), key=lambda c: c.Origin.DistanceTo(point))


def reference_level_id(curve):
    level = getattr(curve, "ReferenceLevel", None)
    if level is not None:
        return level.Id
    return getattr(curve, "LevelId", DB.ElementId.InvalidElementId)


def connector_dimensions(connector):
    """Return the connector dimensions in feet."""
    if connector.Shape == DB.ConnectorProfileType.Round:
        return (2.0 * connector.Radius,)
    return (connector.Width, connector.Height)


def matching_sections(first, second):
    return (first.Shape == second.Shape and
            all(abs(a - b) <= 1e-6 for a, b in
                zip(connector_dimensions(first), connector_dimensions(second))))


def _connector_axis(connector):
    """Return a connector axis with a location-curve fallback."""
    try:
        return connector.CoordinateSystem.BasisZ
    except Exception:
        pass
    try:
        return connector.Owner.Location.Curve.Direction
    except Exception:
        return None


def _connector_axis_dot(first, second):
    first_axis = _connector_axis(first)
    second_axis = _connector_axis(second)
    if first_axis is None or second_axis is None:
        return 0.0
    try:
        return first_axis.DotProduct(second_axis)
    except Exception:
        return 0.0


def align_tray_section(doc, element, start, end, target_up):
    doc.Regenerate()
    actual_up = connectors(element)[0].CoordinateSystem.BasisY
    tangent = (end - start).Normalize()
    angle = core.section_roll_angle(coords(tangent), coords(actual_up), target_up)
    if abs(angle) <= 1e-7:
        return
    if abs(tangent.Z) < 1e-6:
        # Revit reports this constraint only at Transaction.Commit, after rotate
        # and Regenerate have appeared to succeed. Reject it before that point.
        raise ValueError(tr(u'Сечение горизонтального короба повёрнуто вокруг оси. '
                            u'Выровняйте ширину короба по горизонтали: Revit не допускает боковой наклон горизонтального лотка.',
                            u'The horizontal enclosure cross-section is rolled. '
                            u'Align its width horizontally: Revit does not allow a horizontal tray to tilt sideways.'))
    DB.ElementTransformUtils.RotateElement(doc, element.Id,
                                           DB.Line.CreateUnbound(start, tangent), angle)


def join(doc, curves, point):
    """Pair the straight-through ports first, then branch ports for tees/crosses."""
    ports = [nearest_connector(el, point) for el in curves]
    if len(ports) not in (2, 3, 4):
        raise ValueError(tr(u'Поддерживаются узлы с 2, 3 или 4 соединениями.', u'Junctions must have 2, 3 or 4 ports.'))
    pair = min(((i, j) for i in range(len(ports)) for j in range(i+1, len(ports))),
               key=lambda ij: _connector_axis_dot(ports[ij[0]], ports[ij[1]]))
    ports = [ports[pair[0]], ports[pair[1]]] + [p for i, p in enumerate(ports) if i not in pair]
    if len(ports) == 2:
        parallel = abs(_connector_axis_dot(ports[0], ports[1])) > 0.9999
        # Fitting-free trays have no elbow family, even at a change of slope.
        direct = all(isinstance(el, CableTray) and not doc.GetElement(el.GetTypeId()).IsWithFitting
                     for el in curves)
        if parallel or direct:
            if ports[0].Origin.DistanceTo(ports[1].Origin) < 1e-5 and matching_sections(*ports):
                ports[0].ConnectTo(ports[1])
                if direct and not ports[0].IsConnectedTo(ports[1]):
                    raise ValueError(tr(u'Лотки не соединились.', u'The cable trays did not connect.'))
                doc.Regenerate()
                for ref in ports[0].AllRefs:
                    if in_categories(ref.Owner, FITTING_CATS):
                        return ref.Owner
                return None
            if parallel:
                return doc.Create.NewTransitionFitting(ports[0], ports[1])
        return doc.Create.NewElbowFitting(ports[0], ports[1])
    if len(ports) == 3:
        return doc.Create.NewTeeFitting(*ports)
    return doc.Create.NewCrossFitting(*ports)


class RouteFilter(ISelectionFilter):
    __namespace__ = "LowLife.TrayRoute.Pick_" + guid().replace("-", "")

    def __init__(self, trays_only=False, cable_trays_only=False, curves_only=False):
        if cable_trays_only:
            self.cats = (DB.BuiltInCategory.OST_CableTray,)
        elif curves_only:
            self.cats = CURVE_CATS
        else:
            self.cats = ((DB.BuiltInCategory.OST_CableTray, DB.BuiltInCategory.OST_CableTrayFitting)
                         if trays_only else CURVE_CATS + FITTING_CATS)

    def AllowElement(self, element):
        return in_categories(element, self.cats)

    def AllowReference(self, reference, point):
        return False


def pick(uidoc, trays_only=False, cable_trays_only=False):
    selected = [uidoc.Document.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    filter_ = RouteFilter(trays_only=trays_only, cable_trays_only=cable_trays_only)
    result = [el for el in selected if filter_.AllowElement(el)]
    if result:
        return result
    refs = uidoc.Selection.PickObjects(ObjectType.Element, filter_,
            tr(u'Выберите кабельные лотки, затем завершите выбор.', u'Select cable trays, then Finish.')
            if cable_trays_only else
            tr(u'Выберите участки и соединительные детали, затем завершите выбор.', u'Select segments and fittings, then Finish.'))
    return [uidoc.Document.GetElement(ref) for ref in refs]


def resolve_route(elements):
    curves = dict((eid(e.Id), e) for e in elements if in_categories(e, CURVE_CATS))
    explicit = dict((eid(e.Id), e) for e in elements if in_categories(e, FITTING_CATS))
    for fitting in explicit.values():
        curves.update(connected_curves(fitting))
    fittings = {}
    for fitting in explicit.values():
        fittings.update(fitting_members(fitting))
    for curve in list(curves.values()):
        for connector in connectors(curve):
            for ref in connector.AllRefs:
                owner = ref.Owner
                if in_categories(owner, FITTING_CATS):
                    neighbors = connected_curves(owner)
                    if neighbors and all(key in curves for key in neighbors):
                        fittings.update(fitting_members(owner))
    return curves, fittings


def _route_frames(curves, fittings):
    """Orient each connected run consistently regardless of stored curve direction.

    Parallel transport across horizontal/vertical elbows preserves tray lane
    identity. For branching runs the spanning tree is checked at every junction.
    """
    ends = dict((key, [coords(el.Location.Curve.GetEndPoint(i)) for i in (0, 1)]) for key, el in curves.items())
    adjacency = dict((key, []) for key in curves)
    for fitting in fittings.values():
        neighbors = list(connected_curves(fitting))
        for key in neighbors:
            for other in neighbors:
                if key != other:
                    adjacency[key].append((other, fitting))
    frames, directions = {}, {}
    for root in sorted(curves):
        if root in frames:
            continue
        directions[root] = core.unit(core.sub(ends[root][1], ends[root][0]))
        reference = core.frame(*ends[root])
        port = connectors(curves[root])[0]
        axes = (coords(port.CoordinateSystem.BasisX), coords(port.CoordinateSystem.BasisY))
        frames[root] = tuple(core.mul(vector, -1 if core.dot(vector, expected) < 0 else 1)
                             for vector, expected in zip(axes, reference))
        queue = [root]
        while queue:
            parent = queue.pop(0)
            for child, fitting in adjacency[parent]:
                if child in frames:
                    continue
                pc = min(connectors(fitting), key=lambda c: min(c.Origin.DistanceTo(xyz(p)) for p in ends[parent]))
                cc = min(connectors(fitting), key=lambda c: min(c.Origin.DistanceTo(xyz(p)) for p in ends[child]))
                pidx = min((0, 1), key=lambda i: xyz(ends[parent][i]).DistanceTo(pc.Origin))
                cidx = min((0, 1), key=lambda i: xyz(ends[child][i]).DistanceTo(cc.Origin))
                incoming = core.unit(core.sub(ends[parent][pidx], ends[parent][1-pidx]))
                outgoing = core.unit(core.sub(ends[child][1-cidx], ends[child][cidx]))
                axis = core.cross(incoming, outgoing)
                sine = math.sqrt(core.dot(axis, axis))
                cosine = core.dot(incoming, outgoing)
                if cosine < -0.9999:
                    raise ValueError(tr(u'Разворот на 180° требует отдельного участка.', u'A 180 degree turn needs an intermediate segment.'))
                def rotate(vector):
                    if sine < 1e-8:
                        return vector
                    normal = core.mul(axis, 1 / sine)
                    return core.add(core.add(core.mul(vector, cosine), core.mul(core.cross(normal, vector), sine)),
                                    core.mul(normal, core.dot(normal, vector) * (1 - cosine)))
                frames[child] = tuple(rotate(vector) for vector in frames[parent])
                directions[child] = outgoing
                queue.append(child)
    return ends, frames


def _junctions(curves, fittings, shifted):
    nodes = []
    processed = set()
    for fitting in fittings.values():
        if eid(fitting.Id) in processed:
            continue
        members = fitting_members(fitting)
        processed.update(members)
        neighbors = connected_curves(fitting)
        if len(neighbors) not in (2, 3, 4):
            raise ValueError(tr(u'Не поддерживается деталь {}: требуется 2–4 патрубка.',
                                u'Unsupported fitting {}: expected 2–4 ports.').format(eid(fitting.Id)))
        pairs = []
        for key in neighbors:
            source = curves[key]
            port = min([c for member in members.values() for c in connectors(member)],
                       key=lambda c: min(c.Origin.DistanceTo(source.Location.Curve.GetEndPoint(i)) for i in (0, 1)))
            index = min((0, 1), key=lambda i: port.Origin.DistanceTo(source.Location.Curve.GetEndPoint(i)))
            pairs.append((key, index))
        intersection = None
        for i in range(len(pairs)):
            for j in range(i+1, len(pairs)):
                ak, ai = pairs[i]
                bk, bi = pairs[j]
                da = core.sub(shifted[ak][1], shifted[ak][0])
                db = core.sub(shifted[bk][1], shifted[bk][0])
                if abs(core.dot(core.unit(da), core.unit(db))) < 0.9999:
                    intersection = core.line_intersection(shifted[ak][ai], da, shifted[bk][bi], db, 0.5/304.8)
                    break
            if intersection is not None:
                break
        if intersection is None:
            ak, ai = pairs[0]
            bk, bi = pairs[1]
            # Reducers keep both original endpoints and get a transition fitting.
            nodes.append((pairs, core.mul(core.add(shifted[ak][ai], shifted[bk][bi]), 0.5)))
            continue
        for key, index in pairs:
            line = shifted[key]
            direction = core.unit(core.sub(line[1], line[0]))
            distance = core.cross(core.sub(intersection, line[0]), direction)
            if math.sqrt(core.dot(distance, distance)) > 0.5/304.8:
                raise ValueError(tr(u'Смещения лотков не сходятся в детали {}. Разделите трассу на участки.',
                                    u'Tray offsets do not meet in fitting {}. Split the run into sections.').format(eid(fitting.Id)))
            line[index] = intersection
        nodes.append((pairs, intersection))
    # Direct curve-to-curve connections (without a family fitting).
    seen = set()
    for key, curve in curves.items():
        for port in connectors(curve):
            for ref in port.AllRefs:
                other = eid(ref.Owner.Id)
                pair = tuple(sorted((key, other)))
                if other not in curves or other == key or pair in seen:
                    continue
                seen.add(pair)
                i = min((0, 1), key=lambda n: curve.Location.Curve.GetEndPoint(n).DistanceTo(port.Origin))
                j = min((0, 1), key=lambda n: curves[other].Location.Curve.GetEndPoint(n).DistanceTo(ref.Origin))
                point = core.line_intersection(shifted[key][i], core.sub(shifted[key][1], shifted[key][0]),
                                               shifted[other][j], core.sub(shifted[other][1], shifted[other][0]), 0.5/304.8)
                shifted[key][i], shifted[other][j] = point, point
                nodes.append(([(key, i), (other, j)], point))
    return nodes


def add_trays(doc, elements, fallback, tray_type=None):
    # Newly created contents always use the current choice, even for old boxes.
    workset_id = resolve_workset(doc, fallback.get('tray_workset_name', ''))
    curves, fittings = resolve_route(elements)
    if not curves:
        raise ValueError(tr(u'Выберите короб или его соединительные детали.', u'Select an enclosure or its fittings.'))
    configs = {}
    for key, curve in curves.items():
        if not isinstance(curve.Location.Curve, DB.Line):
            raise ValueError(tr(u'Поддерживаются прямые участки с соединительными деталями.', u'Use straight segments connected by fittings.'))
        metadata = read_data(curve)
        configured_type = doc.GetElement(fallback['box_type_uid']) if fallback.get('box_type_uid') else None
        if not metadata and (configured_type is None or curve.GetTypeId() != configured_type.Id):
            raise ValueError(tr(u'Участок {} не относится к типу короба из настроек.',
                                u'Segment {} does not use the configured enclosure type.').format(key))
        configs[key] = copy.deepcopy(metadata['settings'] if metadata else fallback)
        if configs[key]['product'] == 'FIREBOX':
            raise ValueError(tr(u'В FIREBOX кабельные линии укладываются в свободное пространство. Команда «Лотки в короб» предназначена для ОСК.',
                                u'FIREBOX contains cable lines in free space. The Trays in enclosure command is intended for OSK.'))
        configs[key]['inside_flag_param'] = fallback['inside_flag_param']
        configs[key]['enclosure_note_param'] = fallback['enclosure_note_param']
        for index, row in enumerate(configs[key]['trays']):
            uid = row.get('tray_type_uid')
            if not uid and index < len(fallback.get('trays', [])):
                uid = fallback['trays'][index].get('tray_type_uid')
            uid = uid or configs[key].get('tray_type_uid') or fallback.get('tray_type_uid') or (tray_type.UniqueId if tray_type is not None else '')
            element_type = doc.GetElement(uid) if uid else None
            if not isinstance(element_type, CableTrayType):
                raise ValueError(tr(u'Выберите тип для лотка №{} в настройках.',
                                    u'Select the type for tray #{} in settings.').format(index+1))
            row['tray_type_uid'] = uid
        if metadata and metadata.get('tray_ids'):
            if any(doc.GetElement(uid) is not None for uid in metadata['tray_ids']):
                raise ValueError(tr(u'В коробе {} уже созданы лотки. Повторная вставка остановлена.',
                                    u'Enclosure {} already has generated trays. Duplicate insertion stopped.').format(key))
        if not core.fits(*(dimensions(curve) + (configs[key],))):
            raise ValueError(tr(u'Короб {} меньше расчётного сечения. Измените размеры или настройки.',
                                u'Enclosure {} is smaller than the required section. Resize it or edit settings.').format(key))
    signature = lambda settings: (settings['product'], settings['rating'], settings['arrangement'],
                                  settings['gap_mm'], settings['clearance_mm'], settings['trays'],
                                  settings.get('support_bottom_mm'), settings.get('wall_configuration', 'closed'),
                                  settings.get('rod_inset_mm', 25), settings.get('rod_to_tray_mm'),
                                  settings.get('top_clearance_mm'), settings.get('_legacy_osk_floor', False))
    sample = configs[next(iter(configs))]
    if any(signature(c) != signature(sample) for c in configs.values()):
        raise ValueError(tr(u'Выберите короба с одинаковым составом лотков, огнестойкостью и конфигурацией стенок.',
                            u'Select enclosures with the same tray layout, fire resistance and wall configuration.'))
    ends, frames = _route_frames(curves, fittings)
    created, by_source = [], dict((key, []) for key in curves)
    section = core.layout(sample)
    for row in section['trays']:
        row_type = doc.GetElement(row['tray_type_uid'])
        shifted = {}
        for key in curves:
            right, up = frames[key]
            port = connectors(curves[key])[0]
            actual_w, actual_h = dimensions(curves[key])
            if not core.section_fits_axes(row, right, up, coords(port.CoordinateSystem.BasisX),
                                          coords(port.CoordinateSystem.BasisY),
                                          actual_w - section['wall_width'], actual_h - section['wall_height'],
                                          cavity_center=(section['cavity_x'], section['cavity_z'])):
                raise ValueError(tr(u'В участке {} повёрнуто сечение короба: лотки выходят за внутренний габарит. Разделите трассу или выровняйте сечения.',
                                    u'Enclosure {} has a rolled cross-section: trays exceed its inner bounds. Split the run or align the sections.').format(key))
            offset = core.add(core.mul(right, row['x']/304.8), core.mul(up, row['z']/304.8))
            shifted[key] = [core.add(p, offset) for p in ends[key]]
        nodes = _junctions(curves, fittings, shifted)
        lane = {}
        for key, source in curves.items():
            # A fitting must not extend a shifted segment through its opposite end.
            if core.dot(core.sub(shifted[key][1], shifted[key][0]), core.sub(ends[key][1], ends[key][0])) <= 0:
                raise ValueError(tr(u'Слишком короткий участок {} для выбранного расположения лотков.',
                                    u'Segment {} is too short for this tray arrangement.').format(key))
            level = source.ReferenceLevel
            lane[key] = create_curve(doc, row_type, None, level.Id, xyz(shifted[key][0]), xyz(shifted[key][1]), row['width'], row['height'])
            assign_workset(lane[key], workset_id)
            align_tray_section(doc, lane[key], xyz(shifted[key][0]), xyz(shifted[key][1]), frames[key][1])
            mark(lane[key], fallback)
            created.append(lane[key])
            by_source[key].append(lane[key].UniqueId)
        doc.Regenerate()
        for pairs, point in nodes:
            fitting = join(doc, [lane[key] for key, _index in pairs], xyz(point))
            if fitting is not None:
                doc.Regenerate()
                for member in fitting_members(fitting).values():
                    assign_workset(member, workset_id)
                    mark(member, fallback)
                    created.append(member)
                    for key, _index in pairs:
                        by_source[key].append(member.UniqueId)
    doc.Regenerate()
    for key, source in curves.items():
        note(source, configs[key])
        write_data(source, dict(version=1, settings=configs[key], tray_ids=by_source[key]))
    for fitting in fittings.values():
        note(fitting, sample)
        write_data(fitting, dict(version=1, settings=sample))
    return created


def _box_settings_for_trays(settings, curves):
    """Build a one-tray enclosure profile from the selected tray route.

    The saved fire-box settings still provide the product, fire rating,
    clearances and type.  The selected route supplies its actual largest
    section, so the reverse operation does not depend on an unrelated tray
    row left in the settings window.
    """
    result = copy.deepcopy(settings)
    widths, heights = zip(*(dimensions(curve) for curve in curves.values()))
    result['trays'] = [dict(width_mm=max(widths), height_mm=max(heights), tray_type_uid='')]
    if result['product'] == 'FIREBOX':
        clearance = core.number(result.get('clearance_mm', 0))
        result['firebox_width_mm'] = max(widths)+2*clearance
        result['firebox_height_mm'] = max(heights)+2*clearance
    return result


def _curve_components(curves, fittings):
    """Return connected curve components, including direct curve links."""
    adjacency = dict((key, set()) for key in curves)
    for fitting in fittings.values():
        keys = [key for key in connected_curves(fitting) if key in curves]
        for key in keys:
            adjacency[key].update(other for other in keys if other != key)
    for key, curve in curves.items():
        for connector in connectors(curve):
            for ref in connector.AllRefs:
                other = eid(ref.Owner.Id)
                if other in curves and other != key:
                    adjacency[key].add(other)
                    adjacency[other].add(key)
    result, seen = [], set()
    for root in sorted(curves):
        if root in seen:
            continue
        queue, component = [root], []
        seen.add(root)
        while queue:
            key = queue.pop(0)
            component.append(key)
            for other in sorted(adjacency[key]):
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        result.append(component)
    return result


def _parallel_component_groups(curves, fittings):
    """Group disconnected, overlapping straight parallel tray runs.

    A selected run may contain more than one curve (for example, a straight
    segment joined to another segment by a reducer or a transition).  The
    previous implementation only considered one-curve components, so two
    parallel runs with their own fittings bypassed the merge and produced one
    enclosure per run.  Components containing a real bend or branch remain
    separate because a single straight enclosure cannot represent them.
    """
    components = _curve_components(curves, fittings)
    ends = dict((key, [coords(curve.Location.Curve.GetEndPoint(i)) for i in (0, 1)])
                for key, curve in curves.items())
    grouped, used = [], set()
    tolerance = 0.5 / 304.8
    candidates = []
    for component in components:
        root = sorted(component)[0]
        root_start, root_end = ends[root]
        root_direction = core.unit(core.sub(root_end, root_start))
        # Only a straight component can be represented by the one-box
        # geometry below.  Bent/branched components continue through the
        # regular route builder, which creates their fittings correctly.
        if any(abs(abs(core.dot(root_direction,
                              core.unit(core.sub(ends[key][1], ends[key][0])))) - 1.0) > 1e-5
               for key in component if key != root):
            continue
        minimum = min(core.dot(point, root_direction)
                      for key in component for point in ends[key])
        maximum = max(core.dot(point, root_direction)
                      for key in component for point in ends[key])
        candidates.append((component, root_direction, minimum, maximum))

    for index, (root_component, root_direction, root_min, root_max) in enumerate(candidates):
        if index in used:
            continue
        group = list(root_component)
        used.add(index)
        for other_index in range(index + 1, len(candidates)):
            if other_index in used:
                continue
            other_component, direction, other_min, other_max = candidates[other_index]
            if abs(abs(core.dot(root_direction, direction)) - 1.0) > 1e-5:
                continue
            other_min = min(core.dot(point, root_direction)
                            for key in other_component for point in ends[key])
            other_max = max(core.dot(point, root_direction)
                            for key in other_component for point in ends[key])
            if min(root_max, other_max) + tolerance < max(root_min, other_min):
                continue
            group.extend(other_component)
            used.add(other_index)
            # Keep growing the covered interval so overlap is transitive:
            # [0, 10] + [5, 15] + [12, 20] is one continuous parallel group.
            root_min = min(root_min, other_min)
            root_max = max(root_max, other_max)
        grouped.append(group)
    return grouped


def _parallel_box_geometry(curves, frames, settings):
    """Return a one-box section and route offset around parallel trays."""
    reference = sorted(curves)[0]
    start, end = [coords(curves[reference].Location.Curve.GetEndPoint(i)) for i in (0, 1)]
    tangent = core.unit(core.sub(end, start))
    box_right, box_up = frames[reference]
    bounds, longitudinal = [], []
    for key, curve in curves.items():
        curve_start, curve_end = [coords(curve.Location.Curve.GetEndPoint(i)) for i in (0, 1)]
        center = core.mul(core.add(curve_start, curve_end), 0.5)
        offset = core.sub(center, start)
        x = core.dot(offset, box_right)
        z = core.dot(offset, box_up)
        row_right, row_up = frames[key]
        half_x = (abs(core.dot(row_right, box_right)) * curve.Width * 304.8 / 2.0 +
                  abs(core.dot(row_up, box_right)) * curve.Height * 304.8 / 2.0)
        half_z = (abs(core.dot(row_right, box_up)) * curve.Width * 304.8 / 2.0 +
                  abs(core.dot(row_up, box_up)) * curve.Height * 304.8 / 2.0)
        bounds.append((x * 304.8 - half_x, x * 304.8 + half_x,
                       z * 304.8 - half_z, z * 304.8 + half_z))
        longitudinal.extend(core.dot(point, tangent) for point in (curve_start, curve_end))
    min_x = min(item[0] for item in bounds)
    max_x = max(item[1] for item in bounds)
    min_z = min(item[2] for item in bounds)
    max_z = max(item[3] for item in bounds)
    result = copy.deepcopy(settings)
    result['arrangement'] = 'horizontal'
    result['gap_mm'] = 0.0
    result['trays'] = [dict(width_mm=max_x-min_x, height_mm=max_z-min_z, tray_type_uid='')]
    if result['product'] == 'FIREBOX':
        clearance = core.number(result.get('clearance_mm', 0))
        result['firebox_width_mm'] = max_x-min_x+2*clearance
        result['firebox_height_mm'] = max_z-min_z+2*clearance
    section = core.layout(result)
    center_x = (min_x + max_x) / 2.0
    center_z = (min_z + max_z) / 2.0 - section['trays'][0]['z']
    first, last = min(longitudinal), max(longitudinal)
    base = start
    route_start = core.add(base, core.mul(tangent, first - core.dot(base, tangent)))
    route_end = core.add(base, core.mul(tangent, last - core.dot(base, tangent)))
    shift = core.add(core.mul(box_right, center_x/304.8), core.mul(box_up, center_z/304.8))
    return (result, section, core.add(route_start, shift), core.add(route_end, shift), reference)


def _create_box_route(doc, curves, fittings, fallback, element_type, system_type, workset_id):
    """Create boxes for one connected route component."""
    settings = _box_settings_for_trays(fallback, curves)
    section = core.layout(settings)
    ends, frames = _route_frames(curves, fittings)
    shifted = dict((key, list(value)) for key, value in ends.items())
    nodes = _junctions(curves, fittings, shifted)
    created, box_by_source = [], {}
    source_ids = [curve.UniqueId for curve in curves.values()]
    for key, source in curves.items():
        width, height = dimensions(source)
        if width > section['cavity_width'] + 0.5 or height > section['cavity_height'] + 0.5:
            raise ValueError(tr(u'Лоток {} не помещается во внутренний габарит короба.',
                                u'Tray {} does not fit inside the enclosure.').format(eid(source.Id)))
        level = source.ReferenceLevel
        box = create_curve(doc, element_type, system_type, level.Id,
                           xyz(shifted[key][0]), xyz(shifted[key][1]),
                           section['width'], section['height'])
        assign_workset(box, workset_id)
        align_tray_section(doc, box, xyz(shifted[key][0]), xyz(shifted[key][1]),
                           # Use the transported route frame.  The raw
                           # connector axis may be reversed (or belong to a
                           # different local orientation after an elbow),
                           # while the shifted endpoints were built from
                           # ``frames`` above.
                           frames[key][1])
        box_by_source[key] = box
        created.append(box)
    doc.Regenerate()
    for pairs, point in nodes:
        fitting = join(doc, [box_by_source[key] for key, _index in pairs], xyz(point))
        if fitting is not None:
            doc.Regenerate()
            for member in fitting_members(fitting).values():
                assign_workset(member, workset_id)
                note(member, settings)
                write_data(member, dict(version=1, settings=settings))
                created.append(member)
    for box in box_by_source.values():
        note(box, settings)
        write_data(box, dict(version=1, settings=settings, tray_ids=source_ids))
    return created


def _create_parallel_box(doc, curves, fallback, element_type, system_type, workset_id):
    """Create one enclosure around disconnected parallel tray segments."""
    ends, frames = _route_frames(curves, {})
    settings, section, start, end, reference = _parallel_box_geometry(curves, frames, fallback)
    source = curves[reference]
    box = create_curve(doc, element_type, system_type, source.ReferenceLevel.Id,
                       xyz(start), xyz(end), section['width'], section['height'])
    assign_workset(box, workset_id)
    align_tray_section(doc, box, xyz(start), xyz(end), frames[reference][1])
    source_ids = [curve.UniqueId for curve in curves.values()]
    note(box, settings)
    write_data(box, dict(version=1, settings=settings, tray_ids=source_ids))
    return [box]


def add_boxes(doc, elements, fallback):
    """Create fire enclosures along selected cable-tray runs.

    Each selected connected run gets an enclosure segment for every tray
    segment and a matching enclosure fitting at every tray junction.
    Disconnected overlapping parallel runs are grouped into one enclosure
    sized around their combined cross-section. The original trays and all
    fittings participating in the run are marked as OKK elements together.
    """
    workset_id = resolve_workset(doc, fallback.get('box_workset_name', ''))
    curves, fittings = resolve_route(elements)
    curves = dict((key, curve) for key, curve in curves.items() if isinstance(curve, CableTray))
    if not curves:
        raise ValueError(tr(u'Выберите кабельные лотки или их соединительные детали.',
                            u'Select cable trays or their fittings.'))
    if any(not isinstance(curve.Location.Curve, DB.Line) for curve in curves.values()):
        raise ValueError(tr(u'Используйте прямые участки лотков, соединённые деталями.',
                            u'Use straight tray segments connected by fittings.'))
    element_type = doc.GetElement(fallback.get('box_type_uid')) if fallback.get('box_type_uid') else None
    if element_type is None or not isinstance(element_type, (CableTrayType, DuctType)):
        raise ValueError(tr(u'Выберите тип короба в настройках (Shift+клик).',
                            u'Select an enclosure type in settings (Shift+click).'))
    system_type = doc.GetElement(fallback.get('system_type_uid')) if fallback.get('system_type_uid') else None
    created = []
    components = _curve_components(curves, fittings)
    parallel_groups = [group for group in _parallel_component_groups(curves, fittings) if len(group) > 1]
    parallel_keys = set(key for group in parallel_groups for key in group)
    for group in parallel_groups:
        group_curves = dict((key, curves[key]) for key in group)
        created.extend(_create_parallel_box(doc, group_curves, fallback,
                                            element_type, system_type, workset_id))
    for component in components:
        if any(key in parallel_keys for key in component):
            continue
        group_curves = dict((key, curves[key]) for key in component)
        group_fittings = dict((key, fitting) for key, fitting in fittings.items()
                              if any(eid(curve.Id) in group_curves
                                     for curve in connected_curves(fitting).values()))
        created.extend(_create_box_route(doc, group_curves, group_fittings, fallback,
                                         element_type, system_type, workset_id))
    # Mark both explicitly selected details and the complete connected route.
    marked = {}
    for element in list(curves.values()) + list(fittings.values()):
        marked[eid(element.Id)] = element
    for element in marked.values():
        mark(element, fallback)
    return created


def geometry_solids(element):
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    result = []

    def visit(objects):
        if objects is None:
            return
        for obj in objects:
            if isinstance(obj, DB.Solid) and obj.Volume > 1e-9:
                result.append(obj)
            elif isinstance(obj, DB.GeometryInstance):
                visit(obj.GetInstanceGeometry())
    visit(element.get_Geometry(options))
    return result


def nearby_enclosures(doc, settings, volume_provider=None):
    """Shared recognition and broad phase. Marking requires real material solids."""
    configured = doc.GetElement(settings['box_type_uid']) if settings.get('box_type_uid') else None
    boxes = {}
    types = {}
    for cat in CURVE_CATS + FITTING_CATS:
        for el in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
            tid = el.GetTypeId()
            if tid not in types:
                label = type_label(doc.GetElement(tid)).lower().replace('_', ' ')
                types[tid] = ((configured is not None and tid == configured.Id) or
                              any(token in label for token in _BOX_LABELS))
            if types[tid] or read_data(el):
                boxes[eid(el.Id)] = el
    if not boxes and volume_provider:
        return boxes, {}
    if not boxes:
        raise ValueError(tr(u'Короба не найдены. Проверьте тип короба. Отметки сохранены.',
                            u'No enclosures found. Check the enclosure type. Flags are unchanged.'))
    # Resolve only fittings belonging to enclosure curves. An explicit fitting
    # must never pull ordinary adjacent tray runs into the enclosure set.
    curves = [el for el in boxes.values() if in_categories(el, CURVE_CATS)]
    _, fittings = resolve_route(curves)
    boxes.update(fittings)
    cats = List[DB.BuiltInCategory]()
    cats.Add(CURVE_CATS[1])
    cats.Add(FITTING_CATS[1])
    tray_filter = DB.ElementMulticategoryFilter(cats)
    nearby = {}
    for key, box in boxes.items():
        bounds = box.get_BoundingBox(None)
        if volume_provider:
            volumes = volume_provider(box)
            if not volumes:
                continue
        else:
            volumes = geometry_solids(box)
        if bounds is None or not volumes:
            raise ValueError(tr(u'Нет геометрии короба {}.', u'Missing enclosure geometry: {}.').format(key))
        region = DB.BoundingBoxIntersectsFilter(DB.Outline(bounds.Min, bounds.Max))
        ids = (DB.FilteredElementCollector(doc).WherePasses(tray_filter)
               .WhereElementIsNotElementType().WherePasses(region).ToElementIds())
        for element_id in ids:
            nearby.setdefault(eid(element_id), []).extend(volumes)

    return boxes, nearby


def mark_targets(doc, settings, progress=None, list_trays=False):
    """Return flag changes, or all intersecting trays paired with True in read-only list mode."""
    from lowlife.cable_tray import find_trays_and_fittings
    from lowlife.opening_tasks_neighbors import overlaps_volume
    from lowlife.ss1_easy_settings import is_yes_no_param

    trays = find_trays_and_fittings(doc)
    boxes, nearby = nearby_enclosures(doc, settings)
    changes = []
    name = None if list_trays else settings['inside_flag_param'].strip()
    for index, element in enumerate(trays):
        if progress is not None and index % 50 == 0:
            progress.update_progress(index, len(trays))
            if progress.cancelled:
                raise OperationCanceledException()
        key = eid(element.Id)
        if key in boxes:
            continue
        if list_trays:
            if not in_categories(element, (CURVE_CATS[1],)):
                continue
            checked = False  # Include every hit regardless of the stored flag.
        else:
            params = element.GetParameters(name)
            if (len(params) != 1 or params[0].StorageType != DB.StorageType.Integer
                    or not is_yes_no_param(params[0])):
                raise ValueError(tr(u'Проверьте параметр Да/Нет «{}» у элемента {}.',
                                    u'Check Yes/No parameter "{}" on element {}.').format(name, key))
            checked = bool(params[0].AsInteger())
        if key not in nearby and not checked:
            continue
        solids = geometry_solids(element)
        if not solids:
            raise ValueError(tr(u'Нет геометрии элемента {}.', u'Missing element geometry: {}.').format(key))
        try:
            inside = any(overlaps_volume(s, v, retry_scaled=True)
                         for s in solids for v in nearby.get(key, ()))
        except Exception:
            raise ValueError(tr(u'Не удалось проверить пересечение элемента {} с ОКК.',
                                u'Could not check enclosure intersection for element {}.').format(key))
        if checked != inside:
            changes.append((element, inside))
    return changes


def editable_marks(doc, changes):
    """Check only changed flags, just before starting the transaction."""
    allowed, skipped = [], {}
    for element, inside in changes:
        reason = worksharing_conflict(doc, element)
        if reason:
            skipped.setdefault(reason, []).append(int(eid(element.Id)))
        else:
            allowed.append((element, inside))
    return allowed, skipped


def _mark_summary(changes, skipped):
    added = sum(inside for element, inside in changes)
    message = tr(u'ОКК. Установлено отметок: {}. Снято: {}.',
                 u'Enclosure flags set: {}. Cleared: {}.').format(added, len(changes) - added)
    if skipped:
        reasons = (
            ('deleted', tr(u'Удалены из хранилища', u'Deleted in central')),
            ('updated', tr(u'Изменены в хранилище', u'Updated in central')),
            ('owned', tr(u'Заняты другими пользователями', u'Owned by other users')))
        for reason, label in reasons:
            ids = skipped.get(reason)
            if ids:
                message += u'\n{} ({}): {}'.format(label, len(ids), u', '.join(map(unicode, sorted(ids))))
        message += tr(u'\nЗагрузите последние изменения и повторите проверку, когда элементы будут доступны.',
                      u'\nReload Latest and run the check again when the elements are available.')
    forms.alert(message)


def select_enclosed_trays(uidoc, hits):
    from lowlife.fire_box_tray_window import show

    rows = [(int(eid(el.Id)), type_name(el), el.UniqueId) for el, _inside in hits]
    show(uidoc.Document, sorted(rows))


def draw(doc, uidoc, settings):
    from lowlife.fire_boxes_placement import start
    return start(doc, uidoc, settings)


def run(doc, uidoc, action):
    from pyrevit import EXEC_PARAMS
    from lowlife import fire_boxes_ui
    settings = cfg.load()
    try:
        if EXEC_PARAMS.config_mode:
            if action == 'box':
                fire_boxes_ui.show(doc, settings)
                return
            fire_boxes_ui.show(doc)
            return
        if action in ('box', 'mark') and not settings.get('inside_flag_param', '').strip():
            flag_name = _choose_inside_flag(doc, checkbox=(action == 'mark'))
            if not flag_name:
                return
            if not cfg.STORE.update({'inside_flag_param': flag_name}):
                return
            settings['inside_flag_param'] = flag_name
        if action == 'draw' or (action == 'add' and
                                 (not settings.get('box_type_uid') or doc.GetElement(settings['box_type_uid']) is None)):
            settings = fire_boxes_ui.show(doc, settings)
            if settings is None:
                return
        if action == 'add' and not settings.get('inside_flag_param'):
            settings = fire_boxes_ui.show(doc)
            if settings is None:
                return
        if action == 'draw':
            draw(doc, uidoc, settings)
            return  # The native command begins after this API context returns.
        else:
            if action in ('mark', 'list_trays'):
                with forms.ProgressBar(title=tr(u'Проверка содержимого короба', u'Checking enclosure contents'),
                                       cancellable=True) as progress:
                    changes = mark_targets(doc, settings, progress, list_trays=(action == 'list_trays'))
                if action == 'list_trays':
                    select_enclosed_trays(uidoc, changes)
                    return
                if not changes:
                    forms.alert(tr(u'Отметки ОКК актуальны.', u'Enclosure flags are up to date.'))
                    return
                changes, skipped = editable_marks(doc, changes)
                if not changes:
                    _mark_summary(changes, skipped)
                    return
            else:
                selected = pick(uidoc, cable_trays_only=(action == 'box'))
                if not selected:
                    return
                if action == 'add' and any(not row.get('tray_type_uid') for row in settings['trays']):
                    settings = fire_boxes_ui.show(doc, settings)
                    if settings is None:
                        return
            transaction_name = (tr(u'Короб на лотки', u'Enclosure on trays') if action == 'box' else
                                tr(u'Лотки в огнезащитном коробе', u'Trays in fire enclosure'))
            transaction = DB.Transaction(doc, transaction_name)
            transaction.Start()
            try:
                if action == 'add':
                    created = add_trays(doc, selected, settings)
                elif action == 'box':
                    created = add_boxes(doc, selected, settings)
                else:
                    for element, inside in changes:
                        mark(element, settings, inside)
                if transaction.Commit() != DB.TransactionStatus.Committed:
                    if action == 'mark':
                        raise ValueError(tr(u'Запись отметок ОКК отменена. Загрузите последние изменения и проверьте доступ к элементам.',
                                            u'Enclosure flag changes rolled back. Reload Latest and check element ownership.'))
                    raise ValueError(tr(u'Revit отменил операцию.', u'Revit rolled back the operation.'))
            except Exception:
                if transaction.GetStatus() == DB.TransactionStatus.Started:
                    transaction.RollBack()
                raise
        if action == 'mark':
            _mark_summary(changes, skipped)
            return
        if created:
            uidoc.Selection.SetElementIds(List[DB.ElementId]([e.Id for e in created]))
            forms.alert(tr(u'Готово. Элементов: {}.', u'Done. Elements: {}.').format(len(created)))
    except OperationCanceledException:
        return
    except Exception as exc:
        script.get_logger().exception('Fire enclosure operation failed')
        forms.alert(tr(u'Операция не выполнена:\n{}\n\nПроверьте настройки типов, соединительных деталей и параметров.',
                       u'Operation failed:\n{}\n\nCheck type, fitting and parameter settings.').format(exc))
