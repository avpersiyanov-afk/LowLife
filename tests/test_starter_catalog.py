# -*- coding: utf-8 -*-
"""The shipped Revit files, system filters and settings must stay in sync."""
from pathlib import Path
from uuid import UUID
from lowlife import starter_catalog as lib, fop_catalog as fc
from lowlife.family_adapt_core import SYSTEMS
from lowlife.settings_core import SavedSettings

ROOT = Path(lib.__file__).parent / 'assets' / 'starter'


def test_complete_starter_library():
    items = list(lib.assets(lib.SOURCES))
    names = [lib.asset_name(m, s) + '.rfa' for m,s in items]
    assert len(set(names)) == len(names) == 77
    assert len(lib.MODELS) == len(lib.BY_CODE) == 41
    assert set(names) == {f.name for f in ROOT.glob('*.rfa')}
    for name in names:
        with (ROOT / name).open('rb') as asset:
            assert asset.read(8) == bytes.fromhex('d0cf11e0a1b11ae1')
    assert set(lib.ROUTES) == set(lib.SOURCES)
    assert set(lib.ROUTES.values()) == {'call','data','security','fire','control'}


def test_selective_and_incremental_loads():
    assert not list(lib.assets([]))
    assert len(list(lib.assets(['SCS']))) == 14
    assert set(lib.assets(['SKUD','SCS'])) == set(lib.assets(['SKUD'])) | set(lib.assets(['SCS']))
    for group,code in lib.SOURCES.items():
        source = lib.BY_CODE[code]
        assert source.category == lib.PANEL and source.system in SYSTEMS
        devices = [m for m,s in lib.assets([group]) if not s and m.system]
        assert source in devices and len(devices) >= 2
        assert all(m.system == source.system and m.count > 0 for m in devices)
    assert lib.BY_CODE['dual'].count == 2


def test_starter_shared_definitions():
    definitions = [s.split('\t') for s in (ROOT / 'LL.txt').read_text(encoding='utf-16').splitlines()
                   if s.startswith('PARAM\t')]
    rows = lib.parameter_rows(lib.SOURCES, complete=True)
    assert len({UUID(line[1]) for line in definitions}) == len(definitions) == len(rows)
    assert {line[2]:line[3].lower() for line in definitions} == {r.Name:r.spec.data_type for r in rows}
    assert all(r.categories and r.Name.startswith(fc.DEFAULT_PREFIX) for r in rows)
    skud = {r.key:r for r in lib.parameter_rows(['SKUD'])}
    for key in ('passage_point_param','designation_param','device_address_param'):
        assert fc.SECURITY in skud[key].categories


def test_starter_mappings():
    fields = [r.key for r in lib.parameter_rows(lib.SOURCES)]
    ids = {('s_' if s else '')+m.code:str(i) for i,(m,s) in enumerate(lib.assets(lib.SOURCES))}
    for group in ('SCS','SKUD','SOT','SPS','SPA','SOUE'):
        settings = lib.defaults(group,ids,fields)
        for m in lib.MODELS:
            if m.group == group:
                name = "Контроллер" if m.code == "control" else m.title
                assert settings['schematic_category_device_type_ids'][name] == [ids[m.code]]
                assert settings['schematic_category_type_ids'][name] == ids['s_'+m.code]
        if group in fc.FIRE:
            assert settings['panel_designation_key'] == lib.SOURCES[group].upper()
    for role in ('route','panelnode','riser'):
        item = lib.BY_CODE[role]
        assert lib.type_name(item,'SCS') != lib.type_name(item,'SKUD')
    assert lib.defaults('SS1',ids,fields)['cross_family'] == lib.asset_name(lib.BY_CODE['cross'])


def test_project_defaults_do_not_escape_to_user_files():
    local = {'route_type_id':'999', 'device_address_param':''}
    data = SavedSettings(local,{'designation_param':'from another button'},
                         {'route_type_id':'12','device_address_param':'LL_A','designation_param':'LL_B'})
    assert data.get('route_type_id') == '999'
    assert data.get('device_address_param') == ''
    assert data.get('designation_param') == 'LL_B'
    assert data.shared_value('designation_param') is None
    assert dict(data) == local


def test_full_setup_resources_and_interactive_defaults():
    rows = {r.key:r for r in lib.parameter_rows(lib.SOURCES, complete=True)}
    assert len(rows) == 33
    assert rows['package_param'].categories == [fc.CIRCUITS]
    assert rows['inside_flag_param'].spec.data_type == fc.YESNO
    assert rows['box_host_filter_param'].categories == [fc.GENERIC]
    assert 'floor_param_name' not in {r.key for r in lib.parameter_rows(lib.SOURCES)}
    assert fc.GENERIC in rows['floor_param_name'].categories
    assert 'ROOM_INFO' in rows['room_param_name'].systems
    assert len(set(c for c,n in lib.TAGS)) == 9
    assert {n + '.rfa' for c,n in lib.TAGS} == {f.name for f in (ROOT.parent / 'tags').glob('*.rfa')}
    numbers = {lib.defaults(group,{},rows)['circuit_number_format'].format('1.1') for group in fc.FIRE}
    assert len(numbers) == 3
    for system in ('SS1','SOUE_FLOOR'):
        assert lib.defaults(system,{},rows)['lot_param_name']
    assert len(lib.door_layout()['access_types'][0]['composition']) == 4
    ids = {item.code:str(i) for i,item in enumerate(lib.MODELS)}
    assert len(lib.companion_pairs(ids)['pairs']) == 3
    assert not lib.companion_pairs({})['pairs']

def test_starter_rack_weights_and_outline():
    from lowlife import scs_rack_core as core
    cfg = lib.rack_layout()
    families = [lib.asset_name(lib.BY_CODE[k]) for k in ('outlet', 'dual', 'wifi', 'reserve')]
    assert core.selected_ports(families, cfg) == (4, 1, 0)
    units, w, h, d = cfg['outline_sizes'][0]
    assert (w, d, h) == lib.BY_CODE['switch'].size
    rows, free = core.layout(cfg, cfg['profiles'][0], units, 25)
    assert [row[0] for row in rows] == ['patch', 'access'] * 2
    assert free == units - 4
