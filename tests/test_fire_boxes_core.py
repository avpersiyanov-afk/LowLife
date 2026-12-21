# -*- coding: utf-8 -*-
import copy
import math

import pytest

from lowlife import fire_boxes_core as core, fire_boxes_settings as cfg


@pytest.mark.parametrize('product,rating,extra', [
    ('FIREBOX', 90, (100, 100)), ('FIREBOX', 150, (150, 150)),
    ('FIREBOX', 180, (180, 180)), ('FIREBOX', 240, (240, 240)),
    ('OSK', 90, (260, 290)), ('OSK', 180, (280, 290)), ('OSK', 240, (310, 270)),
])
def test_manufacturer_calculator_reference_cases(product, rating, extra):
    values = cfg.defaults()
    values.update(product=product, rating=rating, trays=[dict(width_mm=600, height_mm=200)])
    section = core.layout(values)
    assert (section['width'], section['height']) == (600 + extra[0], 200 + extra[1])


@pytest.mark.parametrize('rating,minimum', [(90,150), (150,175), (180,190), (240,220)])
def test_firebox_uses_atr_service_clearances(rating, minimum):
    values = cfg.defaults()
    values.update(product='FIREBOX', rating=rating,
                  trays=[dict(width_mm=600, height_mm=200)])
    section = core.mounting_section(values)
    assert section['firebox_bottom_clearance'] == core.FIREBOX_BOTTOM_CLEARANCE
    assert section['firebox_top_clearance'] == minimum
    assert section['ceiling_gap'] == minimum
    assert section['height'] == 200 + 2 * core.FIREBOX_WALLS[rating]


def test_firebox_can_request_larger_lid_service_gap_but_not_less():
    values = cfg.defaults()
    values.update(product='FIREBOX', rating=180,
                  trays=[dict(width_mm=600, height_mm=200)])
    values['top_clearance_mm'] = 250
    section = core.mounting_section(values)
    assert section['firebox_top_clearance'] == section['ceiling_gap'] == 250
    assert section['height'] == 380
    values['top_clearance_mm'] = 189
    with pytest.raises(ValueError):
        core.layout(values)


def test_legacy_firebox_metadata_keeps_original_envelope_for_contents():
    values = cfg.defaults()
    values.update(product='FIREBOX', rating=180,
                  _legacy_firebox_geometry=True,
                  trays=[dict(width_mm=600, height_mm=200)])
    section = core.layout(values)
    assert (section['width'], section['height']) == (780, 380)


@pytest.mark.parametrize('rating,wall', [(90,50),(150,75),(180,90),(240,120)])
def test_firebox_sizes_one_cable_space_independently_of_osk_trays(rating,wall):
    values = cfg.defaults()
    values.update(product='FIREBOX',rating=rating,
                  firebox_width_mm=600,firebox_height_mm=200,
                  trays=[],gap_mm='invalid',arrangement='invalid',clearance_mm=50,
                  rod_inset_mm='invalid',ceiling_gap_mm='invalid',tray_type_uid='old-tray')
    section = core.mounting_section(values)
    assert (section['cavity_width'],section['cavity_height']) == (600,200)
    assert (section['width'],section['height']) == (600+2*wall,200+2*wall)
    # A7-ФБ, sheets 3–5: minimum external suspension, independent of OSK inputs.
    assert section['mounting_supported']
    left, right = section['rods']
    assert (left, right) == (-section['width']/2-35, section['width']/2+35)
    assert section['crossbar_length'] == section['width'] + 140
    assert section['crossbar_length']/2 - right == 35
    assert section['crossbar_height'] == 30
    assert section['crossbars'] == [-section['height']/2]
    assert section['firebox_bottom_clearance'] == 60
    assert len(section['trays']) == 1  # Internal sizing rectangle, never a physical tray.
    assert section['trays'][0]['tray_type_uid'] == ''
    assert u'пространство для кабельных линий: 600×200 мм' in core.description(values)
    assert u'лотки:' not in core.description(values)


