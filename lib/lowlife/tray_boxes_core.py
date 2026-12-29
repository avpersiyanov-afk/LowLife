# -*- coding: utf-8 -*-
u"""
Чистая геометрия кнопки «Создать боксы на пересечениях» (Tools.panel/TrayOpeningBoxes),
без Revit API — покрыта tests/test_tray_boxes_core.py. Revit-часть —
tray_boxes.py, настройки — tray_boxes_settings.py.

Векторы — кортежи (x, y, z), длины — в одних единицах (кнопка передаёт
футы). Бокс всегда стоит «ровно» (его ось Z вертикальна) и поворачивается
только вокруг вертикали:

  * лоток проходит сквозь стену — X бокса идёт вдоль стены, Y — поперёк
    (по толщине стены), Z — вверх. Ширина (X) — след лотка на стене плюс
    запас, высота (Z) — высота лотка плюс запас, глубина (Y) — толщина
    стены плюс запас по глубине;
  * лоток (вертикальный) проходит сквозь перекрытие — X бокса идёт вдоль
    ширины лотка, Y — вдоль его высоты, Z — вверх. Ширина — ширина лотка
    плюс запас, глубина — высота лотка плюс запас, высота — толщина
    перекрытия плюс запас по глубине.
"""

import math
import re
from lowlife.i18n import source_text, tr

WALL = u"wall"
FLOOR = u"floor"

# Additional MEP solids shared by tray bypass validation and proposed box locations.
MEP_LAYERS_AND_FABRICATION = (
    "OST_DuctInsulations", "OST_DuctLinings", "OST_PipeInsulations",
    "OST_FabricationDuctwork", "OST_FabricationPipework", "OST_FabricationContainment",
)

# Причины, по которым бокс не ставится (для отчёта).
SKIP_SLOPED = u"лоток идёт наклонно"
SKIP_ANGLE = u"лоток проходит слишком наискось"


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _len(a):
    return math.sqrt(_dot(a, a))


def unit(a):
    n = _len(a)
    if n < 1e-12:
        return None
    return (a[0] / n, a[1] / n, a[2] / n)


def horizontal(a):
    u"""Горизонтальная составляющая, единичная (None — вектор вертикален)."""
    return unit((a[0], a[1], 0.0))


def merge_intervals(intervals, tol=1e-6):
    u"""[(a, b), ...] → объединённые отрезки по возрастанию; смыкающиеся
    (зазор не больше tol) — один отрезок. Куски одной стены/перекрытия
    (слои, части тела) сливаются в одно пересечение."""
    spans = sorted((min(a, b), max(a, b)) for a, b in intervals)
    result = []
    for a, b in spans:
        if result and a <= result[-1][1] + tol:
            if b > result[-1][1]:
                result[-1] = (result[-1][0], b)
        else:
            result.append((a, b))
    return result


class Box(object):
    u"""Где и какого размера бокс.

    center — середина бокса; x_dir — горизонтальное направление оси X
    бокса; width/depth/height — вдоль X/Y/Z бокса; thickness — толщина
    пересечённого элемента (по нормали)."""

    def __init__(self, kind, center, x_dir, width, depth, height, thickness):
        self.kind = kind
        self.center = center
        self.x_dir = x_dir
        self.width = width
        self.depth = depth
        self.height = height
        self.thickness = thickness

    def angle(self):
        u"""Поворот оси X бокса от оси X модели вокруг вертикали, радианы."""
        return math.atan2(self.x_dir[1], self.x_dir[0])

    def origin(self, at_bottom):
        u"""Точка вставки: середина бокса или середина его низа."""
        if not at_bottom:
            return self.center
        x, y, z = self.center
        return (x, y, z - self.height / 2.0)


def _oblique_spans(direction, section_x, normal, axes, length, width, height, round_section):
    """Bounds of the swept section between two parallel host faces.

    Project the section along the route onto a face; the far face adds the
    full route drift through the host. This is not a world-axis section bbox.
    """
    d=unit(direction)
    u=unit(section_x)
    if d is None or u is None or abs(_dot(d,u))>1e-5:
        raise ValueError(tr(u'Некорректная ориентация сечения коммуникации.',
                            u'Invalid MEP section orientation.'))
    v=(d[1]*u[2]-d[2]*u[1],d[2]*u[0]-d[0]*u[2],d[0]*u[1]-d[1]*u[0])
    cosine=_dot(d,normal)
    if abs(cosine)<1e-6:
        return None
    projected=[]
    for axis in (u,v):
        shift=_dot(axis,normal)/cosine
        projected.append(tuple(axis[i]-d[i]*shift for i in range(3)))
    result=[]
    for axis in axes:
        a=width*_dot(projected[0],axis)
        b=height*_dot(projected[1],axis)
        section=math.sqrt(a*a+b*b) if round_section else abs(a)+abs(b)
        result.append(section+length*abs(_dot(d,axis)))
    return result


