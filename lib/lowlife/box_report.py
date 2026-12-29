# -*- coding: utf-8 -*-
"""Local, offline plan report. Only numeric geometry is embedded."""
import io
import os
import tempfile
from lowlife.i18n import tr
from lowlife.documentation_html import render_template


def render(title, pages, warnings, endpoint=None):
    labels = dict(
        sync=tr(u'Синхронизация с Revit',u'Sync with Revit'),
        help=tr(u'Включите для выбора одним кликом. Без синхронизации дважды щёлкните бокс для перехода в Revit.',
                u'Enable for single-click navigation. Otherwise double-click a box to show it in Revit.'),
        offline=tr(u'Нет связи с Revit. Откройте свежий отчёт из модели.',u'Revit disconnected. Open a new report from the model.'),
        document=tr(u'Переключитесь в исходную модель Revit.',u'Activate the original Revit model.'),
        stale=tr(u'Бокс, вид или связь недоступны. Обновите отчёт.',u'Box, view or link unavailable. Refresh the report.'),
        busy=tr(u'Revit занят. Повторите выбор.',u'Revit is busy. Select again.'),
        unselected=tr(u'Проверьте видимость элемента на плане.',u'Check element visibility on the plan.'),
        ok=tr(u'Выбран в Revit',u'Selected in Revit'),
        title=tr(u'Отверстия',u'Openings'), all=tr(u'Все боксы',u'All boxes'),
        clear=tr(u'Без замечаний',u'Clear'), conflict=tr(u'Конфликт',u'Clash'),
        error=tr(u'Проверить',u'Review'), moved=tr(u'Смещён',u'Moved'),
        new=tr(u'Новый',u'New'), changed=tr(u'Изменён',u'Changed'),
        removed=tr(u'Снят',u'Removed'), old=tr(u'Прежний контур',u'Previous outline'),
        route=tr(u'Исходная коммуникация',u'Source route'),
        grid=tr(u'Оси',u'Grids'), structure=tr(u'Конструкции',u'Structures'),
        obstacle=tr(u'Мешающая конструкция',u'Obstructing structure'),
        target=tr(u'Предложено',u'Proposed'), fit=tr(u'Весь этаж',u'Fit level'),
        search=tr(u'Позиция, ID или причина',u'Position, ID or reason'),
        empty=tr(u'Нет боксов',u'No boxes'), mm=tr(u'мм',u'mm'),
        hint=tr(u'Выберите бокс на плане или в списке. Масштаб меняется колесом мыши.',
                u'Select a box on the plan or in the list. Scroll to zoom.'),
        warnings=tr(u'Предупреждения и пропуски',u'Warnings and omissions'))
    return render_template('box_report.html',dict(title=title,pages=pages,warnings=warnings,labels=labels,endpoint=endpoint))


def show(title, pages, warnings):
    folder=tempfile.mkdtemp(prefix='LowLife-Openings-')
    path=os.path.join(folder,'index.html')
    endpoint=None
    try:
        from pyrevit import revit
        from lowlife import box_report_sync
        endpoint=box_report_sync.start(revit.uidoc,pages)
    except Exception as exc:
        warnings=list(warnings)+[tr(u'Синхронизация с Revit недоступна — {}',
                                    u'Revit sync unavailable — {}').format(exc)]
    with io.open(path,'w',encoding='utf-8') as stream:
        stream.write(render(title,pages,warnings,endpoint))
    os.startfile(path)
    return path


def outline(g, delta=None):
    """Plan footprint in model mm. Negate Y for SVG screen coordinates."""
    x,y,z=g['center_mm']
    if delta:
        x,y=x+delta[0],y+delta[1]
    a,b,_=g['x_dir']
    w,d,h=g['size_mm']
    return [[round(x+(i*w*a-j*d*b)/2.,1),round(-y-(i*w*b+j*d*a)/2.,1)]
            for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))]


def route_outlines(doc, data, warnings, position, transform=None):
    """Project straight source solids into the plan's XY frame, with SVG Y pointing down."""
    from pyrevit.api import DB
    from lowlife import opening_tasks_core as core, tray_boxes as boxes
    from lowlife.detector_access_core import convex_hull
    contours = {}
    if not data.get('source_uid'):
        return contours
    options = DB.Options()
    options.DetailLevel = DB.ViewDetailLevel.Fine
    for uid in core.source_ids(data):
        try:
            route = doc.GetElement(uid)
            if not core.in_primary_model(route):
                warnings.append(tr(u'{} · Трасса ID {} из неосновного варианта исключена. Пересчитайте бокс.',
                                   u'{} · Secondary route ID {} excluded. Recalculate this box.').format(
                                       position, boxes._id_int(route.Id)))
                continue
            points = []
            for solid in boxes._solids(route, options):
                for edge in solid.Edges:
                    for p in edge.Tessellate():
                        q = transform.OfPoint(p) if transform is not None else p
                        points.append((round(boxes.mm(q.X), 1), -round(boxes.mm(q.Y), 1)))
            hull = convex_hull(points)
            if len(hull) < 3:
                raise ValueError()
            contours[str(boxes._id_int(route.Id))] = hull
        except Exception:
            warnings.append(tr(u'{} · Не удалось построить контур коммуникации {}.',
                               u'{} · Could not project source route {}.').format(position, uid))
    return contours