def test_legacy_firebox_space_migration_keeps_envelope_and_osk_rows():
    values = cfg.defaults()
    values.update(product='FIREBOX',arrangement='horizontal',clearance_mm=20,gap_mm=80,
                  trays=[dict(width_mm=300,height_mm=100,tray_type_uid='tray-a'),
                         dict(width_mm=200,height_mm=50,tray_type_uid='tray-b')])
    before = core.layout(values)
    migrated = cfg.normalize(values)
    assert (migrated['firebox_width_mm'],migrated['firebox_height_mm']) == (620,140)
    after = core.layout(migrated)
    assert (after['width'],after['height']) == (before['width'],before['height'])
    assert migrated['trays'] == values['trays']
    assert cfg.normalize(migrated) == migrated


@pytest.mark.parametrize('key', ['firebox_width_mm','firebox_height_mm'])
@pytest.mark.parametrize('value', [0,-1,'nan','bad'])
def test_firebox_space_requires_positive_finite_dimensions(key,value):
    values = cfg.normalize(dict(product='FIREBOX'))
    values[key] = value
    with pytest.raises(ValueError):
        core.layout(values)


def test_osk150_uses_its_atr_and_project_clearances_not_firebox_rules():
    assert core.ratings('OSK') == [90, 150, 180, 240]
    assert core.allowances('OSK', 150) == (200, 220)
    assert core.allowances('FIREBOX', 150) == (150, 150)
    with pytest.raises(ValueError):
        core.allowances('OSK', 120)
    with pytest.raises(ValueError):
        core.allowances('other', 90)


def test_vertical_mixed_sizes_clear_gaps_and_centers():
    values = cfg.defaults()
    values.update(clearance_mm=20, gap_mm=80,
                  trays=[dict(width_mm=300, height_mm=100), dict(width_mm=200, height_mm=50)])
    section = core.layout(values)
    first, second = section['trays']
    assert (section['inner_width'], section['inner_height']) == (340, 270)
    assert first['z'] == -90
    assert second['z'] == 65
    assert second['z'] - second['height']/2 - (first['z'] + first['height']/2) == 80
    assert first['x'] == second['x'] == 0


def test_horizontal_sizes_bottom_aligned_not_centered():
    values = cfg.defaults()
    values.update(arrangement='horizontal', gap_mm=50,
                  trays=[dict(width_mm=300, height_mm=100), dict(width_mm=200, height_mm=50)])
    section = core.layout(values)
    a, b = section['trays']
    assert (section['inner_width'], section['inner_height']) == (550, 100)
    assert a['z'] - a['height']/2 == b['z'] - b['height']/2
    assert b['x'] - b['width']/2 - (a['x'] + a['width']/2) == 50
    assert core.fits(section['width'], section['height'], values)
    assert not core.fits(section['width'] - 1, section['height'], values)


@pytest.mark.parametrize('bad', ['nan', 'inf', '-inf', -1, 0, 'bad'])
def test_invalid_tray_size_is_rejected(bad):
    values = cfg.defaults()
    values['trays'][0]['width_mm'] = bad
    with pytest.raises(ValueError):
        core.layout(values)


def test_decimal_comma_and_no_mutation():
    values = cfg.defaults()
    values['trays'][0]['width_mm'] = '300,5'
    before = copy.deepcopy(values)
    assert core.layout(values)['inner_width'] == 300.5
    assert values == before


def test_note_preserves_user_text_and_replaces_only_own_record():
    values = cfg.defaults()
    values['trays'] *= 2
    text = core.merge_note(u'Project note', core.description(values))
    assert u'2 шт. 300×100 мм' in text
    values['rating'] = 90
    text = core.merge_note(text, core.description(values))
    assert text.startswith('Project note\n')
    assert text.count('[LowLife OKK]') == 1
    assert 'EI 180' not in text
    assert 'EI 90' in text


