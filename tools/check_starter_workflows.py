# -*- coding: utf-8 -*-
"""Exercise LL workflows with an actual linked two-room model in a standalone Revit process."""
import os
import sys
import traceback
import tempfile
from contextlib import contextmanager
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT,'lib'))
sys.path.insert(0, os.path.join(ROOT,'tools'))
from check_starter_full import Target
from Autodesk.Revit import DB
import pyrevit
from lowlife import settings_core, starter_library as starter, starter_catalog as catalog
from lowlife import fire_alarm_buttons as fire, fire_alarm_settings as fa, ribbon_catalog
from lowlife import skud_door_placement as placement, skud_door_placement_settings as doors
from lowlife import skud_door_layout as layout, soue_floor_settings, soue_floor
from lowlife import sot_fov, ss1_easy, ss1_easy_settings, geometry
from lowlife.companion_placement import create_companion_instance
from lowlife.params import set_string_param, get_string_param
from lowlife.element_ids import id_value
XYZ = DB.XYZ


class Session(Target):
    def __init__(self, doc):
        Target.__init__(self, doc)
        self.Selection = self
        self.transactions = []
        self.picks = []
        self.Document = self.doc = doc
        self.ActiveView = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                               if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan)

    def PickObject(self, *args):
        return DB.Reference(self.picks[0])

    def PickObjects(self, *args):
        return [DB.Reference(x) for x in self.picks[1:] or self.picks]

    def GetElementIds(self):
        return [e.Id for e in self.picks]

    @contextmanager
    def ProgressBar(self, **kwargs):
        yield self

    def update_progress(self, *args):
        pass

    def SetElementIds(self, ids):
        pass

    def exit(self):
        raise ValueError('unexpected exit')

    @contextmanager
    def Transaction(self, name):
        t = DB.Transaction(self.doc, name)
        t.Start()
        try:
            yield
            assert t.Commit() == DB.TransactionStatus.Committed
            self.transactions.append(name)
        finally:
            if t.GetStatus() == DB.TransactionStatus.Started:
                t.RollBack()

    def get_output(self):
        return self

    def print_md(self, text):
        pass

    def print_table(self, *args, **kwargs):
        pass

    def linkify(self, *args, **kwargs):
        return u'link'

    def alert(self, message, **kwargs):
        if kwargs.get('exitscript') or 'Traceback' in message or (kwargs.get('title') == u'Списки УГО' and len(message)>90):
            print(('alert',repr(message)[:230]))
            raise ValueError(message)
        if kwargs.get('options'):
            return kwargs['options'][-1]
        if kwargs.get('yes') or kwargs.get('yesno'):
            raise ValueError(message)


def floor(doc,level,offset):
    from System.Collections.Generic import List
    loop = DB.CurveLoop()
    corners = [XYZ(x,y,0) for x,y in ((0,0),(40,0),(40,24),(0,24))]
    for p,q in zip(corners,corners[1:]+corners[:1]):
        loop.Append(DB.Line.CreateBound(p,q))
    outlines = List[DB.CurveLoop]()
    outlines.Add(loop)
    slab = DB.Floor.Create(doc,outlines,DB.Floor.GetDefaultFloorType(doc,False),level.Id)
    slab.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(offset)
    return slab


