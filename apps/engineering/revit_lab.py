# -*- coding: utf-8 -*-
"""Run only with pyrevit CLI in a separate, empty Revit session (see revit_lab.ps1)."""
import os
import sys
import traceback
import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit import DB
from System.Diagnostics import Process
from System import Guid
from contextlib import contextmanager

root=os.environ['LL_LAB_ROOT']
out=os.environ['LL_LAB_OUTPUT']
sys.path.insert(0,os.path.join(root,'lib'))
sys.path.insert(0,os.path.join(root,'apps','engineering'))
report=os.path.join(out,'run.log')
templates=os.path.join(os.environ['PROGRAMDATA'],'Autodesk','RVT 2024','Family Templates','English')


def log(message):
    with open(report,'ab') as stream:
        stream.write((u'%s\n'%message).encode('utf-8'))


def guard(d):
    if d.IsWorkshared or (d.PathName and os.path.dirname(d.PathName)!=out):
        raise RuntimeError('Unexpected document path')
    if not any(d.Equals(x) for x in created):
        raise RuntimeError('Not a lab document')


@contextmanager
def tx(d,title):
    guard(d)
    transaction=DB.Transaction(d,title)
    transaction.Start()
    try:
        yield
        status=transaction.Commit()
        if status!=DB.TransactionStatus.Committed:
            raise RuntimeError('Transaction: '+str(status))
    finally:
        if transaction.GetStatus()==DB.TransactionStatus.Started:
            transaction.RollBack()
        transaction.Dispose()


def save_new(d,name):
    guard(d)
    path=os.path.join(out,name)
    if os.path.exists(path):
        raise RuntimeError('Already exists')
    d.SaveAs(path)
    return path


def family(app,template,name,parameters,size):
    f=app.NewFamilyDocument(os.path.join(templates,template+'.rft'))
    created.append(f)
    try:
        with tx(f,'Synthetic family'):
            m=f.FamilyManager
            m.NewType('Lab')
            for k in parameters:
                m.AddParameter(k,DB.GroupTypeId.Data,DB.SpecTypeId.String.Text,True)
            view=next(v for v in DB.FilteredElementCollector(f).OfClass(DB.View)
                      if not v.IsTemplate and v.ViewType in (DB.ViewType.FloorPlan,DB.ViewType.DraftingView)
                      and abs(v.ViewDirection.Z)>0.99)
            p=[DB.XYZ(a*size,b*size,0) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
            loop=DB.CurveArray()
            for a,b in zip(p,p[1:]+p[:1]):
                loop.Append(DB.Line.CreateBound(a,b))
            if name=='LabDevice':
                profile=DB.CurveArrArray()
                profile.Append(loop)
                plane=DB.SketchPlane.Create(f,DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ,DB.XYZ.Zero))
                f.FamilyCreate.NewExtrusion(True,profile,plane,size)
            else:
                for line in loop:
                    f.FamilyCreate.NewDetailCurve(view,line)
                f.FamilyCreate.NewDetailCurve(view,DB.Line.CreateBound(p[0],p[2]))
        path=save_new(f,name+'.rfa')
        log('family '+name+' '+str(f.OwnerFamily.FamilyCategory.BuiltInCategory))
        return path
    finally:
        guard(f)
        f.Close(False)
        created.pop()


def address_tag(app):
    # Reuse a built-in instance Mark label from an Autodesk metric template.
    template=os.path.join(os.path.dirname(os.path.dirname(templates)),'Templates','Default_M_ENU.rte')
    donor=app.NewProjectDocument(template)
    created.append(donor)
    try:
        tags=list(DB.FilteredElementCollector(donor).OfClass(DB.FamilySymbol)
                  .OfCategory(DB.BuiltInCategory.OST_DoorTags))
        log('donors '+str([x.Family.Name for x in tags]))
        f=donor.EditFamily(next(x.Family for x in tags if x.Family.Name=='M_Door Tag'))
        created.append(f)
        try:
            with tx(f,'Device address label'):
                f.OwnerFamily.FamilyCategory=f.Settings.Categories.get_Item(DB.BuiltInCategory.OST_FireAlarmDeviceTags)
            return save_new(f,'LabTag.rfa')
        finally:
            guard(f)
            f.Close(False)
            created.pop()
    finally:
        guard(donor)
        donor.Close(False)
        created.pop()


