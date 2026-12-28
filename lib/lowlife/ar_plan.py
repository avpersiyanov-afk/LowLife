# -*- coding: utf-8 -*-
"""Vector underlays from existing floor plans in an AR document."""
from Autodesk.Revit import DB
from System.Collections.Generic import List
from lowlife.element_ids import id_value
from lowlife.equipment_tags import _walk_geometry
from lowlife.json_snapshot_common import xyz_mm, safe_name
from lowlife.json_snapshot_rooms import boundary_mm, _number
from lowlife import ar_levels_core as core
from lowlife.room_explication import _text_param
from lowlife.loi_fill import get_element_solids

CATS = (DB.BuiltInCategory.OST_Walls, DB.BuiltInCategory.OST_Doors,
        DB.BuiltInCategory.OST_Windows, DB.BuiltInCategory.OST_Rooms)


def _priority(view):
    # Prefer primary plans with all architectural categories enabled.
    hidden = sum(view.GetCategoryHidden(DB.ElementId(cat)) for cat in CATS)
    return (hidden, view.GetPrimaryViewId() != DB.ElementId.InvalidElementId,
            abs(view.Scale - 100), id_value(view.Id))


class _Paths(list):
    """Keep the per-curve boundaries passed by equipment_tags._walk_geometry."""
    def __init__(self, transform):
        list.__init__(self)
        self.transform = transform

    def extend(self, points):
        path = [xyz_mm(self.transform.OfPoint(p))[:2] for p in points]
        if len(path) > 1 and any(p != path[0] for p in path):
            self.append(path)


def _sections(el, plane, transform):
    # Horizontal faces of the clipped solids preserve wall joins and openings.
    sections = []
    for solid in get_element_solids(el):
        clipped = DB.BooleanOperationsUtils.CutWithHalfSpace(solid, plane)
        if clipped is None:
            continue
        for face in clipped.Faces:
            if (not isinstance(face, DB.PlanarFace) or face.FaceNormal.Z > -0.99999
                    or abs(face.Origin.Z - plane.Origin.Z) > 1e-5):
                continue
            rings = []
            for loop in face.GetEdgesAsCurveLoops():
                ring = [xyz_mm(transform.OfPoint(p))[:2] for curve in loop
                        for p in list(curve.Tessellate())[:-1]]
                if len(ring) >= 3:
                    rings.append(ring)
            if rings:
                sections.append(rings)
    return sections


def room_fields(room, number_param, keep_parking_name=False):
    name = _text_param(room, DB.BuiltInParameter.ROOM_NAME)
    if not keep_parking_name:
        name = core.room_name(name)
    number = _text_param(room, name=number_param) if number_param else _number(room)
    return dict(name=name, number=number.strip())


def _read_plan(model, view, transform, number_param):
    vr = view.GetViewRange()
    cut = DB.PlanViewPlane.CutPlane
    level = model.GetElement(vr.GetLevelId(cut)) or view.GenLevel
    z = level.ProjectElevation + vr.GetOffset(cut)
    plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z))
    opts = DB.Options()
    opts.View = view
    walls, openings, rooms = [], [], []
    skipped = 0
    categories = DB.ElementMulticategoryFilter(List[DB.BuiltInCategory](list(CATS)))
    elements = DB.FilteredElementCollector(model, view.Id).WherePasses(categories)
    # A presentation plan may hide whole groups of rooms using view filters.
    by_id = dict((id_value(e.Id), e) for e in elements.WhereElementIsNotElementType())
    level_rooms = DB.FilteredElementCollector(model).OfCategory(DB.BuiltInCategory.OST_Rooms)
    for room in level_rooms.WherePasses(DB.ElementLevelFilter(view.GenLevel.Id)).WhereElementIsNotElementType():
        by_id[id_value(room.Id)] = room
    for el in by_id.values():
        try:
            if isinstance(el, DB.Wall):
                walls.extend(_sections(el, plane, transform))
            elif isinstance(el, DB.Architecture.Room):
                loops = boundary_mm(el, transform)
                if loops and el.Location:
                    rooms.append(dict(loops=loops, xy=xyz_mm(transform.OfPoint(el.Location.Point))[:2],
                                      **room_fields(el, number_param)))
            else:
                paths = _Paths(transform)
                _walk_geometry(el.get_Geometry(opts), paths, [])
                # Some families draw the leaf as a solid and only the swing as a curve.
                try:
                    for rings in _sections(el, plane, transform):
                        for loop in rings:
                            paths.append(loop + loop[:1])
                except Exception:
                    if not paths:
                        raise
                if paths:
                    openings.append(paths)
                else:
                    skipped += 1
        except Exception:
            skipped += 1
    if walls or openings or rooms:
        return dict(view=safe_name(view), walls=walls, openings=openings, rooms=rooms, skipped=skipped)


def collect(model, transform, level_ids, number_param):
    if not level_ids:
        return {}
    selected = {}
    for view in DB.FilteredElementCollector(model).OfClass(DB.ViewPlan):
        if view.IsTemplate or view.ViewType != DB.ViewType.FloorPlan or not view.GenLevel:
            continue
        uid = view.GenLevel.UniqueId
        if uid not in level_ids:
            continue
        score = _priority(view)
        if uid not in selected or score < selected[uid][0]:
            selected[uid] = score, view
    plans = {}
    for uid, (_, view) in selected.items():
        try:
            plans[uid] = _read_plan(model, view, transform, number_param)
        except Exception:
            from pyrevit import script
            script.get_logger().warning("AR underlay failed: %s", view.Id, exc_info=True)
    return plans
