# -*- coding: utf-8 -*-
"""Exercise LL starter assets on a disposable project via pyrevit run --revit=2024."""
import os
import sys
import traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
from Autodesk.Revit import DB
from lowlife import family_catalog as catalog
from lowlife.starter_catalog import SOURCES, MODELS, assets, asset_name, DETAIL
from lowlife.companion_placement import create_companion_instance
from lowlife.electrical_circuits import create_circuit
from lowlife.element_ids import id_value


def check(app):
    project = app.NewProjectDocument(DB.UnitSystem.Metric)
    try:
        from lowlife import starter_library as starter, fop_catalog as fc
        from lowlife import settings_core, scs_settings, skud_settings, fire_alarm_settings
        from lowlife.scs import system_scope_name
        from lowlife.starter_catalog import GROUP_LABEL
        # Simulate the active blank project and a fresh user in this standalone test process.
        class TestContext(object):
            Document = project
        context = TestContext()
        context.ActiveUIDocument = context
        settings_core.__revit__ = context
        settings_core._read_file = lambda *a, **k: {}
        before = app.SharedParametersFilename
        # Inject a failure after loading and binding, then verify the entire operation rolled back.
        original = starter.configure
        def reject(*args):
            raise ValueError('rollback probe')
        starter.configure = reject
        baseline = catalog.project_family_names(project)
        try:
            starter.install(project,['CALL'])
            raise AssertionError('Expected rollback')
        except ValueError as ex:
            assert str(ex) == 'rollback probe'
        finally:
            starter.configure = original
        assert baseline == catalog.project_family_names(project)
        assert before == app.SharedParametersFilename
        from lowlife.fop_setup import find_binding
        assert all(not find_binding(project,r.Name)[0] for r in starter.catalog.parameter_rows(['CALL']))
        # The model-only mode must not touch the user's parameter file or create a profile.
        assert starter.install(project,['SCS'],False) == (14,1,0,0)
        assert not starter.profile(project)
        assert before == app.SharedParametersFilename
        print(('first', starter.install(project,['SCS'])))
        first = starter.install(project,SOURCES)
        print(('add', first))
        second = starter.install(project,SOURCES)
        print(('repeat', second))
        assert second == (0,0,82,0),second
        assert before == app.SharedParametersFilename
        for system in ('SCS','SKUD','SOT','SPS','SOUE','SPA','SS1'):
            values = starter.project_defaults(project,fc.SYSTEM_FILES[system])
            assert values.get('device_address_param'), system
            if system != 'SS1':
                assert values.get('schematic_category_type_ids'),system
        assert values.get('cross_type')
        scs = scs_settings.get_settings_silent()
        skud = skud_settings.get_settings_silent()
        assert scs['route_type_id'] and scs['route_type_id'] != skud['route_type_id']
        assert scs['family_filter'] != skud['family_filter']
        for module in (scs_settings,skud_settings,fire_alarm_settings):
            values = module.load_saved_values()
            missing = [f[0] for f in module.TEXT_FIELDS if f[5] and not values.get(f[0])]
            assert not missing, (module.__name__, missing)
            symbols = module.get_schematic_category_symbols(project,module.get_settings_silent())
            assert symbols, module.__name__
        instances = {}
        tx = DB.Transaction(project,'LL test')
        tx.Start()
        try:
            level = next(v.GenLevel for v in DB.FilteredElementCollector(project).OfClass(DB.ViewPlan)
                         if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate)
            from lowlife.dwg_transfer import create_drafting_view
            view = create_drafting_view(project,'LL',1)
            from lowlife import route_lines_settings as routes
            from lowlife.route_lines import find_route_line_symbols
            route_settings = routes.get_settings_silent()
            for group,_,_ in routes.PANELS:
                for role in ('pipe','box','tray','pipe_open'):
                    matches = find_route_line_symbols(project,route_settings[routes.type_key(group,role)],
                                                     route_settings[routes.family_key(group)])
                    assert len(matches) == 1, (group,role,len(matches))
            for i,(m,s) in enumerate(assets(SOURCES)):
                family = catalog.find_family_by_name(project,asset_name(m,s))
                assert id_value(family.FamilyCategory.Id) == int(getattr(
                    DB.BuiltInCategory,DETAIL if s else m.category)),m.code
                symbol = project.GetElement(next(iter(family.GetFamilySymbolIds())))
                if s:
                    assert family.FamilyPlacementType == DB.FamilyPlacementType.ViewBased
                    symbol.Activate()
                    assert project.Create.NewFamilyInstance(DB.XYZ(i,0.,0.),symbol,view)
                    continue
                inst = create_companion_instance(project,symbol,DB.XYZ(i*5.,0,0),None,level)
                assert inst is not None, m.code
                instances[m.code] = inst
            project.Regenerate()
            for group,code in SOURCES.items():
                assert system_scope_name(instances[code]) == GROUP_LABEL[group],code
            from lowlife.params import set_string_param
            from lowlife.fire_alarm_circuits import find_panels
            from lowlife.skud import is_controller
            assert is_controller(instances['control'],skud['controller_workset_keyword'],skud['controller_type_keyword'])
            for system in fc.FIRE:
                fire_alarm_settings.set_system(system)
                config = fire_alarm_settings.get_settings_silent()
                panel = instances[SOURCES[system]]
                assert set_string_param(panel,config['device_address_param'],'1')
                assert panel.Id in [el.Id for el in find_panels(project,config).values()],system
            box = instances['box']
            for field,value in zip((u'Ширина',u'Глубина',u'Высота'),(2.,1.,.75)):
                assert box.LookupParameter(field).Set(value)
            project.Regenerate()
            bounds = box.get_BoundingBox(None)
            size = bounds.Max - bounds.Min
            assert size.IsAlmostEqualTo(DB.XYZ(2.,1.,.75)),str(size)
            errors = []
            n = 0
            for m in MODELS:
                if not m.system or m.code in SOURCES.values():
                    continue
                source = instances[SOURCES[m.group]]
                for i in range(m.count):
                    circuit,error = create_circuit(project,source,[instances[m.code]],m.system)
                    if not circuit or not circuit.BaseEquipment or circuit.BaseEquipment.Id != source.Id:
                        errors.append((m.code,i,error))
                    else:
                        n += 1
            print(('circuits', n, repr(errors)))
            assert not errors
        finally:
            tx.RollBack()
    finally:
        project.Close(False)


if __name__ == '__main__' or '__revit__' in globals():
    try:
        check(getattr(__revit__,'Application',__revit__))
        print('Starter checks passed')
    except Exception:
        print(repr(traceback.format_exc()))
        raise