def architecture(app, path, with_tray=False, shared=False):
    folder = os.path.dirname(os.path.dirname(os.path.normpath(app.FamilyTemplatePath)))
    template = os.path.join(folder, 'Templates','English','DefaultMetric.rte')
    doc = app.NewProjectDocument(template)
    try:
        session = Session(doc)
        level = min(geometry.get_document_levels(doc), key=lambda x: abs(x.ProjectElevation))
        with session.Transaction('LL test rooms'):
            z = level.ProjectElevation
            points = [XYZ(x,y,z) for x,y in ((0,0),(40,0),(40,24),(0,24))]
            walls = []
            for a,b in list(zip(points,points[1:]+points[:1]))+[(XYZ(28,0,z),XYZ(28,24,z))]:
                walls.append(DB.Wall.Create(doc,DB.Line.CreateBound(a,b),level.Id,False))
            door = next(iter(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors)
                             .OfClass(DB.FamilySymbol)))
            if not door.IsActive:
                door.Activate()
            doc.Regenerate()
            doc.Create.NewFamilyInstance(XYZ(28,12,z),door,walls[-1],level,DB.Structure.StructuralType.NonStructural)
            doc.Regenerate()
            for x,name in ((10,u'Прихожая'),(35,u'Коридор')):
                room = doc.Create.NewRoom(level,DB.UV(x,10))
                room.get_Parameter(DB.BuiltInParameter.ROOM_NAME).Set(name)
            doc.Regenerate()
            assert room.Area > 0
            if with_tray:
                floor(doc,level,0.)
                symbol = DB.FilteredElementCollector(doc).OfClass(DB.Electrical.CableTrayType).FirstElement()
                DB.Electrical.CableTray.Create(doc,symbol.Id,XYZ(2,7,z+3),XYZ(12,7,z+3),level.Id)
        if shared:
            doc.EnableWorksharing('LL levels', 'LL main')
            with session.Transaction('Extra workset'):
                DB.Workset.Create(doc, 'LL spare')
            options = DB.SaveAsOptions()
            worksharing = DB.WorksharingSaveAsOptions()
            worksharing.SaveAsCentral = True
            options.SetWorksharingOptions(worksharing)
            doc.SaveAs(path, options)
        else:
            doc.SaveAs(path)
    finally:
        doc.Close(False)


def linked(session, path, saved):
    doc, plan = session.doc, session.ActiveView
    level = plan.GenLevel
    def symbol(code):
        return doc.GetElement(saved['symbols'][code])
    with session.Transaction('Link'):
        link = DB.RevitLinkType.Create(doc,DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(path),
                                       DB.RevitLinkOptions(False))
        DB.RevitLinkInstance.Create(doc, link.ElementId)
    rooms = placement.collect_rooms_with_doors(doc,plan)
    entry = next(r.doors[0] for r in rooms if r.doors)
    with session.Transaction('LL test placement'):
        settings = doors.get_settings_silent()
        items = layout.composition_items(settings['access_types'][0],settings['slots'])[0]
        result = placement.place_access_point(doc,entry,items,placement.SymbolIndex(doc),
                                             [level],placement.ExistingIndex(doc))
        assert result['created'] == 4,repr(result)
        print('Access point passed')
        cam = create_companion_instance(doc,symbol('bullet'),XYZ(14,22,8),None,level)
        doc.Regenerate()
        opts = sot_fov.get_settings_silent()
        aimed = sot_fov.auto_aim_cameras(doc,[cam],plan,opts)
        print(('aim',aimed[0][1],repr(aimed[0][2])))
        assert aimed[0][1].startswith('ok'),repr(aimed[0][2])
        doc.Regenerate()
        zones = sot_fov.build_fov_zones(doc,[cam],plan,opts)
        assert zones[0][1] == 'ok',repr(zones[0][1])
        print('Clipped zone passed')
        create_companion_instance(doc,symbol('shaft'),XYZ(38,4,0),None,level)
        doc.Regenerate()
        result = ss1_easy.run(doc,[level],0.,ss1_easy_settings.load_all(),symbol('cross'),symbol('feed'))
        print(('ss1',result.shafts,result.crosses,result.feeds,result.circuits))
        assert result.crosses and result.feeds and result.circuits
        assert result.addresses == result.feeds
        param = ss1_easy_settings.load_all()['device_address_param']
        assert all(get_string_param(row[0],param).startswith(u'СС1-') and
                   len(get_string_param(row[0],param)) > 4 for row in result.placed_feeds)
        opts = soue_floor_settings.load_all()
        assert opts['lot_param_name'] and ss1_easy_settings.load_all()['lot_param_name']
        tasks, notes = soue_floor.gather(doc,[level],opts,{})
        speakers, notes = soue_floor.collect_speakers(doc,opts)
        outcome = soue_floor.run(doc,[level],tasks,opts,symbol('speaker'),speakers,{},replace=False)
        print(('speakers',len(tasks),sum(outcome.placed.values())))
        assert sum(outcome.placed.values()) > 0


