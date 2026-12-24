# -*- coding: utf-8 -*-
"""CLI-only integration checks on a new metric project. No interactive document is used."""
import os
import sys
import traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT,'lib'))
from Autodesk.Revit import DB
from lowlife import settings_core, starter_library as starter, starter_catalog as catalog
from lowlife import ribbon_catalog, route_lines_settings as routes, cable_tray_settings as trays
from lowlife.companion_placement import create_companion_instance
from lowlife.electrical_circuits import create_circuit
from lowlife.circuit_builtins import set_circuit_wire_type
from lowlife.element_ids import id_value
from lowlife.scs import detect_cable_type, safe_element_name
from lowlife import equipment_tags, wire_catalog, sot_fov
from lowlife import scs_settings, skud_settings, fire_alarm_settings
import pyrevit


class Target(object):
    """Replace only the final mouse placement with deterministic API placement."""
    def __init__(self, doc):
        self.Document = self.doc = doc
        self.uidoc = self.ActiveUIDocument = self
        self.items = []

    def PostRequestForElementTypePlacement(self, symbol):
        t = DB.Transaction(self.doc,'Placement')
        t.Start()
        try:
            a = DB.XYZ(0, len(self.items)*3., 0)
            b = a + DB.XYZ(12,0,0)
            level = self.ActiveView.GenLevel
            if isinstance(symbol, DB.Electrical.CableTrayType):
                inst = DB.Electrical.CableTray.Create(self.doc,symbol.Id,a,b,level.Id)
            else:
                inst = self.doc.Create.NewFamilyInstance(DB.Line.CreateBound(a,b),symbol,level,
                                                         DB.Structure.StructuralType.NonStructural)
            assert inst.GetTypeId() == symbol.Id
            assert t.Commit() == DB.TransactionStatus.Committed
            self.items.append(inst)
        finally:
            if t.GetStatus() == DB.TransactionStatus.Started:
                t.RollBack()


def check_imports(entries):
    """Resolve direct LL dependencies in IronPython without opening any command UI."""
    import ast
    failures = []
    for entry in entries:
        path = os.path.join(entry['folder'],'script.py')
        with open(path,'rb') as f:
            source = f.read()
        compile(source,path,'exec')
        for node in ast.parse(source, filename=path).body:
            if isinstance(node, ast.ImportFrom) and (node.module or '').startswith('lowlife'):
                try:
                    names = [name.name for name in node.names]
                    module = __import__(node.module, globals(), locals(), names, 0)
                    for name in names:
                        if name != '*':
                            getattr(module, name)
                except Exception as exc:
                    failures.append((entry['button'],node.module,repr(exc)))
    print(('Dependencies',len(entries),failures))
    assert not failures,failures


def buttons(target):
    labels = {'LineInPipe':u'Труба', 'LineInTray':u'Лоток', 'LineInBox':u'Короб',
              'LineInPipeOpen':u'Труба открыто'}
    buttons = ribbon_catalog.list_buttons()
    check_imports(buttons)
    old = pyrevit.revit
    try:
        pyrevit.revit = target
        for entry in buttons:
            script = os.path.join(entry['folder'],'script.py')
            panel, key = entry['panel'],entry['button']
            route = panel.startswith('RouteLines') and key in labels
            tray = panel in dict((p, n) for p,n,_ in trays.PANELS)
            if not route and not tray:
                continue
            before = len(target.items)
            execfile(script, {'__file__':script,'__name__':'__main__','__shiftclick__':False})
            assert len(target.items) == before + 1,(panel,key)
            inst = target.items[-1]
            if route:
                assert detect_cable_type(inst) == labels[key],(panel,key)
                name = routes.get_settings_silent()[routes.family_key(panel[10:].lower())]
                assert name in safe_element_name(inst.Symbol.Family)
            else:
                assert trays.default_tray_type(panel,key) in safe_element_name(target.doc.GetElement(inst.GetTypeId()))
        assert len(target.items) == 40
        print('40 placement commands passed')
    finally:
        pyrevit.revit = old


