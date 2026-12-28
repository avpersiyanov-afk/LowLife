# -*- coding: utf-8 -*-
"""Local, offline plan report. Only numeric geometry is embedded."""
import io
import os
import tempfile
from lowlife.i18n import tr
from lowlife.documentation_html import render_template


def render(title, pages, warnings):
    labels = dict(
        title=tr(u'Отверстия',u'Openings'), all=tr(u'Все боксы',u'All boxes'),
        clear=tr(u'Без замечаний',u'Clear'), conflict=tr(u'Конфликт',u'Clash'),
        error=tr(u'Проверить',u'Review'), moved=tr(u'Смещён',u'Moved'),
        new=tr(u'Новый',u'New'), changed=tr(u'Изменён',u'Changed'),
        removed=tr(u'Снят',u'Removed'), old=tr(u'Прежний контур',u'Previous outline'),
        route=tr(u'Исходная коммуникация',u'Source route'),
        target=tr(u'Предложено',u'Proposed'), fit=tr(u'Весь этаж',u'Fit level'),
        search=tr(u'Позиция, ID или причина',u'Position, ID or reason'),
        empty=tr(u'Нет боксов',u'No boxes'), mm=tr(u'мм',u'mm'),
        hint=tr(u'Выберите бокс на плане или в списке. Масштаб меняется колесом мыши.',
                u'Select a box on the plan or in the list. Scroll to zoom.'),
        warnings=tr(u'Предупреждения и пропуски',u'Warnings and omissions'))
    return render_template('box_report.html',dict(title=title,pages=pages,warnings=warnings,labels=labels))


def show(title, pages, warnings):
    folder=tempfile.mkdtemp(prefix='LowLife-Openings-')
    path=os.path.join(folder,'index.html')
    with io.open(path,'w',encoding='utf-8') as stream:
        stream.write(render(title,pages,warnings))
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


def context(rows, sources):
    """Slice the actual hosts in link coordinates. Preserve openings and transforms."""
    from pyrevit.api import DB
    from lowlife.ar_plan import _sections
    from lowlife import tray_boxes as boxes
    seen=set()
    rings=[]
    missed=0
    for data,g in rows:
        key=(data['host_link_uid'],data['host_uid'])
        if key in seen:
            continue
        seen.add(key)
        try:
            src=sources[key[0]]
            host=src.doc.GetElement(key[1])
            pt=src.to_local(boxes._xyz([boxes.ft(c) for c in g['center_mm']]))
            plane=DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ,pt)
            sections=_sections(host,plane,src.transform or DB.Transform.Identity)
            if not sections:
                missed+=1
            for section in sections:
                rings.append([[[float(x),-float(y)] for x,y in loop] for loop in section])
        except Exception:
            missed+=1
    return rings,missed


def pages_for(result):
    from lowlife import opening_tasks_revit as api, tray_boxes as boxes
    pages=[]
    warnings=[u'ID {} · {}'.format(boxes._id_int(eid),msg) for eid,msg in result.warnings]
    warnings.extend(u'ID {} · {}'.format(boxes._id_int(route.Id),msg) for route,_,msg in result.failed)
    warnings.extend(u'ID {} · {}'.format(boxes._id_int(inst.Id),msg) for inst,msg in result.filter_errors)
    for level,rows,state,proposals,advice,sources,plan,clean in result.pages:
        items=[]
        hosts=[]
        for inst,data in rows:
            uid=inst.UniqueId
            try:
                g=api.host_geometry(inst,data,None)
                hosts.append((data,g))
                delta=proposals[uid][2] if uid in proposals else None
                item=dict(id=int(boxes._id_int(inst.Id)),pos=data['coord_position'],state=state[uid],
                          note=advice.get(uid,u''),shape=outline(g),size=g['size_mm'],z=g['center_mm'][2])
                item['routes']=route_outlines(inst.Document,data,warnings,item['pos'])
                if delta:
                    if state[uid]=='moved':
                        item['old']=outline(g,[-v for v in delta])
                    else:
                        item['target']=outline(g,delta)
                items.append(item)
            except Exception as exc:
                warnings.append(u'{} · {}'.format(data['coord_position'],exc))
        rings,missed=context(hosts,sources)
        if missed:
            warnings.append(tr(u'{} · Не удалось построить контуров конструкций — {}',
                               u'{} · Missing host outlines — {}').format(level.Name,missed))
        pages.append(dict(name=plan.Name,items=items,rings=rings,views=[plan.Name,clean.Name]))
    return sorted(pages,key=lambda p:p['name']),warnings
