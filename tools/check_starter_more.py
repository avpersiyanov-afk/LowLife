# -*- coding: utf-8 -*-
"""Additional CLI integration tests. Only touch a new or reopened, unsaved scratch model."""
import sys
import os
import traceback
import tempfile
import shutil
import io
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from check_starter_workflows import (ROOT, Session, DB, XYZ, starter, settings_core, pyrevit,
                                     create_companion_instance, get_string_param, set_string_param,
                                     ribbon_catalog, id_value, architecture, floor)
from lowlife import dialogs, select_list, wire_catalog as wire, wire_catalog_ui, xlsx_dialogs
from lowlife import json_snapshot, circuit_manager_ui, ui_theme, selection, scs_settings
from lowlife.electrical_circuits import create_circuit
from lowlife.circuit_builtins import set_panel_name, set_circuit_wire_type


class Runner(Session):
    def __init__(self, doc, folder):
        Session.__init__(self,doc)
        self.WPFWindow = dialogs.Forms().WPFWindow
        self.cancelled = False
        self.folder = folder
        self.entries = ribbon_catalog.list_buttons()
        self.failures, self.done, self.patch_list = [], [], []
        self.plan = self.ActiveView
        self.paths = {}
        self.symbols = starter.profile(doc).get('symbols',{})
        self.key = ''
        self.options = {}
        self.Application = doc.Application
        self.settings = {'LowLifeJsonSnapshot_settings.json':{'scope':'selection'}}

    def patch(self, obj, key, value):
        self.patch_list.append((obj,key,getattr(obj,key,None)))
        setattr(obj,key,value)

    def restore(self):
        for obj,key,value in reversed(self.patch_list):
            setattr(obj,key,value)

    def dialog(self, values, *args, **kwargs):
        values = list(values)
        if self.key in self.options:
            return self.options[self.key](values)
        return values if kwargs.get('multiselect') else values[0]

    WarningBar = Session.ProgressBar

    def get_envvar(self,key):
        return self.settings.get(key)

    def set_envvar(self,key,value):
        self.settings[key] = value

    def debug(self,*args):
        self.notes.append(args)

    def get_logger(self):
        return self

    def error(self, *args, **kwargs):
        raise ValueError(traceback.format_exc())

    exception = error

    def set_title(self, title):
        self.title = title

    def PickBox(self,*args):
        box = DB.BoundingBoxXYZ()
        box.Min,box.Max = XYZ(-4,-4,0), XYZ(44,30,1)
        return box

    def get_selection(self):
        self.elements = self.picks
        return self

    def alert(self, message, **kwargs):
        self.messages.append(message)
        if len(self.messages)>30:
            raise ValueError('Unexpected repeated prompt')
        if kwargs.get('exitscript') or 'Traceback' in message:
            raise ValueError(message)
        return kwargs.get('options', [True])[0]

    def print_table(self,*a,**kw):
        self.tables.append(kw.get('table_data', a[0] if a else []))

    def print_md(self,text):
        self.notes.append(text)

    def file(self,*args,**kwargs):
        return os.path.join(self.folder, self.paths[self.key])

    pick_file = save_file = file

    def TemplateListItem(self,obj,**kwargs):
        return obj

    def Transaction(self,name,**kwargs):
        return Session.Transaction(self,name)

    def install(self):
        def read(path,strict=False,missing=None):
            return self.settings.get(os.path.basename(path), {} if missing is None else missing)
        original_write = settings_core._write_file
        def write(path,data):
            if os.path.dirname(path) == self.folder:
                return original_write(path,data)
            self.settings[os.path.basename(path)] = data
            return True
        from lowlife import ar_levels
        self.patch(ar_levels,'_read_file',settings_core._read_file)
        self.patch(ar_levels,'_write_file_atomically',settings_core._write_file_atomically)
        self.patch(os,'startfile',lambda *a: None)
        self.patch(select_list,'select_views',lambda *a,**k:[self.plan])
        self.patch(settings_core,'__revit__',self)
        self.patch(settings_core,'_read_file',read)
        self.patch(settings_core,'_write_file',write)
        self.patch(settings_core,'_write_file_atomically',write)
        self.patch(pyrevit,'revit',self)
        self.patch(pyrevit,'script',self)
        self.patch(dialogs,'Forms',lambda *a,**kw: self)
        self.patch(select_list,'SelectFromList',type('Pick',(object,),{'show':staticmethod(self.dialog)}))
        self.patch(select_list,'CommandSwitchWindow',select_list.SelectFromList)
        self.patch(xlsx_dialogs,'save_xlsx_path',self.file)
        self.patch(wire_catalog_ui,'forms',self)
        self.patch(wire_catalog_ui,'show_edit_window',lambda *a: [(None,{wire.KEY_COLUMN:u'LL test row'})])
        self.patch(selection,'pick_model_elements',lambda *a,**k: self.picks)

    def exercise(self,scenario):
        try:
            scenario(self)
        except Exception:
            self.failures.append(scenario.__name__)
            print('FAIL '+scenario.__name__+' '+traceback.format_exc()[-490:])

    def run(self,key,picks=None,panel=None,view=None,verify=None):
        self.active_view = self.ActiveView = view or self.plan
        self.key, self.picks = key, picks or []
        self.selected = []
        self.messages,self.tables,self.notes = [],[],[]
        e = next(e for e in self.entries if e['button']==key and (not panel or e['panel']==panel))
        label = e['panel']+'/'+key
        script = os.path.join(e['folder'],'script.py')
        scope = {'__file__':script,'__name__':'__main__','__shiftclick__':False,'__revit__':self}
        try:
            # There is no foreground view or mouse in pyRevit CLI.
            with io.open(script, encoding='utf-8-sig') as f:
                import re
                source = re.sub(r'\b(?:revit\.)?doc\.ActiveView','revit.ActiveView',f.read())
            if key == 'SplitScheduleOnSheet':
                source = source.replace('Interaction.InputBox(', 'revit.InputBox(')
            exec(compile(source,script,'exec'),scope)
            if key == 'TrayOpeningBoxes' and scope['result'].failed:
                raise ValueError(scope['result'].failed[0][-1])
            if verify:
                assert verify(scope), repr(self.messages)[-200:]
            self.done.append(label)
            print('PASS '+label)
            return scope
        except (Exception,SystemExit):
            self.failures.append(label)
            print('FAIL '+label+' '+traceback.format_exc()[-490:])
            return {}

    def add(self,code,x,y,z=2):
        return create_companion_instance(self.doc,self.doc.GetElement(self.symbols[code]),
                                         XYZ(x,y,z),None,self.plan.GenLevel)

    def fixture(self):
        profile = starter.profile(self.doc)
        self.cfg = scs_settings.get_settings_silent()
        with self.Transaction('Starter devices'):
            self.panel = self.add('switch',2,3)
            self.dev = self.add('outlet',12,3)
            self.spare = self.add('wifi',10,7)
            self.fire = self.add('smoke',15,10,7)
            self.doc.Regenerate()
            set_panel_name(self.panel,'LL-test')
            for el,address in ((self.panel,'11'),(self.dev,'11.01')):
                assert set_string_param(el,self.cfg['device_address_param'],address)
            self.circuit,error = create_circuit(self.doc,self.panel,[self.dev],'Data')
            assert self.circuit,repr(error)
            assert set_circuit_wire_type(self.doc,self.circuit,self.doc.GetElement(profile['cables']['SCS']).Id)
        self.run('LineInPipe',panel='RouteLinesData')
        self.line = self.items[0]

    def exchange(self):
        doc = self.doc
        self.paths.update(WireCatalogExport='wire.xlsx',WireCatalogImport='wire.xlsx',
                          ScheduleToExcel='devices.xlsx',ScheduleFromExcel='devices.xlsx',
                          JsonToModel='sample.json',ModelToJson='sample.json')
        self.run('WireCatalog',verify=lambda s: len(self.tables[-1])==9)
        self.run('WireCatalogExport',verify=lambda s: os.path.getsize(self.file())>100)
        self.run('WireCatalogEdit',verify=lambda s:len(wire.find_wire_catalogs(doc)[0].rows)==10)
        self.run('WireCatalogImport',verify=lambda s:not s['stats']['errors'] and len(s['entries'])==9)
        sched = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule)
                     if v.Name == u'LL · Устройства данных')
        self.run('ScheduleToExcel',view=sched,verify=lambda s: s['n_els']>=2 and os.path.getsize(self.file())>100)
        self.run('ScheduleFromExcel',verify=lambda s:'res' in s)
        exported = self.run('ModelToJson',[self.dev],verify=lambda s:any(e['uid']==self.dev.UniqueId for e in s['snapshot']['elements']))
        if 'snapshot' in exported:
            data = exported['snapshot']
            field = self.cfg['device_address_param']
            next(e for e in data['elements'] if e['uid']==self.dev.UniqueId)['params'][field] = '11.02'
            json_snapshot.write_snapshot(self.file(),data)
            self.run('JsonToModel',verify=lambda s:get_string_param(self.dev,field)=='11.02')

    def models(self):
        from lowlife import skud_settings, fire_alarm_settings as fa, route_preview, loi_check_settings
        self.patch(route_preview,'forms',self)
        self.patch(route_preview,'schedule_preview_cleanup',lambda *a:None)
        self.patch(loi_check_settings,'forms',self)
        doc = self.doc
        ar = os.path.join(self.folder,'Architecture.rvt')
        architecture(doc.Application,ar,with_tray=True)
        with self.Transaction('Architecture'):
            link = DB.RevitLinkType.Create(doc,DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(ar),
                                         DB.RevitLinkOptions(False))
            DB.RevitLinkInstance.Create(doc,link.ElementId)
            floor(doc,self.plan.GenLevel,10.)
            panel = self.add('control',2,14)
            reader = self.add('reader',12,14)
            facp = self.add('facp',2,9)
            doc.Regenerate()
            for group,source,dev,system in [('SKUD',panel,reader,'Security'),('SPS',facp,self.fire,'FireAlarm')]:
                set_panel_name(source,'LL'+group)
                circ,error = create_circuit(doc,source,[dev],system)
                assert circ,repr(error)
                cfg = skud_settings.get_settings_silent() if group=='SKUD' else self.cfg
                assert set_string_param(source,cfg['device_address_param'],'1')
                assert set_string_param(dev,cfg['device_address_param'],'1.1.1')
                if group == 'SPS':
                    fa.set_system('SPS')
                    assert set_string_param(circ,fa.get_settings_silent()['circuit_route_param'],'1.1.1')
                else:
                    skud_circuit = circ
            for code,circ,cfg,y in [('route',self.circuit,self.cfg,4),
                    ('SKUD_route',skud_circuit,skud_settings.get_settings_silent(),15)]:
                node = self.add(code,6,y,0)
                assert set_string_param(node,cfg['addr_param_name'],'F1.1')
                assert set_string_param(circ,cfg['circuit_route_param'],'F1.1')
        for panel,item in [('SCS',self.dev),('SKUD',reader),('SPS',self.fire)]:
            self.run('ShowCircuitRoute',[item],panel,verify=lambda s:len(s['created_ids'])>0)
        self.run('DetectorAccess',[self.fire],verify=lambda s:bool(s['checks']))
        self.run('DetectorsToSlab',[self.fire],verify=lambda s:s['move_result'].moved==1)
        self.run('UpdateLevelName',[self.spare],verify=lambda s:bool(self.messages) and
                 not self.selected and self.spare.LevelId==self.plan.GenLevel.Id)
        self.run('CheckLOI',verify=lambda s:bool(self.tables))
        self.run('RoomTags',verify=lambda s:s.get('errors')==0 and DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_RoomTags).WhereElementIsNotElementType().GetElementCount()>=2)
        self.options['ServiceCircuitCalculateAndMark'] = lambda values: values[0]
        self.run('ServiceCircuitCalculateAndMark',[self.panel],verify=lambda s:bool(s['results']))
        self.paths['RoomLots'] = 'lots.xlsx'
        self.settings['LowLifeRoomLots_settings.json'] = {'lot_param_name':DB.LabelUtils.GetLabelFor(DB.BuiltInParameter.ROOM_NUMBER)}
        self.run('RoomLots',verify=lambda s:len(s['lots'])==2 and not s['multi'])

    def SetElementIds(self,ids):
        self.selected = list(ids)

    def clipboard_copy(self,value):
        self.clip = value

    def GetReferences(self):
        return [DB.Reference(x) for x in self.picks]

    def GetOpenUIViews(self):
        self.ViewId = self.ActiveView.Id
        return [self]

    def ZoomAndCenterRectangle(self,a,b):
        self.tables.append((a,b))

    def PickPoint(self,*a):
        return XYZ.Zero

    def RefreshActiveView(self):
        self.refreshed = True

    def spatial(self):
        from lowlife import room_finder, dwg_transfer, xlsx_io, link_views_dialog, link_worksets_dialog
        from lowlife import opening_tasks_ui, tray_boxes_result
        doc = self.doc
        self.paths.update(TraySection='section.xlsx',LinkTraysToExcel='links.xlsx')
        self.run('LinkTraysToExcel',verify=lambda s:os.path.getsize(self.file())>100)
        self.patch(link_worksets_dialog,'show',lambda rows: [])
        self.patch(link_views_dialog,'show',lambda views,rows,**k:self.tables.extend(rows))
        self.run('LinkViews',verify=lambda s:bool(self.tables))
        self.run('LinkWorksets',verify=lambda s:len(s['rows'])>0)
        self.options['FindRoom'] = lambda values: None if self.tables or self.messages else next(x for x in values if hasattr(x,'record'))
        self.patch(room_finder,'zoom_to_bbox',lambda uidoc,view,box:self.tables.append(box) or True)
        self.run('FindRoom',verify=lambda s:bool(self.tables[0]))
        with self.Transaction('Tray, axes and detail'):
            typ = next(t for t in DB.FilteredElementCollector(doc).OfClass(DB.Electrical.CableTrayType)
                       if not t.IsWithFitting)
            def tray(a,b):
                return DB.Electrical.CableTray.Create(doc,typ.Id,XYZ(*a),XYZ(*b),self.plan.GenLevel.Id)
            first = tray((14,5,3),(30,5,3))
            second = tray((36,5,6),(44,5,6))
            for x in (4,8,16):
                DB.Grid.Create(doc, DB.Line.CreateBound(XYZ(x,0,0),XYZ(x,17,0)))
            draft = dwg_transfer.create_drafting_view(doc,'LL test',10)
            sym = doc.GetElement(self.symbols['s_outlet'])
            if not sym.IsActive:
                sym.Activate()
            detail = doc.Create.NewFamilyInstance(XYZ(-1,0,0),sym,draft)
            vft = next(t for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                       if t.ViewFamily == DB.ViewFamily.ThreeDimensional)
            view = DB.View3D.CreateIsometric(doc,vft.Id)
        from lowlife import ar_task_annotations_settings as cfg
        name = cfg.type_key(self.dev.Symbol)
        from lowlife import equipment_tags
        text_type = DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType).FirstElement()
        self.settings[cfg.FILE_NAME] = {'selected_types':[name],name:'LL data',
                                        'text_type_name':equipment_tags._safe_name(text_type)}
        self.run('ARTaskAnnotations',verify=lambda s:s['stats']['created']>0)
        self.run('CopyElementId',[self.dev],verify=lambda s:self.clip==str(id_value(self.dev.Id)))
        self.run('ZoomToElement',[self.dev],verify=lambda s:bool(self.tables))
        self.patch(select_list,'show_dropdown',lambda *a,**k:'LL-TEST')
        self.run('RackLayout',[self.dev],verify=lambda s:isinstance(self.ActiveView,DB.ViewDrafting))
        self.run('DimensionGrids',verify=lambda s:len(s['chains'])>0)
        self.run('Rotate3DView',[first],view=view,verify=lambda s:self.refreshed)
        self.run('TagDetails',[detail],view=draft,verify=lambda s:
                 DB.FilteredElementCollector(doc,draft.Id).OfClass(DB.IndependentTag).GetElementCount()==1)
        xlsx_io.write_xlsx(os.path.join(self.folder,'section.xlsx'),
                           [list('ABCDEFGHI'),['LL',8,'T1',4,'','Data',10,60,200]])
        self.run('TraySection',view=draft,verify=lambda s:len(s['placed'])==4 and not s['unplaced'])
        self.patch(select_list,'show_dropdown',lambda *a,**k:'45')
        self.run('TrayConnection',[first,second],verify=lambda s:bool(s['segments']) and
                 all(c.IsConnected for part in s['segments'] for c in part.ConnectorManager.Connectors))
        self.patch(tray_boxes_result,'show',lambda *a,**k:(True,0))
        self.patch(opening_tasks_ui,'pick_routes',lambda cfg:[first])
        scope = self.run('TrayOpeningBoxes',[first],verify=lambda s:len(s['result'].created)==1 and
                 get_string_param(s['result'].created[0][2],s['settings']['box_host_filter_param']))
        if 'result' in scope:
            self.opening = (scope['result'].created[0][2],first)
        with self.Transaction('Fragment'):
            box = self.plan.CropBox
            box.Min,box.Max = XYZ(-4,-4,box.Min.Z),XYZ(44,30,box.Max.Z)
            self.plan.CropBox = box
            self.plan.CropBoxActive = True
        self.run('FragmentExplication',verify=lambda s:s['count']==2)
        self.run('UpdateExplication',verify=lambda s:bool(s['done']) and not s['failed'])
        self.enclosures(typ)
        self.sheets()

    def enclosures(self,typ):
        from lowlife import fire_boxes as fb, fire_boxes_ui, fire_box_tray_window
        from lowlife import fire_boxes_settings
        cfg = fire_boxes_settings.load()
        self.patch(fb,'forms',self)
        self.patch(fb,'script',self)
        self.patch(fire_boxes_ui,'show',lambda doc,cfg:self.tables.append(cfg))
        self.patch(fire_box_tray_window,'show',lambda doc,rows:self.tables.extend(rows))
        from lowlife import access_zones, tray_bypass
        self.patch(access_zones,'install',lambda *a:True)
        self.patch(access_zones,'script',self)
        self.patch(access_zones,'forms',self)
        self.run('DrawFireBox',verify=lambda s:self.tables[0]['box_type_uid'])
        doc = self.doc
        with self.Transaction('Fire boxes'):
            outer = doc.GetElement(cfg['box_type_uid'])
            blank = fb.create_curve(doc,outer,None,self.plan.GenLevel.Id,XYZ(2,18,3),XYZ(18,18,3),900,900)
            tray = fb.create_curve(doc,typ,None,self.plan.GenLevel.Id,XYZ(2,22,3),XYZ(18,22,3),300,100)
            crossing = fb.create_curve(doc,typ,None,self.plan.GenLevel.Id,XYZ(7,1,3),XYZ(7,15,3),300,100)
        self.patch(tray_bypass,'forms',self)
        self.patch(tray_bypass,'script',self)
        self.run('TrayBypass',[crossing],verify=lambda s:len(self.selected)>1)
        self.run('AccessZones',[tray],verify=lambda s:len(self.notes)==1)
        def marked(el):
            return el.LookupParameter(cfg['inside_flag_param']).AsInteger()
        self.run('AddFireBox',[tray],verify=lambda s:marked(tray)==1)
        self.run('AddInternalTrays',[blank],verify=lambda s:sum(
            marked(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.Electrical.CableTray))>=2)
        with self.Transaction('Clear test flag'):
            fb.mark(tray,cfg,False)
        self.run('MarkInsideFireBox',verify=lambda s:marked(tray)==1)
        self.run('ListFireBoxTrays',verify=lambda s:any(r[2]==tray.UniqueId for r in self.tables))

    def InputBox(self,prompt,title,default):
        return next(self.answers)

    def sheets(self):
        doc = self.doc
        self.options['DocumentationCheck'] = lambda values:values[1]
        from lowlife import filter_selection as fs
        self.settings[fs.SETTINGS_FILE_NAME] = {'category_names':[self.dev.Category.Name]}
        self.patch(fs,'forms',self)
        self.run('CategoryFilterSelect',[self.dev],verify=lambda s:self.dev.Id in self.selected)
        self.run('DocumentationCheck',verify=lambda s:len(self.messages)==1 and len(self.messages[0])>80)
        with self.Transaction('Sheet and schedule'):
            sheet = DB.ViewSheet.Create(doc,DB.ElementId.InvalidElementId)
            for i in range(25):
                self.add('outlet',45+i,5,3)
            doc.Regenerate()
            sched = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule)
                         if v.Name == u'LL · Устройства данных')
            inst = DB.ScheduleSheetInstance.Create(doc,sheet.Id,sched.Id,XYZ.Zero)
        self.answers = iter(['110','15','200'])
        self.run('SplitScheduleOnSheet',[inst],view=sheet,verify=lambda s:sched.GetSegmentCount()>1)

    def views(self):
        from lowlife import ar_levels, view_range_ui, view_crop_dialog, family_section_settings as fs
        from lowlife import level_views_core,level_views_dialog, route_lines_settings as routes
        from lowlife import link_datums_copy_dialog, circuit_highlight, link_views_dialog, link_worksets_dialog
        self.patch(fs,'is_configured',lambda:True)
        self.patch(fs,'ask_run_options',lambda *a:fs.load_saved_values())
        self.patch(view_crop_dialog,'ask',lambda *a:('self',''))
        self.patch(view_range_ui,'choose_range',lambda doc,view,*a:(view.GenLevel,0.,view.GenLevel,3500.,1200.,0.))
        def choices(doc,templates,*args):
            template = templates[0]
            return dict(action='create',items=[(template,'LL')],mask=level_views_core.DEFAULT_MASK,
                        values={template.Name:'LL'},checked=[template.Name],align=False,pick_levels=False)
        self.patch(level_views_dialog,'show',choices)
        self.patch(circuit_highlight,'install_idling_watch',lambda *args:None)
        self.patch(link_datums_copy_dialog,'show',lambda *args:None)
        self.patch(ar_levels,'_settings',lambda:dict(ar_folder=self.folder,ar_categories=['OST_Doors','OST_Walls']))
        self.patch(ar_levels,'forms',self)
        self.patch(ar_levels,'script',self)
        self.patch(ar_levels,'SelectFromList',select_list.SelectFromList)
        self.patch(routes.SETTINGS,'show_settings_form',lambda saved:saved)
        for group,_,_ in routes.PANELS:
            self.run('RouteLineSettings',panel='RouteLines'+group.title(),
                     verify=lambda s:all(routes.get_settings_silent()[routes.type_key(group,k)] for k,_,_ in routes.ROLES))
        self.run('HighlightNoCircuit',verify=lambda s:s['count']>0)
        self.run('ARLevelSnapshot',verify=lambda s:any(n.startswith('LowLife_AR_') for n in os.listdir(self.folder)))
        self.run('ARLevelCompare',verify=lambda s:any(n.endswith('.html') for n in os.listdir(self.folder)))
        self.run('CompareLinkDatums',verify=lambda s:bool(self.notes))
        self.run('AlignViewRange',verify=lambda s:bool(self.transactions))
        for button,cls in [('FamilySection',DB.ViewSection),('LevelViews',DB.ViewPlan)]:
            def count():
                return DB.FilteredElementCollector(self.doc).OfClass(cls).GetElementCount()
            before = count()
            self.run(button,[self.panel],verify=lambda s:count()>before)
        self.run('ParkingMarks',verify=lambda s:bool(s['results']))
        self.run('CropView',verify=lambda s:self.plan.CropBoxActive)

    def engineering(self):
        from lowlife import engineering_ui as ui, engineering_revit as adapter
        import webbrowser
        cfg = {'project':'73382abe-a00c-4c73-a96c-c639970ae1dd','system':'SCS','url':'http://127.0.0.1:8765'}
        outbox = []
        self.patch(adapter,'connection',lambda doc:cfg)
        self.patch(adapter,'matches_document',lambda *a:True)
        self.patch(ui,'background',lambda *a:outbox.append(a))
        self.patch(webbrowser,'open',lambda url:outbox.append(url))
        self.patch(adapter.Cache,'read',lambda obj:dict(number=1,updated='test',rows={cfg['project']:dict(entity='projects',id=cfg['project'],status='approved')}))
        self.run('Engineering',verify=lambda s:len(outbox)==1)
        self.run('SyncEngineering',verify=lambda s:len(outbox)==2)
        for key in ('ScanEngineering','CheckEngineering'):
            self.run(key,[self.dev],verify=lambda s:bool(self.tables))


    def basics(self):
        original = self.doc.Application.SharedParametersFilename
        try:
            self.doc.Application.SharedParametersFilename = ''
            for panel in ('SCS','SKUD'):
                self.run('SetupParameters',panel=panel,verify=lambda s:not s['errors'] and not s['missing_definition'])
                assert not self.doc.Application.SharedParametersFilename
        finally:
            self.doc.Application.SharedParametersFilename = original
        for key,pick in [('WritePanelName',self.panel),('WriteLoadName',self.dev)]:
            self.run(key,[pick],verify=lambda s:s['result'].written==1)
        with self.Transaction('Quantities'):
            labels = [self.cfg['route_label_'+key+'_format'].format(3) for key in ('pipe','tray','pipe_open','box')]
            assert set_string_param(self.circuit,self.cfg['route_method_param'],u'; '.join(labels))
        self.run('RouteQuantities',verify=lambda s:s['sections'][0]['parsed_items']>=4)
        self.run('GenericModelLength',[self.line],verify=lambda s:s['total_ft']>0)
        self.run('RoomInfo',[self.dev],verify=lambda s:get_string_param(self.dev,self.cfg['room_param_name']))
        for key in ('CircuitManager','CircuitLoad'):
            self.patch(ui_theme,'apply',lambda window:self)
            self.run(key,verify=lambda s:len(circuit_manager_ui._WINDOWS[key=='CircuitLoad'].rows)>0)
        self.run('GenericModelToDetailLine',[self.line],verify=lambda s:not self.line.IsValidObject)
        lines = list(DB.FilteredElementCollector(self.doc,self.plan.Id).OfClass(DB.CurveElement))
        if lines:
            self.run('GenericModelToLine',[lines[-1]],verify=lambda s:not lines[-1].IsValidObject)
        self.run('DeleteViewCircuits',verify=lambda s:not self.circuit.IsValidObject)

    def Show(self):
        pass