def loops(session,saved):
    doc = session.doc
    old = pyrevit.revit,fire.revit,fire.forms,fire.pyrevit_script
    try:
        pyrevit.revit = fire.revit = fire.forms = fire.pyrevit_script = session
        entries = {e['button']: e for e in ribbon_catalog.list_buttons()}
        for system, codes, make, calc in (
                ('SPS',('smoke','heat'),'BuildLoopCircuitsSPS','CalcLoopLengths'),
                ('SOUE',('strobe','sign'),'BuildLoopCircuits','CalcLoopLengths'),
                ('SPA',('relay','damper'),'BuildLoopCircuitsSPA','CalcLoopLengthsSPA')):
            fa.set_system(system)
            cfg = fa.get_settings_silent()
            with session.Transaction('LL addresses'):
                for i,code in enumerate((catalog.SOURCES[system],)+codes):
                    symbol = doc.GetElement(saved['symbols'][code])
                    fi = create_companion_instance(doc,symbol,XYZ(i*6, -6*len(code), 6),None,session.ActiveView.GenLevel)
                    assert set_string_param(fi,cfg['device_address_param'],'1.1.'+str(i) if i else '1')
            for key in (make,calc):
                e = entries[key] if key != 'CalcLoopLengths' else next(e for e in ribbon_catalog.list_buttons()
                     if e['panel']==system and e['button']==key)
                script = os.path.join(e['folder'],'script.py')
                execfile(script,{'__file__':script,'__name__':'__main__','__shiftclick__':False})
            from lowlife.fire_alarm_circuits import existing_circuits_by_number
            expected = cfg['circuit_number_format'].format('1.1')
            circuit = existing_circuits_by_number(doc,cfg).get(expected)
            assert circuit and circuit.BaseEquipment,system
            assert circuit.LookupParameter(cfg['wire_length_param']).AsDouble() > 0,system
            assert get_string_param(circuit,cfg['circuit_route_param']),system
            print(('loop passed',system))
    finally:
        pyrevit.revit,fire.revit,fire.forms,fire.pyrevit_script = old


def diagrams(session, saved):
    from lowlife import scs_settings, skud_settings, sot_settings, dialogs
    from lowlife.electrical_circuits import create_circuit
    from lowlife.circuit_builtins import set_panel_name
    doc = session.doc
    with session.Transaction('LL sources'):
        for index, (group, settings, codes) in enumerate((
                ('SCS',scs_settings,('outlet','wifi')),
                ('SOT',sot_settings,('bullet','dome')),
                ('SKUD',skud_settings,('reader','lock','exit','door')))):
            cfg = settings.get_settings_silent()
            for i,code in enumerate((catalog.SOURCES[group],)+codes):
                sym = doc.GetElement(saved['symbols'][code])
                fi = create_companion_instance(doc,sym,XYZ(i*6,40+index*6,6),None,session.ActiveView.GenLevel)
                assert set_string_param(fi,cfg['device_address_param'],'2.1.'+str(i) if i else '2')
                if not i:
                    panel = fi
                    set_panel_name(panel,catalog.GROUP_LABEL[group]+u' 2')
                else:
                    if group == 'SKUD':
                        assert set_string_param(fi,cfg['passage_point_param'],'2.1')
                    circuit,error = create_circuit(doc,panel,[fi],catalog.BY_CODE[code].system)
                    assert circuit,repr(error)
    old = pyrevit.revit, pyrevit.script, dialogs.Forms
    errors = []
    try:
        pyrevit.revit = pyrevit.script = session
        dialogs.Forms = lambda *a, **k: session
        def unexpected(*args, **kwargs):
            raise ValueError(('unexpected settings dialog',kwargs))
        modules = (scs_settings, skud_settings, sot_settings, fa)
        originals = [m.get_settings_interactive for m in modules]
        for module in modules:
            module.get_settings_interactive = unexpected
        for e in ribbon_catalog.list_buttons():
            key = e['button']
            if key not in ('BuildSpsSchematic','BuildSkudSchematic','BuildSotSchematic','BuildScsSchematic'):
                continue
            try:
                script = os.path.join(e['folder'],'script.py')
                before = DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting).GetElementCount()
                execfile(script,{'__file__':script,'__name__':'__main__','__shiftclick__':False})
                assert DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting).GetElementCount() > before,key
                print(('diagram passed',key))
            except Exception:
                errors.append(key)
                print((key,repr(traceback.format_exc())[-800:]))
    finally:
        for module, func in zip(modules, originals):
            module.get_settings_interactive = func
        pyrevit.revit, pyrevit.script, dialogs.Forms = old
    return errors