def wall_box(center, tray_dir, wall_dir, crossing_len, tray_width, tray_height,
             extra, depth_extra, max_slope_deg, max_angle_deg, section_x=None, round_section=False):
    u"""Бокс в стене. tray_dir — ось лотка, wall_dir — направление стены в
    этой точке, crossing_len — длина оси лотка внутри стены.
    section_x задаёт пространственную ориентацию сечения для наклонного прохода.
    Без section_x сохраняется прежнее ограничение наклона отдельной кнопки лотков.

    Возвращает (Box, None) или (None, причина пропуска)."""
    d = unit(tray_dir)
    if d is None or (section_x is None and abs(d[2]) > math.sin(math.radians(max_slope_deg))):
        return None, SKIP_SLOPED
    d_h = horizontal(d)
    w = horizontal(wall_dir)
    if d_h is None or w is None:
        return None, SKIP_SLOPED
    normal = (-w[1], w[0], 0.0)
    cos_a = abs(_dot(d_h, normal))
    if cos_a < math.cos(math.radians(max_angle_deg)) or cos_a < 1e-6:
        return None, SKIP_ANGLE
    if section_x is not None:
        spans=_oblique_spans(d,section_x,normal,(w,(0.0,0.0,1.0)),crossing_len,
                             tray_width,tray_height,round_section)
        if spans is None:
            return None,SKIP_ANGLE
        thickness=crossing_len*abs(_dot(d,normal))
        return Box(WALL,center,w,spans[0]+2.0*extra,thickness+depth_extra,
                   spans[1]+2.0*extra,thickness),None
    tan_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a)) / cos_a
    thickness = crossing_len * cos_a
    width = tray_width / cos_a + thickness * tan_a + 2.0 * extra
    return Box(WALL, center, w, width, thickness + depth_extra,
               tray_height + 2.0 * extra, thickness), None


def floor_box(center, tray_dir, width_dir, crossing_len, tray_width, tray_height,
              extra, depth_extra, max_slope_deg, allow_sloped=False, round_section=False,
              align_pipe=False):
    u"""Бокс в перекрытии. tray_dir — ось лотка; allow_sloped разрешает наклон.
    width_dir — пространственное направление ширины сечения, crossing_len —
    длина оси лотка внутри перекрытия. По умолчанию сохраняется старый допуск.

    Возвращает (Box, None) или (None, причина пропуска)."""
    d = unit(tray_dir)
    if d is None or (not allow_sloped and abs(d[2]) < math.cos(math.radians(max_slope_deg))):
        return None, SKIP_SLOPED
    x_dir = horizontal(width_dir) or (1.0, 0.0, 0.0)
    if allow_sloped:
        # A circular pipe's connector can roll independently of the slab.
        # Project onto common axes before computing the swept dimensions.
        if align_pipe and round_section:
            x_dir = (1.0, 0.0, 0.0)
        y_dir=(-x_dir[1],x_dir[0],0.0)
        spans=_oblique_spans(d,width_dir,(0.0,0.0,1.0),(x_dir,y_dir),crossing_len,
                             tray_width,tray_height,round_section)
        if spans is None:
            return None,SKIP_SLOPED
        thickness=crossing_len*abs(d[2])
        return Box(FLOOR,center,x_dir,spans[0]+2.0*extra,spans[1]+2.0*extra,
                   thickness+depth_extra,thickness),None
    thickness = crossing_len * abs(d[2])
    return Box(FLOOR, center, x_dir, tray_width + 2.0 * extra, tray_height + 2.0 * extra,
               thickness + depth_extra, thickness), None


