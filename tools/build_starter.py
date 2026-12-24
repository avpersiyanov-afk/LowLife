# -*- coding: utf-8 -*-
"""Build missing starter assets with pyrevit run (Revit 2024, English metric templates)."""
import math
import os
import sys
import traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
from Autodesk.Revit import DB
from lowlife.family_adapt_edit import edit
from lowlife.family_adapt import repair
from lowlife.tray_section import mm_to_feet as mm
from lowlife.starter_catalog import PANEL, SOURCES, assets, asset_name, type_name, CAMERA, SPEAKER, parameter_rows

XYZ = DB.XYZ


def body(fd, width, depth, height, z=0., x=0., y=0., circular=False):
    origin = XYZ(mm(x), mm(y), mm(z))
    plane = DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(XYZ.BasisZ, origin))
    profile = DB.CurveArray()
    if circular:
        for a in (0., math.pi):
            profile.Append(DB.Arc.Create(origin, mm(width/2.), a, a+math.pi, XYZ.BasisX, XYZ.BasisY))
    else:
        points = [origin + XYZ(i*mm(width/2.), j*mm(depth/2.), 0)
                  for i, j in ((-1,-1),(1,-1),(1,1),(-1,1))]
        for p, q in zip(points, points[1:] + points[:1]):
            profile.Append(DB.Line.CreateBound(p, q))
    loops = DB.CurveArrArray()
    loops.Append(profile)
    return fd.FamilyCreate.NewExtrusion(True, loops, plane, mm(height))


def model(fd, item):
    w, d, h = item.size
    shape = item.shape
    fm = fd.FamilyManager
    spec = DB.SpecTypeId
    if item.code in ('bullet', 'dome'):
        for key, kind, value, instance in (
                ('focal_length_param_name', spec.Length, mm(3.6), True),
                ('sensor_format_param_name', spec.String.Text, CAMERA['sensor_format'], False),
                ('distance_param_name', spec.Length, mm(10000), True),
                ('camera_h_res_param_name', spec.Int.Integer, 1920, False),
                ('tilt_param_name', spec.Angle, math.radians(15), True)):
            fm.Set(fm.AddParameter(CAMERA[key], DB.GroupTypeId.Data, kind, instance), value)
    if item.code == 'speaker':
        for key, value in (('kind_param_name', u'Потолочный'), ('power_param_name', u'1 / 3 / 6')):
            fm.Set(fm.AddParameter(SPEAKER[key], DB.GroupTypeId.Data, spec.String.Text, False),value)
        fm.Set(fm.AddParameter(SPEAKER['spl_param_name'], DB.GroupTypeId.Data, spec.Number, False), 90.)

    if shape == 'node':
        # The marker must intersect the plan view range above its level.
        body(fd, w, d, h, 0, circular=True)
        return
    if shape in ('disk','speaker','dome'):
        body(fd, w, d, h*.35, -h*.35, circular=True)
        body(fd, w*.78, d*.78, h*.65, -h, circular=True)
        return
    if shape == 'box':
        return box(fd, item)
    if shape == 'monitor':
        body(fd,w*.45,d,15)
        body(fd,w*.08,d*.25,h*.25,15)
        body(fd,w,35,h*.75,h*.25+15)
        return
    if shape == 'shaft':
        fd.FamilyManager.Set(fd.FamilyManager.AddParameter(
            u'СС', DB.GroupTypeId.Data, DB.SpecTypeId.Boolean.YesNo, True), 1)
    z = 0 if shape in ('rack','shaft') else -h/2.
    body(fd,w,d,h,z)
    if shape == 'socket':
        for i in range(item.count):
            body(fd,w*.4/item.count,5,h*.36,-h*.18,
                 (i-(item.count-1)/2.)*w*.5,-d/2.-2.5)
    elif shape in ('panel','rack','module'):
        body(fd,w*.86,6,h*.86,z+h*.07,0,-d/2.-3)
        for i in range(3):
            body(fd,w*.38,4,h*.036,z+h*(.68+i*.07),-w*.14,-d/2.-8)
    elif shape in ('reader','siren','sign','button','camera'):
        body(fd,w*.7,d*.18,h*.62,-h*.31,0,-d*.59)
    elif shape in ('contact','lock'):
        body(fd,w*.2,d*.9,h*.9,-h*.45,w*.66,0)


