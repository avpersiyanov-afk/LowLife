# -*- coding: utf-8 -*-
"""Additional command scenarios for check_starter_more. No external actions or modal UI."""
import os
from Autodesk.Revit import DB
from System import OperationCanceledException
from lowlife import select_list

XYZ = DB.XYZ


def sheets_and_lines(t):
    from lowlife import line_bypass as bypass, change_clouds_ui
    from lowlife import loi_settings, loi_fill, opening_tasks_neighbors
    from System.Collections.Generic import List
    doc = t.doc
    with t.Transaction('LOI and crossing lines'):
        def line(a,b):
            return doc.Create.NewDetailCurve(t.plan,DB.Line.CreateBound(XYZ(*a),XYZ(*b)))
        first = line((10,12,0),(20,12,0))
        second = line((15,5,0),(15,18,0))
        mass = DB.DirectShape.CreateElement(doc,DB.ElementId(DB.BuiltInCategory.OST_Mass))
        shape = opening_tasks_neighbors.envelope_solid(dict(center_mm=[3658,914,610],
                                                            x_dir=[1,0,0],size_mm=[1000]*3))
        mass.SetShape(List[DB.GeometryObject]([shape]))
        mark = DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS
        mass.get_Parameter(mark).Set('LL-Zone')
    t.settings[loi_settings.SETTINGS_FILE_NAME] = dict(param_names_text=DB.LabelUtils.GetLabelFor(mark))
    t.patch(loi_settings,'show_scope_dialog',lambda doc,selected_ids:dict(_view=None,_selected_ids=selected_ids))
    t.run('FillLOI',[t.dev],verify=lambda s:t.dev.get_Parameter(mark).AsString()=='LL-Zone')
    t.patch(bypass,'OperationCanceledException',OperationCanceledException)
    t.patch(bypass,'forms',t)
    t.patch(bypass,'revit',t)
    t.patch(bypass,'ask_diameter_mm',lambda:2.)
    t.patch(bypass,'ask_bypass_mode',lambda:False)
    t.patch(bypass,'ask_side_reference',lambda *a:XYZ(16,12,0))
    def pick(*a):
        if not t.picks:
            raise OperationCanceledException()
        return DB.Reference(t.picks.pop(0))
    t.patch(t,'PickObject',pick)
    t.run('LineBypass',[second,first],verify=lambda s:not second.IsValidObject)
    t.settings['LowLifeChangeClouds_settings.json'] = dict(family_name='LL_TEST',
                 cipher_param='A', number_param='B',date_param='C',code_param='D',content_param='E',order_param='F')
    t.patch(change_clouds_ui,'show_changes_window',lambda name,rows:t.tables.append((name,rows)))
    t.run('ChangeClouds',verify=lambda s:t.tables==[(None,[])])
    t.patch(t,'PickObject',lambda *a:DB.Reference(t.picks[0]))


def drawing(t):
    # Revit reads DXF via DWGImportOptions. No external converter or project files.
    import clr
    doc = t.doc
    path = os.path.join(t.folder,'line.dxf')
    with open(path,'w') as stream:
        stream.write('0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n'
                     '0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0\n20\n0\n30\n0\n'
                     '11\n2000\n21\n0\n31\n0\n0\nENDSEC\n0\nEOF\n')
    options = DB.DWGImportOptions()
    options.ThisViewOnly = True
    options.Unit = DB.ImportUnit.Millimeter
    ref = clr.Reference[DB.ElementId]()
    with t.Transaction('DXF'):
        assert doc.Import(path,options,t.plan,ref)
    t.options['DwgToDrafting'] = lambda values:values[0]
    t.paths['DwgToDrafting'] = 'line.dxf'
    t.run('DwgToDrafting',[doc.GetElement(ref.Value)],verify=lambda s:s['result'].lines>0)