def manual_buttons(session, saved, entries):
    from lowlife import manual_circuits as manual, generic_circuits, scs_manual_circuits
    from lowlife import fire_alarm_isolator_circuits as branches
    from lowlife import generic_circuits_settings
    doc = session.doc
    assert generic_circuits_settings.get_settings_silent()['conductor_type_id']
    modules = (manual, generic_circuits, scs_manual_circuits, branches)
    revits = [m.revit for m in modules]
    old = (manual.choose_panel_and_devices,manual.pick_panel_and_devices,manual.pick_system_type,
           branches.pick_devices_and_isolator,manual.forms)
    try:
        for module in modules:
            module.revit = session
        manual.forms = session
        manual.choose_panel_and_devices = manual.pick_panel_and_devices = lambda *a, **k: (panel,devices)
        manual.pick_system_type = lambda default: default
        for row, (key, codes, expected) in enumerate((
                ('BuildGenericCircuits', ('nvr','bullet'), 1),
                ('BuildCircuitsSCS', ('switch','dual'), 2),
                ('BuildCircuitsSKUD', ('control','reader','lock'), 2),
                ('BuildIsolatorCircuitsSPS', ('isolator','manual','smoke'), 2))):
            with session.Transaction('LL manual devices'):
                placed = [create_companion_instance(doc, doc.GetElement(saved['symbols'][code]),
                          XYZ(i*5,80+row*6,5),None,session.ActiveView.GenLevel) for i, code in enumerate(codes)]
            panel, devices = placed[0], placed[1:]
            picks = iter(((devices, panel),(None,None)))
            branches.pick_devices_and_isolator = lambda *a: next(picks)
            path = os.path.join(next(e for e in entries if e['button']==key)['folder'],'script.py')
            execfile(path,{'__file__':path,'__name__':'__main__','__shiftclick__':False})
            circuits = [c for c in DB.FilteredElementCollector(doc).OfClass(DB.Electrical.ElectricalSystem)
                        if c.BaseEquipment and c.BaseEquipment.Id == panel.Id]
            print(('manual',key,len(circuits)))
            assert len(circuits) == expected,key
    finally:
        for module, obj in zip(modules, revits):
            module.revit = obj
        (manual.choose_panel_and_devices,manual.pick_panel_and_devices,manual.pick_system_type,
         branches.pick_devices_and_isolator,manual.forms) = old


def with_test_inputs(session, saved):
    from lowlife import room_schematic_picker, ugo_ui, ugo_revit, ugo_core
    offered = []
    def choose_list(doc, data):
        if offered:
            return None
        offered.append(True)
        group = data['groups'][0]
        rows = ugo_core.selected_rows(ugo_revit.catalog(doc,data),group)
        assert len(rows) == 5
        return data, group, rows, None
    def rooms(doc, records):
        return u'LL test rooms', {session.ActiveView.GenLevel.Name:[
            dict(kind='room',label=u'LL test room',room_ids=[])]}
    from lowlife import skud_door_rooms_form, soue_floor_rooms, equipment_tags_form, select_list
    def access(rooms, types, *args):
        return dict(choice={r.key: types[0] for r in rooms},action='place',
                    overrides={d.unique_key: True for r in rooms for d in r.doors})

    def tags(doc, view, elements):
        symbol = doc.GetElement(saved['tags']['OST_ElectricalEquipmentTags'])
        return [(e,None,symbol.Id) for e in elements if
                id_value(e.Category.Id) == int(DB.BuiltInCategory.OST_ElectricalEquipment)]

    level = session.ActiveView.GenLevel
    class Switch(object):
        @staticmethod
        def show(options, **kwargs):
            return options[1]
    # Keep the simulated dialog choices out of the user's preferences.
    changes = [(ugo_ui,'show',choose_list),(ugo_ui,'forms',session),
               (room_schematic_picker,'show',rooms),
               (skud_door_rooms_form,'show_rooms_table',access),
               (doors,'save_room_types',lambda *a: None),
               (doors,'save_door_overrides',lambda *a: None),
               (ss1_easy,'ask_levels_and_offset',lambda *a: ([level],0.)),
               (soue_floor,'ask_levels',lambda *a: [level]),
               (soue_floor_rooms,'ask_missing_noise',lambda *a: True),
               (equipment_tags_form,'choose_tag_entries',tags),
               (select_list,'CommandSwitchWindow',Switch)]
    previous = [(obj,name,getattr(obj,name)) for obj,name,_ in changes]
    try:
        for obj,name,value in changes:
            setattr(obj,name,value)
        return commands(session,saved)
    finally:
        for obj,name,value in previous:
            setattr(obj,name,value)