def check(app, scenarios=None):
    folder = tempfile.mkdtemp(prefix='LL_commands_')
    doc = None
    target = None
    try:
        doc = app.NewProjectDocument(DB.UnitSystem.Metric)
        target = Runner(doc,folder)
        target.install()
        starter.prepare(doc)
        target.symbols = starter.profile(doc)['symbols']
        target.fixture()
        if scenarios:
            for scenario in scenarios:
                target.exercise(scenario)
            print(('TOTAL', len(target.done) - 1, target.failures))
            assert not target.failures and len(set(target.done)) == 33
            return
        target.exchange()
        target.models()
        target.spatial()
        import check_starter_interfaces as other
        for scenario in (other.sheets_and_lines, other.drawing, other.offline):
            target.exercise(scenario)
        target.views()
        target.engineering()
        target.basics()
        target.exercise(other.catalog)
        target.exercise(other.roles)
        target.exercise(other.files)
        target.exercise(other.dispatch)
        target.exercise(other.worksets)
        print(('TOTAL',len(target.done),target.failures))
        assert not target.failures and len(set(target.done)) == 109
    finally:
        if target:
            target.restore()
        if doc:
            doc.Close(False)
        shutil.rmtree(folder)


if __name__ == '__main__' or '__revit__' in globals():
    try:
        check(getattr(__revit__,'Application',__revit__))
        print('Additional checks passed')
    except Exception:
        print(traceback.format_exc())
        raise
