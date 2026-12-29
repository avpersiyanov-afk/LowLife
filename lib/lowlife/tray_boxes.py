# -*- coding: utf-8 -*-
u"""
Кнопка «Создать боксы на пересечениях» (Tools.panel/TrayOpeningBoxes) — Revit-часть.
Чистая геометрия (размеры, поворот) — tray_boxes_core.py, настройки —
tray_boxes_settings.py.

Расстановка координационных боксов по прямым коммуникациям. Геометрия
и запись размеров общие с ВИС. Для наклонных конструкций ручная команда
может рассчитывать габарит непосредственно по пересечению тел.

В «Комментарии» нового бокса пишется имя пользователя Revit, дата и время
создания («ivanov 05.03.2026 09:07»).

Размеры пишутся в параметры экземпляра; если параметр — параметр типа,
создаётся (или берётся уже созданный) типоразмер «<тип> ШxГxВ».

Повторный запуск обновляет собственные координационные боксы.
Старые и чужие экземпляры используются только для поиска дубликатов.

Семейство бокса — без основы (на уровне) или на рабочей плоскости; на
основе грани/стены не поддерживается. Вызывать внутри открытой транзакции.
"""

from lowlife.element_ids import id_value
try:
    unicode
except NameError:
    unicode = str

import math
from lowlife.i18n import source_text, tr
from lowlife.slab_marks_core import BoxGrid
from datetime import datetime

from Autodesk.Revit.DB import (
    BuiltInCategory, BuiltInParameter, BoundingBoxIntersectsFilter, ElementMulticategoryFilter,
    ElementTransformUtils, Family, FamilyInstance, FamilyPlacementType,
    FilteredElementCollector, FilteredWorksetCollector, GeometryInstance, Level, Line, PlanarFace, CylindricalFace, LocationCurve, LocationPoint,
    Opening, Options, Outline, RevitLinkInstance, Transform, Solid, SolidCurveIntersectionOptions, StorageType,
    ViewDetailLevel, WorksetKind, XYZ, SubTransaction, TransactionStatus,
    BooleanOperationsUtils, BooleanOperationsType, CurveLoop, GeometryCreationUtilities,
)
from Autodesk.Revit.DB.Structure import StructuralType
from System.Collections.Generic import List

from lowlife import tray_boxes_core as core
from lowlife import opening_levels_core, opening_tasks_core as tasks
from lowlife import tray_boxes_settings as cfg
from lowlife.scs import safe_element_name
from lowlife.params import get_string_param, set_string_param

FT_TO_MM = 304.8

# Уже стоящий бокс считается тем же, если его точка вставки ближе этого.
SAME_BOX_MM = 30.0

# Пересечения оси с телом короче этого — касание, а не проход насквозь.
MIN_CROSSING_MM = 1.0


def mm(value_ft):
    return value_ft * FT_TO_MM


def ft(value_mm):
    return float(value_mm) / FT_TO_MM


def _t(p):
    return (p.X, p.Y, p.Z)


def _xyz(t):
    return XYZ(t[0], t[1], t[2])


_id_int = id_value


# ------------------------------------------------------------
# Семейство бокса
# ------------------------------------------------------------

def find_box_types(doc, settings):
    u"""Загруженные типы бокса: семейство — по словам box_family_words,
    тип — по box_type_words. [(подпись, FamilySymbol)] по подписи."""
    family_words = core.split_words(settings.get("box_family_words"))
    type_words = core.split_words(settings.get("box_type_words"))
    result = []
    for family in FilteredElementCollector(doc).OfClass(Family):
        family_name = safe_element_name(family) or u""
        if not core.name_has(family_name, family_words):
            continue
        for sid in family.GetFamilySymbolIds():
            symbol = doc.GetElement(sid)
            type_name = safe_element_name(symbol) or u""
            if symbol is not None and core.name_has(type_name, type_words):
                result.append((u"{} : {}".format(family_name, type_name), symbol))
    result.sort(key=lambda item: item[0].lower())
    return result


def find_box_worksets(doc, settings):
    u"""Пользовательские рабочие наборы, в имени которых есть слово из
    box_workset_words, по имени. Пустой список — модель без рабочих наборов
    или слова не заданы (тогда боксы — в активном рабочем наборе)."""
    words = core.split_words(settings.get("box_workset_words"))
    if not doc.IsWorkshared or not words:
        return []
    worksets = [w for w in FilteredWorksetCollector(doc).OfKind(WorksetKind.UserWorkset)
                if core.name_has(w.Name, words)]
    worksets.sort(key=lambda w: w.Name.lower())
    return worksets


def placement_supported(symbol):
    placement = symbol.Family.FamilyPlacementType
    return placement in (FamilyPlacementType.OneLevelBased,
                         FamilyPlacementType.WorkPlaneBased)


# ------------------------------------------------------------
# Пересечения лотка со стенами и перекрытиями
# ------------------------------------------------------------

class Crossing(object):
    u"""Отрезок оси лотка внутри стены/перекрытия (координаты модели)."""

    def __init__(self, kind, start, end, host, link, wall_dir=None):
        self.kind = kind
        self.start = start
        self.end = end
        self.host = host
        self.link = link
        self.wall_dir = wall_dir

    def center(self):
        return tuple((a + b) / 2.0 for a, b in zip(self.start, self.end))

    def length(self):
        return math.sqrt(sum((a - b) ** 2 for a, b in zip(self.start, self.end)))

    def host_label(self):
        name = safe_element_name(self.host) or u""
        where = safe_element_name(self.link) if self.link is not None else tr(u"модель")
        return u"{} (Id {}, {})".format(name, _id_int(self.host.Id), where)


def _host_categories(settings,include_roofs=False):
    hosts = settings.get("box_hosts")
    cats = []
    if hosts in (cfg.HOSTS_ALL, cfg.HOSTS_WALLS):
        cats.append(BuiltInCategory.OST_Walls)
    if hosts in (cfg.HOSTS_ALL, cfg.HOSTS_FLOORS):
        cats.append(BuiltInCategory.OST_Floors)
        if include_roofs:cats.append(BuiltInCategory.OST_Roofs)
    return cats


def _solids(element, options, strict=False):
    """Read cut instance geometry. In strict mode reject partial solid coverage."""
    if strict:
        from Autodesk.Revit.DB import Mesh
    result = []

    def walk(geometry):
        if geometry is None:
            if strict:
                raise ValueError(tr(u"Нет геометрии элемента #{}",
                                    u"No geometry for element #{}").format(element.Id))
            return
        for obj in geometry:
            if isinstance(obj, Solid):
                volume = obj.Volume
                if strict and (not (0 <= volume < float("inf")) or
                               (volume == 0 and obj.Faces.Size)):
                    raise ValueError(tr(u"Некорректное тело элемента #{}",
                                        u"Invalid solid for element #{}").format(element.Id))
                if volume > (0 if strict else 1e-9):
                    result.append(obj)
            elif isinstance(obj, GeometryInstance):
                walk(obj.GetInstanceGeometry())
            elif strict and isinstance(obj, Mesh) and obj.NumTriangles:
                raise ValueError(tr(u"Невозможно проверить сетку элемента #{}",
                                    u"Cannot check mesh for element #{}").format(element.Id))

    walk(element.get_Geometry(options))
    return result