def devices(target, saved):
    doc, plan = target.doc, target.ActiveView
    draft = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting) if not v.IsTemplate)
    instances = {}
    for i, item in enumerate(catalog.MODELS):
        sym = doc.GetElement(saved['symbols'][item.code])
        z = 9 if item.code in ('bullet','dome') else 0
        inst = create_companion_instance(doc,sym,DB.XYZ(i*5.,-12,z),None,plan.GenLevel)
        assert inst is not None, item.code
        instances[item.code] = inst
    doc.Regenerate()
    detail = doc.GetElement(saved['symbols']['s_smoke'])
    detail.Activate()
    instances['detail'] = doc.Create.NewFamilyInstance(DB.XYZ.Zero,detail,draft)
    from lowlife.params import set_schematic_address
    address = fire_alarm_settings.get_settings_silent()['device_address_param']
    mark = instances['detail'].get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    mark.Set('')
    assert set_schematic_address(instances['detail'],address,'1.2.3') and mark.AsString() == '1.2.3'
    assert set_schematic_address(instances['detail'],address,'1.2.4') and mark.AsString() == '1.2.4'
    mark.Set('Custom')
    assert set_schematic_address(instances['detail'],address,'1.2.5') and mark.AsString() == 'Custom'
    instances['tray'] = next(e for e in target.items if isinstance(e, DB.Electrical.CableTray))
    for (category,name),code in zip(catalog.TAGS,('switch','outlet','reader','smoke','call','detail','box','tray')):
        inst = instances[code]
        view = draft if code == 'detail' else plan
        symbol = doc.GetElement(saved['tags'][category])
        if code != 'tray':
            inst.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set('TEST-'+code)
        doc.Regenerate()
        tag = equipment_tags._create_tag(doc,view,inst,symbol.Id,DB.XYZ(0,-2,0))
        doc.Regenerate()
        print(('tag',code,repr(tag.TagText)))
        assert tag.TagText and (code == 'tray' or 'TEST-'+code in tag.TagText),code
    from lowlife import service_circuit_runtime as runtime
    baseline = {r.circuit_id for r in runtime.collect_electrical_circuits(doc)}
    print(('preexisting',list(baseline)))
    confirmed = set()
    circuits = 0
    for m in catalog.MODELS:
        if not m.system or m.code in catalog.SOURCES.values():
            continue
        source = instances[catalog.SOURCES[m.group]]
        for k in range(m.count):
            circuit,error = create_circuit(doc,source,[instances[m.code]],m.system)
            assert circuit and circuit.BaseEquipment.Id == source.Id,(m.code,error)
            wire = doc.GetElement(saved['cables'][m.group])
            assert set_circuit_wire_type(doc,circuit,wire.Id),m.code
            doc.Regenerate()
            assert circuit.LookupParameter(wire_catalog.DEFAULT_KEY_PARAM_NAME).AsElementId() == wire.Id
            confirmed.add(id_value(circuit.Id))
            circuits += 1
            from lowlife.circuit_load import circuit_record
            assert circuit_record(circuit)['equipment']
    print(('wired',circuits))
    assert circuits == 28
    from lowlife import service_circuit_runtime as runtime, route_nodes, route_addressing
    from lowlife import geometry, companion_placement, companion_placement_settings as cp
    from lowlife import ss1_easy, ss1_easy_settings
    assert ss1_easy.is_ss_shaft(instances['shaft'], ss1_easy_settings.load_all())
    graph = runtime.build_document_graph(doc)
    print(('graph',len(graph.route_lines),list(graph.networks)))
    assert len(graph.route_lines) == 20
    records = runtime.collect_electrical_circuits(doc)
    print(('records',len(records)))
    extra = [r for r in records if r.circuit_id not in confirmed | baseline]
    print(('extra',[(r.circuit_id,r.source_id,r.device_ids,r.system_kind) for r in extra]))
    assert {r.circuit_id for r in records} == confirmed | baseline
    assert len(confirmed) == 28
    levels = geometry.get_document_levels(doc)
    for module in (scs_settings,skud_settings):
        cfg = dict(module.get_settings_silent())
        cfg['endpoint_cable_type_value'] = cfg['device_cable_type_value']
        symbols = {}
        for role in ('panel','route','riser'):
            k = role+'_type_id'
            cfg[k] = DB.ElementId(int(cfg[k]))
            symbols[role] = doc.GetElement(cfg[k])
        result = route_nodes.place_route_nodes(doc,plan,cfg,symbols,levels)
        doc.Regenerate()
        assert result['segments_found'] == 4 and len(result['created']) >= 4
        print(('placed',result['counts_by_category'],[(str(el.Id),str(el.GetTypeId()),str(el.Location.Point)) for el in result['created'][:2]]))
        print(('visible',len(list(DB.FilteredElementCollector(doc,plan.Id).OfCategory(DB.BuiltInCategory.OST_GenericModel).WhereElementIsNotElementType()))))
        data = route_addressing.renumber_addresses(doc,plan,cfg,True)
        assert not data['error'], repr(data['error'])
        changed, skipped = route_addressing.write_addresses(data['route_points'],data['panels'],data['risers'],cfg,True)
        assert changed and not skipped
        print(('route nodes',module.__name__,len(changed)))
    pairs = cp.to_runtime_settings(doc,cp.load_saved_values())['pairs']
    for pair in pairs:
        src = next(i for i in instances.values() if i.GetTypeId() == pair['base_symbols'][0].Id)
        result = companion_placement.place_companions_for_pair(doc,plan,[src],pair,levels)
        assert result['created'],repr(result)[:250]
    print('3 companion pairs passed')
    from lowlife import skud_door_placement as placement, skud_door_placement_settings as doors
    from lowlife import skud_door_layout as layout
    settings = doors.get_settings_silent()
    items = layout.composition_items(settings['access_types'][0],settings['slots'])[0]
    source = placement.DoorSource(doc,DB.Transform.Identity,None,'test')
    # A placed family supplies the point and normal. The frame uses its fallback door dimensions.
    entry = placement.DoorEntry(instances['monitor'], source, 1)
    result = placement.place_access_point(doc, entry, items, placement.SymbolIndex(doc),
                                          levels, placement.ExistingIndex(doc))
    print(('door',result['created']))
    assert result['created'] == 4,repr(result)
    cams = [instances['bullet'],instances['dome']]
    opts = sot_fov.load_saved_values()
    for cam in cams:
        diagnostics = sot_fov.diagnose_camera_params(doc,cam,opts)
        assert all(r['status']=='ok' for r in diagnostics['roles'] if r['required'])
        assert sot_fov._optical_fov(doc,cam,opts)
    statuses = sot_fov.build_fov_zones(doc,cams,plan,opts)
    print(('zones',[x[1] for x in statuses]))
    assert all(s.startswith('ok') for _,s,_ in statuses),repr(statuses)[:500]
    preview,status,detail = sot_fov.build_camera_preview_view(doc,cams[0],plan,opts)
    assert preview is not None,status
    print('Camera preview passed')