def test_3d_corner_shifted_routes_meet_and_skew_routes_fail():
    assert core.line_intersection((1, 0, 3), (0, 1, 0), (0, 2, 3), (1, 0, 0)) == (1, 2, 3)
    with pytest.raises(ValueError):
        core.line_intersection((1, 0, 3), (0, 1, 0), (0, 2, 5), (1, 0, 0), tolerance=0.1)


@pytest.mark.parametrize('end', [(10,0,0), (0,10,0), (0,0,10), (-5,2,10)])
def test_cross_section_axes_are_orthonormal(end):
    right, up = core.frame((0,0,0), end)
    tangent = core.unit(end)
    assert abs(core.dot(right, up)) < 1e-8
    assert abs(core.dot(right, tangent)) < 1e-8
    assert abs(core.dot(up, tangent)) < 1e-8
    assert core.dot(right, right) == pytest.approx(1)
    assert core.dot(up, up) == pytest.approx(1)


@pytest.mark.parametrize('rating', [150, 180])
def test_settings_roundtrip_and_no_project_parameter_names(tmp_path, monkeypatch, rating):
    monkeypatch.setenv('APPDATA', str(tmp_path))
    values = cfg.defaults()
    values['rating'] = rating
    assert values['inside_flag_param'] == values['enclosure_note_param'] == ''
    values['box_type_uid'] = 'example-type-uid'
    cfg.save(values)
    assert cfg.load() == cfg.normalize(values)


def test_rolled_enclosure_cannot_hide_out_of_bounds_tray():
    row = dict(x=0,z=0,width=300,height=100)
    assert core.section_fits_axes(row, (1,0,0),(0,1,0),(1,0,0),(0,1,0),300,200)
    assert not core.section_fits_axes(row, (1,0,0),(0,1,0),(0,1,0),(1,0,0),300,200)


@pytest.mark.parametrize('tangent', [(1,0,0),(-1,0,0),(0,1,0),(0,-1,0)])
@pytest.mark.parametrize('sign', [-1, 1])
def test_horizontal_tray_connector_sign_never_causes_a_half_turn(tangent, sign):
    assert core.section_roll_angle(tangent, (0,0,sign), (0,0,1)) == pytest.approx(0)


def test_vertical_tray_still_aligns_a_genuinely_rotated_section():
    assert abs(core.section_roll_angle((0,0,1), (1,0,0), (0,1,0))) == pytest.approx(math.pi/2)
    assert abs(core.section_roll_angle((0,0,1), (-1,0,0), (0,1,0))) == pytest.approx(math.pi/2)


def test_section_roll_uses_the_small_angle_near_a_half_turn():
    angle = core.section_roll_angle((1,0,0), (0,math.sin(0.001),-math.cos(0.001)), (0,0,1))
    assert abs(angle) == pytest.approx(0.001)


def test_single_type_settings_migrate_to_rows_without_overwriting_types():
    old = dict(tray_type_uid='legacy', trays=[dict(width_mm=300,height_mm=100),
               dict(width_mm=200,height_mm=50,tray_type_uid='explicit')])
    migrated = cfg.normalize(old)
    assert [r['tray_type_uid'] for r in migrated['trays']] == ['legacy','explicit']
    assert 'tray_type_uid' not in old['trays'][0]


def test_mixed_type_ids_survive_layout_and_storage(tmp_path,monkeypatch):
    monkeypatch.setenv('APPDATA',str(tmp_path))
    values = cfg.defaults()
    values['box_type_uid'] = 'box'
    values['trays'] = [dict(width_mm=300,height_mm=100,tray_type_uid='perforated'),
                       dict(width_mm=200,height_mm=50,tray_type_uid='ladder')]
    cfg.save(values)
    loaded = cfg.load()
    assert [r['tray_type_uid'] for r in core.layout(loaded)['trays']] == ['perforated','ladder']