def _outline(points):
    xs = [p.X for p in points]
    ys = [p.Y for p in points]
    zs = [p.Z for p in points]
    return Outline(XYZ(min(xs), min(ys), min(zs)), XYZ(max(xs), max(ys), max(zs)))


def _box_points(bbox):
    pts = []
    for x in (bbox.Min.X, bbox.Max.X):
        for y in (bbox.Min.Y, bbox.Max.Y):
            for z in (bbox.Min.Z, bbox.Max.Z):
                pts.append(bbox.Transform.OfPoint(XYZ(x, y, z)))
    return pts


def _wall_direction(wall, point):
    loc = wall.Location
    if not isinstance(loc, LocationCurve):
        return None
    curve = loc.Curve
    if isinstance(curve, Line):
        return curve.Direction
    try:
        projected = curve.Project(point)
        return curve.ComputeDerivatives(projected.Parameter, False).BasisX.Normalize()
    except Exception:
        return None


class _Source(object):
    u"""Документ, где искать стены/перекрытия: сама модель или связь."""

    def __init__(self, doc, link=None):
        self.doc = doc
        self.link = link
        self.transform = link.GetTotalTransform() if link is not None else None
        self.inverse = self.transform.Inverse if link is not None else None
        self._solids = {}
        self._horizontal = {}
        self._wall_openings = {}
        self._wall_faces = {}
        self.kr = link is not None and core.is_architecture_or_structure_model(doc.Title, structural_only=True)
        self._host_indexes = {}
        self._host_queries = {}
        self._host_filters = {}

    def to_local(self, p):
        return self.inverse.OfPoint(p) if self.inverse is not None else p

    def to_model(self, p):
        return self.transform.OfPoint(p) if self.transform is not None else p

    def to_model_vector(self, v):
        return self.transform.OfVector(v) if self.transform is not None else v

    def solids(self, element, options, strict=False):
        key = (_id_int(element.Id), strict)
        if key not in self._solids:
            self._solids[key] = _solids(element, options, strict=True) if strict else _solids(element, options)
        return self._solids[key]

    def wall_faces(self, wall, axis, options):
        """Normal limits of a straight wall in the source document, independent of location line."""
        key = (wall.UniqueId, tuple(axis))
        if key not in self._wall_faces:
            normal = XYZ(-axis[1], axis[0], 0)
            values = [mm(p.DotProduct(normal)) for s in self.solids(wall, options)
                      for edge in s.Edges for p in edge.Tessellate()]
            self._wall_faces[key] = (min(values), max(values)) if values else None
        return self._wall_faces[key]

    def wall_openings(self, wall, axis, options):
        """Actual door heads and native rectangular cuts in model coordinates."""
        key = (_id_int(wall.Id), tuple(axis))
        if key in self._wall_openings:
            return self._wall_openings[key]
        from lowlife.parking_marks import solid_faces
        from lowlife.skud_door_placement import _door_point
        openings, doors, heads = [], {}, {}
        for eid in wall.FindInserts(True, False, False, False):
            insert = self.doc.GetElement(eid)
            if not tasks.in_primary_model(insert):
                continue
            if isinstance(insert, Opening) and insert.IsRectBoundary:
                points = [self.to_model(p) for p in insert.BoundaryRect]
                xs = [core._dot(_t(p), axis) for p in points]
                zs = [p.Z for p in points]
                openings.append((min(xs), max(xs), min(zs), max(zs), _id_int(eid)))
            elif (isinstance(insert, FamilyInstance) and insert.Category is not None and
                  _id_int(insert.Category.Id) == int(BuiltInCategory.OST_Doors)):
                doors[_id_int(eid)] = insert
        if doors:
            # Door symbols and swing arcs can be wider than the actual wall cut.
            for solid in self.solids(wall, options):
                for part in solid_faces(solid, self.transform or Transform.Identity):
                    if part.up:
                        continue
                    for eid in wall.GetGeneratingElementIds(part.face):
                        door_id = _id_int(eid)
                        if door_id not in doors:
                            continue
                        xs = [core._dot(_t(self.to_model(p)), axis)
                              for loop in part.face.EdgeLoops for edge in loop for p in edge.Tessellate()]
                        if xs:
                            heads.setdefault(door_id, []).append((min(xs), max(xs), part.z))
        missing = []
        for door_id, door in doors.items():
            origin = _door_point(door)
            if not heads.get(door_id) or origin is None:
                missing.append(door_id)
                continue
            faces = heads[door_id]
            openings.append((min(f[0] for f in faces), max(f[1] for f in faces),
                             self.to_model(origin).Z, max(f[2] for f in faces), door_id))
        self._wall_openings[key] = (openings, missing)
        return openings, missing

    def hosts(self,categories,outline):
        """Native quick queries first; batch-local bounds index for large runs."""
        from lowlife.opening_tasks_core import in_primary_model
        key=tuple(sorted(int(c) for c in categories))
        if key not in self._host_filters:
            self._host_filters[key]=ElementMulticategoryFilter(List[BuiltInCategory](categories))
        category_filter=self._host_filters[key]
        self._host_queries[key]=self._host_queries.get(key,0)+1
        if key not in self._host_indexes and self._host_queries[key]>=128:
            grid=BoxGrid(cell=ft(5000))
            for host in FilteredElementCollector(self.doc).WherePasses(category_filter).WhereElementIsNotElementType():
                if not in_primary_model(host):
                    continue
                bounds=host.get_BoundingBox(None)
                if bounds is None:
                    continue
                points=_box_points(bounds)
                low=XYZ(min(p.X for p in points),min(p.Y for p in points),min(p.Z for p in points))
                high=XYZ(max(p.X for p in points),max(p.Y for p in points),max(p.Z for p in points))
                grid.add((host,low.Z,high.Z),(low.X,low.Y,high.X,high.Y))
            self._host_indexes[key]=grid
        if key not in self._host_indexes:
            candidates=FilteredElementCollector(self.doc).WherePasses(category_filter).WherePasses(
                BoundingBoxIntersectsFilter(outline)).WhereElementIsNotElementType()
            return [el for el in candidates if in_primary_model(el)]
        low,high=outline.MinimumPoint,outline.MaximumPoint
        eps=1e-9
        return [host for host,z0,z1 in self._host_indexes[key].overlapping(
                    (low.X-eps,low.Y-eps,high.X+eps,high.Y+eps))
                if z0<=high.Z+eps and z1>=low.Z-eps]

    def horizontal_host(self,element,options):
        """Cache the fast path: one flat slab between two horizontal faces."""
        key=_id_int(element.Id)
        if key not in self._horizontal:
            levels=set()
            flat=True
            for solid in self.solids(element,options):
                for face in solid.Faces:
                    if not isinstance(face,PlanarFace):
                        if isinstance(face,CylindricalFace) and abs(self.to_model_vector(face.Axis).Z)>1.0-1e-8:continue
                        flat=False;break
                    normal=self.to_model_vector(face.FaceNormal)
                    if abs(normal.Z)>1.0-1e-8 and abs(normal.X)<1e-10 and abs(normal.Y)<1e-10:
                        levels.add(round(self.to_model(face.Origin).Z,6))
                    elif abs(normal.Z)>1e-8:
                        flat=False;break
                if not flat:break
            self._horizontal[key]=flat and len(levels)==2
        return self._horizontal[key]