def commands(session, saved):
    from lowlife import dialogs, scs_settings, skud_settings, room_info_settings
    doc = session.doc
    old = pyrevit.revit, pyrevit.script, dialogs.Forms
    modules = [m for m in (scs_settings,skud_settings,room_info_settings,sot_fov)
               if hasattr(m,'forms')]
    originals = [m.forms for m in modules]
    errors = []
    try:
        pyrevit.revit = pyrevit.script = session
        dialogs.Forms = lambda *a, **k: session
        for module in modules:
            module.forms = session
        entries = ribbon_catalog.list_buttons()
        for e in entries:
            if e['panel'] in ('RouteLinesData','RouteLinesSecurity') and e['button'].startswith('LineIn'):
                path = os.path.join(e['folder'],'script.py')
                execfile(path,{'__file__':path,'__name__':'__main__','__shiftclick__':False})
        assert len(session.items) == 8
        tray_entry = next(e for e in entries if e['panel']=='TrayLadder')
        path = os.path.join(tray_entry['folder'],'script.py')
        execfile(path,{'__file__':path,'__name__':'__main__','__shiftclick__':False})
        def instance(code):
            type_id = doc.GetElement(saved['symbols'][code]).Id
            return next(fi for fi in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
                        if fi.GetTypeId() == type_id)
        cam = next(fi for fi in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
                   if fi.GetTypeId() == doc.GetElement(saved['symbols']['bullet']).Id
                   and fi.Location.Point.Y < 25)
        for key in ('FillFloor','InspectConnectors','InspectSchematicDevices','CameraParamsCheck',
                    'AimCameras','CameraFov','AssignCircuitsAndCables','AssignSkudRooms',
                    'PlaceRouteNodes','PlaceSkudRouteNodes','RenumberAddresses','RenumberSkudAddresses',
                    'SyncCircuitsAndLengths','CalcSkudLengths','PlaceCompanionDevices',
                    'CameraPreviewView','SS1Easy','PlaceTypicalFloor','PlaceDoorAccessPoints',
                    'TagTrays','TagEquipment','ServiceCircuitGraph','BuildRoomSchematic','UgoLegends'):
            try:
                session.picks = [cam]
                if key in ('TagTrays','TagEquipment'):
                    session.picks = [session.items[-1] if key == 'TagTrays' else instance('switch')]
                    n_tags = DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag).GetElementCount()
                elif key == 'InspectConnectors':
                    session.picks = [instance('facp'),instance('smoke')]
                elif key == 'InspectSchematicDevices':
                    session.picks = [instance('s_reader')]
                entry = next(e for e in entries if e['button'] == key)
                path = os.path.join(entry['folder'],'script.py')
                before = len(session.transactions)
                # CLI has no foreground view. Pass the real plan of the test document.
                with open(path,'rb') as f:
                    source = f.read().decode('utf-8-sig').replace('view = doc.ActiveView','view = revit.ActiveView')
                scope = {'__file__':path,'__name__':'__main__','__shiftclick__':False}
                if 'view = revit.ActiveView' in source:
                    exec(compile(source,path,'exec'),scope)
                else:
                    execfile(path,scope)
                if key in ('RenumberAddresses','RenumberSkudAddresses','CalcSkudLengths'):
                    cfg = scs_settings.get_settings_silent()
                    route_type = DB.ElementId(int(cfg['route_type_id']))
                    written = [get_string_param(e,cfg['addr_param_name'])
                               for e in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance)
                               if e.GetTypeId() == route_type]
                    assert any(written),('lost SCS addresses',key)
                    if key == 'RenumberAddresses':
                        addresses = sorted(x for x in written if x)
                    else:
                        assert sorted(x for x in written if x) == addresses,key
                if key == 'UgoLegends':
                    from lowlife import ugo_revit, detail_tags
                    group = ugo_revit.load(doc)['groups'][0]
                    assert session.ActiveView.UniqueId == group['view_uid']
                    first = doc.GetElement(group['items'][0])
                    tag = doc.GetElement(saved['tags']['OST_DetailComponentTags'])
                    with session.Transaction('Tag detail item'):
                        assert not detail_tags.place(doc,session.ActiveView,[first],tag.Id,2.)
                if key == 'FillFloor':
                    from lowlife import floor_settings
                    param = floor_settings.get_settings_silent()['floor_param_name']
                    assert get_string_param(cam,param) == session.ActiveView.GenLevel.Name
                if key in ('TagTrays','TagEquipment'):
                    assert DB.FilteredElementCollector(doc).OfClass(DB.IndependentTag).GetElementCount() > n_tags
                if key not in ('InspectConnectors','InspectSchematicDevices','CameraParamsCheck','ServiceCircuitGraph'):
                    assert len(session.transactions) > before,key
                print(('ran',key))
            except Exception:
                errors.append(key)
                print((key,repr(traceback.format_exc())[-560:]))
        manual_buttons(session,saved,entries)
    finally:
        for module, obj in zip(modules,originals):
            module.forms = obj
        pyrevit.revit, pyrevit.script, dialogs.Forms = old
    return errors