def offline(t, answer=None, verify_mail=None, verify_text=None):
    from lowlife import email_ai, email_tasks_settings, email_tasks_excel, spellcheck_ui
    from lowlife import email_tasks_run
    requests = []
    class Offline(object):
        name = description = 'LL offline'
        def run(self,request,**kwargs):
            requests.append(request)
            if answer:
                return answer(t.key, request)
            return '{"fixes":[],"tasks":[]}'
    t.patch(email_ai,'prepare',lambda *a,**k:Offline())
    settings = email_tasks_settings.load()
    settings['test_mode'] = True
    t.patch(email_tasks_settings,'load',lambda:settings)
    t.patch(email_tasks_excel,'default_output_path',lambda:os.path.join(t.folder,'tasks.xlsx'))
    t.patch(email_tasks_run,'save_raw_answer',lambda *a:None)
    t.run('EmailTasks',verify=verify_mail or (lambda s:requests and s['result'].emails and not s['result'].batch_errors))
    requests[:] = []
    t.options['SpellCheck'] = lambda values:values[:1]
    t.run('SpellCheck',verify=verify_text or (lambda s:requests and s['items'] and not s['batch_errors']))


def files(t):
    from lowlife import export_rename, export_watcher, rename_by_list
    from lowlife._vendor.PyPDF2 import PdfFileReader, PdfFileWriter
    import shutil
    root = os.path.join(t.folder,'exports')
    os.mkdir(root)
    t.patch(t,'pick_folder',lambda *a,**k:root)
    t.patch(export_watcher,'ensure_installed',lambda:None)
    t.patch(export_rename,'forms',t)
    t.patch(export_rename,'load_config',lambda:dict(export_rename.DEFAULTS,last_folder=''))
    t.patch(export_rename,'save_config',lambda cfg:True)
    t.patch(rename_by_list,'forms',t)
    for n in ('1','2'):
        writer = PdfFileWriter()
        writer.addBlankPage(200,300)
        with open(os.path.join(root,'LL0000_'+n+'.pdf'),'wb') as stream:
            writer.write(stream)
    def pages():
        with open(os.path.join(root,'LL0000.pdf'),'rb') as stream:
            return PdfFileReader(stream).getNumPages()
    t.run('MergePDF',verify=lambda s:pages()==2)
    result = os.path.join(root,'LL000.pdf')
    t.run('RenameExportFiles',verify=lambda s:os.path.exists(result))
    for name in ('A','B'):
        folder = os.path.join(root,name)
        os.mkdir(folder)
        shutil.copyfile(result,os.path.join(folder,'before.pdf'))
    t.patch(rename_by_list,'_show_rename_dialog',lambda stems,*a:{stems[0]:'after'})
    t.run('RenameByList',verify=lambda s:all(os.path.isfile(os.path.join(root,n,'after.pdf')) for n in ('A','B')))


def dispatch(t):
    # Boundary checks only. Verify each command dispatches to the expected handler.
    from lowlife import media_keys, panel_themes, command_pane, ui_theme
    from lowlife import export_watcher
    from pyrevit import HOST_APP
    t.patch(export_watcher,'ensure_installed',lambda:None)
    t.patch(command_pane,'switch',lambda *a:None)
    t.patch(ui_theme,'apply',lambda window:t)
    t.patch(t,'ShowDialog',lambda:None)
    t.run('About',verify=lambda s:bool(s['window'].version_tb.Text))
    t.options['Language'] = lambda values:t.tables.extend(values)
    t.run('Language',verify=lambda s:len(t.tables)==2)
    for button,expected in [('Previous',0xb1),('Next',0xb0),('PlayPause',0xb3),
                            ('VolumeDown',0xae),('VolumeUp',0xaf)]:
        t.patch(media_keys,'press_key',lambda key:t.tables.append(key))
        t.run(button,verify=lambda s:t.tables==[expected])
    for button,handler in [
            ('Search','lowlife.ribbon_search.run'), ('MyPanels','lowlife.favorites_ui.run'),
            ('Greeting','lowlife.greeting_window.show'), ('Feedback','pnotes.feedback.run'),
            ('DatumFilter','lowlife.datum_filter_panel.show'),('ModelFilter','lowlife.model_filter_panel.show'),
            ('HideLinkedElements','lowlife.link_hide.run'),

            ('CaptureExportCommand','lowlife.command_probe.arm'),
            ('NewNote','pnotes.ui.run_new_note'),
            ('Summary','pnotes.ui.run_summary'),('Setup','pnotes.ui.run_setup')]:
        name,method = handler.rsplit('.',1)
        module = __import__(name,fromlist=[method])
        assert callable(getattr(module,method))
        t.patch(module,method,lambda *a,**k:t.tables.append((a,k)))
        t.run(button,verify=lambda s:len(t.tables)==1)


