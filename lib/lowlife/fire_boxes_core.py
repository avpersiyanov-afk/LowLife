# -*- coding: utf-8 -*-
"""Fire enclosure sizing and cross-section geometry, without Revit.

OSK-90/180/240 values reproduce 2fpro.com/d3dcont/calc-osk.js; OSK-150 uses
the attached A5-OSK150 and explicit project gaps. FIREBOX wall and service
clearances follow the attached A7-ФБ technical solutions.  OSK values are
TOTAL allowances, not panel thicknesses; project clearances are kept separate
from the manufacturer's and ATR dimensions.
"""
try:
    unicode
except NameError:
    unicode = str

import math
from collections import OrderedDict
from lowlife.i18n import tr

# A7-ФБ, sheet 2: the wall thickness is the thickness of one side of the
# FIREBOX panel.  The model envelope therefore adds it twice in each closed
# direction.
FIREBOX_WALLS = {90: 50, 150: 75, 180: 90, 240: 120}
# A7-ФБ, sheet 5: external H1 clearance above the lid for its removal.
# These are reference minimum values; a project may request a larger gap.
FIREBOX_TOP_CLEARANCES = {90: 150, 150: 175, 180: 190, 240: 220}
# A7-ФБ, sheet 5: lower suspension assembly / rod projection below the box.
# The crossbar supports the box directly; this is not an air gap above it.
FIREBOX_BOTTOM_CLEARANCE = 60.0
# A7-ФБ, sheets 3–5: minimum from box face to M12 axis and axis to profile end.
FIREBOX_SIDE_STEP = 35.0
CROSSBAR_HEIGHT = 30.0  # 30×30 mm for both FIREBOX and supported OSK systems.
# OSK-150: A5-OSK150 sheets 2-4,9. Width = 2*(35+65), where
# 65 mm is the starred project side clearance on sheet 9. Height =
# 2*35 + 50 (crossbar within the floor frame, sheet 5, 2-2) + 100 mm headroom.
# Unlike the other ratings, these are NOT online-calculator allowances.
OSK_ALLOWANCES = {90: (260, 290), 150: (200, 220), 180: (280, 290), 240: (310, 270)}
# Attached ATR A2-OSK90 sheets 2-4,10; A5-OSK150 sheets 2-4,9;
# A1-OSK180 sheets 2-3,8. OSK-150 has two layers: 25 + 10 mm.
OSK_PANELS = {90: 25.0, 150: 35.0, 180: 70.0}
OSK_MOUNTING = {
    90: dict(bottom=50.0, minimum_bottom=50.0, profile=50.0, rod_threshold=1200, sheet=10),
    150: dict(bottom=50.0, minimum_bottom=50.0, profile=50.0, rod_threshold=1200, sheet=9),
    180: dict(bottom=50.0, minimum_bottom=30.0, profile=0.0, rod_threshold=1500, sheet=8),
}
WALL_CONFIGURATIONS = ('closed', 'no_top', 'no_left', 'no_right')


def wall_configuration(settings):
    configuration = settings.get('wall_configuration', 'closed')
    if configuration not in WALL_CONFIGURATIONS:
        raise ValueError(tr(u'Неизвестная конфигурация стенок короба.', u'Unknown enclosure wall configuration.'))
    if configuration != 'closed' and (settings['product'] != 'OSK' or int(settings['rating']) not in OSK_PANELS):
        raise ValueError(tr(u'Трёхсторонние конфигурации доступны для ОСК-90, ОСК-150 и ОСК-180.',
                            u'Three-sided configurations are available for OSK-90, OSK-150 and OSK-180.'))
    return configuration


def number(value, minimum=0, positive=False):
    result = float(unicode(value).replace(',', '.'))
    if math.isnan(result) or math.isinf(result) or result < minimum or (positive and result <= 0):
        raise ValueError(tr(u'Укажите положительный конечный размер.', u'Enter a positive finite dimension.') if positive else tr(u'Недопустимый размер.', u'Invalid dimension.'))
    return result


def ratings(product):
    if product not in ('FIREBOX', 'OSK'):
        raise ValueError(tr(u'Неизвестная конструкция короба.', u'Unknown enclosure system.'))
    return sorted(FIREBOX_WALLS if product == 'FIREBOX' else OSK_ALLOWANCES)


