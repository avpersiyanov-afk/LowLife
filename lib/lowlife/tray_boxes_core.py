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

def is_architecture_or_structure_model(title):
    """Match complete discipline tokens, shared by plan visibility and bypass routing."""
    tokens = set(re.findall(u"[A-Z\u0410-\u042f\u04010-9]+", (title or u"").upper()))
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


def position_parameter(names):
    """Resolve a unique project-prefixed field without hardcoding the project prefix."""
    from lowlife.fop_catalog import _tokens
    matches = [name for name in names if _tokens(name)[-2:] == source_text(u'позиция текст').split()]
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
