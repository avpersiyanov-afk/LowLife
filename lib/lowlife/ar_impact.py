# -*- coding: utf-8 -*-
"""Read-only SS checks. Bounds in host mm, solids in host feet."""
from lowlife.slab_marks_core import BoxGrid, point_in_polygon
from lowlife.tag_layout import segment_hits_rect, rect_inflate, rect_gap
from lowlife.service_circuit_adapters import infer_system
from lowlife.ar_levels_core import rectangle

SYSTEMS = dict(SCS=u"СКС", SKUD=u"СКУД", SOT=u"СОТ", SPS=u"СПС",
               SOUE=u"СОУЭ", SPA=u"СПА", KNS=u"КНС", SOTS=u"СОТС")
ROUTES = ('CableTray', 'CableTrayFitting', 'Conduit', 'ConduitFitting', 'Wire')
DEVICES = ('DataDevices', 'CommunicationDevices', 'SecurityDevices', 'TelephoneDevices',
           'FireAlarmDevices', 'ElectricalEquipment', 'ElectricalFixtures', 'NurseCallDevices')


def classify(workset, rules, route=False):
    import re
    name = (workset or u"").upper()
    matches = set(k for k, word in rules if word and word.strip() and word.upper().strip() in name)
    if not matches:
        for token in re.findall(u"[A-ZА-ЯЁ0-9]+", name):
            code = infer_system('', token)
            matches.update(k for k, ru in SYSTEMS.items() if token in (k, ru) or code == k)
    if len(matches) == 1:
        return matches.pop()
    return 'KNS' if route and not matches else 'unknown'


def settings():
    from lowlife import scs_settings, skud_settings, fire_alarm_settings as fire
    skud = skud_settings.get_settings_silent()
    rules = [('SCS', scs_settings.get_settings_silent().get('workset_filter_key')),
             ('SKUD', skud.get('controller_workset_keyword')),
             ('SKUD', skud.get('workset_filter_key'))]
    previous = fire._current_system
    try:
        for key in ('SPS', 'SOUE', 'SPA'):
            fire.set_system(key)
            rules.append((key, fire.get_settings_silent().get('workset_filter_key')))
    finally:
        fire.set_system(previous)
    return rules


def xy(box):
    return box[0], box[1], box[3], box[4]


def room_hit(box, loops):
    rect = rect_inflate(xy(box), 0.1)
    x, y = (box[0]+box[3])/2.0, (box[1]+box[4])/2.0
    inside = sum(point_in_polygon(x, y, loop) for loop in loops if len(loop) >= 3) % 2
    edge = any(segment_hits_rect(loop[i-1], p, rect)
               for loop in loops for i, p in enumerate(loop))
    return inside, edge


def check_solids(first, second, overlap):
    failed = not first or not second
    for a in first:
        for b in second:
            try:
                if overlap(a, b, 1e-9):
                    return 'collision'
            except Exception:
                failed = True
    return 'review' if failed else None


class Changes(object):
    def __init__(self, changes, before, current):
        self.grid = BoxGrid()
        self.by_id = {}
        for level, rows in changes.items():
            maps = [{r['id']: uid for uid, r in snap['rows'][level].items()}
                    for snap in (before, current)]
            for index, (_, old, new) in enumerate(rows):
                uid = maps[int(bool(new))][(new or old)['id']]
                item = (level, index, uid, old, new)
                for row in (old, new):
                    if row:
                        self.by_id.setdefault(row['id'], []).append(item)
                        self.grid.add(item, xy(row['box']))

    def candidates(self, box, host):
        found = []
        seen = set()
        for item in self.by_id.get(host, []) + list(self.grid.overlapping(xy(box))):
            level, index, uid, old, new = item
            if (level, index) in seen:
                continue
            seen.add((level, index))
            hits = [bool(r and r['box'][2] <= box[5] and r['box'][5] >= box[2]
                         and not rect_gap(xy(r['box']), xy(box))) for r in (old, new)]
            reasons = []
            if any(r and r['id'] == host for r in (old, new)):
                reasons.append('support')
            if 'boundary' in (new or old):
                loops = [(r or {}).get('boundary') or [] for r in (old, new)]
                if any(hits) and loops[0] != loops[1]:
                    a, b = [room_hit(box, rings) if hit else (0, False)
                            for rings, hit in zip(loops, hits)]
                    if a != b or a[1] or b[1] or not any(loops):
                        reasons.append('room')
                exact = False
            else:
                if hits[0] and (not new or old['box'] != new['box']):
                    reasons.append('history')
                exact = hits[1]
            if reasons or exact:
                found.append((level, index, uid, reasons, exact))
        return found


