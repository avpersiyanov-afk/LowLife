# -*- coding: utf-8 -*-
"""On-demand check of final task envelopes against neighboring linked walls."""
try:
    unicode
except NameError:
    unicode = str

from System.Collections.Generic import List
from Autodesk.Revit.Exceptions import InvalidOperationException
from Autodesk.Revit.DB import (BooleanOperationsUtils, BooleanOperationsType, SolidUtils, Transform,
    BoundingBoxIntersectsFilter, BuiltInCategory, CurveLoop, ElementId,
    FilteredElementCollector, GeometryCreationUtilities, Line, Options, XYZ, FamilyInstance)
from lowlife.i18n import tr
from lowlife import opening_tasks_revit as api, tray_boxes as boxes


def envelope_solid(g):
    """Logical sized box, independent of symbolic family lines and nested geometry."""
    center=boxes._xyz([boxes.ft(v) for v in g['center_mm']])
    x=boxes._xyz(g['x_dir'])
    y=XYZ(-x.Y,x.X,0)
    w,d,h=[boxes.ft(v) for v in g['size_mm']]
    base=center.Subtract(XYZ(0,0,h/2.0))
    points=[base.Add(x.Multiply(a*w/2.0)).Add(y.Multiply(b*d/2.0))
            for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    loop=CurveLoop()
    for i in range(4):
        loop.Append(Line.CreateBound(points[i],points[(i+1)%4]))
    return GeometryCreationUtilities.CreateExtrusionGeometry(List[CurveLoop]([loop]),XYZ.BasisZ,h)


def overlaps_volume(first, second, minimum_volume=0.0, retry_scaled=False,
                    allow_contact=None, strict=False):
    """Test positive overlap in cubic feet. Inspect contact only in original coordinates."""
    try:
        intersection = BooleanOperationsUtils.ExecuteBooleanOperation(
            first, second, BooleanOperationsType.Intersect)
    except InvalidOperationException:
        if not retry_scaled or allow_contact is not None:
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
        return volume > minimum_volume and not (allow_contact and allow_contact(intersection))
    finally:
        intersection.Dispose()


def neighbor_hits(body, candidates, host_uid, solids, on_error=None):
    """The host is excluded only within its actual source instance."""
    hits = []
    for element in candidates:
        if element.UniqueId == host_uid:
            continue
        try:
            bodies = solids(element)
            if not bodies:
                raise ValueError(tr(u'Нет геометрии соседней конструкции {}.',
                                    u'Missing neighboring structure geometry {}.').format(element.UniqueId))
            if any(overlaps_volume(body, solid, boxes.ft(1.0)**3, retry_scaled=True, strict=True)
                   for solid in bodies):
                hits.append(element)
        except Exception as ex:
            if on_error is None:
                raise
            on_error(ex)
    return hits


def check_sources(inst, data, sources, options):
    """Test the actual sized box in each selected source frame, including local hosts."""
    categories = [BuiltInCategory.OST_Walls, BuiltInCategory.OST_Floors, BuiltInCategory.OST_Roofs]
    hits, errors = [], []
    for uid, source in sources.items():
        body = None
        try:
            body = envelope_solid(api.host_geometry(inst, data, source.link))
            region = boxes._outline(boxes._box_points(body.GetBoundingBox()))
            own = data['host_uid'] if uid == data['host_link_uid'] else None
            adjacent = neighbor_hits(body, source.hosts(categories, region), own,
                                     lambda el:source.solids(el, options),
                                     lambda ex:errors.append((inst.Id, unicode(ex))))
            if adjacent:
                hits.append((inst, source.link, adjacent))
        except Exception as ex:
            errors.append((inst.Id, unicode(ex)))
        finally:
            if body is not None:
                body.Dispose()
    return hits, errors


def check(doc, elements):
    """Return [(box, link, [walls])], [(box, error)]. No model writes."""
    matches,errors=[],[]
    options=Options()
    solids={}
    for inst in elements:
        body=None
        try:
            data=api.metadata(inst)
            if not data or data.get('owner_uid')!=inst.UniqueId:
                continue
            link=doc.GetElement(data['host_link_uid'])
            linked=link.GetLinkDocument() if link is not None else None
            if linked is None:
                raise ValueError(tr(u'Связь конструкции не загружена.',u'Host link is unloaded.'))
            body=envelope_solid(api.host_geometry(inst,data,link))
            region=BoundingBoxIntersectsFilter(boxes._outline(boxes._box_points(body.GetBoundingBox())))
            def cached(wall):
                key = (link.UniqueId, wall.UniqueId)
                if key not in solids:
                    solids[key] = boxes._solids(wall, options)
                return solids[key]
            candidates = FilteredElementCollector(linked).OfCategory(
                BuiltInCategory.OST_Walls).WhereElementIsNotElementType().WherePasses(region)
            walls = neighbor_hits(body, candidates, data['host_uid'], cached)
            if walls:
                matches.append((inst,link,walls))
        except Exception as ex:
            errors.append((inst,unicode(ex)))
        finally:
            if body is not None:
                body.Dispose()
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