@pytest.mark.parametrize('rating,wall,bottom,top',[(90,25,50,190),(150,35,50,100),(180,70,50,100)])
def test_physical_panels_and_mounting_clearances(rating,wall,bottom,top):
    values = cfg.defaults()
    values['rating'] = rating
    section = core.mounting_section(values)
    assert section['wall'] == wall
    assert section['cavity_width'] == section['width']-2*wall
    assert section['cavity_height'] == section['height']-2*wall
    assert section['bottom_clear'] == bottom
    assert section['top_clear'] == top
    assert section['trays'][0]['z']-section['trays'][0]['height']/2 == -section['height']/2+wall+bottom
    assert len(section['rods']) == 2


def test_osk150_atr_section_and_additional_rod_threshold():
    values = cfg.defaults()
    values.update(rating=150, trays=[dict(width_mm=600,height_mm=200)])
    section = core.mounting_section(values)
    assert (section['width'], section['height']) == (800, 420)
    assert section['side_clear'] == 65
    assert section['profile_height'] == 50
    assert section['crossbar_height'] == 30
    assert section['source_sheet'] == 9
    assert 'EI 150' in core.description(values)
    values.update(arrangement='horizontal', gap_mm=100,
                  trays=[dict(width_mm=450,height_mm=100)] * 2)
    assert not core.mounting_section(values)['middle_rod_required']  # Exactly 1200 mm.
    values['trays'] = [dict(width_mm=451,height_mm=100)] * 2
    wide = core.mounting_section(values)
    assert wide['middle_rod_required'] and not wide['middle_rod_missing']
    assert len(wide['rods']) == 3


@pytest.mark.parametrize('rating', [90, 150])
def test_floor_crossbar_is_inside_frame_and_tray_clears_it(rating):
    values = cfg.defaults()
    values.update(rating=rating, support_bottom_mm=49)
    with pytest.raises(ValueError):
        core.mounting_section(values)
    values.update(support_bottom_mm=60, clearance_mm=10)
    section = core.mounting_section(values)
    floor = section['cavity_z'] - section['cavity_height']/2
    assert section['crossbars'][0] == floor + 50
    assert section['tray_bottom'] == floor + 60
    assert section['floor_gap'] == 10
    values.update(support_bottom_mm=0, _legacy_osk_floor=True)
    old = core.layout(values)
    assert old['bottom_clear'] == 90
    assert old['height'] == (410 if rating == 90 else 370)


def test_legacy_box_metadata_keeps_original_centered_offsets():
    values = cfg.defaults()
    values.pop('support_bottom_mm')
    values['trays'] = [dict(width_mm=300,height_mm=100),dict(width_mm=200,height_mm=50)]
    assert [r['z'] for r in core.layout(values)['trays']] == [-75,100]


def test_additional_rod_goes_in_free_gap_instead_of_through_tray():
    values = cfg.defaults()
    values['arrangement'] = 'horizontal'
    values['trays'] = [dict(width_mm=800,height_mm=100)]*2
    section = core.mounting_section(values)
    assert section['middle_rod_required']
    assert not section['middle_rod_missing']
    assert section['rods'][1] == 0


def test_wide_single_tray_needs_designed_extra_suspension():
    values = cfg.defaults()
    values['trays'][0]['width_mm'] = 1500
    section = core.mounting_section(values)
    assert section['middle_rod_missing']
    assert len(section['rods']) == 2


def test_crossbar_cannot_overlap_lower_tray():
    values = cfg.defaults()
    values['trays'] *= 2
    values['gap_mm'] = 10
    with pytest.raises(ValueError):
        core.mounting_section(values)


def test_rod_collision_and_excessive_bottom_offset_are_rejected():
    values = cfg.defaults()
    values['rod_inset_mm'] = 100
    with pytest.raises(ValueError):
        core.mounting_section(values)
    values = cfg.defaults()
    values['support_bottom_mm'] = 300
    with pytest.raises(ValueError):
        core.layout(values)


def test_no_osk240_mounting_details_are_invented():
    values = cfg.defaults()
    values['rating'] = 240
    section = core.mounting_section(values)
    assert section['wall'] is None
    assert not section['mounting_supported']
    assert section['rods'] == section['crossbars'] == []