def passage_box(kind, points, x_dir, extra, depth_extra):
    """Enclose the clipped route in an upright frame, including off-axis extrema."""
    x = horizontal(x_dir) or (1.0, 0.0, 0.0)
    axes = (x, (-x[1], x[0], 0.0), (0.0, 0.0, 1.0))
    center = [0.0, 0.0, 0.0]
    spans = []
    for axis in axes:
        coords = [_dot(point, axis) for point in points]
        if not coords or max(coords) - min(coords) < 1e-9:
            raise ValueError(tr(u'Не удалось определить объём прохода.',
                                u'Could not determine the passage volume.'))
        mid = (max(coords) + min(coords)) / 2.0
        center = [c + mid * a for c, a in zip(center, axis)]
        spans.append(max(coords) - min(coords))
    normal = 1 if kind == WALL else 2
    thickness = spans[normal]
    spans[normal] += depth_extra
    return enlarge_opening(Box(kind, tuple(center), x, spans[0], spans[1], spans[2],
                               thickness), 2.0 * extra)


def coordination_key(uid, data):
    """Only original manual coordination instances may be moved on a rerun."""
    if data and data.get('role') == 'coordination' and data.get('owner_uid') == uid:
        return data['source_uid'], data['host_uid'], data['host_link_uid']
    return None


def opening_sides(box):
    u"""Две стороны отверстия; толщина конструкции не участвует."""
    return (box.width, box.height if box.kind == WALL else box.depth)


def recommended_increase_mm(side_mm):
    u"""Добавка к обеим сторонам отверстия, выбранная по большей стороне."""
    # Допуск только против погрешности перевода футов в миллиметры.
    if side_mm > 1200.0 + 1e-7:
        return 200.0
    if side_mm > 600.0 + 1e-7:
        return 150.0
    if side_mm > 300.0 + 1e-7:
        return 100.0
    return 50.0


def enlarge_opening(box, increase):
    u"""Копия с увеличенными обеими сторонами отверстия.
    Единицы increase — те же, что у Box. Центр и толщина сохраняются.
    """
    if increase < 0:
        raise ValueError("increase must be non-negative")
    width, depth, height = box.width, box.depth, box.height
    width += increase
    if box.kind == WALL:
        height += increase
    else:
        depth += increase
    return Box(box.kind, box.center, box.x_dir, width, depth, height, box.thickness)


def _opening_limits(box, openings, distance, head_gap=0):
    """Allowable offsets along wall X and up Z, measured from the untouched center."""
    if box.kind != WALL:
        return
    x, z = _dot(box.center, box.x_dir), box.center[2]
    w, h = box.width / 2.0, box.height / 2.0
    for left, right, bottom, top, eid in openings:
        gap = max(left - (x+w), x-w - right, 0.0)
        if gap <= distance + 1e-8 and bottom < z+h:
            rank = (gap, abs(z-h-top), abs(x-(left+right)/2.0), eid)
            yield rank, left+w-x, right-w-x, top+head_gap+h-z


def opening_alignment_warning(box, openings, distance, head_gap=0):
    """Check the final box in wall X and world Z without changing placement."""
    nearest, short = None, None
    for rank, lo, hi, up in _opening_limits(box, openings, distance, head_gap):
        if lo <= 1e-8 and hi >= -1e-8:
            if up <= 1e-8:
                return None
            if up <= head_gap+1e-8 and (short is None or rank < short):
                short = rank
        if nearest is None or rank < nearest:
            nearest = rank
    if nearest is not None:
        if short is not None:
            return tr(u'Над проёмом (ID {}) зазор менее 200 мм.',
                      u'Clearance above opening (ID {}) below 200 mm.').format(short[-1])
        return tr(u'Не в створе проёма (ID {}).',
                  u'Not aligned above the opening (ID {}).').format(nearest[-1])
    return None


def passage_axes(box):
    x = box.x_dir
    return x, (0,0,1) if box.kind == WALL else (-x[1],x[0],0)


def end_clearance(wall, slab, corner):
    """Slide 15 table in mm. Never extrapolate to unlisted thicknesses."""
    if wall not in (200, 250, 300, 350):
        return None
    if corner:
        return 2*wall
    if slab in (200, 220, 250, 300):
        return wall + slab/2.0
    return None


