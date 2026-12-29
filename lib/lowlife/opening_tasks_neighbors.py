# -*- coding: utf-8 -*-
"""On-demand check of final task envelopes against neighboring linked walls."""
try:
    unicode
except NameError:
    unicode = str

from lowlife import tray_boxes_core as core
from System.Collections.Generic import List
from Autodesk.Revit.Exceptions import InvalidOperationException
from Autodesk.Revit.DB import (BooleanOperationsUtils, BooleanOperationsType, SolidUtils, Transform,
    BuiltInCategory, CurveLoop, ElementId,
    FilteredElementCollector, GeometryCreationUtilities, Line, Options, XYZ, FamilyInstance)
from lowlife.i18n import tr
from lowlife import opening_tasks_revit as api, tray_boxes as boxes


def envelope_loop(base, x, w, d):
    """Oriented footprint shared by solid checks and plan detail lines."""
    y=XYZ(-x.Y,x.X,0)
    points=[base.Add(x.Multiply(a*w/2.0)).Add(y.Multiply(b*d/2.0))
            for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    loop=CurveLoop()
    for i in range(4):
        loop.Append(Line.CreateBound(points[i],points[(i+1)%4]))
    return loop


def envelope_solid(g):
    """Logical sized box, independent of symbolic family lines and nested geometry."""
    center=boxes._xyz([boxes.ft(v) for v in g['center_mm']])
    x=boxes._xyz(g['x_dir'])
    w,d,h=[boxes.ft(v) for v in g['size_mm']]
    loop=envelope_loop(center.Subtract(XYZ(0,0,h/2.0)), x, w, d)
    return GeometryCreationUtilities.CreateExtrusionGeometry(List[CurveLoop]([loop]),XYZ.BasisZ,h)


def overlaps_volume(first, second, minimum_volume=0.0, retry_scaled=False,
                    allow_contact=None, strict=False, on_overlap=None):
    """Test positive overlap in cubic feet. Inspect contact only in original coordinates."""
    try:
        intersection = BooleanOperationsUtils.ExecuteBooleanOperation(
            first, second, BooleanOperationsType.Intersect)
    except InvalidOperationException:
        if not retry_scaled or allow_contact is not None or on_overlap is not None:
            raise
        # Revit can fail on almost coincident edges. Apply the same similarity
        # to both copies near the origin, preserving contact and relative pose.
        factor = 10.0
        shift = Transform.CreateTranslation(first.ComputeCentroid().Negate())
        transform = shift.ScaleBasisAndOrigin(factor)
        copies = []
        try:
            for solid in (first, second):
                copies.append(SolidUtils.CreateTransformed(solid, transform))
            return overlaps_volume(copies[0], copies[1], minimum_volume * factor ** 3, strict=strict)
        finally:
            for solid in copies:
                solid.Dispose()
    try:
        volume = intersection.Volume
        if strict and not (0 <= volume < float("inf")):
            raise ValueError(tr(u"Некорректный объём пересечения.", u"Invalid intersection volume."))
        hit = volume > minimum_volume and not (allow_contact and allow_contact(intersection))
        if hit and on_overlap is not None:
            on_overlap(intersection)
        return hit
    finally:
        intersection.Dispose()


def neighbor_hits(body, candidates, host_uid, solids, on_error=None, support_body=None):
    """The host is excluded only within its actual source instance."""
    hits = []
    for element in candidates:
        if element.UniqueId == host_uid:
            continue
        try:
            bodies = solids(element)
            if not bodies:
                raise ValueError(tr(u'Нет геометрии соседнего элемента {}.',
                                    u'Missing neighboring element geometry {}.').format(element.UniqueId))
            test_body = body
            if support_body is not None and boxes._id_int(element.Category.Id) in (
                    int(BuiltInCategory.OST_Walls), int(BuiltInCategory.OST_StructuralColumns),
                    int(BuiltInCategory.OST_StructuralFraming)):
                test_body = support_body
            if any(overlaps_volume(test_body, solid, boxes.ft(1.0)**3, retry_scaled=True, strict=True)
                   for solid in bodies):
                hits.append(element)
        except Exception as ex:
            if on_error is None:
                raise
            on_error(ex)
    return hits


def route_warnings(inst, data, options, source=None):
    """Check every original route against the sized envelope and actual family geometry."""
    from lowlife.loi_fill import curve_intersects_solid, point_in_solid
    geometry = api.host_geometry(inst, data, None)
    if data.get('box_move') and api.core.geometry_equal(data['box_move']['after'], geometry):
        return []
    host = source.doc.GetElement(data['host_uid']) if source else None
    bodies = boxes._solids(inst, options)
    issues = []
    envelope = envelope_solid(geometry)
    try:
        for uid in api.core.source_ids(data):
            el = inst.Document.GetElement(uid)
            curve = getattr(getattr(el, 'Location', None), 'Curve', None)
            if not isinstance(curve, Line):
                issues.append(tr(u'Исходная трасса удалена или изменена.', u'Source route missing or changed.'))
            elif (not curve_intersects_solid(envelope, curve) or
                  (bodies and not any(curve_intersects_solid(s, curve) for s in bodies))):
                issues.append(tr(u'Ось трассы ID {} не пересекает бокс.',
                                 u'Route axis ID {} misses the box.').format(boxes._id_int(el.Id)))
            elif host is not None:
                warning = boxes.open_end_inside(el, host, source, options,
                                               lambda p:point_in_solid(envelope, p, boxes.ft(.01)))
                if warning:
                    issues.append(warning)
    finally:
        envelope.Dispose()
    return issues


def joined_walls(source, own, geometry, options, adjacent, on_error):
    """Joined return walls can end exactly at the host face after Revit cleans the join."""
    wall = source.doc.GetElement(own)
    line = getattr(getattr(wall, 'Location', None), 'Curve', None)
    if not isinstance(line, Line) or unicode(getattr(wall, 'CrossSection', 'Vertical')) != 'Vertical':
        return []
    x = geometry['x_dir']
    if abs(core._dot(boxes._t(line.Direction), x)) < 1-1e-8:
        return []
    limits = source.wall_faces(wall, x, options)
    if not limits or limits[1]-limits[0] > boxes.mm(wall.Width)+1:
        return []
    probe = core.wall_join_envelope(geometry, limits)
    if not probe:
        return []
    seen = set(el.UniqueId for el in adjacent)
    body = envelope_solid(probe)
    try:
        region = boxes._outline(boxes._box_points(body.GetBoundingBox()))
        candidates = []
        for other in source.hosts([BuiltInCategory.OST_Walls], region):
            if other.UniqueId == own or other.UniqueId in seen:
                continue
            axis = getattr(other.Location, 'Curve', None)
            if isinstance(axis, Line) and abs(axis.Direction.DotProduct(line.Direction)) < .999:
                candidates.append(other)
        return neighbor_hits(body, candidates, own, lambda el:source.solids(el, options), on_error)
    finally:
        body.Dispose()


def _other_routes(source, candidates, own):
    """Only the current document contains the original routes and their layers."""
    from lowlife.opening_tasks_core import in_primary_model
    for el in candidates:
        if source.link is None:
            if el.UniqueId in own or not in_primary_model(el):
                continue
            host_id = getattr(el, 'HostElementId', None)
            if host_id is not None:
                host = source.doc.GetElement(host_id)
                if host is not None and (host.UniqueId in own or not in_primary_model(host)):
                    continue
        yield el


def check_sources(inst, data, sources, options, offset_mm=None, frames=None, routes=None, walls_only=False):
    """Test the actual sized box in each selected source frame, including local hosts."""
    categories = [BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs]
    host_source = sources.get(data['host_link_uid'])
    if host_source and getattr(host_source,'kr',False) and data.get('host_category')!='roof':
        categories.extend([BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming])
    if walls_only:
        categories = [BuiltInCategory.OST_Walls]
    if routes is not None:
        categories, excluded = routes
    hits, errors = [], []
    for uid, source in sources.items():
        body = support_body = None
        try:
            if frames is None:
                geometry = api.host_geometry(inst, data, source.link)
            else:
                geometry = frames[uid]
            if offset_mm is not None:
                shift = boxes._xyz(offset_mm)
                if source.inverse is not None:
                    shift = source.inverse.OfVector(shift)
                geometry = dict(geometry, center_mm=[v+d for v,d in
                                zip(geometry['center_mm'], boxes._t(shift))])
            body = envelope_solid(geometry)
            # Joined walls can stop exactly at the slab face. Keep the actual
            # envelope for other slabs, roofs and MEP clearance checks.
            if routes is None and data.get('kind') == core.FLOOR:
                probe = core.slab_join_envelope(geometry)
                if probe is not geometry:
                    support_body = envelope_solid(probe)
            region = boxes._outline(boxes._box_points((support_body or body).GetBoundingBox()))
            own = data['host_uid'] if uid == data['host_link_uid'] else None
            candidates = source.hosts(categories, region)
            if routes is not None:
                candidates = _other_routes(source, candidates, excluded)
                own = None
                solids = lambda el:source.solids(el, options, strict=True)
            else:
                solids = lambda el:source.solids(el, options)
            adjacent = neighbor_hits(body, candidates, own, solids,
                                     lambda ex:errors.append((inst.Id, unicode(ex))), support_body)
            if own and data.get('kind') == core.WALL:
                try:
                    adjacent.extend(joined_walls(source, own, geometry, options, adjacent,
                                                 lambda ex:errors.append((inst.Id, unicode(ex)))))
                except Exception as ex:
                    errors.append((inst.Id, unicode(ex)))
            if adjacent:
                hits.append((inst, source.link, adjacent))
        except Exception as ex:
            errors.append((inst.Id, unicode(ex)))
        finally:
            if support_body is not None:
                support_body.Dispose()
            if body is not None:
                body.Dispose()
    return hits, errors


def _projection(source, points, box, axes):
    """Project link coordinates into the box frame, relative to its center in mm."""
    model = [boxes._t(source.to_model(p)) for p in points]
    spans = [[boxes.mm(core._dot(p,axis))-core._dot(box.center,axis)
              for p in model] for axis in axes]
    return [(min(s),max(s)) for s in spans]


def _wall_rules(rules, source, host, box, options):
    from lowlife.parking_marks import solid_faces
    curve = host.Location.Curve
    if not isinstance(curve, Line):
        rules.manual = True
        rules.review.append(tr(u'Криволинейная стена — проверить торцы с КР',
                               u'Curved wall — review ends with structural team'))
        return
    x = box.x_dir
    y = (-x[1],x[0],0)
    rules.ends = _projection(source, [curve.GetEndPoint(i) for i in (0,1)], box, [x])[0]
    # The actual underside must cover the proposed opening, even near a slab cutout.
    def above(left,right,face):
        for a in (left,(left+right)/2.0,right):
            if face.point_at(boxes.ft(box.center[0]+x[0]*a),
                             boxes.ft(box.center[1]+x[1]*a)) is not None:
                return True
        return False

    outline = boxes._outline(boxes._box_points(host.get_BoundingBox(None)))
    categories = [BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors,
                  BuiltInCategory.OST_StructuralColumns, BuiltInCategory.OST_StructuralFraming]
    for el in source.hosts(categories, outline):
        if el.UniqueId == host.UniqueId:
            continue
        category = boxes._id_int(el.Category.Id)
        for solid in source.solids(el,options):
            if category == int(BuiltInCategory.OST_Floors):
                for part in solid_faces(solid,source.transform or Transform.Identity):
                    z = boxes.mm(part.z)-box.center[2]
                    if not part.up and z > 0:
                        rules.soffits.append((z,lambda l,r,f=part:above(l,r,f)))
                continue
            points = [p for edge in solid.Edges for p in edge.Tessellate()]
            if not points:
                continue
            (lo,hi),(near,far),(bottom,top) = _projection(source,points,box,[x,y,(0,0,1)])
            if near > box.depth/2 or far < -box.depth/2:
                continue
            if category == int(BuiltInCategory.OST_StructuralFraming):
                rules.exclusions.append((lo,bottom,hi,top,tr(u'Зона балки',u'Beam zone')))
            elif top > -rules.h and bottom < rules.h:
                if category == int(BuiltInCategory.OST_Walls):
                    direction = source.to_model_vector(el.Location.Curve.ComputeDerivatives(.5,True).BasisX.Normalize())
                    if abs(core._dot(boxes._t(direction),x)) > .999:
                        continue
                rules.ribs.append((lo,hi))


def _slab_rules(rules, source, host, box, options):
    from Autodesk.Revit.DB import BuiltInParameter
    param = host.get_Parameter(BuiltInParameter.FLOOR_ATTR_THICKNESS_PARAM)
    if param is None or not param.HasValue or param.AsDouble() <= 0:
        rules.manual = True
        rules.review.append(tr(u'Проверить толщину плиты и зоны опор с КР',
                               u'Check slab thickness and supports with structural team'))
        return
    h = round(boxes.mm(param.AsDouble()), 3)
    # Query the complete search window plus the 6h zone (slide 15).
    rules.slab_thickness = h
    reach = boxes.ft(rules.search_radius()+6*h+rules.w+rules.h)
    local = source.to_local(boxes._xyz([boxes.ft(c) for c in box.center]))
    pad = XYZ(reach,reach,boxes.ft(box.height/2.0+1))
    region = boxes._outline([local.Subtract(pad),local.Add(pad)])
    axes = core.passage_axes(box)
    categories = [BuiltInCategory.OST_Walls, BuiltInCategory.OST_StructuralColumns,
                  BuiltInCategory.OST_StructuralFraming]
    support = tr(u'Над опорой или балкой',u'Above a support or beam')
    end = tr(u'Торцевая или угловая зона опоры',u'Support end or corner zone')
    for el in source.hosts(categories, region):
        wall = boxes._id_int(el.Category.Id) == int(BuiltInCategory.OST_Walls)
        for solid in source.solids(el,options):
            points = [p for edge in solid.Edges for p in edge.Tessellate()]
            if not points:
                continue
            (l,r),(b,t),(low,high) = _projection(source,points,box,list(axes)+[(0,0,1)])
            if low > box.height/2.0+.01 or high < -box.height/2.0-.01:
                continue
            rules.exclusions.append((l,b,r,t,support))
            if not wall:
                if boxes._id_int(el.Category.Id) == int(BuiltInCategory.OST_StructuralColumns):
                    rules.exclusions.append((l-6*h,b-6*h,r+6*h,t+6*h,
                        tr(u'Проверить зону колонны с КР',u'Review column zone with structural team')))
                continue
            curve = el.Location.Curve
            if not isinstance(curve,Line):
                rules.exclusions.append((l-6*h,b-6*h,r+6*h,t+6*h,end))
                continue
            axis = boxes._t(source.to_model_vector(curve.Direction))
            normal = (-axis[1],axis[0],0)
            (left,right),(near,far) = _projection(source,points,box,[axis,normal])
            width = round(boxes.mm(el.Width),3)
            span = 2*(abs(core._dot(axes[0],axis))*rules.w+abs(core._dot(axes[1],axis))*rules.h)
            for i in (0,1):
                joined = el.Location.get_ElementsAtJoin(i)
                corner = any(other.Id != el.Id and
                             boxes._id_int(other.Category.Id) == int(BuiltInCategory.OST_Walls)
                             for other in joined)
                a = core.end_clearance(width,h,corner)
                if a is None or span > (right-left)/3.0+1e-6:
                    rules.exclusions.append((l-6*h,b-6*h,r+6*h,t+6*h,
                        tr(u'Проверить контур продавливания и 1/3 длины с КР',
                           u'Review punching perimeter and one-third limit with structural team')))
                    break
                interval = (left-6*h,left+a) if i == 0 else (right-a,right+6*h)
                # Conservative projection for supports skew to the opening axes.
                corners = [(s,d) for s in interval for d in (near-6*h,far+6*h)]
                xs,ys = [[s*core._dot(axis,u)+d*core._dot(normal,u) for s,d in corners] for u in axes]
                rules.exclusions.append((min(xs),min(ys),max(xs),max(ys),end))


def _model_box(g):
    width,depth,height = g['size_mm']
    return core.Box(g['kind'],g['center_mm'],g['x_dir'],width,depth,height,
                    depth if g['kind']==core.WALL else height)


def kr_review(g, source, options, level, peers):
    """Evaluate only linked KR walls/slabs, using the final, unmodified dimensions."""
    from lowlife.opening_tasks_core import opening_rect
    host = source.doc.GetElement(g['host_uid'])
    box = _model_box(g)
    rules = core.KRRules(box)
    warning = None
    if rules.wall:
        _wall_rules(rules,source,host,box,options)
        openings, missing = source.wall_openings(host,box.x_dir,options)
        cuts = [(boxes.mm(a),boxes.mm(b),boxes.mm(c),boxes.mm(d),eid)
                for a,b,c,d,eid in openings if d > level.ProjectElevation]
        if missing:
            rules.manual = True
            rules.review.append(tr(u'Проверить границы дверей с КР',u'Review door boundaries with structural team'))
        warning = core.opening_alignment_warning(box,cuts,1000,200)
        start = core._dot(box.center,box.x_dir)
        cuts.sort()
        for first,second in zip(cuts,cuts[1:]):
            if first[1] < start < second[0] and second[0]-first[1] < 1200:
                rules.review.append(tr(u'Простенок менее 1200 мм — согласовать с КР',
                                       u'Pier below 1200 mm — consult structural team'))
                rules.manual = True
    else:
        _slab_rules(rules,source,host,box,options)
    if max(core.opening_sides(box)) > 500.0001:
        rules.review.append(tr(u'Сторона более 500 мм — проверить выдачу на ОПР',
                               u'Side over 500 mm — verify early design issue'))
    if any(abs(s-10*round(s/10.0)) > .001 for s in core.opening_sides(box)):
        rules.review.append(tr(u'Габариты не кратны 10 мм',u'Dimensions are not multiples of 10 mm'))
    for other in peers:
        if other is g:
            continue
        rect = opening_rect(g,other)
        gap = rules.peer_gap(rect)
        if not rules.wall and gap > rules.search_radius()+200:
            continue
        rules.peers.append(rect)
        if gap < 200-1e-6:
            if rules.wall:
                rules.review.append(tr(u'Для одной дисциплины рассмотреть объединение',
                                       u'Consider combining openings of the same discipline'))
            elif gap >= 100-1e-6:
                rules.review.append(tr(u'Рекомендуемый зазор в плите — 200 мм',
                                       u'Recommended slab gap is 200 mm'))
    rules.review = sorted(set(rules.review))
    issues = rules.violations(0,0)
    if warning:
        issues.insert(0,warning)
    return rules,issues


class MoveRoutes(object):
    """One box, many trial positions. Cache a superset of links near each trial."""
    def __init__(self, inst, data, sources, options, geometry):
        from lowlife.detector_access import OBSTACLE_CATEGORIES
        from lowlife.opening_tasks_core import source_ids
        names = OBSTACLE_CATEGORIES + core.MEP_LAYERS_AND_FABRICATION
        self.categories = [getattr(BuiltInCategory, n) for n in names if hasattr(BuiltInCategory, n)]
        self.own = set(source_ids(data))
        self.own.add(inst.UniqueId)
        self.inst, self.data, self.sources, self.options = inst, data, sources, options
        self.geometry = geometry
        self.frames = {'':geometry}
        self.anchor = None
        self.blocked = None
        self.error = None

    def _nearby(self, delta):
        # The half-diagonal covers every link orientation. Requery if a later
        # target leaves the extra 1 m margin. This margin never limits the move.
        import math
        center = boxes._xyz([boxes.ft(c+d) for c,d in zip(self.geometry['center_mm'],delta)])
        extent = boxes.ft(1000 + math.sqrt(sum(v*v for v in self.geometry['size_mm']))/2.0)
        pad = XYZ(extent,extent,extent)
        near = {}
        for src in self.sources:
            point = src.to_local(center)
            region = boxes._outline([point.Subtract(pad),point.Add(pad)])
            elements = src.hosts(self.categories,region)
            if next(_other_routes(src,elements,self.own),None) is None:
                continue
            uid = src.link.UniqueId if src.link is not None else ''
            near[uid] = src
            if uid not in self.frames:
                self.frames[uid] = api.host_geometry(self.inst,self.data,src.link)
        return near

    def clear(self, delta):
        if self.anchor is None or sum((x-y)**2 for x,y in zip(delta,self.anchor)) > 1000**2:
            self.near = self._nearby(delta)
            self.anchor = delta
        if not self.near:
            return True
        hits, errors = check_sources(self.inst,self.data,self.near,self.options,delta,self.frames,
                                     routes=(self.categories,self.own))
        if hits and not self.blocked:
            _, link, items = hits[0]
            self.blocked = tr(u'Место занято коммуникацией — {} (ID {})',
                              u'Location occupied by MEP — {} (ID {})').format(
                link.Name if link is not None else tr(u'текущая модель',u'current model'),
                boxes._id_int(items[0].Id))
        if errors and not self.error:
            self.error = tr(u'Не проверена геометрия коммуникаций — {}',
                            u'Could not verify MEP geometry — {}').format(errors[0][1])
        return not hits and not errors


def proposed_move(inst, data, sources, options, level, hits, rules, route_sources, reasons, targets, moving=False):
    """Check translated logical solids only. Never edit the family or its routes."""
    from lowlife.loi_fill import point_in_solid
    source = sources[data['host_link_uid']]
    host = source.doc.GetElement(data['host_uid'])
    g = dict(api.host_geometry(inst, data, None), owner_uid=inst.UniqueId,
             host_link_uid=data['host_link_uid'], position=data['coord_position'])
    blocked = []
    width, depth, height = g['size_mm']
    box = _model_box(g)
    u, v = core.passage_axes(box)
    cuts = []
    if box.kind == core.WALL:
        openings, missing = source.wall_openings(host, u, options)
        if missing:
            return box, None
        cuts = [(boxes.mm(a), boxes.mm(b), boxes.mm(c), boxes.mm(d), eid)
                for a,b,c,d,eid in openings if d > level.ProjectElevation]
        if data.get('opening_warning') and not cuts:
            return box, None
    obstacles = []
    for _, link, elements in hits:
        other = sources[link.UniqueId if link is not None else '']
        for element in elements:
            for solid in other.solids(element, options):
                points = [p for edge in solid.Edges for p in edge.Tessellate()]
                if points:
                    (l,r),(bottom,top) = _projection(other,points,box,(u,v))
                    obstacles.append((l,bottom,r,top))
    routes = MoveRoutes(inst,data,route_sources,options,g)
    frames = {uid:api.host_geometry(inst, data, src.link) for uid,src in sources.items()}
    bodies = source.solids(host, options)
    half_u, half_v = [max(0, side/2.0-0.1) for side in core.opening_sides(box)]

    verify_depth = moving and (box.kind == core.WALL or not source.horizontal_host(host,options))
    crossing = boxes.Crossing(box.kind,None,None,host,source.link) if verify_depth else None

    def accept(delta):
        center = [a+b for a,b in zip(box.center, delta)]
        if cuts:
            target = core.Box(box.kind, center, u, width, depth, height, box.thickness)
            if core.opening_alignment_warning(target, cuts, 1000, 200 if rules else 0):
                return False
        candidate = dict(g,center_mm=center)
        occupied = targets.blocker(candidate,rules)
        if occupied:
            if not blocked:
                blocked.append(occupied)
            return False
        # Reject a move off the original wall/slab or into a void.
        for a,b in ((0,0),(-1,-1),(1,-1),(1,1),(-1,1)):
            point = boxes._xyz([boxes.ft(c+a*half_u*x+b*half_v*y)
                                for c,x,y in zip(center,u,v)])
            local = source.to_local(point)
            if not any(point_in_solid(s, local, boxes.ft(.01)) for s in bodies):
                return False
        conflicts, errors = check_sources(inst, data, sources, options, delta, frames)
        if conflicts or errors or not routes.clear(delta):
            return False
        if verify_depth:
            normal = (-u[1],u[0],0) if box.kind == core.WALL else (0,0,1)
            footprint = core.Box(box.kind,tuple(boxes.ft(c) for c in center),u,
                                 boxes.ft(width),boxes.ft(depth),boxes.ft(height),boxes.ft(box.thickness))
            fit = boxes.fit_vertical_host(footprint,crossing,source,options,normal,0,projected=True)
            drift = abs(core._dot(fit.center,normal)-core._dot(footprint.center,normal))
            if drift+fit.thickness/2 > footprint.thickness/2+boxes.ft(.01):
                return False
        targets.reserve(candidate)
        return True

    delta = core.suggest_move(box, cuts, obstacles, accept, rules=rules, reserved=targets.edges(g,rules))
    if delta is None:
        if blocked:
            reasons.append(tr(u'Место уже предложено для бокса {}',
                              u'Location already proposed for box {}').format(blocked[0]))
        reasons.extend(note for note in (routes.blocked,routes.error) if note)
    return box, delta


def check(doc, elements):
    """Return [(box, link, [walls])], [(box, error)]. No model writes."""
    matches,errors=[],[]
    options=Options()
    sources={}
    for inst in elements:
        try:
            data=api.metadata(inst)
            if not data or data.get('owner_uid')!=inst.UniqueId:
                continue
            uid=data['host_link_uid']
            if uid not in sources:
                link=doc.GetElement(uid)
                linked=link.GetLinkDocument() if link is not None else None
                if linked is None:
                    raise ValueError(tr(u'Связь конструкции не загружена.',u'Host link is unloaded.'))
                sources[uid]=boxes._Source(linked,link)
            hits,failed=check_sources(inst,data,{uid:sources[uid]},options,walls_only=True)
            matches.extend(hits)
            errors.extend((inst,message) for _,message in failed)
        except Exception as ex:
            errors.append((inst,unicode(ex)))
    return matches,errors


def run(uidoc):
    from lowlife.dialogs import Forms
    from pyrevit import script
    forms = Forms()
    from lowlife import select_list
    from lowlife.route_preview import zoom_to_fit_points
    doc=uidoc.Document
    elements=list(FilteredElementCollector(doc).OfClass(FamilyInstance))
    with forms.ProgressBar(title=tr(u'Проверка соседних стен',u'Checking neighboring walls')):
        matches,errors=check(doc,elements)
    out=script.get_output()
    if errors:
        out.print_table([[out.linkify(inst.Id),error] for inst,error in errors],
                        columns=[tr(u'Не проверен бокс',u'Unchecked box'),tr(u'Причина',u'Reason')])
        out.show()
    if not matches:
        forms.alert(tr(u'Боксов, заходящих в соседние стены: 0. Не проверено: {}.',
                       u'Boxes overlapping neighboring walls: 0. Unchecked: {}.').format(len(errors)))
        return
    out.print_table([[out.linkify(inst.Id),link.Name,u', '.join(unicode(boxes._id_int(w.Id)) for w in walls)]
                     for inst,link,walls in matches],
                    columns=[tr(u'Бокс',u'Box'),tr(u'Модель конструкций',u'Structural model'),tr(u'ID соседних стен',u'Neighbor wall IDs')])
    options={u'{} | {} | {}'.format(boxes._id_int(inst.Id),link.Name,
             u', '.join(unicode(boxes._id_int(w.Id)) for w in walls)):inst for inst,link,walls in matches}
    chosen=select_list.SelectFromList.show(sorted(options),
        title=tr(u'Боксы в соседних стенах — выберите для подсветки',u'Boxes overlapping neighboring walls — select to highlight'),multiselect=True)
    if chosen:
        selected=[options[label] for label in chosen]
        uidoc.Selection.SetElementIds(List[ElementId]([inst.Id for inst in selected]))
        uidoc.ShowElements(List[ElementId]([inst.Id for inst in selected]))
        points=[p for inst in selected for p in boxes._box_points(inst.get_BoundingBox(None))]
        zoom_to_fit_points(uidoc,uidoc.ActiveView,points)