def export_view(doc,view,key):
    import base64
    from lowlife.documentation_html import sheet_image
    guard(doc)
    image=sheet_image(doc,view)
    if not image:
        raise RuntimeError('No export: '+key)
    with open(os.path.join(out,key+'.png'),'wb') as stream:
        stream.write(base64.b64decode(image))
    log('PNG '+key)


def main():
    app=getattr(__revit__,'Application',__revit__)
    log('pid %s Revit %s'%(Process.GetCurrentProcess().Id,app.VersionNumber))
    if app.VersionNumber!='2024' or app.Documents.Size or str(Process.GetCurrentProcess().Id) in os.environ['LL_BLOCKED_PIDS'].split(','):
        raise RuntimeError('Only a fresh empty Revit 2024 process is allowed')
    import lowlife.engineering_revit as adapter
    if not os.path.abspath(adapter.__file__).lower().startswith(os.path.join(root,'lib').lower()+os.sep):
        raise RuntimeError('Wrong extension')
    log(adapter.__file__)
    files=[family(app,'Metric Fire Alarm Device','LabDevice',[],0.45),
           family(app,'Metric Detail Item','LabNode',['LabAddress','LabLink','LabTransferred','LabSource','LabRoom'],0.016),
           address_tag(app)]
    project=app.NewProjectDocument(DB.UnitSystem.Metric)
    created.append(project)
    try:
        with tx(project,'Lab project'):
            for path in files:
                obj=clr.Reference[DB.Family]()
                if not project.LoadFamily(path,obj):
                    raise RuntimeError(path)
            level=DB.Level.Create(project,0.0)
            level.Name='Lab 01'
            types=list(DB.FilteredElementCollector(project).OfClass(DB.ViewFamilyType))
            def view_type(kind):
                return next(t.Id for t in types if t.ViewFamily==kind)
            plan=DB.ViewPlan.Create(project,view_type(DB.ViewFamily.FloorPlan),level.Id)
            plan.Name='Lab plan'
            plan.Scale=50
            view=DB.ViewDrafting.Create(project,view_type(DB.ViewFamily.Drafting))
            view.Name='Lab SKUD'
            view.Scale=1
        log('project ready')
        from revit_scenario import exercise,verify
        evidence=exercise(project,plan,view,tx,log,export_view)
        path=save_new(project,'LowLife-Lab.rvt')
        cfg=dict(document=project.ProjectInformation.UniqueId,scope_token=adapter.profile_token(project))
        if not adapter.matches_document(project,cfg):
            raise RuntimeError('Profile rejected original')
        save_new(project,'LowLife-Clone.rvt')
        if project.ProjectInformation.UniqueId!=cfg['document']:
            raise RuntimeError('Clone did not preserve project information identifier')
        if adapter.matches_document(project,cfg):
            raise RuntimeError('Clone inherited connection')
        log('SaveAs kept project UID and isolated profile')
    finally:
        guard(project)
        project.Close(False)
        created.pop()
    reopened=app.OpenDocumentFile(path)
    created.append(reopened)
    try:
        guard(reopened)
        if not adapter.matches_document(reopened,cfg):
            raise RuntimeError('Profile lost on reopen')
        log('Original profile recognized on reopen')
        verify(reopened,evidence,log)
        views=dict(SKUD=evidence['view'],Plan=evidence['plan'])
        for key,data in evidence['others'].items():
            views[key]=data['view']
        for key,uid in sorted(views.items()):
            export_view(reopened,reopened.GetElement(uid),key)
        log('PASS')
    finally:
        guard(reopened)
        reopened.Close(False)


created=[]
try:
    main()
except Exception:
    log(traceback.format_exc())
    raise