def box(fd, item):
    w, d, h = item.size
    form = body(fd,w,d,h/2.)
    form.get_Parameter(DB.BuiltInParameter.EXTRUSION_START_PARAM).Set(mm(-h/2.))
    fd.Regenerate()
    fm = fd.FamilyManager
    view = next(v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan)
                if v.ViewType == DB.ViewType.FloorPlan)
    for name, value, axis in zip((u'Ширина',u'Глубина',u'Высота'),item.size,
                                 (XYZ.BasisX, XYZ.BasisY, XYZ.BasisZ)):
        p = fm.AddParameter(name, DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, True)
        fm.Set(p, mm(value))
        half = fm.AddParameter(name + u' LL', DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, True)
        fm.SetFormula(half, name + ' / 2')
        if axis.Z:
            neg = fm.AddParameter(u'Низ LL', DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, True)
            fm.SetFormula(neg, '-' + name + ' / 2')
            for key, label in (('START',neg),('END',half)):
                fm.AssociateElementParameterToFamilyParameter(
                    form.get_Parameter(getattr(DB.BuiltInParameter,'EXTRUSION_'+key+'_PARAM')), label)
            continue
        center = next(r for r in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane)
                      if abs(r.GetPlane().Normal.DotProduct(axis)) > .999 and
                      abs(r.GetPlane().Origin.DotProduct(axis)) < 1e-6)
        from lowlife.family_adapt import faces
        for area, ref, pt in faces(fd):
            if abs(abs(pt.DotProduct(axis))-mm(value/2.)) < 1e-6:
                refs = DB.ReferenceArray()
                refs.Append(center.GetReference())
                refs.Append(ref)
                dim = fd.FamilyCreate.NewDimension(view, DB.Line.CreateBound(XYZ.Zero, pt), refs)
                dim.FamilyLabel = half
        fd.Regenerate()


def symbol(fd, item):
    view = next(v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan)
                if not v.IsTemplate)
    def line(x,y,a,b):
        fd.FamilyCreate.NewDetailCurve(view,DB.Line.CreateBound(
            XYZ(mm(x),mm(y),0), XYZ(mm(a),mm(b),0)))
    if item.shape in ('disk','dome','speaker','button','reader'):
        fd.FamilyCreate.NewDetailCurve(view, DB.Arc.Create(XYZ.Zero,mm(3),0.,2*math.pi,
                                                          XYZ.BasisX,XYZ.BasisY))
    else:
        line(-4,-3,4,-3)
        line(4,-3,4,3)
        line(4,3,-4,3)
        line(-4,3,-4,-3)
    if item.code in SOURCES.values():
        line(-4,-3,4,3)
        line(-4,3,4,-3)
    elif item.shape in ('camera','dome'):
        line(-2,0,2,2)
        line(-2,0,2,-2)
        line(2,-2,2,2)
    elif item.shape == 'socket':
        for i in range(item.count):
            x = (i-(item.count-1)/2.)*3
            line(x-1,1,x,-1)
            line(x,-1,x+1,1)
    else:
        line(-2,0,2,0)
        if item.shape in ('button','module','disk'):
            line(0,-2,0,2)


def generate(app):
    folder = os.path.join(os.path.dirname(os.path.normpath(app.FamilyTemplatePath)), 'English')
    directory = os.path.join(ROOT,'lib','lowlife','assets','starter')
    if not os.path.isdir(directory):
        os.makedirs(directory)
    from lowlife import fop_setup as fs, fop_catalog as fc
    path = os.path.join(directory, 'LL.txt')
    old = fs.connected_path(app)
    try:
        if not fs.create_file(path):
            raise IOError(path)
        source = fs.open_file(app, path)
        for row in parameter_rows(SOURCES, complete=True):
            if not fs.find_definition(source, row.Name)[1]:
                fs.create_definition(source, 'LL', row.Name, row.spec.data_type)
    finally:
        app.SharedParametersFilename = old
    errors = []
    for item, detail in assets(SOURCES):
        path = os.path.join(directory, asset_name(item,detail)+u'.rfa')
        if os.path.exists(path):
            continue
        template = 'Detail Item' if detail else (
            'Electrical Equipment' if item.category == PANEL else 'Generic Model')
        fd = app.NewFamilyDocument(os.path.join(folder, 'Metric '+template+'.rft'))
        try:
            with edit(fd):
                for nid in DB.FilteredElementCollector(fd).OfClass(DB.TextNote).ToElementIds():
                    fd.Delete(nid)
                if not detail:
                    fd.OwnerFamily.FamilyCategory = DB.Category.GetCategory(
                        fd,getattr(DB.BuiltInCategory,item.category))
                if not detail and item.category == PANEL:
                    fd.OwnerFamily.get_Parameter(DB.BuiltInParameter.FAMILY_CONTENT_PART_TYPE).Set(
                        int(DB.PartType.OtherPanel))
                fm = fd.FamilyManager
                if fm.CurrentType is None:
                    fm.NewType(type_name(item))
                else:
                    fm.RenameCurrentType(type_name(item))
                if detail:
                    symbol(fd,item)
                else:
                    model(fd,item)
                    if item.shape == 'node':
                        fm.NewType(type_name(item,'SKUD'))
            if item.system and not detail:
                repair(fd,item.system,item.count)
            fd.SaveAs(path)
        except Exception:
            print((item.code,detail,repr(traceback.format_exc())))
            errors.append(item.code)
        finally:
            fd.Close(False)
    if errors:
        raise ValueError(errors)
    print('Starter library generated')


if __name__ == '__main__' or '__revit__' in globals():
    generate(getattr(__revit__,'Application',__revit__))