def allowances(product, rating):
    if int(rating) not in ratings(product):
        raise ValueError(tr(u'Огнестойкость не поддерживается выбранной конструкцией.', u'Fire resistance is not supported by this enclosure system.'))
    if product == 'FIREBOX':
        wall = FIREBOX_WALLS[int(rating)]
        return (2 * wall, 2 * wall)
    return OSK_ALLOWANCES[int(rating)]


def firebox_top_clearance(rating, requested=None):
    """Return the ATR minimum or a larger project-selected H1 gap."""
    minimum = float(FIREBOX_TOP_CLEARANCES[int(rating)])
    if requested is None or requested == '':
        return minimum
    value = number(requested)
    if value < minimum:
        raise ValueError(tr(u'Для FIREBOX оставьте над крышкой не менее {} мм по АТР.',
                            u'Leave at least {} mm above the lid for FIREBOX per the ATR.').format(minimum))
    return value


def layout(settings):
    configuration = wall_configuration(settings)
    cable_space = (settings['product'] == 'FIREBOX' and
                   (settings.get('firebox_width_mm') is not None or
                    settings.get('firebox_height_mm') is not None))
    # A virtual sizing rectangle reuses the section geometry, without tray
    # types or lane spacing. Legacy metadata still uses its saved envelope.
    rows = ([dict(width_mm=settings.get('firebox_width_mm'),
                  height_mm=settings.get('firebox_height_mm'))] if cable_space
            else settings.get('trays') or [])
    if not rows or len(rows) > 32:
        raise ValueError(tr(u'Укажите от 1 до 32 лотков.', u'Specify 1 to 32 trays.'))
    direction = 'horizontal' if cable_space else settings.get('arrangement', 'vertical')
    if direction not in ('vertical', 'horizontal'):
        raise ValueError(tr(u'Выберите расположение лотков.', u'Select a tray arrangement.'))
    gap = 0.0 if cable_space else number(settings.get('gap_mm', 100))
    clearance = 0.0 if cable_space else number(settings.get('clearance_mm', 0))
    sizes = [(number(r['width_mm'], positive=True), number(r['height_mm'], positive=True)) for r in rows]
    if direction == 'vertical':
        width = max(w for w, h in sizes)
        height = sum(h for w, h in sizes) + gap * (len(sizes) - 1)
    else:
        width = sum(w for w, h in sizes) + gap * (len(sizes) - 1)
        height = max(h for w, h in sizes)
    placements, cursor = [], 0.0
    for index, (w, h) in enumerate(sizes):
        x = cursor + w / 2 - width / 2 if direction == 'horizontal' else 0
        z = cursor + h / 2 - height / 2 if direction == 'vertical' else (h - height) / 2
        placements.append(dict(index=index, x=x, z=z, width=w, height=h,
                               tray_type_uid=('' if cable_space else
                                              rows[index].get('tray_type_uid') or settings.get('tray_type_uid', ''))))
        cursor += (w if direction == 'horizontal' else h) + gap
    inner_w, inner_h = width + 2 * clearance, height + 2 * clearance
    dw, dh = allowances(settings['product'], int(settings['rating']))
    legacy_floor = settings.get('_legacy_osk_floor', False)
    if legacy_floor and int(settings['rating']) == 150:
        dh = 250
    wall = (OSK_PANELS.get(int(settings['rating'])) if settings['product'] == 'OSK'
            else float(FIREBOX_WALLS[int(settings['rating'])]))
    custom_spacing = (settings['product'] == 'OSK' and wall is not None
                      and settings.get('rod_to_tray_mm') is not None)
    if custom_spacing:
        side = number(settings.get('rod_inset_mm', 25), positive=True) + number(settings['rod_to_tray_mm'], positive=True)
        if side < clearance:
            raise ValueError(tr(u'Боковые расстояния меньше дополнительного запаса. Уменьшите запас или увеличьте расстояния на схеме.',
                                u'Side distances are smaller than the extra clearance. Reduce the clearance or increase the diagram distances.'))
        dw = 2*(wall + side - clearance)
    # FIREBOX is a two-part tray.  Its physical envelope includes the panel
    # thickness only.  The 60 mm bottom distance and H1 from A7-ФБ sheet 5
    # are mounting clearances outside the tray and must not enlarge the box.
    # Metadata created before the ATR update has no service-clearance fields;
    # keep those existing enclosures usable when their contents are inserted.
    firebox = (settings['product'] == 'FIREBOX' and
               not settings.get('_legacy_firebox_geometry', False))
    firebox_bottom = FIREBOX_BOTTOM_CLEARANCE if firebox else 0.0
    firebox_top = firebox_top_clearance(int(settings['rating']), settings.get('top_clearance_mm')) if firebox else 0.0
    section = dict(trays=placements, inner_width=inner_w, inner_height=inner_h,
                width=inner_w + dw, height=inner_h + dh,
                allowance_width=dw, allowance_height=dh)
    section['wall'] = wall
    section['custom_side_spacing'] = custom_spacing
    section['cavity_width'] = section['width'] - 2*wall if wall is not None else inner_w
    section['cavity_height'] = section['height'] - 2*wall if wall is not None else inner_h
    if settings['product'] == 'OSK' and wall is not None and 'support_bottom_mm' in settings:
        mounting = OSK_MOUNTING[int(settings['rating'])]
        bottom = number(settings['support_bottom_mm'])
        if legacy_floor:
            bottom = (bottom or (80.0 if mounting['profile'] else mounting['bottom'])) + clearance
        elif bottom == 0:
            bottom = mounting['bottom'] + clearance
        minimum = max(mounting['minimum_bottom'], clearance)
        if bottom < minimum:
            raise ValueError(tr(u'Под лотком нужно место для траверсы и каркаса: не менее {} мм.',
                                u'Allow at least {} mm below the tray for the crossbar and frame.').format(minimum))
        offset_z = -section['height']/2 + wall + bottom + height/2
        for row in placements:
            row['z'] += offset_z
    section['tray_bottom'] = min(r['z'] - r['height']/2 for r in placements)
    section['tray_top'] = max(r['z'] + r['height']/2 for r in placements)
    section['bottom_clear'] = section['tray_bottom'] + section['cavity_height']/2
    section['top_clear'] = section['cavity_height']/2 - section['tray_top']
    custom_top = ((settings['product'] == 'OSK' and wall is not None)
                  and settings.get('top_clearance_mm') is not None)
    section['custom_top_clearance'] = custom_top
    if custom_top:
        top = number(settings['top_clearance_mm'])
        if top < clearance:
            raise ValueError(tr(u'Запас над лотком меньше дополнительного запаса. Уменьшите дополнительный запас или увеличьте верхний зазор.',
                                u'The top gap is smaller than the extra clearance. Reduce the extra clearance or increase the top gap.'))
        # Change only the headroom. Keep the lower mounting clearance and move
        # the tray group with the floor relative to the new enclosure axis.
        delta = top - section['top_clear']
        section['height'] += delta
        section['cavity_height'] += delta
        section['allowance_height'] += delta
        for row in placements:
            row['z'] -= delta/2
        section['tray_bottom'] -= delta/2
        section['tray_top'] -= delta/2
        section['top_clear'] = top
    if firebox:
        # Keep mounting clearances separate from the internal cavity geometry.
        # The diagram uses these fields to draw the space needed for support
        # and lid removal outside the physical FIREBOX envelope.
        section['firebox_bottom_clearance'] = firebox_bottom
        section['firebox_top_clearance'] = firebox_top
    section['side_clear'] = (section['cavity_width'] - width)/2
    section['rod_to_tray'] = (0.0 if settings['product'] == 'FIREBOX' else
                              section['side_clear'] - number(settings.get('rod_inset_mm', 25), positive=True))
    if section['top_clear'] < -0.001:
        raise ValueError(tr(u'Лотки выходят за крышку короба: уменьшите нижний отступ.',
                            u'Trays exceed the enclosure lid: reduce the bottom clearance.'))
    # Keep the clear interior and tray offsets inside it unchanged. Only remove
    # one panel from the external envelope, whose centre remains the route axis.
    dx = -wall/2 if configuration == 'no_left' else wall/2 if configuration == 'no_right' else 0.0
    dz = wall/2 if configuration == 'no_top' else 0.0
    if configuration in ('no_left', 'no_right'):
        section['width'] -= wall
        section['allowance_width'] -= wall
    if configuration == 'no_top':
        section['height'] -= wall
        section['allowance_height'] -= wall
    section['cavity_x'], section['cavity_z'] = dx, dz
    section['wall_configuration'] = configuration
    section['wall_width'] = section['width'] - section['cavity_width']
    section['wall_height'] = section['height'] - section['cavity_height']
    for row in placements:
        row['x'] += dx
        row['z'] += dz
    section['tray_bottom'] += dz
    section['tray_top'] += dz
    return section