def analyze(doc, link, changes, before, current):
    from Autodesk.Revit import DB
    from System.Collections.Generic import List
    from lowlife.linked_elements import loaded_links
    from lowlife.element_ids import id_value
    from lowlife.json_snapshot_common import xyz_mm, safe_name
    from lowlife.loi_fill import _transform_bbox, get_element_solids
    from lowlife.opening_tasks_neighbors import overlaps_volume
    from lowlife.scs import get_workset_name
    from lowlife import sot_settings
    index = Changes(changes, before, current)
    rules = settings()
    cameras = set(str(i) for ids in sot_settings.load_schematic_category_device_type_ids().values()
                  for i in (ids or []))
    ar = link.GetLinkDocument()
    ar_transform = link.GetTotalTransform()
    cache = {}
    bic = DB.BuiltInCategory
    categories = List[bic]([getattr(bic, 'OST_'+k) for k in ROUTES + DEVICES])
    routes = set(int(getattr(bic, 'OST_'+k)) for k in ROUTES)
    result = dict(rows=[], skipped=0, project=str(doc.ProjectInformation.UniqueId),
                  ar=str(ar.ProjectInformation.UniqueId), instance=str(link.UniqueId),
                  instanceId=str(id_value(link.Id)))
    for source in [None] + list(loaded_links(doc)):
        model = source.GetLinkDocument() if source else doc
        transform = source.GetTotalTransform() if source else None
        elements = DB.FilteredElementCollector(model).WherePasses(
            DB.ElementMulticategoryFilter(categories)).WhereElementIsNotElementType()
        for el in elements:
            try:
                face = getattr(el, 'HostFace', None)
                host = (id_value(face.LinkedElementId) if source is None and face and face.ElementId == link.Id
                        else id_value(el.Host.Id) if source and source.Id == link.Id and getattr(el, 'Host', None) else None)
                bounds = _transform_bbox(el.get_BoundingBox(None), transform)
                if not bounds:
                    result['skipped'] += 1
                    continue
                box = [float(v) for v in xyz_mm(bounds.Min)+xyz_mm(bounds.Max)]
                solids = None
                for level, number, uid, reasons, exact in index.candidates(box, host):
                    if exact:
                        try:
                            if uid not in cache:
                                cache[uid] = get_element_solids(ar.GetElement(uid), ar_transform, strict=True)
                            if solids is None:
                                solids = get_element_solids(el, transform, strict=True)
                            status = check_solids(cache[uid], solids, overlaps_volume)
                        except Exception:
                            status = 'review'
                        if status:
                            reasons.append(status)
                    if not reasons:
                        continue
                    route = id_value(el.Category.Id) in routes
                    axis = []
                    if route:
                        try:
                            curve = el.Location.Curve
                            axis = [[float(v) for v in xyz_mm(transform.OfPoint(p) if transform else p)[:2]]
                                    for p in curve.Tessellate()]
                            if len(set(map(tuple, axis))) < 2:
                                axis = []
                        except Exception:
                            axis = []
                    system = classify(get_workset_name(el), rules, route and id_value(el.Category.Id) != int(bic.OST_Wire))
                    if not source and str(id_value(el.GetTypeId())) in cameras:
                        system = 'SOT'
                    result['rows'].append(dict(level=str(level), change=number, arUid=str(uid),
                        doc=str(model.ProjectInformation.UniqueId), link=str(source.UniqueId) if source else '',
                        linkId=str(id_value(source.Id)) if source else '', id=str(id_value(el.Id)),
                        uid=str(el.UniqueId), name=safe_name(el), system=system, reasons=reasons,
                        route=route, axis=axis, points=rectangle(box, 0)))
            except Exception:
                result['skipped'] += 1
    return result