def sources(doc, settings):
    u"""Где искать стены/перекрытия — по настройке «Модель»: эта модель,
    она же со всеми связями или все экземпляры одной связи (по имени файла)."""
    chosen = settings.get("box_source_model") or cfg.SOURCE_ALL
    result = [_Source(doc)] if chosen in (cfg.SOURCE_HOST, cfg.SOURCE_ALL) else []
    if chosen == cfg.SOURCE_HOST:
        return result
    for link in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
        link_doc = link.GetLinkDocument()
        if link_doc is None:
            continue
        if chosen == cfg.SOURCE_ALL or link_doc.Title == chosen:
            result.append(_Source(link_doc, link))
    return result


def tray_crossings(tray, srcs, categories, options):
    u"""Пересечения оси коммуникации с конструкциями всех источников."""
    loc = tray.Location
    if not isinstance(loc, LocationCurve) or not isinstance(loc.Curve, Line):
        return []
    axis = loc.Curve
    start = axis.GetEndPoint(0)
    direction = axis.Direction
    bbox = tray.get_BoundingBox(None)
    if bbox is None:
        return []
    corners = _box_points(bbox)
    min_len = ft(MIN_CROSSING_MM)

    result = []
    curve_options=SolidCurveIntersectionOptions()
    try:
        for src in srcs:
            local_axis = axis.CreateTransformed(src.inverse) if src.inverse is not None else axis
            outline = _outline([src.to_local(p) for p in corners])
            hosts = src.hosts(categories,outline)
            for host in hosts:
                spans = []
                for solid in src.solids(host, options):
                    try:
                        hit = solid.IntersectWithCurve(local_axis, curve_options)
                    except Exception:
                        continue
                    try:
                        for i in range(hit.SegmentCount):
                            seg = hit.GetCurveSegment(i)
                            try:
                                a = src.to_model(seg.GetEndPoint(0))
                                b = src.to_model(seg.GetEndPoint(1))
                                spans.append((a.Subtract(start).DotProduct(direction),
                                              b.Subtract(start).DotProduct(direction)))
                            finally:
                                seg.Dispose()
                    finally:
                        hit.Dispose()
                is_wall = _id_int(host.Category.Id) == int(BuiltInCategory.OST_Walls)
                for a, b in core.merge_intervals(spans, ft(1.0)):
                    if b - a < min_len:
                        continue
                    pa = start.Add(direction.Multiply(a))
                    pb = start.Add(direction.Multiply(b))
                    wall_dir = None
                    if is_wall:
                        mid_local = src.to_local(pa.Add(pb).Divide(2.0))
                        local_dir = _wall_direction(host, mid_local)
                        if local_dir is None:
                            continue
                        wall_dir = _t(src.to_model_vector(local_dir))
                    result.append(Crossing(core.WALL if is_wall else core.FLOOR,
                                           _t(pa), _t(pb), host, src.link, wall_dir))
    finally:
        curve_options.Dispose()
    return result


def read_size(inst, name):
    p = inst.LookupParameter(name) or inst.Symbol.LookupParameter(name)
    if p is None or p.StorageType != StorageType.Double:
        raise ValueError(tr(u'Нет параметра длины: ',u'Missing length parameter: ') + name)
    return p.AsDouble()


def coalesce_crossings(route, crossings):
    # Layers or voids may split one host into several solid-axis spans.
    # One source/host identity must produce one envelope, not overwrite its own draft.
    groups = {}
    start = route.Location.Curve.GetEndPoint(0)
    direction = route.Location.Curve.Direction
    for crossing in crossings:
        groups.setdefault(crossing.host.UniqueId,[]).append(crossing)
    result = []
    for parts in groups.values():
        distances = [_xyz(p).Subtract(start).DotProduct(direction)
                     for part in parts for p in (part.start,part.end)]
        first = parts[0]
        result.append(Crossing(first.kind,
            _t(start.Add(direction.Multiply(min(distances)))),
            _t(start.Add(direction.Multiply(max(distances)))),
            first.host,first.link,first.wall_dir))
    return result


def scope_bounds(scope):
    """Align the narrow-phase test to the actual edges of a rotated Revit scope box."""
    from Autodesk.Revit.DB import BoundingBoxXYZ
    edges = [edge for edge in scope.get_Geometry(Options()) if isinstance(edge, Line)]
    axis = next((edge.Direction for edge in edges if abs(edge.Direction.Z)<1e-8), None)
    if axis is None:
        raise ValueError(tr(u'Не удалось определить границы области «{}».',
                            u'Cannot read the edges of scope box "{}".').format(safe_element_name(scope)))
    frame = Transform.Identity
    frame.BasisX = axis
    frame.BasisY = XYZ.BasisZ.CrossProduct(axis)
    inverse = frame.Inverse
    local = _outline([inverse.OfPoint(edge.GetEndPoint(i)) for edge in edges for i in (0,1)])
    bounds = BoundingBoxXYZ()
    bounds.Transform = frame
    bounds.Min = local.MinimumPoint
    bounds.Max = local.MaximumPoint
    return bounds


def in_scope(box, settings):
    bounds = settings.get('_opening_scope_bounds')
    return not bounds or any(Outline(b.Min, b.Max).Contains(
        b.Transform.Inverse.OfPoint(_xyz(box.center)), 1e-8) for b in bounds)


def tray_width_direction(tray):
    u"""Направление ширины сечения лотка (BasisX системы координат
    соединителя), иначе — горизонталь поперёк оси."""
    try:
        for connector in tray.ConnectorManager.Connectors:
            return _t(connector.CoordinateSystem.BasisX)
    except Exception:
        pass
    d = tray.Location.Curve.Direction
    return (-d.Y, d.X, 0.0)