def mounting_section(settings, section=None):
    """Physical section used by BOTH preview and routing (millimetres).

    Rod inset and ceiling gap are project choices; starred ATR dimensions are
    not mandatory constants. No construction details are inferred for OSK240.
    """
    section = section or layout(settings)
    firebox = settings['product'] == 'FIREBOX' and 'firebox_top_clearance' in section
    supported = firebox or (settings['product'] == 'OSK' and int(settings['rating']) in OSK_PANELS)
    result = dict(section, rods=[], crossbars=[], middle_rod_required=False,
                  middle_rod_missing=False, mounting_supported=supported,
                  ceiling_gap=0.0)
    if not supported:
        return result
    result['crossbar_height'] = CROSSBAR_HEIGHT
    if firebox:
        # The top of the external profile bears directly against the box.
        axis = section['width']/2 + FIREBOX_SIDE_STEP
        result.update(rods=[-axis, axis], crossbars=[-section['height']/2],
                      crossbar_length=2*(axis + FIREBOX_SIDE_STEP),
                      ceiling_gap=section['firebox_top_clearance'])
        return result
    if section['wall_configuration'] != 'no_top':
        result['ceiling_gap'] = number(settings.get('ceiling_gap_mm', 200))
    if settings['arrangement'] == 'vertical' and len(section['trays']) > 1 and number(settings.get('gap_mm', 100)) < CROSSBAR_HEIGHT:
        raise ValueError(tr(u'Между ярусами нужно не менее 30 мм для траверсы.',
                            u'Allow at least 30 mm between tiers for a crossbar.'))
    inset = number(settings.get('rod_inset_mm', 25), positive=True)
    half_cavity = section['cavity_width']/2
    left, right = section['cavity_x'] - half_cavity + inset, section['cavity_x'] + half_cavity - inset
    radius = 5.0  # M8/M10 envelope: use the larger diameter for clearance checks.
    if inset < radius:
        raise ValueError(tr(u'Ось шпильки слишком близко к стенке: шпилька выходит за внутреннее пространство.',
                            u'The rod axis is too close to the wall: the rod extends outside the clear interior.'))
    if left >= right:
        raise ValueError(tr(u'Шпильки не помещаются в сечении.', u'The rods do not fit the cross-section.'))
    def clear(x):
        return all(x+radius <= r['x']-r['width']/2 or x-radius >= r['x']+r['width']/2
                   for r in section['trays'])
    if not clear(left) or not clear(right):
        raise ValueError(tr(u'Шпилька пересекает лоток: измените отступ шпильки или компоновку.',
                            u'A rod intersects a tray: change the rod inset or layout.'))
    rods = [left, right]
    mounting = OSK_MOUNTING[int(settings['rating'])]
    threshold = mounting['rod_threshold']
    if section['width'] > threshold:
        result['middle_rod_required'] = True
        candidates = [section['cavity_x']]
        ordered = sorted(section['trays'], key=lambda row: row['x'])
        candidates += [(a['x']+a['width']/2+b['x']-b['width']/2)/2 for a,b in zip(ordered,ordered[1:])]
        candidates = [x for x in candidates if left+radius*2 < x < right-radius*2 and clear(x)]
        if candidates:
            rods.append(min(candidates, key=lambda x: abs(x-section['cavity_x'])))
        else:
            result['middle_rod_missing'] = True
    result['rods'] = sorted(rods)
    result['crossbars'] = sorted(set(r['z']-r['height']/2 for r in section['trays']))
    result['profile_height'] = mounting['profile']
    result['crossbar_length'] = right - left + 20
    # A2/A5 sheet 4, detail A and sheet 5, section 2-2. The lowest
    # crossbar is flush with the frame. Upper tiers have separate supports.
    floor = section['cavity_z'] - section['cavity_height']/2
    if mounting['profile'] and not settings.get('_legacy_osk_floor'):
        result['crossbars'][0] = floor + mounting['profile']
    result['floor_gap'] = (section['bottom_clear'] - mounting['profile']
                           if mounting['profile'] else section['bottom_clear'] - result['crossbar_height'])
    result['source_sheet'] = mounting['sheet']
    result['rod_inset'] = inset
    return result