class KRRules(object):
    """Local X/Z or X/Y constraints in mm, relative to the original center."""
    def __init__(self, box):
        self.wall = box.kind == WALL
        self.minimum_gap = 200 if self.wall else 100
        self.w, self.h = [side/2.0 for side in opening_sides(box)]
        self.ends = None
        self.ribs, self.peers = [], []
        self.exclusions = []
        self.review = []
        self.manual = False
        self.soffits = []
        self.slab_thickness = 0

    def search_radius(self):
        # Search beyond a 6h support zone, with room for the full opening.
        return max(1000, 6*self.slab_thickness+2*(self.w+self.h))

    def peer_gap(self, rect, a=0, b=0):
        x,y,r,t = rect
        return math.hypot(max(0,x-a-self.w,a-r-self.w),max(0,y-b-self.h,b-t-self.h))

    def violations(self, a, b):
        eps = 1e-6
        left, right = a-self.w, a+self.w
        bottom, top = b-self.h, b+self.h
        issues = []
        if self.ends and (left < self.ends[0]+400-eps or right > self.ends[1]-400+eps):
            issues.append(tr(u'До торца стены менее 400 мм', u'Wall end clearance below 400 mm'))
        if any(max(lo-right,left-hi) < 500-eps for lo,hi in self.ribs):
            issues.append(tr(u'До поперечной опоры менее 500 мм', u'Transverse support clearance below 500 mm'))
        for z,over in self.soffits:
            if (z < top-eps or eps < z-top < 200-eps) and over(left,right):
                issues.append(tr(u'Под плитой нужен зазор 0 или от 200 мм', u'Allow 0 or at least 200 mm below slab'))
                break
        for rect in self.peers:
            if self.peer_gap(rect,a,b) < self.minimum_gap-eps:
                issues.append(tr(u'Между отверстиями менее 200 мм',u'Wall opening gap below 200 mm')
                              if self.wall else tr(u'Между отверстиями менее 100 мм',u'Slab opening gap below 100 mm'))
                break
        for x,y,r,t,reason in self.exclusions:
            if min(right,r)-max(left,x)>eps and min(top,t)-max(bottom,y)>eps and reason not in issues:
                issues.append(reason)
        return issues

    def seeds(self, xs, ys):
        if self.ends:
            lo,hi = self.ends
            xs.update([math.ceil(lo+400+self.w),math.floor(hi-400-self.w)])
        for lo,hi in self.ribs:
            xs.update([math.floor(lo-500-self.w),math.ceil(hi+500+self.w)])
        for z,over in self.soffits:
            ys.update([round(z-self.h),math.floor(z-self.h-200+1e-7)])
        for x,y,r,t in self.peers:
            for d in ([200] if self.wall else [100,200]):
                xs.update([math.floor(x-self.w-d),math.ceil(r+self.w+d)])
                ys.update([math.floor(y-self.h-d),math.ceil(t+self.h+d)])
        for x,y,r,t,_ in self.exclusions:
            xs.update([math.floor(x-self.w),math.ceil(r+self.w)])
            ys.update([math.floor(y-self.h),math.ceil(t+self.h)])

    def midpoints(self):
        if not self.ends:
            return []
        left, right = self.ends
        result = []
        for lo,hi in sorted(self.ribs)+[(right,right)]:
            if lo > left:
                result.append(round((left+lo)/2.0))
            left = max(left,hi)
        return result


def suggest_move(box, openings, obstacles, accept, radius=1000, rules=None, reserved=()):
    """Propose a whole-mm move in the passage plane. Only accept verified targets.

    Obstacles are relative projected bounds. They seed candidates but do not
    replace checking each proposed position against actual model solids.
    """
    from lowlife.detector_access_core import ring_offsets
    limits = list(_opening_limits(box, openings, 1000, 200 if rules else 0))
    u, v = passage_axes(box)
    w, h = [n/2.0 for n in opening_sides(box)]
    xs, ys = set([0]), set([0])
    for left, bottom, right, top in list(obstacles)+list(reserved):
        xs.update([math.floor(left-w+1e-7), math.ceil(right+w-1e-7)])
        ys.update([math.floor(bottom-h+1e-7), math.ceil(top+h-1e-7)])
    preferred = set()
    if rules:
        if not rules.wall:
            radius = rules.search_radius()
        rules.seeds(xs,ys)
        if limits:
            for _,lo,hi,up in limits:
                preferred.update([math.ceil(lo-1e-7),math.floor(hi+1e-7)])
        elif not openings:
            preferred.update(rules.midpoints())
        xs.update(preferred)
    candidates = set()
    def add(a, b):
        if a or b:
            candidates.add((bool(preferred and a not in preferred), a*a+b*b, abs(b), a, b))
    def consider(a, b):
        if not limits:
            add(a,b)
        for _, lo, hi, up in limits:
            lo,hi = math.ceil(lo-1e-7),math.floor(hi+1e-7)
            if lo <= hi:
                add(max(lo,min(hi,a)),max(math.ceil(up-1e-7),b))
    bounded = (rules and not rules.wall) or (not rules and obstacles)
    if bounded:
        xs = [a for a in xs if abs(a) <= radius]
        ys = [b for b in ys if abs(b) <= radius]
    for a in xs:
        for b in ys:
            consider(a,b)
    # A skew wall, a notch or a second obstruction can defeat the projected bounds.
    for a,b in ring_offsets(max(100,radius/10.0), radius):
        consider(round(a),round(b))
    for d in range(100,int(radius)+1,100):
        for a,b in ((d,0),(-d,0),(0,d),(0,-d)):
            consider(a,b)
    for secondary, length2, _, a, b in sorted(candidates):
        if bounded and length2 > radius*radius:
            continue
        if rules and rules.violations(a,b):
            continue
        delta = tuple(a*i+b*j for i,j in zip(u,v))
        if accept(delta):
            return delta
    return None