def box_for(tray, crossing, settings):
    u"""(Box, None) или (None, причина) — в футах."""
    d = _t(tray.Location.Curve.Direction)
    extra = ft(settings.get("size_extra_mm") or 0.0)
    depth_extra = ft(settings.get("depth_extra_mm") or 0.0)
    slope = settings.get("max_slope_deg") or 0.0
    section_x=getattr(tray,'section_x',None)
    round_section=getattr(tray,'round_section',False)
    if crossing.kind == core.WALL:
        if section_x is not None and hasattr(crossing.host,'CrossSection') and unicode(crossing.host.CrossSection)!='Vertical':
            return None,tr(u'Наклонная стена не поддерживается автоматическим созданием проёма. Требуется ручное решение.',
                           u'A slanted wall cannot be cut automatically. Manual resolution is required.')
        return core.wall_box(crossing.center(), d, crossing.wall_dir, crossing.length(),
                             tray.Width, tray.Height, extra, depth_extra, slope,
                             settings.get("max_wall_angle_deg", 60.0) or 0.0,
                             section_x=section_x,round_section=round_section)
    return core.floor_box(crossing.center(), d, section_x or tray_width_direction(tray), crossing.length(),
                          tray.Width, tray.Height, extra, depth_extra, slope,
                          allow_sloped=section_x is not None,round_section=round_section,
                          align_pipe=round_section and _id_int(tray.Category.Id)==int(BuiltInCategory.OST_PipeCurves))


def needs_vertical_fit(box,crossing,source,options,direction):
    """Validate every member before a group uses its first route for fitting."""
    if box.kind!=core.FLOOR or source.horizontal_host(crossing.host,options):
        return False
    if abs(abs(direction[2])-1.0)>1e-8:
        raise ValueError(tr(u'Для наклонной кровли или плиты пока поддерживается только вертикальная коммуникация.',
                            u'Only vertical routes are supported through sloped roofs or slabs.'))
    return True


def _clip_prism(source, host, options, footprint, direction, length):
    """Clip a source-local profile extruded along a model-space direction."""
    loop=CurveLoop()
    for i in range(4):loop.Append(Line.CreateBound(footprint[i],footprint[(i+1)%4]))
    vector=source.inverse.OfVector(direction) if source.inverse is not None else direction
    prism=GeometryCreationUtilities.CreateExtrusionGeometry(List[CurveLoop]([loop]),vector,length)
    points=[]
    try:
        for solid in source.solids(host,options):
            clipped=None
            try:
                clipped=BooleanOperationsUtils.ExecuteBooleanOperation(solid,prism,BooleanOperationsType.Intersect)
                if clipped is not None and clipped.Volume>1e-9:
                    points.extend(source.to_model(p) for p in _box_points(clipped.GetBoundingBox()))
            except Exception as ex:
                raise ValueError(tr(u'Не удалось рассчитать тело прохода через конструкцию: {}',
                                    u'Could not calculate the passage through the host: {}').format(ex))
            finally:
                if clipped is not None:clipped.Dispose()
    finally:
        prism.Dispose()
    return points


def _clipped_passage(route, crossing, source, options, extra, depth_extra):
    """A conservative rectangular sweep also encloses round and insulated routes."""
    axis = route.Location.Curve
    d = axis.Direction
    x = _xyz(route.section_x).Normalize()
    y = d.CrossProduct(x).Normalize()
    start = axis.GetEndPoint(0)
    footprint = [source.to_local(start.Add(x.Multiply(a * route.Width / 2.0))
                                 .Add(y.Multiply(b * route.Height / 2.0)))
                 for a, b in ((-1,-1), (1,-1), (1,1), (-1,1))]
    points = _clip_prism(source, crossing.host, options, footprint, d, axis.Length)
    orientation = crossing.wall_dir if crossing.kind == core.WALL else route.section_x
    return core.passage_box(crossing.kind, [_t(p) for p in points],
                            orientation, extra, depth_extra)


def open_end_inside(route, host, source, options, near):
    """Distinguish a free end embedded in the host from a joint with a fitting."""
    from lowlife.loi_fill import point_in_solid
    axis = route.Location.Curve
    for i, sign in ((0,-1), (1,1)):
        tip = axis.GetEndPoint(i)
        step = axis.Direction.Multiply(sign * ft(1))
        if not near(tip.Subtract(step)):
            continue
        if any(c.Origin.DistanceTo(tip) < ft(1) and c.IsConnected
               for c in route.ConnectorManager.Connectors):
            continue
        inside = [source.to_local(tip.Add(step.Multiply(side))) for side in (-1,1)]
        if any(all(point_in_solid(s, p, ft(.01)) for p in inside)
               for s in source.solids(host, options)):
            return tr(u'Свободный конец трассы ID {} внутри конструкции. Сквозной проход не подтверждён.',
                      u'Free end of route ID {} inside the host. Through passage unconfirmed.').format(
                          _id_int(route.Id))


def passage(route, crossing, settings, source, options):
    """Common VIS sizing. Only manual coordination can use a non-cuttable envelope."""
    if getattr(route, 'element', None) is not None:
        warning = open_end_inside(route, crossing.host, source, options,
                                  lambda p: min(p.DistanceTo(_xyz(q)) for q in
                                                (crossing.start, crossing.end)) < ft(1.1))
        if warning:
            raise ValueError(warning)
    manual = settings.get('_coordination', False)
    direction = _t(route.Location.Curve.Direction)
    depth = ft(settings.get('depth_extra_mm') or 0)
    inclined = (manual and crossing.kind == core.FLOOR and
                abs(abs(direction[2])-1.0) > 1e-8 and
                not source.horizontal_host(crossing.host, options))
    box, reason = (None, None) if inclined else box_for(route, crossing, settings)
    projected = box is None
    if projected:
        if not manual:
            if reason == core.SKIP_SLOPED:
                reason = tr(u'Ось идёт вдоль конструкции. Проверьте проход вручную.',
                            u'The axis runs along the host. Review the crossing manually.')
            elif reason == core.SKIP_ANGLE:
                reason = tr(u'Угол к нормали стены превышает допустимый. Проверьте проход вручную.',
                            u'Wall crossing angle exceeds the limit. Review manually.')
            raise ValueError(reason)
        if crossing.kind == core.WALL:
            if unicode(getattr(crossing.host, 'CrossSection', 'Vertical')) == 'Vertical':
                wall = core.horizontal(crossing.wall_dir)
                # A riser embedded in a vertical wall has no through passage.
                if wall is None or abs(wall[0]*direction[1] - wall[1]*direction[0]) < 1e-8:
                    raise ValueError(tr(u'Коммуникация идёт вдоль стены.', u'Route runs along the wall.'))
        elif not inclined:
            raise ValueError(tr(u'Коммуникация идёт вдоль плиты.', u'Route runs along the slab.'))
        box = _clipped_passage(route, crossing, source, options,
                               ft(settings.get('size_extra_mm') or 0), depth)
    if not projected:
        needs_vertical_fit(box, crossing, source, options, direction)
    return box, projected