def fits(actual_width, actual_height, settings, tolerance=0.5):
    section = layout(settings)
    return actual_width + tolerance >= section['width'] and actual_height + tolerance >= section['height']


def description(settings):
    """Model data, deliberately independent of interface language."""
    section = layout(settings)
    if settings['product'] == 'FIREBOX':
        return u'FIREBOX; EI {}; пространство для кабельных линий: {:g}×{:g} мм'.format(
            settings['rating'], float(section['cavity_width']), float(section['cavity_height']))
    groups = OrderedDict()
    for row in section['trays']:
        key = u'{:g}\u00d7{:g}'.format(float(row['width']), float(row['height']))
        groups[key] = groups.get(key, 0) + 1
    sizes = u'; '.join(u'{} \u0448\u0442. {} \u043c\u043c'.format(n, size) for size, n in groups.items())
    product_name = u'\u041e\u0421\u041a' if settings['product'] == 'OSK' else 'FIREBOX'
    result = u'{}; EI {}; \u043b\u043e\u0442\u043a\u0438: {}'.format(product_name, settings['rating'], sizes)
    configuration = wall_configuration(settings)
    if configuration != 'closed':
        result += u'; ' + {'no_top': u'без верхней стенки (к перекрытию)',
                          'no_left': u'без левой стенки (к стене)',
                          'no_right': u'без правой стенки (к стене)'}[configuration]
    return result