def sized_type_name(base, width_mm, depth_mm, height_mm):
    u"""Имя типоразмера под размеры бокса — когда размеры в семействе —
    параметры типа: «<исходный тип> 350x250x150» (ширина×глубина×высота)."""
    return u"{} {:.0f}x{:.0f}x{:.0f}".format(
        base, float(width_mm), float(depth_mm), float(height_mm))


def creation_comment(user, when):
    u"""Текст для «Комментариев» нового бокса: кто и когда его создал.
    when — datetime."""
    return u"{} {}".format(user or u"", when.strftime("%d.%m.%Y %H:%M")).strip()


def name_has(name, words):
    u"""Есть ли в имени хотя бы одно из слов (без учёта регистра). Пустой
    список — подходит любое имя."""
    words = [w.strip().lower() for w in words if w and w.strip()]
    if not words:
        return True
    name = (name or u"").lower()
    return any(w in name for w in words)


def split_words(text):
    return [w.strip() for w in (text or u"").split(u",") if w.strip()]

def is_architecture_or_structure_model(title, structural_only=False):
    """Match complete discipline tokens, shared by plan visibility and bypass routing."""
    tokens = set(re.findall(u"[A-Z\u0410-\u042f\u04010-9]+", (title or u"").upper()))
    if structural_only:
        return bool(tokens.intersection((source_text(u"КР"), u"KR")))
    return bool(tokens.intersection((u"\u0410\u0420", u"\u041a\u0420", u"AR", u"KR")))


def position_prefix(discipline, level_name, template, kind):
    """Project floor token, preserving prefixes such as П1 and roof designations."""
    from lowlife.level_views_core import level_tokens, TOKEN_FLOOR
    from lowlife.opening_tasks_manifest import canonical_discipline
    parsed = template.parse(level_name)
    floor = level_tokens(level_name, 0, parsed)[TOKEN_FLOOR] or level_name
    floor = re.sub(source_text(u'^(?:этаж|floor)\\s*'), u'', floor.strip(), flags=re.I)
    floor = re.sub(source_text(u'\\s+(?:этаж|floor)$'), u'', floor, flags=re.I).strip()
    if floor.isdigit():
        floor = u'{}'.format(int(floor))
    discipline = canonical_discipline(discipline)
    if not discipline or not floor:
        raise ValueError(tr(u'Для позиции нужны дисциплина и этаж.', u'Position requires a discipline and floor.'))
    return u'{}-{}.{}.'.format(discipline, floor, source_text(u'С' if kind == WALL else u'П'))


def position_parameter(names, suffix=u'позиция текст'):
    """Resolve a unique project-prefixed field without hardcoding the project prefix."""
    from lowlife.fop_catalog import _tokens
    words = source_text(suffix).split()
    matches = [name for name in names if _tokens(name)[-len(words):] == words]
    return matches[0] if len(matches) == 1 else None