def placement_box(route, crossing, settings, source, options, prepared=None, enlarged=False):
    box, projected = prepared or passage(route, crossing, settings, source, options)
    direction = _t(route.Location.Curve.Direction)
    depth = ft(settings.get('depth_extra_mm') or 0)
    mode = settings.get('opening_increase', 'none')
    if not enlarged and mode != 'none':
        amount = (core.recommended_increase_mm(mm(max(core.opening_sides(box))))
                  if mode == 'auto' else float(mode))
        box = core.enlarge_opening(box, ft(amount))
    # After clipping, fit the upright opening over its full final footprint.
    return fit_vertical_host(box, crossing, source, options, direction, depth,
                             projected=projected)


def fit_vertical_host(box,crossing,source,options,direction,depth_extra,projected=False):
    """Fit an upright box over the final enlarged opening, including slope drift."""
    wall = box.kind == core.WALL
    if not projected and not needs_vertical_fit(box, crossing, source, options, direction):
        return box
    bounds = crossing.host.get_BoundingBox(None)
    if bounds is None:
        raise ValueError(tr(u'Нет геометрии конструкции.', u'Host geometry is missing.'))
    x = box.x_dir
    y = (-x[1], x[0], 0.0)
    z = (0.0, 0.0, 1.0)
    normal, across = (y, z) if wall else (z, y)
    width, span = core.opening_sides(box)
    points = [source.to_model(p) for p in _box_points(bounds)]
    limits = [core._dot(_t(p), normal) for p in points]
    low, high = min(limits)-ft(10), max(limits)+ft(10)
    offset = core._dot(box.center, normal)
    base = [c+(low-offset)*n for c,n in zip(box.center,normal)]
    footprint = [source.to_local(XYZ(*[base[i] + a*width*x[i]/2 + b*span*across[i]/2
                                       for i in range(3)]))
                 for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
    clipped = _clip_prism(source, crossing.host, options, footprint, XYZ(*normal), high-low)
    limits = [core._dot(_t(p), normal) for p in clipped]
    if not limits or max(limits)-min(limits)<=ft(.1):
        raise ValueError(tr(u'В габарите отверстия не найдено тело конструкции.',
                            u'No host body was found inside the opening footprint.'))
    low, high = min(limits), max(limits)
    center = tuple(c + ((low+high)/2-offset)*n for c,n in zip(box.center,normal))
    thickness = high-low
    depth = thickness+depth_extra
    return core.Box(box.kind, center, x, width, depth if wall else span,
                    span if wall else depth, thickness)


# ------------------------------------------------------------
# Расстановка
# ------------------------------------------------------------

def check_opening(box, host, source, options, level):
    warning, check_error = None, None
    if box.kind == core.WALL:
        try:
            openings, missing = source.wall_openings(host, box.x_dir, options)
            if missing:
                check_error = tr(u'Не определены границы дверей с ID {}.',
                                 u'Unknown door cut boundaries for IDs {}.').format(
                                     u', '.join(unicode(i) for i in missing))
            warning = core.opening_alignment_warning(
                box, (op for op in openings if op[3] > level.ProjectElevation), ft(1000))
        except Exception as ex:
            check_error = tr(u'Не удалось проверить проёмы стены — {}',
                             u'Could not verify wall openings — {}').format(ex)
    return warning, check_error


class Result(object):
    def __init__(self):
        self.plans = []
        self.task_plans = []
        self.shifted = []
        self.pages = []
        self.action = "place"
        self.entries = []
        self.by_box = {}
        self.text_labels = 0
        self.conflicts = []
        self.report_hits = {}
        self.opening_conflicts = 0
        self.guidance = []
        self.warnings = []
        self.touched = set()
        self.updated = []
        self.created = []   # (коммуникация, Crossing, бокс)
        self.existing = []  # (коммуникация, Crossing, уже стоящий бокс) — не тронуты
        self.skipped = []   # (коммуникация, Crossing, причина)
        self.failed = []    # (коммуникация, Crossing или None, текст ошибки)
        self.missing_params = set()
        self.filter_errors = []  # (бокс, ошибка записи фильтра)
        self.new_types = []
        self.boxes = []     # (экземпляр, исходный Box) — только новые


class BoxPlacer(object):
    def __init__(self, doc, symbol, settings, workset=None):
        self.doc = doc
        self.workset = workset
        self.comment = core.creation_comment(doc.Application.Username, datetime.now())
        self.symbol = symbol
        self.family = symbol.Family
        self.settings = settings
        from lowlife.opening_levels import Resolver
        self.level_resolver = Resolver(doc)
        self.level_resolver.level_pairs = opening_levels_core.level_pairs(settings.get("opening_level_pairs"))
        self.at_bottom = settings.get("box_origin") == cfg.ORIGIN_BOTTOM
        self.params = [
            ("width", settings.get("box_width_param")),
            ("depth", settings.get("box_depth_param")),
            ("height", settings.get("box_height_param")),
        ]
        family_words = core.split_words(settings.get("box_family_words"))
        from lowlife.opening_tasks_storage import read
        self.manual = settings.get('_coordination', False)
        self.managed = {}
        self.existing = []
        self.positions = core.Positions()
        self.position_name = settings.get('box_position_param')
        recipient = settings.get('opening_recipient', 'KR')
        for inst in FilteredElementCollector(doc).OfClass(FamilyInstance):
            if not isinstance(inst.Location, LocationPoint):
                continue
            candidate = core.name_has(safe_element_name(inst.Symbol.Family), family_words)
            if self.manual and not candidate:
                continue
            data = read(inst) or {}
            key = None
            if self.manual:
                key = core.coordination_key(inst.UniqueId, data)
                if self.position_name or inst.Symbol.Family.Id == self.family.Id:
                    name = self._position_field(inst)
                    if name:
                        self.positions.reserve(inst.UniqueId, get_string_param(inst, name))
            elif data.get('role') == 'draft':
                if data.get('recipient', 'KR') != recipient:
                    continue
                if data.get('owner_uid') == inst.UniqueId:
                    key = (data['source_uid'], data['host_uid'], data['host_link_uid'])
            if key is not None:
                for uid in tasks.source_ids(data):
                    member_key = (uid, key[1], key[2])
                    if member_key in self.managed:
                        raise ValueError(tr(u'Найдены дубли привязки боксов.', u'Duplicate box identity.'))
                    self.managed[member_key] = (inst, data)
                self.positions.reserve(inst.UniqueId, data.get('coord_position'))
            elif candidate:
                self.existing.append(inst)
        self.result = Result()
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()

    def _position_field(self, inst):
        if not self.position_name:
            self.position_name = core.position_parameter(
                p.Definition.Name for p in inst.Parameters
                if p.StorageType == StorageType.String and not p.IsReadOnly)
        return self.position_name

    # --- поиск уже стоящего --------------------------------------------

    def _existing_at(self, origin, center, candidates=None):
        u"""Уже стоящий бокс: точка вставки ближе SAME_BOX_MM к нужной или
        габарит бокса накрывает середину пересечения."""
        tol = ft(SAME_BOX_MM)
        for inst in (self.existing if candidates is None else candidates):
            if inst.Location.Point.DistanceTo(origin) <= tol:
                return inst
            bbox = inst.get_BoundingBox(None)
            if bbox is not None and all(
                    lo - tol <= v <= hi + tol for lo, v, hi in (
                        (bbox.Min.X, center.X, bbox.Max.X),
                        (bbox.Min.Y, center.Y, bbox.Max.Y),
                        (bbox.Min.Z, center.Z, bbox.Max.Z))):
                return inst
        return None

    # --- вставка --------------------------------------------------------

    def _align(self, inst, origin, box):
        doc = self.doc
        loc = inst.Location
        delta = box.angle() - loc.Rotation
        if abs(math.sin(delta)) > 1e-9 or math.cos(delta) < 0:
            axis = Line.CreateBound(loc.Point, loc.Point.Add(XYZ.BasisZ))
            ElementTransformUtils.RotateElement(doc, inst.Id, axis, delta)
            doc.Regenerate()
        shift = origin.Subtract(inst.Location.Point)
        if shift.GetLength() > 1e-9:
            ElementTransformUtils.MoveElement(doc, inst.Id, shift)

    def _create(self, origin, box, level):
        doc = self.doc
        if level is None:
            raise ValueError(tr(u'Не определён уровень конструкции.',u'Host level could not be resolved.'))
        from lowlife import level_assign
        inst=level_assign.create_on_level(doc,self.symbol,origin,level)
        if inst is None:
            raise ValueError(tr(u'Семейство бокса не применило уровень конструкции.',
                                u'The box family did not apply the host level.'))
        doc.Regenerate()
        self._align(inst, origin, box)
        if self.workset is not None:
            param = inst.get_Parameter(BuiltInParameter.ELEM_PARTITION_PARAM)
            if param is not None and not param.IsReadOnly:
                param.Set(id_value(self.workset.Id))
        param = inst.get_Parameter(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if param is not None and not param.IsReadOnly:
            param.Set(self.comment)
        from lowlife.opening_levels import assign_level
        assign_level(doc,inst,level)
        self.existing.append(inst)
        return inst

    # --- размеры --------------------------------------------------------

    def _sized_type(self, type_names, values):
        u"""Типоразмер с нужными значениями параметров типа (создаётся копией
        выбранного типа)."""
        base = safe_element_name(self.symbol) or u""
        name = core.sized_type_name(base, mm(values["width"]), mm(values["depth"]),
                                    mm(values["height"]))
        for sid in self.family.GetFamilySymbolIds():
            sym = self.doc.GetElement(sid)
            if (safe_element_name(sym) or u"") == name:
                return sym
        sym = self.symbol.Duplicate(name)
        for role, pname in type_names:
            p = sym.LookupParameter(pname)
            if p is not None and not p.IsReadOnly:
                p.Set(values[role])
        self.result.new_types.append(name)
        return sym

    def _apply_sizes(self, inst, box):
        values = {"width": box.width, "depth": box.depth, "height": box.height}
        type_names = []
        for role, pname in self.params:
            if not pname:
                continue
            p = inst.LookupParameter(pname)
            if p is not None and p.StorageType == StorageType.Double and not p.IsReadOnly:
                p.Set(values[role])
                continue
            tp = self.symbol.LookupParameter(pname)
            if tp is not None and tp.StorageType == StorageType.Double:
                type_names.append((role, pname))
            else:
                self.result.missing_params.add(pname)
        if type_names:
            sym = self._sized_type(type_names, values)
            if inst.Symbol.Id != sym.Id:
                if not sym.IsActive:
                    sym.Activate()
                inst.ChangeTypeId(sym.Id)

    def _set_host_filter(self, inst, kind, required=True):
        u"""Классификация экземпляра без изменения параметров типа."""
        try:
            name = self.settings.get("box_host_filter_param") or u""
            param = inst.LookupParameter(name) if name else None
            if param is None or param.IsReadOnly or param.StorageType != StorageType.String:
                if not required:
                    return
                raise ValueError(tr(u"В настройке «Параметр фильтра по конструкции» указано «{}». Такой параметр отсутствует у бокса, недоступен для записи или не является текстовым параметром экземпляра. Проверьте это поле в настройках команды; оно предназначено для значений «стена»/«перекрытие».",
                                    u"The Host filter parameter setting specifies '{}'. This parameter is missing on the box, read-only, or is not a text instance parameter. Check that setting; it stores wall/floor classification.").format(name))
            if not param.Set(source_text(u"стена" if kind == core.WALL else u"перекрытие")):
                raise ValueError(tr(u"Не удалось записать параметр «{}».", u"Could not write parameter '{}'.").format(name))
        except Exception as ex:
            if required:
                self.result.filter_errors.append((inst, u"{}".format(ex)))

    def apply_geometry(self, inst, box, level):
        from lowlife.opening_levels import assign_level
        self.result.missing_params.clear()
        self._apply_sizes(inst, box)
        assign_level(self.doc, inst, level)
        if self.result.missing_params:
            raise ValueError(tr(u'Нет параметров размеров бокса', u'Missing box size parameters')
                             + u' — ' + u', '.join(sorted(self.result.missing_params)))
        self.doc.Regenerate()
        actual = [read_size(inst, name) for _, name in self.params]
        if any(abs(a-b)>1e-6 for a,b in zip(actual, (box.width, box.depth, box.height))):
            raise ValueError(tr(u'Семейство не применило запрошенные размеры',
                                u'Family did not apply the requested dimensions'))

    def place(self, group, source, options, draft):
        members, crossing, box, level, info = group
        route = members[0]
        from lowlife.opening_levels import assign_level
        from lowlife.opening_tasks_storage import write
        sub = SubTransaction(self.doc)
        type_count = len(self.result.new_types)
        filters = len(self.result.filter_errors)
        count = len(self.existing)
        try:
            warning, check_error = check_opening(box,crossing.host,source,options,level)
            if not in_scope(box, self.settings):
                return
            origin = _xyz(box.origin(self.at_bottom))
            link_uid = crossing.link.UniqueId if crossing.link is not None else ''
            uids = sorted(r.UniqueId for r in members)
            keys = [(uid, crossing.host.UniqueId, link_uid) for uid in uids]
            matches = {self.managed[k][0].UniqueId:self.managed[k] for k in keys if k in self.managed}
            if len(matches) > 1:
                ids = sorted(_id_int(inst.Id) for inst, _ in matches.values())
                raise ValueError(tr(u'К коммуникациям группы уже привязаны боксы с ID {}. Проверьте их перед объединением.',
                                    u'Multiple existing boxes match this group (IDs {}). Review before merging.').format(
                                        u', '.join(unicode(i) for i in ids)))
            previous, old = next(iter(matches.values()), (None, {}))
            removed = set(tasks.source_ids(old)).difference(uids) if previous is not None else set()
            if removed and (self.manual or self.settings.get('opening_recipient','KR') != 'KR'
                            or any(tasks.in_primary_model(self.doc.GetElement(uid)) for uid in removed)):
                raise ValueError(tr(u'Выберите все коммуникации общего бокса. Если группа разделилась, проверьте прежний бокс.',
                                    u'Select all routes in the shared box. If the group split, review the previous box.'))
            if previous is None:
                other = self._existing_at(origin, _xyz(box.center))
                if other is not None:
                    if not self.manual:
                        raise ValueError(tr(
                            u'Проверьте бокс с ID {}. Его габарит или точка вставки совпадает с проходкой, но привязки к заданию нет.',
                            u'Check unmanaged box ID {}. Its bounds or insertion point match this crossing.').format(
                                _id_int(other.Id)))
                    self.result.existing.append((route, crossing, other))
                    return
            sub.Start()
            if previous is not None:
                inst = previous
                if self.manual and inst.Symbol.Family.Id != self.family.Id:
                    raise ValueError(tr(u'У бокса другое семейство.', u'The box has a different family.'))
                assign_level(self.doc, inst, level)
                self._align(inst, origin, box)
            else:
                inst = self._create(origin, box, level)
            self.apply_geometry(inst, box, level)
            self._set_host_filter(inst, crossing.kind, required=self.manual)
            prefix = core.position_prefix(self.settings['opening_discipline'], level.Name,
                                          self.level_resolver.level_template, crossing.kind)
            position = self.positions.next(inst.UniqueId, prefix)
            data = dict(old, schema=1, owner_uid=inst.UniqueId, source_uid=old['source_uid'] if old.get('source_uid') in uids else route.UniqueId,
                        host_uid=crossing.host.UniqueId, host_link_uid=link_uid, kind=crossing.kind,
                        origin_bottom=self.at_bottom, size_params=[name for _, name in self.params],
                        level=info, coord_position=position)
            if all(getattr(r,'element',None) is not None for r in members):
                from lowlife.box_revisions import route_stamp
                data['route_stamp'] = route_stamp(members)
            if data.get('box_move'):
                review_note(inst, data, self.settings, False)
                data.pop('box_move')
            for name, message in (('opening_warning', warning), ('opening_check_error', check_error)):
                if message:
                    data[name] = message
                else:
                    data.pop(name, None)
            if len(uids) > 1:
                data['source_uids'] = uids
            else:
                data.pop('source_uids', None)
            if _id_int(crossing.host.Category.Id) == int(BuiltInCategory.OST_Roofs):
                data['host_category'] = 'roof'
            if data.get('route_stamp'):
                from lowlife.opening_tasks_neighbors import route_warnings
                issues = route_warnings(inst, data, options)
                if issues:
                    raise ValueError(u' '.join(issues))
            if self.manual:
                name = self._position_field(inst)
                if (not name or not set_string_param(inst, name, position)
                        or get_string_param(inst, name) != position):
                    raise ValueError(tr(u'Проверьте текстовый параметр позиции в настройках боксов.',
                                        u'Check the box position text parameter in settings.'))
                data.update(role='coordination', position_param=name)
            else:
                draft(inst, data)
            write(inst, data)
            if sub.Commit() != TransactionStatus.Committed:
                raise ValueError(tr(u'Изменение бокса не зафиксировано.', u'Box update was not committed.'))
        except Exception as ex:
            if sub.GetStatus() == TransactionStatus.Started:
                sub.RollBack()
            del self.result.new_types[type_count:]
            del self.result.filter_errors[filters:]
            self.result.failed.extend((member, crossing, unicode(ex)) for member in members)
            return
        finally:
            del self.existing[count:]
            sub.Dispose()
        self.positions.reserve(inst.UniqueId, position)
        for uid in removed:
            self.managed.pop((uid, crossing.host.UniqueId, link_uid), None)
        for key in keys:
            self.managed[key] = (inst, data)
        self.result.entries.append((route, crossing, inst, box))
        self.result.by_box[inst.UniqueId] = (members, box, position)
        self.result.touched.add(level.UniqueId)
        if old.get('level', {}).get('box_level_uid'):
            self.result.touched.add(old['level']['box_level_uid'])
        entries = self.result.updated if previous is not None else self.result.created
        entries.append((route, crossing, inst))
        if previous is None:
            self.result.boxes.append((inst, box))


def enlarge_created(doc, result, symbol, settings, increase_mm):
    u"""Дополнительное увеличение новых отверстий. В открытой транзакции.
    None — автоматически по большей стороне исходного отверстия.
    Типы копируются, поэтому ранее стоящие экземпляры не меняются.
    """
    placer = BoxPlacer(doc, symbol, settings)
    for inst, original in result.boxes:
        amount = (core.recommended_increase_mm(mm(max(core.opening_sides(original))))
                  if increase_mm is None else increase_mm)
        box = core.enlarge_opening(original, ft(amount))
        # Не допускаем частично применённого размера: вызывающий откатит транзакцию.
        for _role, pname in placer.params:
            p = inst.LookupParameter(pname) if pname else None
            if p is None or p.StorageType != StorageType.Double or p.IsReadOnly:
                p = symbol.LookupParameter(pname) if pname else None
            if p is None or p.StorageType != StorageType.Double or p.IsReadOnly:
                raise ValueError(tr(u"Нельзя изменить параметр размера: {}",
                                    u"Cannot change size parameter: {}").format(pname))
        placer._apply_sizes(inst, box)
        if placer.at_bottom:
            shift = _xyz(box.origin(True)).Subtract(_xyz(original.origin(True)))
            if shift.GetLength() > 1e-9:
                ElementTransformUtils.MoveElement(doc, inst.Id, shift)
    return placer.result.new_types


def placement_groups(routes, src, categories, options, settings, resolver, result, progress=None):
    """Group EIR footprints, apply ZNP once, then close overlaps of the final volumes."""
    passages = []
    selected_levels = settings.get('_opening_level_uids')
    for index, route in enumerate(routes):
        if progress:
            progress(index)
        if settings.get('opening_recipient','KR') == 'KR' and not tasks.in_primary_model(route):
            continue
        try:
            crossings = coalesce_crossings(route, tray_crossings(route, [src], categories, options))
        except Exception as ex:
            result.failed.append((route, None, unicode(ex)))
            continue
        for crossing in crossings:
            try:
                prepared = passage(route, crossing, settings, src, options)
                if not in_scope(prepared[0], settings):
                    continue
                level, info = resolver.resolve(crossing)
                if selected_levels is not None and level.UniqueId not in selected_levels:
                    continue
                passages.append((route, crossing, prepared, level, info))
            except Exception as ex:
                result.failed.append((route, crossing, unicode(ex)))
    passages.sort(key=lambda item:item[0].UniqueId)
    groups = [([route], crossing, prepared, level, info)
              for route, crossing, prepared, level, info in passages]
    enlarged = False
    while groups:
        shapes = []
        for members, crossing, (box, projected), level, info in groups:
            shapes.append(dict(kind=box.kind, host_model=src.link.UniqueId if src.link is not None else 'local',
                               level_uid=level.UniqueId, elevation_mm=info.get('elevation_mm'),
                               host_uid=crossing.host.UniqueId, x_dir=box.x_dir,
                               center_mm=[mm(v) for v in box.center],
                               size_mm=[mm(v) for v in (box.width, box.depth, box.height)]))
        batches = tasks.pipe_groups(shapes, rotate_floors=True, volumes=enlarged)
        if enlarged and len(batches) == len(groups):
            break
        combined = []
        for indices in batches:
            first = groups[indices[0]]
            if enlarged and len(indices) == 1:
                combined.append(first)
                continue
            _, crossing, (box, projected), level, info = first
            members = [r for i in indices for r in groups[i][0]]
            try:
                if len(indices) > 1:
                    merged = tasks.merge_geometry([shapes[i] for i in indices], rotate_floors=True,
                                                  rotate_walls=enlarged)
                    w, d, h = [ft(v) for v in merged['size_mm']]
                    box = core.Box(box.kind, tuple(ft(v) for v in merged['center_mm']),
                                   merged['x_dir'], w, d, h, box.thickness)
                    projected = any(groups[i][2][1] for i in indices)
                    if any(groups[i][3].UniqueId != level.UniqueId for i in indices):
                        probe = Crossing(box.kind, box.center, box.center, crossing.host,
                                         crossing.link, crossing.wall_dir)
                        level, info = resolver.resolve(probe)
                box = placement_box(members[0], crossing, settings, src, options,
                                    (box, projected), enlarged=enlarged)
                combined.append((members, crossing, (box, projected), level, info))
            except Exception as ex:
                result.failed.extend((member, crossing, unicode(ex)) for member in members)
        # A new rectangular envelope can reach another box even if neither input did.
        groups = combined
        enlarged = True
    result_groups = []
    stage = settings.get('_opening_stage')
    for members, crossing, (box, projected), level, info in groups:
        if stage:
            # Decide after ZNP merging, in the same frame as the eventual issue.
            geometry = dict(kind=box.kind, center_mm=[mm(v) for v in box.center])
            if _id_int(crossing.host.Category.Id) == int(BuiltInCategory.OST_Roofs):
                geometry['host_category'] = 'roof'
            data = dict(level=info, geometry=geometry)
            if opening_levels_core.issue_stage(data,resolver.level_template,settings['_opening_zero_mm']) != stage:
                continue
        result_groups.append((members, crossing, box, level, info))
    return result_groups


def run(doc, routes, symbol, settings, progress=None, workset=None, link=None, draft=None):
    """One placement pipeline. VIS supplies only the recipient link and draft writer."""
    settings = dict(settings, _coordination=draft is None)
    if draft is None:
        from lowlife import opening_tasks_settings
        discipline = settings.get('coord_discipline', '').strip()
        if not discipline:
            discipline = opening_tasks_settings.make('VIS', doc).get_settings_silent().get('opening_discipline')
        if not discipline:
            from lowlife import starter_library
            if starter_library.profile(doc).get('box_filter'):
                discipline = u'СС'
        if not discipline:
            raise ValueError(tr(u'Укажите дисциплину для позиции в настройках (Shift+клик).',
                                u'Set the position discipline in settings (Shift+click).'))
        settings['opening_discipline'] = discipline
    if settings.get('_opening_stage') and '_opening_zero_mm' not in settings:
        from lowlife.link_datums import _base_z
        settings['_opening_zero_mm'] = mm(_base_z(doc))
    placer = BoxPlacer(doc, symbol, settings, workset)
    categories = _host_categories(settings, include_roofs=True)
    options = Options()
    options.ComputeReferences = False
    options.DetailLevel = ViewDetailLevel.Fine
    srcs = sources(doc, settings) if draft is None else [_Source(link.GetLinkDocument(), link)]
    count = len(routes)
    total = 2 * len(srcs) * count
    for n, source in enumerate(srcs):
        start = 2 * n * count
        groups = placement_groups(routes, source, categories, options, settings,
                                  placer.level_resolver, placer.result,
                                  (lambda i:progress(start+i, total)) if progress else None)
        for index, group in enumerate(groups):
            if progress:
                progress(start+count+int((index+1)*count/len(groups))-1, total)
            placer.place(group, source, options, draft)
    if placer.result.touched:
        doc.Regenerate()
        from lowlife import coordination_plans
        coordination_plans.refresh(doc, placer, srcs, options)
    return placer.result


def review_note(inst, data, settings, add):
    """Remove only the marker we actually appended, never the user's text."""
    info = data['box_move']
    used = [v for k,v in settings.items() if k.endswith('_param')] + [data.get('position_param')]
    available = [p for p in inst.Parameters if p.StorageType == StorageType.String
                 and not p.IsReadOnly and p.Definition.Name not in used]
    if add:
        name = core.position_parameter([p.Definition.Name for p in available],u'примечание')
        param = next((p for p in available if p.Definition.Name == name),None)
        if param is None:
            param = next((p for p in available if _id_int(p.Id)==int(BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)),None)
    else:
        param = next((p for p in available if _id_int(p.Id)==info.get('field_id')),None)
    if param is None:
        return
    text = param.AsString() or u''
    if add:
        label = tr(u'Проверить', u'Review')
        if label not in text:
            suffix = (u' · ' if text else u'') + label
            if param.Set(text+suffix):
                info.update(suffix=suffix,field_id=int(_id_int(param.Id)))
    elif info.get('suffix') and text.endswith(info['suffix']):
        param.Set(text[:-len(info['suffix'])])