def grid_paths(grids, rect):
    """Clip transformed lines and tessellated arcs to the plan, without joining gaps."""
    from lowlife.tray_tags_core import clip_segment, lerp
    paths=[]
    for grid in grids:
        points=[(x,-y) for x,y in grid.get('path',grid.get('line',()))]
        path=[]
        for a,b in zip(points,points[1:]):
            span=clip_segment(a,b,rect)
            if not span:
                continue
            start,end=([round(v,1) for v in lerp(a,b,t)] for t in span)
            if start==end:
                continue
            if not path or path[-1]!=start:
                path=[start]
                paths.append(dict(name=grid['name'],points=path))
            path.append(end)
    return paths


def section_height(z, height, bottom, top):
    """Cut through the overlapping Z interval even if the centre misses the obstacle."""
    lo,hi=max(bottom,z-height/2.),min(top,z+height/2.)
    if hi<=lo:
        return None
    return z if bottom<z<top else (lo+hi)/2.


def context(rows, sources, doc, warnings, hits_by_box=None):
    """Shared drawing layers for placement, revisions and KR. All output in model mm."""
    from pyrevit.api import DB
    from lowlife.ar_plan import _sections
    from lowlife import tray_boxes as boxes, tray_boxes_core, link_datums, opening_tasks_neighbors as neighbors
    from lowlife.tag_layout import rect_inflate, rect_union
    from lowlife.opening_tasks_core import in_primary_model
    from lowlife.opening_tasks_revit import linked_geometry
    cache,obstacles,groups={},{},{}
    rings,background,grids=[],[],[]
    seen=set()
    options=DB.Options()
    options.DetailLevel=DB.ViewDetailLevel.Fine

    def cut(src,el,z):
        key=(src,el.UniqueId,round(z,6))
        if key not in cache:
            plane=DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ,DB.XYZ(0,0,z))
            cache[key]=[[[[round(float(x),1),-round(float(y),1)] for x,y in loop]
                         for loop in section] for section in _sections(el,plane,src.transform or DB.Transform.Identity)]
        return cache[key]

    for data,g,item in rows:
        key=(data['host_link_uid'],data['host_uid'])
        src=sources.get(key[0])
        if not src:
            warnings.append(tr(u'{} · Связь не загружена.',u'{} · Link unavailable.').format(item['pos']))
            continue
        groups.setdefault(src,[]).append((data,g))
        centre=boxes._xyz([boxes.ft(c) for c in g['center_mm']])
        if key not in seen:
            try:
                host=src.doc.GetElement(key[1])
                shapes=cut(src,host,src.to_local(centre).Z) if host and in_primary_model(host) else []
                if shapes:
                    rings.extend(shapes)
                    seen.add(key)
                else:
                    warnings.append(tr(u'{} · Нет сечения конструкции.',u'{} · Missing host section.').format(item['pos']))
            except Exception as ex:
                warnings.append(u'{} · {}'.format(item['pos'],ex))
        if item['state']=='removed':
            continue
        hits=(hits_by_box or {}).get(data.get('owner_uid'))
        if hits is None:
            # Revision and KR snapshots have no placement result. Use their actual frame.
            try:
                frame=linked_geometry(g,src.link,inverse=True) if src.link else g
                hits,errors=neighbors.check_sources(src.link or doc.ProjectInformation,dict(data,kind=g['kind']),
                    {key[0]:src},options,frames={key[0]:frame})
                warnings.extend(u'{} · {}'.format(item['pos'],msg) for _,msg in errors)
            except Exception as ex:
                warnings.append(u'{} · {}'.format(item['pos'],ex))
                continue
        for _,link,others in hits:
            source=sources[link.UniqueId if link is not None else '']
            for el in others:
                label=u'{} · ID {} · {}'.format(el.Category.Name,boxes._id_int(el.Id),link.Name if link else doc.Title)
                try:
                    box=el.get_BoundingBox(None)
                    probe=tray_boxes_core.slab_join_envelope(g)
                    z=section_height(source.to_local(centre).Z,boxes.ft(probe['size_mm'][2]),box.Min.Z,box.Max.Z)
                    if z is None:
                        raise ValueError(tr(u'Нет общего диапазона высот',u'No shared elevation range'))
                    code=u'{}:{}:{}'.format(link.UniqueId if link else '',el.UniqueId,round(z,6))
                    if code not in obstacles:
                        shapes=cut(source,el,z)
                        if not shapes:
                            # A bounding box can include empty space above or below a cut.
                            local=linked_geometry(probe,link,inverse=True) if link else probe
                            body=neighbors.envelope_solid(local)
                            heights=[]
                            try:
                                for solid in source.solids(el,options):
                                    neighbors.overlaps_volume(body,solid,boxes.ft(1.)**3,
                                        on_overlap=lambda part:heights.append(part.ComputeCentroid().Z))
                            finally:
                                body.Dispose()
                            for at in heights:
                                shapes=cut(source,el,at)
                                if shapes:
                                    break
                        if not shapes:
                            raise ValueError(tr(u'Нет сечения',u'No section'))
                        obstacles[code]=dict(label=label,rings=shapes,uid=el.UniqueId,
                                             link_uid=link.UniqueId if link else '')
                    item.setdefault('blockers',[]).append(code)
                except Exception as ex:
                    warnings.append(u'{} · {} · {}'.format(item['pos'],label,ex))

    cats=DB.BuiltInCategory
    for src,entries in groups.items():
        try:
            # Context uses the source datum, independent of differences between KR and VIS.
            datums=[data.get('level',{}).get('elevation_mm') for data,g in entries if data.get('level')]
            elevations=sorted(v for v in datums if v is not None)
            z=elevations[len(elevations)//2] if elevations else entries[0][1]['center_mm'][2]
            section=src.to_local(DB.XYZ(0,0,boxes.ft(z+1200))).Z
            corners=[src.to_local(DB.XYZ(boxes.ft(x),boxes.ft(-y),boxes.ft(z))) for data,g in entries for x,y in outline(g)]
            pad=DB.XYZ(boxes.ft(10000),boxes.ft(10000),boxes.ft(1500))
            region=boxes._outline([p.Add(pad) for p in corners]+[p.Subtract(pad) for p in corners])
            categories=[cats.OST_Walls,cats.OST_StructuralColumns,cats.OST_Floors]
            for el in src.hosts(categories,region):
                key=(src.link.UniqueId if src.link else '',el.UniqueId)
                if key in seen:
                    continue
                try:
                    bbox=el.get_BoundingBox(None)
                    if not bbox:
                        continue
                    if boxes._id_int(el.Category.Id)==int(cats.OST_Floors):
                        at=(bbox.Min.Z+bbox.Max.Z)/2.
                        if abs(at-(section-boxes.ft(1200)))>boxes.ft(1000):
                            continue
                    elif bbox.Min.Z<section<bbox.Max.Z:
                        at=section
                    else:
                        continue
                    background.extend(cut(src,el,at))
                except Exception as ex:
                    warnings.append(u'ID {} · {}'.format(boxes._id_int(el.Id),ex))
            grids.extend(link_datums.collect_grids(src.doc,src.transform,include_paths=True))
        except Exception as ex:
            warnings.append(u'{} · {}'.format(src.doc.Title,ex))
    points=[pt for shape in rings+background for loop in shape for pt in loop]
    points.extend(pt for _,_,item in rows for pt in item['shape'])
    axes=[]
    if points:
        if not grids:
            grids=link_datums.collect_grids(doc,None,include_paths=True)
        bounds=rect_inflate(rect_union([(x,y,x,y) for x,y in points]),3000)
        axes=grid_paths(grids,bounds)
    return dict(rings=rings,background=background,grids=axes,obstacles=obstacles)


def pages_for(result, progress=None):
    from lowlife import opening_tasks_revit as api, tray_boxes as boxes
    pages=[]
    warnings=[u'ID {} · {}'.format(boxes._id_int(eid),msg) for eid,msg in result.warnings]
    warnings.extend(u'ID {} · {}'.format(boxes._id_int(route.Id),msg) for route,_,msg in result.failed)
    warnings.extend(u'ID {} · {}'.format(boxes._id_int(inst.Id),msg) for inst,msg in result.filter_errors)
    for level,rows,state,proposals,advice,sources,plan,clean in result.pages:
        if progress:
            progress(len(pages),len(result.pages))
        items=[]
        hosts=[]
        for inst,data in rows:
            uid=inst.UniqueId
            try:
                g=api.host_geometry(inst,data,None)
                delta=proposals[uid][2] if uid in proposals else None
                item=dict(id=int(boxes._id_int(inst.Id)),box_uid=uid,pos=data['coord_position'],state=state[uid],
                          note=advice.get(uid,u''),shape=outline(g),size=g['size_mm'],z=g['center_mm'][2])
                item['routes']=route_outlines(inst.Document,data,warnings,item['pos'])
                if delta:
                    if state[uid]=='moved':
                        item['old']=outline(g,[-v for v in delta])
                    else:
                        item['target']=outline(g,delta)
                items.append(item)
                check=g
                if delta and state[uid]=='moved':
                    check=dict(g,center_mm=[x-d for x,d in zip(g['center_mm'],delta)])
                hosts.append((data,check,item))
            except Exception as exc:
                warnings.append(u'{} · {}'.format(data['coord_position'],exc))
        layers=context(hosts,sources,plan.Document,warnings,result.report_hits)
        pages.append(dict(name=plan.Name,plan_uid=plan.UniqueId,items=items,views=[v.Name for v in (plan,clean) if v is not None],**layers))
    return sorted(pages,key=lambda p:p['name']),warnings