def check(app, preview_path=None):
    from lowlife import skud_door_placement_settings as doors, skud_door_layout as layout
    from lowlife import soue_floor_settings, soue_floor, companion_placement_settings as cp
    cached = preview_path and os.path.isfile(preview_path)
    doc = app.OpenDocumentFile(preview_path) if cached else app.NewProjectDocument(DB.UnitSystem.Metric)
    target = Target(doc)
    old_read = settings_core._read_file
    before = app.SharedParametersFilename
    try:
        settings_core.__revit__ = target
        settings_core._read_file = lambda *a,**k: {}
        if not cached:
            assert starter.prepare(doc) == (86,5,0,32)
            if preview_path:
                doc.SaveAs(preview_path)
        assert before == app.SharedParametersFilename
        saved = starter.profile(doc)
        from lowlife import starter_setup, ugo_revit
        lists = ugo_revit.load(doc)
        assert len(lists['groups']) == 9 and len(lists['rows']) == 36
        assert sum(len(g['items']) for g in lists['groups']) == 72
        assert all(doc.GetElement(g['view_uid']) for g in lists['groups'])
        print('UGO lists passed')
        assert doc.GetElement(saved['group']).Groups.Size == 1
        names = {v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule)}
        assert all(name in names for category,name in starter_setup.SCHEDULES)
        assert len(wire_catalog.find_wire_catalogs(doc)[0].rows) == 9
        target.ActiveView = next(v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                                 if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan)
        assert scs_settings.get_settings_silent()['conductor_type_id']
        assert skud_settings.get_schematic_category_wire_type_elem_ids(doc,skud_settings.get_settings_silent())
        for system in ('SPS','SOUE','SPA'):
            fire_alarm_settings.set_system(system)
            assert fire_alarm_settings.get_category_wire_type_elem_ids(doc),system
        settings = doors.get_settings_silent()
        assert len(layout.composition_items(settings['access_types'][0],settings['slots'])[0]) == 4
        pairs = cp.to_runtime_settings(doc,cp.load_saved_values())['pairs']
        assert len(pairs) == 3 and all(pair['companion_symbol'] and pair['base_symbols'] for pair in pairs)
        assert soue_floor.collect_speakers(doc,soue_floor_settings.load_all())[0]
        print('Settings passed')
        buttons(target)
        tx = DB.Transaction(doc,'LL devices')
        tx.Start()
        try:
            devices(target,saved)
        finally:
            tx.RollBack()
        assert starter.prepare(doc) == (0,0,91,0)
    finally:
        settings_core._read_file = old_read
        del settings_core.__revit__
        doc.Close(False)


if __name__ == '__main__' or '__revit__' in globals():
    try:
        check(getattr(__revit__,'Application',__revit__))
        print('Full setup passed')
    except Exception:
        print(repr(traceback.format_exc()))
        raise
