# -*- coding: utf-8 -*-
"""Build the bundled LowLife route family in Revit 2024 (developer tool)."""
import math
import os
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
from Autodesk.Revit import DB
from lowlife.family_adapt_edit import build_line, edit
from lowlife.tray_section import mm_to_feet
from lowlife.route_lines_settings import ROLES

DEFAULTS = {key: name for key, _, name in ROLES}
NAMES = tuple(DEFAULTS[k] for k in ("pipe", "box", "tray", "pipe_open"))


def annotation(fd):
    fm = fd.FamilyManager
    view = next(v for v in DB.FilteredElementCollector(fd).OfClass(DB.View)
                if v.ViewType == DB.ViewType.DrawingSheet)
    with edit(fd):
        # Stock annotation templates can include an instructional text note.
        for note_id in DB.FilteredElementCollector(fd).OfClass(DB.TextNote).ToElementIds():
            fd.Delete(note_id)
        for plane in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane):
            if abs(plane.GetPlane().Normal.X) > .999:
                plane.Name = "LL Center X"
        switches = [fm.AddParameter(n, DB.GroupTypeId.Graphics, DB.SpecTypeId.Boolean.YesNo, True)
                    for n in (u"LL Circle", u"LL Channel", u"LL Cover", u"LL Exposed")]
        coordinates = [(-.75, .5), (-.75, -.5), (.75, -.5), (.75, .5), (-.95, .5), (.95, .5)]
        points = [DB.XYZ(mm_to_feet(x), mm_to_feet(y), 0.) for x, y in coordinates]
        curves = [(DB.Arc.Create(DB.XYZ.Zero, mm_to_feet(.5), 0., 2.*math.pi,
                                 DB.XYZ.BasisX, DB.XYZ.BasisY), 0)]
        curves.extend((DB.Line.CreateBound(points[i], points[i+1]), 1) for i in range(3))
        curves.append((DB.Line.CreateBound(points[4], points[5]), 2))
        curves.append((DB.Line.CreateBound(DB.XYZ(0, mm_to_feet(-.9), 0),
                                         DB.XYZ(0, mm_to_feet(.9), 0)), 3))
        for curve, index in curves:
            item = fd.FamilyCreate.NewDetailCurve(view, curve)
            fm.AssociateElementParameterToFamilyParameter(
                item.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM), switches[index])
        fm.RenameCurrentType(u"LL Route")
    return [p.Definition.Name for p in switches]


def decorate(fd, family, names):
    fm = fd.FamilyManager
    view = next(v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan)
                if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate)
    length = fm.get_Parameter(DB.BuiltInParameter.FAMILY_LINE_LENGTH_PARAM)
    width = fm.CurrentType.AsDouble(length)
    with edit(fd):
        DB.Element.Name.SetValue(family, u"LL Route Symbol")
        symbol = fd.GetElement(next(iter(family.GetFamilySymbolIds())))
        symbol.Activate()
        instance = fd.FamilyCreate.NewFamilyInstance(DB.XYZ(width/2., 0, 0), symbol, view)
        fd.Regenerate()
        switches = []
        for name in names:
            switch = fm.AddParameter(name, DB.GroupTypeId.Graphics, DB.SpecTypeId.Boolean.YesNo, False)
            fm.AssociateElementParameterToFamilyParameter(instance.LookupParameter(name), switch)
            switches.append(switch)
        for i, name in enumerate(NAMES):
            if i:
                fm.NewType(name)
            else:
                fm.RenameCurrentType(name)
            for p, flag in zip(switches, (i in (0,3), i in (1,2), i == 1, i == 3)):
                fm.Set(p, int(flag))
        for family_type in fm.Types:
            fm.CurrentType = family_type
            fd.Regenerate()
            idx = NAMES.index(family_type.Name)
            if [instance.LookupParameter(k).AsInteger() for k in names] != [idx in (0,3), idx in (1,2), idx == 1, idx == 3]:
                raise ValueError('Visibility failed')
        fm.CurrentType = next(t for t in fm.Types if t.Name == NAMES[0])
        refs = DB.ReferenceArray()
        planes = sorted([r for r in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane)
                         if abs(r.GetPlane().Normal.X) > .999], key=lambda r: r.BubbleEnd.X)
        refs.Append(planes[0].GetReference())
        refs.Append(instance.GetReferenceByName("LL Center X"))
        refs.Append(planes[-1].GetReference())
        line = DB.Line.CreateBound(DB.XYZ(0, 1, 0), DB.XYZ(width, 1, 0))
        dim = fd.FamilyCreate.NewDimension(view, line, refs)
        dim.AreSegmentsEqual = True
        fd.Regenerate()
        for value in (width*2, width):
            fm.Set(length, value)
            fd.Regenerate()
            if abs(instance.Location.Point.X - value/2.) > 1e-6:
                raise ValueError('Midpoint failed')
    return instance


def generate(app, directory, output=None):
    fd = app.NewFamilyDocument(os.path.join(directory, 'Metric Generic Model line based.rft'))
    try:
        build_line(fd, False)
        nested = app.NewFamilyDocument(os.path.join(directory, 'Annotations', 'Metric Generic Annotation.rft'))
        try:
            names = annotation(nested)
            family = nested.LoadFamily(fd)
        finally:
            nested.Close(False)
        instance = decorate(fd, family, names)
        if output:
            fd.SaveAs(output)
        return [len(list(fd.FamilyManager.Types)), instance.Location.Point.X]
    finally:
        fd.Close(False)


if __name__ == '__main__' or '__revit__' in globals():
    app = getattr(__revit__, 'Application', __revit__)
    folder = os.path.join(os.path.dirname(os.path.normpath(app.FamilyTemplatePath)), 'English')
    generate(app, folder, os.path.join(ROOT, 'lib', 'lowlife', 'assets', 'LL_Route.rfa'))