class Positions(object):
    """Keep issued numbers stable. Reserve only after the individual box commits."""
    def __init__(self):
        self.by_owner = {}
        self.maxima = {}
        self.owners = {}

    def reserve(self, uid, value):
        prefix, sep, number = (value or u'').strip().rpartition(u'.')
        if not sep or not number.isdigit() or int(number) < 1:
            return
        prefix += sep
        self.maxima[prefix] = max(int(number), self.maxima.get(prefix, 0))
        self.owners.setdefault(value, uid)
        self.by_owner[uid] = value

    def next(self, uid, prefix):
        old = self.by_owner.get(uid)
        if old and old.rpartition(u'.')[0]+u'.' == prefix and self.owners.get(old) == uid:
            return old
        return prefix + u'{}'.format(self.maxima.get(prefix, 0) + 1)


def accept_plan_tag(text, position, selected):
    """Explicit types may add fields, but the complete plan mark must match."""
    value = (text or u'').strip()
    if selected:
        return bool(position and re.search(u'(?<![\\w.-])'+re.escape(position)+u'(?![\\w.-])',value,re.U))
    return value == position


def plan_members(managed, touched):
    """Refresh all known positions on affected levels, including the vacated level."""
    groups = {uid: [] for uid in touched}
    seen = set()
    for inst, data in managed:
        if inst.UniqueId in seen:
            continue
        seen.add(inst.UniqueId)
        uid = (data.get('level') or {}).get('box_level_uid')
        if uid in groups and data.get('coord_position'):
            groups[uid].append((inst, data))
    return groups


COORD_MASK = source_text(u'LowLife - Координация - {Режим} - {Уровень}')
TASK_MASK = source_text(u'LowLife - Задания - {Режим} - {Уровень}')


def slab_join_envelope(g):
    """Probe 0.5 mm past each slab face without widening the opening in plan."""
    if g.get('kind') != FLOOR or g.get('host_category') == 'roof':
        return g
    w, d, h = g['size_mm']
    return dict(g, size_mm=[w, d, h + 1.0])


def wall_join_envelope(g, limits):
    """Cover both wall faces even for short MEP segments. Probe 0.5 mm past a joined face."""
    x = g['x_dir']
    normal = (-x[1], x[0], 0)
    offset = _dot(g['center_mm'], normal)
    low, high = limits
    w, d, h = g['size_mm']
    if offset + d/2.0 <= low or offset - d/2.0 >= high:
        return None
    shift = (low+high)/2.0-offset
    return dict(g, center_mm=[v+shift*n for v,n in zip(g['center_mm'], normal)],
                size_mm=[w, high-low+1.0, h])


def coordination_sets(grouped, existing):
    """Reuse the legacy mixed view once. Refresh vacated views without creating empty ones."""
    legacy = existing.get(None)
    for kind in (WALL, FLOOR):
        rows = grouped.get(kind, [])
        found = existing.get(kind)
        if not found and legacy and (rows or not grouped):
            found, legacy = legacy, None
        if rows or found:
            yield kind, rows, found


def box_plan_name(settings, mode, tokens, task, kind=None):
    from lowlife import level_views_core as masks
    from lowlife.opening_tasks_names import safe_name
    key, default = ('box_task_mask', TASK_MASK) if task else ('box_coord_mask', COORD_MASK)
    mask = (settings.get(key) or '').strip() or default
    values = dict(tokens)
    values[source_text(u'Режим')] = mode
    values[source_text(u'Получатель')] = settings.get('opening_recipient', '')
    values[source_text(u'Дисциплина')] = settings.get('coord_discipline') or settings.get('opening_discipline', '')
    if kind:
        token = source_text(u'Конструкция')
        values[token] = source_text(u'Стены') if kind == WALL else source_text(u'Перекрытия')
        if not any(match.group(1).strip() == token for match in masks._TOKEN_RE.finditer(mask)):
            mask += u' - {' + token + u'}'
    if masks.validate_mask(mask, sorted(values)):
        raise ValueError(tr(u'Проверьте маску имени вида «{}».', u'Check view name mask “{}”.').format(mask))
    name = masks.apply_mask(mask, values)
    if not name.strip():
        raise ValueError(tr(u'Маска дала пустое имя вида.',u'The mask produced an empty view name.'))
    return safe_name(name)


def can_relocate(action, data, selected, hits):
    """Opening alignment and roofs are advisory, even with a second clash."""
    return (action == 'move' and selected and data.get('kind') in (WALL, FLOOR)
            and data.get('host_category') != 'roof' and not data.get('opening_warning')
            and not data.get('opening_check_error') and any(c in (WALL,FLOOR) for c in hits))