def merge_note(existing, note):
    """Replace our own line; preserve the user's other notes."""
    lines = [line for line in (existing or u'').splitlines() if not line.startswith('[LowLife OKK] ')]
    return u'\n'.join(lines + [u'[LowLife OKK] ' + note])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mul(a, n):
    return tuple(x * n for x in a)


def unit(a):
    length = math.sqrt(dot(a, a))
    if length < 1e-9:
        raise ValueError(tr(u'Нулевая длина оси.', u'Zero length axis.'))
    return mul(a, 1 / length)


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def frame(start, end):
    direction = unit(sub(end, start))
    right = cross(direction, (0, 0, 1))
    if dot(right, right) < 1e-8:
        right = (1, 0, 0)
    right = unit(right)
    up = unit(cross(right, direction))
    return right, up


def section_roll_angle(tangent, actual_up, target_up):
    """Align rectangular section axes, which are equivalent modulo 180 degrees.

    Revit connector axes may point opposite to the section's up direction.
    Their sign alone must never turn an upright tray upside down.
    """
    actual_up, target_up = unit(actual_up), unit(target_up)
    if dot(actual_up, target_up) < 0:
        actual_up = mul(actual_up, -1)
    return math.atan2(dot(unit(tangent), cross(actual_up, target_up)),
                      dot(actual_up, target_up))


def line_intersection(a, da, b, db, tolerance=1.0):
    """Intersection of 3D infinite lines, refusing skew/parallel lines."""
    da, db = unit(da), unit(db)
    c = dot(da, db)
    denominator = 1 - c*c
    if abs(denominator) < 1e-8:
        if math.sqrt(dot(cross(sub(b, a), da), cross(sub(b, a), da))) > tolerance:
            raise ValueError(tr(u'Параллельные смещённые трассы не сходятся.', u'Parallel offset routes do not meet.'))
        return mul(add(a, b), 0.5)
    delta = sub(b, a)
    t = (dot(delta, da) - c * dot(delta, db)) / denominator
    s = (c * dot(delta, da) - dot(delta, db)) / denominator
    p, q = add(a, mul(da, t)), add(b, mul(db, s))
    if math.sqrt(dot(sub(p, q), sub(p, q))) > tolerance:
        raise ValueError(tr(u'Смещённые трассы не сходятся в пространстве.', u'Offset routes do not meet in 3D.'))
    return mul(add(p, q), 0.5)


def section_fits_axes(row, right, up, box_right, box_up, inner_width, inner_height, tolerance=0.5, cavity_center=(0, 0)):
    """Containment of an offset tray rectangle in a possibly rolled enclosure."""
    offset = add(mul(right, row['x']-cavity_center[0]), mul(up, row['z']-cavity_center[1]))
    for axis, limit in ((box_right, inner_width), (box_up, inner_height)):
        occupied = (abs(dot(offset, axis)) + abs(dot(right, axis)) * row['width']/2
                    + abs(dot(up, axis)) * row['height']/2)
        if occupied > limit/2 + tolerance:
            return False
    return True