def worksets(t):
    from lowlife import cable_tray_settings as cfg
    doc = t.doc
    doc.EnableWorksharing('LL levels','LL main')
    with t.Transaction('Workset'):
        ws = DB.Workset.Create(doc,'LL trays')
    t.settings[cfg.FILE_NAME] = {cfg.ASSIGN_WORKSET_KEY:ws.Name}
    t.run('AssignTrayWorkset',verify=lambda s:s['count']>0 and all(
        tray.WorksetId==ws.Id for tray in DB.FilteredElementCollector(doc).OfClass(DB.Electrical.CableTray)))


def catalog(t):
    from lowlife import family_manager as fm, starter_library, starter_catalog
    doc = t.doc
    code = 'dual'
    root = starter_library.ROOT
    name = starter_catalog.asset_name(starter_catalog.BY_CODE[code])
    with t.Transaction('Remove unused family for reload'):
        doc.Delete(doc.GetElement(t.symbols[code]).Family.Id)
    assert fm.fc.find_family_by_name(doc,name) is None
    original = fm.Manager
    def select(*args):
        manager = original(*args)
        row = next(r for r in manager.catalog if r.FamilyName == name)
        assert not row.InModel
        manager.result = (False,[row],False,False)
        manager.win.Close()
        manager.win = t
        return manager
    t.Title = 'LL'
    t.patch(t,'ShowDialog',lambda:None)
    t.patch(fm,'forms',t)
    t.patch(fm.fc,'resolve_catalog_root',lambda:root)
    t.patch(fm,'Manager',select)
    t.run('LoadFamiliesFromCatalog',verify=lambda s:fm.fc.find_family_by_name(doc,name) is not None)


def roles(t):
    from lowlife import opening_tasks_window as windows, opening_tasks_focus as preview
    from lowlife import ui_theme
    t.patch(ui_theme,'apply',lambda window:t)
    t.patch(windows.journal,'retry_pending',lambda *a:None)
    t.patch(windows.parts,'fetch',lambda *a:None)
    for role in ('VIS','KR','AR'):
        t.run(role+'Interface',verify=lambda s:windows._WINDOWS[role].role==role and
              windows._WINDOWS[role].actions.Items.Count>0)
        if role in windows._WINDOWS:
            windows._WINDOWS[role].Close()
    actions = iter([lambda values:values[0], lambda values:t.tables.extend(values)])
    t.options['ExportViews'] = lambda values:next(actions)(values)
    t.run('ExportViews',verify=lambda s:len(t.tables)>1)
    inst,source = t.opening
    link = DB.FilteredElementCollector(t.doc).OfClass(DB.RevitLinkInstance).FirstElement()
    with t.Transaction('Draft for 3D preview'):
        preview.store.write(inst,dict(schema=preview.api.core.VERSION,role='draft',owner_uid=inst.UniqueId,source_uid=source.UniqueId,
                                      host_link_uid=link.UniqueId,task_id='LL-test'))
    t.patch(preview,'revit',t)
    t.patch(preview,'forms',t)
    t.patch(preview,'zoom_to_fit_points',lambda *args,**kwargs:True)
    t.run('VISBox3D',[inst],verify=lambda s:isinstance(t.ActiveView,DB.View3D) and t.ActiveView.IsSectionBoxActive)