def start_button(app, folder):
    """Use a temp destination and reopen without a UI in the DB-only CLI runner."""
    class Home(object):
        doc = uidoc = None
        Application = app
        opened = None

        def OpenAndActivateDocument(self, path):
            self.opened = app.OpenDocumentFile(path)

    home = Home()
    from pyrevit import forms
    def failure(message, **kwargs):
        raise ValueError(message)
    original_alert = forms.alert
    entry = next(e for e in ribbon_catalog.list_buttons() if e['button'] == 'FopParameters')
    script = os.path.join(entry['folder'],'script.py')
    old, create = pyrevit.revit, starter.create_project
    try:
        forms.alert = failure
        pyrevit.revit = home
        starter.create_project = lambda application: create(application, folder)
        execfile(script,{'__file__':script,'__name__':'__main__','__shiftclick__':False,'__revit__':home})
        assert home.opened and starter.profile(home.opened)['complete']
        print('Start button passed')
        return home.opened
    finally:
        pyrevit.revit = old
        forms.alert = original_alert
        starter.create_project = create


def check(app):
    folder = tempfile.mkdtemp(prefix='LL_Link_')
    path = os.path.join(folder,'AR.rvt')
    doc = None
    original = settings_core._read_file
    try:
        settings_core._read_file = lambda *a,**k: {}
        doc = start_button(app,folder)
        session = Session(doc)
        settings_core.__revit__ = session
        saved = starter.profile(doc)
        loops(session,saved)
        errors = diagrams(session,saved)
        architecture(app,path)
        linked(session,path,saved)
        errors.extend(with_test_inputs(session,saved))
        assert not errors,errors
    finally:
        if doc is not None:
            project = doc.PathName
            doc.Close(False)
            os.remove(project)
        settings_core._read_file = original
        if hasattr(settings_core,'__revit__'):
            del settings_core.__revit__
        if os.path.isfile(path):
            os.remove(path)
        if not os.listdir(folder):
            os.rmdir(folder)


if __name__ == '__main__' or '__revit__' in globals():
    try:
        check(getattr(__revit__,'Application',__revit__))
        print('Linked checks passed')
    except Exception:
        print(repr(traceback.format_exc()))
        raise
