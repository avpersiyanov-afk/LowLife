# -*- coding: utf-8 -*-
"""Иконки кнопок, нарисованные заново (CPython 3 + Pillow).

    python docs/brand/draw_icons.py            # записать icon.png и перекрасить
    python docs/brand/draw_icons.py --preview out.png

Рисует в прежней палитре (светлый фон, синие линии, оранжевый акцент) —
это исходник для restyle_icons.py: после записи icon.png скрипт удаляет
старый icon.dark.png и запускает restyle_icons, который делает светлую и
тёмную версии в фирменной палитре.

Сюда попадают иконки, у которых старый рисунок не соответствовал кнопке
(корзина у «Подсветить без цепи», значок адресов у цепей шлейфов и т.п.).
Координаты — в сетке 96×96, рисуется с 4-кратным запасом и уменьшается.
"""
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TAB = os.path.join(ROOT, "LowLife.tab")

BG = (235, 241, 245)
BLUE = (48, 112, 186)
ORANGE = (240, 140, 40)
PALE_ORANGE = (250, 205, 160)
WHITE = (248, 250, 253)
ROUTE_INK = (26, 26, 26)
K = 4
LW = 5


class Canvas(object):
    def __init__(self):
        self.im = Image.new("RGBA", (96 * K, 96 * K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)
        self.d.rounded_rectangle([2 * K, 2 * K, 94 * K - 1, 94 * K - 1], radius=16 * K, fill=BG)

    @staticmethod
    def _s(pts):
        return [(x * K, y * K) for x, y in pts]

    def line(self, pts, color=BLUE, w=LW):
        pts = self._s(pts)
        self.d.line(pts, fill=color, width=int(w * K), joint="curve")
        r = w * K / 2.0
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse([x - r, y - r, x + r, y + r], fill=color)

    def dashed(self, a, b, color=BLUE, w=3, dash=5, gap=4):
        (x0, y0), (x1, y1) = a, b
        length = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        t = 0.0
        while t < length:
            e = min(length, t + dash)
            self.d.line(self._s([(x0 + ux * t, y0 + uy * t), (x0 + ux * e, y0 + uy * e)]),
                        fill=color, width=int(w * K))
            t = e + gap

    def rect(self, box, outline=BLUE, fill=None, w=LW, r=3):
        x0, y0, x1, y1 = box
        self.d.rounded_rectangle([x0 * K, y0 * K, x1 * K, y1 * K], radius=r * K,
                                 outline=outline, fill=fill, width=int(w * K) if outline else 0)

    def circle(self, c, r, outline=BLUE, fill=None, w=LW):
        x, y = c
        self.d.ellipse([(x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K],
                       outline=outline, fill=fill, width=int(w * K) if outline else 0)

    def polygon(self, pts, fill=None, outline=None, w=LW):
        self.d.polygon(self._s(pts), fill=fill)
        if outline:
            self.line(list(pts) + [pts[0]], outline, w)

    def magnifier(self, c=(64, 64), r=13, handle=15):
        x, y = c
        self.circle(c, r, BLUE, WHITE, LW)
        a = math.radians(45)
        self.line([(x + r * math.cos(a), y + r * math.sin(a)),
                   (x + (r + handle) * math.cos(a), y + (r + handle) * math.sin(a))], BLUE, 7)

    def badge(self, c=(72, 72), r=19):
        self.circle(c, r, BLUE, WHITE, 4)

    def save(self, path):
        self.im.resize((96, 96), Image.LANCZOS).save(path)


def tag_details(c):
    c.circle((48, 64), 19, BLUE, WHITE, 4)
    c.line([(35, 77), (61, 51)], BLUE, 4)
    c.rect((18, 12, 78, 33), ORANGE, None, 4)
    c.line([(30, 22), (66, 22)], ORANGE, 4)


def ugo_legends(c):
    # A legend: three different symbols with text rows.
    c.rect((13, 12, 83, 84), BLUE, WHITE, 3)
    c.circle((30, 30), 7, BLUE, None, 3)
    c.rect((23, 45, 37, 57), BLUE, None, 3)
    c.polygon([(30, 65), (38, 77), (22, 77)], ORANGE)
    for y in (30, 51, 72):
        c.line([(47, y), (72, y)], BLUE, 3)


def link_worksets(c):
    # Two linked model sheets with open/closed workset switches.
    c.rect((14, 15, 56, 68), BLUE, WHITE, 4)
    c.rect((36, 29, 81, 82), BLUE, WHITE, 4)
    for y, active in ((43, True), (58, False), (73, True)):
        c.rect((44, y - 4, 72, y + 4), BLUE, None, 2, 4)
        c.circle((67 if active else 49, y), 4, None, ORANGE if active else BLUE)


def _graph(c):
    """Граф устройств — общий знак структурных схем (как у СОТ/СПС)."""
    c.line([(24, 26), (44, 44)])
    c.line([(44, 44), (64, 32)])
    c.line([(44, 44), (34, 64)])
    for p in ((24, 26), (44, 44), (64, 32)):
        c.circle(p, 8, BLUE, WHITE, 4.5)
    c.circle((34, 64), 8, None, ORANGE)


def schematic_scs(c):
    _graph(c)
    c.badge()
    # Розетка RJ45: корпус с выступом-защёлкой снизу и контактами.
    c.polygon([(61, 64), (83, 64), (83, 78), (77, 78), (77, 82), (67, 82), (67, 78), (61, 78)],
              outline=BLUE, w=3)
    for x in (66, 70, 74, 78):
        c.line([(x, 67), (x, 71)], ORANGE if x in (70, 74) else BLUE, 2)


def schematic_skud(c):
    _graph(c)
    c.badge()
    # Ключ: кольцо и бородка.
    c.circle((64, 72), 5.5, BLUE, None, 3)
    c.line([(69.5, 72), (83, 72)], BLUE, 3)
    c.line([(79, 72), (79, 78)], ORANGE, 3)
    c.line([(83, 72), (83, 77)], ORANGE, 3)


def highlight_no_circuit(c):
    # Провод подходит к устройству, но обрывается; устройство подсвечено.
    c.line([(8, 50), (26, 50)])
    c.line([(26, 50), (32, 42)], ORANGE, 4)
    c.line([(32, 58), (38, 50)], ORANGE, 4)
    c.rect((44, 20, 88, 80), ORANGE, None, 8, 12)
    c.rect((50, 26, 82, 74), BLUE, WHITE, 5, 6)
    c.circle((50, 50), 6, BLUE, WHITE, 4)
    c.circle((66, 50), 6, None, BLUE)


def loop_circuits(c):
    # Панель, из которой выходит и в которую возвращается замкнутый шлейф
    # с устройствами на нём (одно выделено).
    c.d.rounded_rectangle([20 * K, 22 * K, 84 * K, 74 * K], radius=16 * K,
                          outline=BLUE, width=int(4.5 * K))
    c.rect((8, 32, 32, 64), BLUE, WHITE, 5, 3)
    c.circle((20, 48), 4, None, ORANGE)
    c.circle((56, 24), 7, BLUE, WHITE, 4.5)
    c.circle((84, 48), 7, BLUE, WHITE, 4.5)
    c.circle((56, 72), 7.5, None, ORANGE)


def camera_fov(c):
    # План: камера в углу и сектор её обзора.
    apex = (20, 76)
    r = 64
    a0, a1 = -78, -22
    pts = [apex] + [(apex[0] + r * math.cos(math.radians(a)), apex[1] + r * math.sin(math.radians(a)))
                    for a in range(a0, a1 + 1, 2)]
    c.polygon(pts, fill=PALE_ORANGE)
    c.line([pts[0], pts[1]], ORANGE, 3.5)
    c.line([pts[0], pts[-1]], ORANGE, 3.5)
    c.d.arc([(apex[0] - r) * K, (apex[1] - r) * K, (apex[0] + r) * K, (apex[1] + r) * K],
            a0, a1, fill=ORANGE, width=int(3.5 * K))
    # Корпус камеры, повёрнутый по биссектрисе сектора.
    ang = math.radians((a0 + a1) / 2.0)
    ux, uy = math.cos(ang), math.sin(ang)
    vx, vy = -uy, ux
    def p(t, s):
        return (apex[0] + ux * t + vx * s, apex[1] + uy * t + vy * s)
    c.polygon([p(-14, -7), p(4, -7), p(4, 7), p(-14, 7)], fill=BLUE)
    c.polygon([p(4, -4), p(10, -7), p(10, 7), p(4, 4)], fill=BLUE)
    c.circle(p(-8, 0), 2.5, None, WHITE)


def camera_view(c):
    # Видоискатель: уголки кадра, внутри — перспектива помещения, индикатор записи.
    for (x, y, dx, dy) in ((12, 18, 1, 1), (84, 18, -1, 1), (12, 78, 1, -1), (84, 78, -1, -1)):
        c.line([(x, y + 12 * dy), (x, y), (x + 12 * dx, y)], BLUE, 5)
    c.rect((38, 38, 58, 58), BLUE, WHITE, 3.5, 1)
    for (x0, y0, x1, y1) in ((22, 28, 38, 38), (74, 28, 58, 38), (22, 68, 38, 58), (74, 68, 58, 58)):
        c.line([(x0, y0), (x1, y1)], BLUE, 3)
    c.circle((22, 28), 4, None, ORANGE)


def diag_schematic(c):
    # Схема (контроллер и устройства) под лупой.
    c.rect((10, 12, 30, 26), BLUE, WHITE, 4, 2)
    c.line([(20, 26), (20, 62)], BLUE, 4)
    for y in (40, 56):
        c.line([(20, y), (34, y)], BLUE, 4)
        c.rect((34, y - 5, 44, y + 5), BLUE, WHITE, 3.5, 1.5)
    c.magnifier((62, 52), 15, 16)
    c.circle((62, 52), 5, None, ORANGE)


def diag_connectors(c):
    # Электрический коннектор (вилка) под лупой.
    c.rect((10, 28, 34, 52), BLUE, WHITE, 5, 4)
    c.line([(16, 18), (16, 28)], BLUE, 5)
    c.line([(28, 18), (28, 28)], BLUE, 5)
    c.line([(22, 52), (22, 62), (36, 62)], BLUE, 4)
    c.magnifier((60, 50), 15, 16)
    c.circle((60, 50), 5, None, ORANGE)


def door_room(c):
    # Дверь (точка прохода) и метка помещения.
    c.rect((14, 22, 46, 84), BLUE, None, 5, 2)
    c.polygon([(18, 26), (40, 32), (40, 86), (18, 80)], fill=WHITE, outline=BLUE, w=4)
    c.circle((35, 58), 3, None, BLUE)
    c.line([(8, 84), (88, 84)], BLUE, 5)
    # Метка-булавка помещения.
    cx, cy, r = 68, 34, 13
    c.polygon([(cx - r * 0.75, cy + r * 0.66), (cx, cy + 30), (cx + r * 0.75, cy + r * 0.66)], fill=ORANGE)
    c.circle((cx, cy), r, None, ORANGE)
    c.circle((cx, cy), 5, None, WHITE)


def feedback(c):
    """«Обратная связь»: облачко сообщения с оранжевым восклицательным знаком."""
    c.rect((12, 16, 84, 64), BLUE, WHITE, 5, 12)
    c.polygon([(28, 61), (26, 82), (46, 61)], fill=BLUE)
    c.polygon([(31, 59), (30, 74), (42, 59)], fill=WHITE)
    c.line([(48, 26), (48, 44)], ORANGE, 7)
    c.circle((48, 54), 4.2, None, ORANGE)


def visibility_diagnostics(c):
    c.magnifier((41, 41), 30, 25)
    eye = [(21, 41), (28, 34), (35, 30), (41, 29), (47, 30), (54, 34), (61, 41)]
    c.line(eye + [(x, 82 - y) for x, y in reversed(eye[:-1])], BLUE, 4)
    c.circle((41, 41), 7, None, ORANGE)
    c.line([(24, 58), (58, 24)], WHITE, 8)
    c.line([(24, 58), (58, 24)], ORANGE, 4)


def ribbon_search(c):
    """«Поиск»: кнопки ленты сеткой, одна найдена (оранжевая), над ней лупа."""
    for x, y in ((12, 12), (40, 12), (12, 40)):
        c.rect((x, y, x + 22, y + 22), BLUE, WHITE, 4, 5)
    c.rect((40, 40, 62, 62), ORANGE, PALE_ORANGE, 4, 5)
    c.magnifier((51, 51), 17, 18)
    c.rect((45, 45, 57, 57), None, ORANGE, 0, 3)


def favorites(c):
    """«Избранное»: панель ленты с кнопками, на одной — оранжевая звезда."""
    c.rect((10, 22, 86, 78), BLUE, WHITE, 5, 8)
    c.line([(10, 66), (86, 66)], BLUE, 4)
    c.rect((20, 32, 38, 54), BLUE, None, 4, 4)
    star = []
    for i in range(10):
        r = 15 if i % 2 == 0 else 6.5
        a = math.radians(-90 + i * 36)
        star.append((62 + r * math.cos(a), 44 + r * math.sin(a)))
    c.polygon(star, fill=ORANGE)


def level_name(c):
    """«Обновить имя уровня»: элементы на линии уровня, отметка уровня с
    оранжевой стрелкой к элементу — имя уровня прописывается элементам."""
    # Линии уровней (верхняя — пунктиром), с отметкой-треугольником справа.
    c.dashed((10, 30), (62, 30), BLUE, 3, 6, 4)
    c.line([(10, 70), (62, 70)], BLUE, 5)
    for y in (30, 70):
        c.polygon([(66, y - 9), (84, y - 9), (75, y)], fill=WHITE, outline=BLUE, w=3.5)
        c.line([(75, y), (75, y + 4)], BLUE, 3)
    c.polygon([(70, 61), (80, 61), (75, 66)], fill=ORANGE)
    # Элементы, стоящие на уровне.
    c.rect((14, 48, 30, 64), BLUE, WHITE, 4.5, 2)
    c.rect((38, 52, 52, 64), BLUE, WHITE, 4.5, 2)
    # Стрелка: имя уровня -> элемент.
    c.line([(75, 54), (75, 42), (22, 42), (22, 46)], ORANGE, 4)
    c.polygon([(16, 44), (28, 44), (22, 51)], fill=ORANGE)



def spell_check(c):
    """«Проверка орфографии»: надпись «Абв» с оранжевым волнистым
    подчёркиванием ошибки, строки текста и галочка исправления."""
    font = None
    for name in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 30 * K)
            break
        except IOError:
            continue
    if font is None:
        font = ImageFont.load_default()
    c.d.text((12 * K, 10 * K), u"Абв", font=font, fill=BLUE)
    # Волнистое подчёркивание под словом
    wave = [(12 + i * 1.5, 50 + 3 * math.sin(i * 1.5 / 4.0 * math.pi)) for i in range(41)]
    c.line(wave, ORANGE, 3.5)
    c.line([(12, 66), (46, 66)], BLUE, 5)
    c.line([(12, 80), (44, 80)], BLUE, 5)
    c.badge((70, 70), 17)
    c.line([(62, 70), (68, 77), (79, 63)], ORANGE, 5)


def documentation_check(c):
    c.rect((15, 13, 74, 82), BLUE, WHITE, 4)
    c.line([(25, 30), (63, 30)], BLUE, 4)
    c.line([(25, 42), (52, 42)], BLUE, 4)
    c.line([(25, 55), (42, 55)], BLUE, 4)
    c.magnifier((65, 63), 14, 13)
    c.line([(59, 63), (63, 67), (71, 58)], ORANGE, 3)


def crop_view(c):
    """«Обрезать вид»: план с рамкой подрезки, заданной двумя оранжевыми
    углами-точками; за рамкой — пунктир обрезанной части."""
    c.dashed((10, 30), (86, 30), BLUE, 3, 5, 4)
    c.dashed((30, 10), (30, 86), BLUE, 3, 5, 4)
    c.rect((22, 22, 74, 74), BLUE, WHITE, 5, 2)
    c.line([(32, 40), (64, 40)], BLUE, 4)
    c.line([(32, 54), (56, 54)], BLUE, 4)
    c.rect((40, 60, 64, 68), BLUE, None, 3, 1)
    for p in ((22, 22), (74, 74)):
        c.circle(p, 7, None, ORANGE)
        c.circle(p, 2.5, None, WHITE)


def fragment_explication(c):
    """«Экспликация фрагмента»: фрагмент плана в рамке подрезки (оранжевые
    углы) и таблица экспликации рядом."""
    c.rect((8, 14, 46, 52), BLUE, WHITE, 4, 2)
    c.line([(8, 34), (30, 34), (30, 14)], BLUE, 3)
    c.line([(30, 34), (30, 52)], BLUE, 3)
    for p in ((8, 14), (46, 52)):
        c.circle(p, 5, None, ORANGE)
    c.rect((34, 44, 88, 86), BLUE, WHITE, 4.5, 2)
    c.d.rectangle([34 * K, 44 * K, 88 * K, 54 * K], fill=BLUE)
    for y in (64, 75):
        c.line([(36, y), (86, y)], BLUE, 2.5)
    for x in (46, 76):
        c.line([(x, 54), (x, 86)], BLUE, 2.5)
    c.line([(50, 59), (70, 59)], ORANGE, 3)


def update_explication(c):
    """«Обновить экспликацию»: таблица экспликации и оранжевые стрелки
    обновления."""
    c.rect((8, 10, 62, 60), BLUE, WHITE, 4.5, 2)
    c.d.rectangle([8 * K, 10 * K, 62 * K, 20 * K], fill=BLUE)
    for y in (32, 46):
        c.line([(10, y), (60, y)], BLUE, 2.5)
    for x in (20, 50):
        c.line([(x, 20), (x, 60)], BLUE, 2.5)
    cx, cy, r = 66, 66, 18
    c.circle((cx, cy), r + 4, None, WHITE)
    box = [(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K]
    c.d.arc(box, 200, 340, fill=ORANGE, width=int(5 * K))
    c.d.arc(box, 20, 160, fill=ORANGE, width=int(5 * K))
    for ang, turn in ((340, 1), (160, 1)):
        a = math.radians(ang)
        tip = (cx + r * math.cos(a), cy + r * math.sin(a))
        t = (-math.sin(a), math.cos(a))
        c.polygon([(tip[0] + t[0] * 7, tip[1] + t[1] * 7),
                   (tip[0] - math.cos(a) * 6, tip[1] - math.sin(a) * 6),
                   (tip[0] + math.cos(a) * 6, tip[1] + math.sin(a) * 6)], fill=ORANGE)


def dwg_to_drafting(c):
    """«DWG → чертёжный»: пунктирная подложка, обводка сплошными линиями
    (оранжевым — обводимый сейчас отрезок) и перенесённая надпись «Аа»."""
    # Подложка DWG — пунктиром: контур помещения и перегородка.
    c.dashed((10, 12), (74, 12), BLUE, 3, 5, 4)
    c.dashed((74, 12), (74, 50), BLUE, 3, 5, 4)
    c.dashed((40, 12), (40, 40), BLUE, 3, 5, 4)
    # Уже обведено линиями детализации.
    c.line([(74, 12), (10, 12), (10, 62), (40, 62)], BLUE, 5)
    c.line([(40, 12), (40, 26)], ORANGE, 5)
    # Перенесённый текст.
    font = None
    for name in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 22 * K)
            break
        except IOError:
            continue
    if font is None:
        font = ImageFont.load_default()
    c.rect((44, 54, 88, 86), BLUE, WHITE, 4, 4)
    c.d.text((66 * K, 70 * K), u"Аа", font=font, fill=BLUE, anchor="mm")


def check_loi(c):
    """«Проверка LOI»: спецификация (шапка, строки, столбцы) с оранжевой
    пустой ячейкой и лупа над ней — проверка заполнения параметров."""
    c.rect((8, 10, 70, 74), BLUE, WHITE, 4.5, 2)
    c.d.rectangle([8 * K, 10 * K, 70 * K, 21 * K], fill=BLUE)
    for y in (34, 47, 60):
        c.line([(10, y), (68, y)], BLUE, 2.5)
    for x in (28, 49):
        c.line([(x, 21), (x, 74)], BLUE, 2.5)
    c.d.rectangle([50 * K, 35 * K, 67 * K, 46 * K], fill=PALE_ORANGE)
    c.line([(54, 40.5), (63, 40.5)], ORANGE, 3)
    c.magnifier((60, 58), 13, 14)
    c.line([(54, 58), (59, 63), (67, 53)], ORANGE, 4)


def align_view_range(c):
    """«Секущий диапазон»: вид сбоку на этаж — нижний уровень (сплошной),
    уровень выше (пунктир), между ними оранжевая секущая плоскость и
    скобка диапазона с отметками-треугольниками."""
    # Уровни: текущий — сплошной, следующий этаж — пунктир.
    c.dashed((10, 18), (70, 18), BLUE, 3, 6, 4)
    c.line([(10, 80), (70, 80)], BLUE, 5)
    for y in (18, 80):
        c.polygon([(72, y - 9), (88, y - 9), (80, y)], fill=WHITE, outline=BLUE, w=3.5)
    # Верх диапазона чуть ниже уровня выше, секущая плоскость — оранжевая.
    c.line([(18, 30), (62, 30)], BLUE, 3.5)
    c.line([(18, 52), (62, 52)], ORANGE, 5)
    c.polygon([(62, 45), (62, 59), (72, 52)], fill=ORANGE)
    # Скобка диапазона слева: от уровня до верха.
    c.line([(18, 30), (12, 30), (12, 80)], BLUE, 3.5)
    c.rect((26, 62, 40, 80), BLUE, WHITE, 4, 2)
    c.rect((46, 68, 58, 80), BLUE, WHITE, 4, 2)


def ar_levels(c, compare=False):
    for y in (28, 50, 72):
        c.polygon([(12, y - 10), (28, y - 10), (20, y)], fill=WHITE, outline=BLUE, w=4)
        c.line([(20, y), (76, y)], BLUE, 4)
    if compare:
        c.magnifier((59, 54), 19, 16)
        c.line([(48, 57), (57, 57), (57, 49), (69, 49)], ORANGE, 5)
    else:
        c.rect((47, 39, 68, 51), BLUE, WHITE, 4)
        c.rect((34, 46, 85, 81), BLUE, WHITE, 5, 6)
        c.circle((59, 63), 11, ORANGE, WHITE, 5)


def level_views(c):
    """«Виды по уровням»: три уровня (отметки-треугольники) и на каждом —
    свой план; оранжевые стрелки «уровень → вид»."""
    for y in (22, 48, 74):
        c.polygon([(8, y - 8), (22, y - 8), (15, y)], fill=WHITE, outline=BLUE, w=3)
        c.line([(15, y), (40, y)], BLUE, 3.5)
        c.line([(44, y), (52, y)], ORANGE, 4)
        c.polygon([(52, y - 5), (52, y + 5), (59, y)], fill=ORANGE)
        c.rect((62, y - 9, 88, y + 9), BLUE, WHITE, 3.5, 2)
        c.line([(75, y - 9), (75, y + 1)], BLUE, 2.5)
        c.line([(62, y + 1), (80, y + 1)], BLUE, 2.5)


def soue_floor(c):
    """План этажа (квартиры по сторонам коридора) с оповещателями в прихожих и коридоре."""
    c.rect((10, 14, 86, 82), BLUE, WHITE, 4, 2)
    c.line([(12, 40), (84, 40)], BLUE, 3.5)
    c.line([(12, 56), (84, 56)], BLUE, 3.5)
    for x in (35, 61):
        c.line([(x, 16), (x, 40)], BLUE, 3.5)
        c.line([(x, 56), (x, 80)], BLUE, 3.5)
    # оповещатели: на стенах квартир у коридора и по оси коридора
    for x in (22, 48, 74):
        c.polygon([(x - 5, 39), (x + 5, 39), (x + 3, 33), (x - 3, 33)], fill=ORANGE)
        c.polygon([(x - 5, 57), (x + 5, 57), (x + 3, 63), (x - 3, 63)], fill=ORANGE)
    for x in (30, 66):
        c.circle((x, 48), 4.5, None, ORANGE)


def fop_parameters(c):
    """«Параметры в ФОП»: файл параметров (строки-параметры, одна новая —
    оранжевая, с плюсом) и стрелка к категориям (три блока справа)."""
    c.polygon([(10, 10), (46, 10), (58, 22), (58, 86), (10, 86)], fill=WHITE,
              outline=BLUE, w=4.5)
    c.line([(46, 10), (46, 22), (58, 22)], BLUE, 3.5)
    for y in (32, 44, 56):
        c.line([(18, y), (48, y)], BLUE, 3.5)
    c.line([(22, 64), (22, 78)], ORANGE, 4.5)
    c.line([(15, 71), (29, 71)], ORANGE, 4.5)
    c.line([(35, 71), (50, 71)], ORANGE, 5)
    for y in (16, 40, 64):
        c.rect((70, y, 88, y + 16), BLUE, WHITE, 4, 3)
    c.rect((70, 64, 88, 80), ORANGE, PALE_ORANGE, 4, 3)
    c.line([(52, 72), (63, 72)], ORANGE, 4)
    c.polygon([(70, 72), (63, 66), (63, 78)], fill=ORANGE)


def rotate_3d_view(c):
    """«Повернуть 3D вид»: изометрический куб на вертикальной оси (пунктир)
    и оранжевая стрелка поворота вокруг неё."""
    c.dashed((48, 6), (48, 90), BLUE, 3, 5, 4)
    top = [(48, 26), (70, 37), (48, 48), (26, 37)]
    left = [(26, 37), (48, 48), (48, 72), (26, 61)]
    right = [(48, 48), (70, 37), (70, 61), (48, 72)]
    c.polygon(left, WHITE)
    c.polygon(right, PALE_ORANGE)
    c.polygon(top, WHITE)
    for face in (top, left, right):
        c.line(list(face) + [face[0]], BLUE, 4)
    box = [10 * K, 62 * K, 86 * K, 88 * K]
    c.d.arc(box, 200, 340, fill=ORANGE, width=int(5 * K))
    c.d.arc(box, 20, 140, fill=ORANGE, width=int(5 * K))
    a = math.radians(140)
    tip = (48 + 38 * math.cos(a), 75 + 13 * math.sin(a))
    c.polygon([(tip[0] - 9, tip[1] - 2), (tip[0] + 3, tip[1] - 7), (tip[0] + 2, tip[1] + 6)], ORANGE)


def greeting(c):
    """«Приветствие»: крупная буква «П» (начало «Привет») и оранжевый «!»
    на табличке — приветствие большими буквами."""
    c.rect((10, 14, 86, 82), BLUE, WHITE, 5, 12)
    c.line([(24, 68), (24, 28), (56, 28), (56, 68)], BLUE, 9)
    c.line([(72, 28), (72, 54)], ORANGE, 9)
    c.circle((72, 66), 5, None, ORANGE)


def detectors_to_slab(c):
    """«Извещатели на перекрытие»: перекрытие с перепадом отметки, под ним
    извещатель с оранжевой стрелкой вверх и отметка высоты от пола."""
    # перекрытие: слева ниже, справа выше (перепад)
    c.polygon([(8, 26), (46, 26), (46, 14), (88, 14), (88, 24), (54, 24), (54, 36), (8, 36)],
              fill=WHITE, outline=BLUE, w=4)
    # пол
    c.line([(8, 84), (88, 84)], BLUE, 5)
    # извещатель на низу перекрытия (правая часть) и стрелка подъёма
    c.polygon([(62, 25), (80, 25), (77, 33), (65, 33)], fill=ORANGE)
    c.line([(71, 66), (71, 44)], ORANGE, 5)
    c.polygon([(64, 46), (78, 46), (71, 37)], fill=ORANGE)
    # отметка высоты от пола слева: размерная линия и треугольник
    c.line([(22, 40), (22, 80)], BLUE, 3)
    c.polygon([(15, 40), (29, 40), (22, 47)], fill=BLUE)
    c.polygon([(15, 80), (29, 80), (22, 73)], fill=BLUE)
    c.line([(32, 60), (48, 60)], BLUE, 3)
    c.polygon([(32, 52), (44, 52), (38, 60)], fill=WHITE, outline=BLUE, w=2.5)


def detector_access(c):
    """«Доступ к извещателям»: разрез — под перекрытием извещатель, под ним
    воздуховод перекрывает зону доступа (пунктир от пола); стрелка переноса
    к извещателю на новом месте со свободной зоной."""
    # перекрытие и пол
    c.rect((6, 10, 90, 20), outline=BLUE, fill=WHITE, w=4, r=1)
    c.line([(8, 86), (88, 86)], BLUE, 5)
    # старое место: извещатель, зона доступа пунктиром, воздуховод поперёк
    c.polygon([(18, 20), (34, 20), (31, 27), (21, 27)], fill=BLUE)
    for x in (13, 39):
        c.dashed((x, 30), (x, 84), BLUE, w=3)
    c.rect((8, 38, 44, 52), outline=BLUE, fill=WHITE, w=4, r=2)
    c.line([(14, 41), (38, 49)], BLUE, 3)
    c.line([(14, 49), (38, 41)], BLUE, 3)
    # новое место: извещатель, свободная зона, стрелка переноса
    c.polygon([(62, 20), (78, 20), (75, 27), (65, 27)], fill=ORANGE)
    for x in (57, 83):
        c.dashed((x, 30), (x, 84), ORANGE, w=3)
    c.line([(30, 62), (60, 62)], ORANGE, 5)
    c.polygon([(58, 55), (58, 69), (68, 62)], fill=ORANGE)


def parking_marks(c):
    """«Отметки парковки»: план — машиноместо с буквой «P», рядом зона с
    оранжевой штриховкой, над ними высотные отметки (треугольник на полке)."""
    # зона: диагональная штриховка, обрезанная по прямоугольнику зоны
    c.rect((50, 40, 88, 88), outline=None, fill=WHITE, r=2)
    hatch = Image.new("RGBA", c.im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(hatch)
    for k in range(-40, 50, 9):
        draw.line([((50 + k) * K, 88 * K), ((98 + k) * K, 40 * K)], fill=ORANGE, width=int(2.5 * K))
    mask = Image.new("L", c.im.size, 0)
    ImageDraw.Draw(mask).rectangle([50 * K, 40 * K, 88 * K, 88 * K], fill=255)
    c.im.paste(hatch, (0, 0), Image.composite(hatch, Image.new("RGBA", c.im.size), mask))
    c.rect((50, 40, 88, 88), outline=BLUE, fill=None, w=4, r=2)
    # машиноместо: контур и «P»
    c.rect((8, 40, 42, 88), outline=BLUE, fill=WHITE, w=4, r=2)
    c.line([(20, 78), (20, 52), (28, 52)], BLUE, 5)
    c.d.arc([22 * K, 52 * K, 34 * K, 66 * K], 270, 90, fill=BLUE, width=int(5 * K))
    c.line([(20, 66), (28, 66)], BLUE, 5)
    # высотные отметки над машиноместом и зоной
    for x, shelf, color in ((25, 16, BLUE), (69, -16, ORANGE)):
        c.polygon([(x - 7, 22), (x + 7, 22), (x, 30)], fill=color)
        c.line([(x, 22), (x + shelf, 22)], BLUE, 3)
        c.line([(x, 30), (x, 36)], BLUE, 3)


def tag_trays(c):
    """«Марки лотков»: два параллельных лотка, марки стопкой над ними,
    выноски — вертикаль от края лотка и полка к марке."""
    for y0 in (54, 74):
        c.rect((6, y0, 90, y0 + 12), BLUE, WHITE, 4, 1)
        for x in range(16, 90, 12):
            c.line([(x, y0 + 2), (x, y0 + 10)], BLUE, 2)
    for (x, y_tray, y_shelf) in ((18, 74, 19), (32, 54, 39)):
        c.line([(x, y_tray), (x, y_shelf), (44, y_shelf)], ORANGE, 3)
        c.circle((x, y_tray), 3, None, ORANGE)
    for y in (11, 31):
        c.rect((44, y, 88, y + 16), None, BLUE, 0, 3)
        c.line([(50, y + 8), (80, y + 8)], WHITE, 3)


def tray_connection(c):
    """Two tray runs at different elevations joined by a fixed-angle rise."""
    # The lower and upper runs stay visibly separate, while the orange diagonal
    # marks the newly created sloped segment and its two native fittings.
    c.rect((7, 61, 45, 76), BLUE, WHITE, 4, 2)
    c.rect((51, 20, 89, 35), BLUE, WHITE, 4, 2)
    for x in (17, 29, 41):
        c.line([(x, 63), (x, 74)], BLUE, 2)
    for x in (61, 73, 85):
        c.line([(x, 22), (x, 33)], BLUE, 2)
    c.line([(43, 68), (58, 28)], ORANGE, 6)
    c.circle((43, 68), 4.5, ORANGE, WHITE, 3)
    c.circle((58, 28), 4.5, ORANGE, WHITE, 3)
    c.d.arc([28 * K, 50 * K, 54 * K, 76 * K], 290, 345,
            fill=ORANGE, width=int(3 * K))


def assign_tray_workset(c):
    """<Назначить всем лоткам РН>: trays and fittings receive a workset."""
    # Cable trays and their fittings are grouped on the left; the arrow and
    # workset tag on the right show the one-way assignment performed by the
    # button.
    for y0 in (26, 60):
        c.rect((8, y0, 46, y0 + 12), BLUE, WHITE, 4, 1)
        for x in (18, 30, 42):
            c.line([(x, y0 + 2), (x, y0 + 10)], BLUE, 2)
    c.rect((58, 30, 88, 66), BLUE, WHITE, 4, 3)
    c.line([(64, 42), (82, 42)], ORANGE, 4)
    c.line([(64, 52), (78, 52)], ORANGE, 4)
    c.line([(48, 46), (59, 46)], ORANGE, 5)
    c.polygon([(58, 38), (58, 54), (70, 46)], fill=ORANGE)


def ar_task_annotations(c):
    """Семейства на плане и две текстовые выноски задания АР."""
    c.rect((10, 55, 30, 79), BLUE, WHITE, 4, 2)
    c.rect((42, 63, 61, 85), BLUE, WHITE, 4, 2)
    for x, y, top in ((20, 55, 20), (52, 63, 40)):
        c.line([(x, y), (x, top), (62, top)], ORANGE, 3)
        c.circle((x, y), 3, None, ORANGE)
        c.line([(64, top - 6), (87, top - 6)], BLUE, 4)
        c.line([(64, top), (81, top)], BLUE, 3)


def compare_link_datums(c):
    """«Оси и уровни КФП»: оси с марками-кружками и уровень с отметкой
    (модель — синие), поверх — те же оси/уровень связи оранжевым пунктиром;
    одна ось связи смещена — расхождение."""
    # Уровень: модель — сплошной, связь — пунктир чуть выше.
    c.line([(8, 72), (70, 72)], BLUE, 4)
    c.dashed((8, 64), (70, 64), ORANGE, 3, 5, 3)
    c.polygon([(72, 63), (88, 63), (80, 72)], fill=WHITE, outline=BLUE, w=3.5)
    # Оси модели с марками.
    for x in (22, 50):
        c.line([(x, 28), (x, 86)], BLUE, 4)
        c.circle((x, 18), 10, BLUE, WHITE, 3.5)
    # Ось связи: первая совпадает, вторая сдвинута.
    c.dashed((22, 30), (22, 86), ORANGE, 3, 5, 3)
    c.dashed((58, 30), (58, 86), ORANGE, 3, 5, 3)
    c.line([(51, 46), (57, 46)], ORANGE, 3)


def tray_opening_boxes(c):
    """«Создать боксы на пересечениях»: стена в разрезе (штриховка), сквозь неё — лоток,
    вокруг лотка в стене — оранжевый бокс с запасом."""
    c.rect((38, 8, 58, 88), BLUE, WHITE, 4, 1)
    for y in range(14, 86, 10):
        c.line([(40, y + 6), (56, y - 2)], BLUE, 2)
    c.rect((32, 34, 64, 62), ORANGE, PALE_ORANGE, 4, 2)
    c.rect((6, 40, 90, 56), BLUE, WHITE, 4, 1)
    for x in range(14, 90, 10):
        if not 34 <= x <= 62:
            c.line([(x, 43), (x, 53)], BLUE, 2)


def _name_tag(c, box):
    """Оранжевая бирка с «текстом» (две строки-штриха) — записанное имя."""
    x0, y0, x1, y1 = box
    c.rect(box, ORANGE, PALE_ORANGE, 3.5, 4)
    c.line([(x0 + 6, y0 + 7), (x1 - 6, y0 + 7)], ORANGE, 3)
    c.line([(x0 + 6, y1 - 7), (x1 - 14, y1 - 7)], ORANGE, 3)


def write_load_name(c):
    """«Имя нагрузки»: панель, цепь к устройству, на цепи — бирка с именем."""
    c.rect((8, 54, 28, 84), BLUE, WHITE, 5, 3)
    c.line([(18, 54), (18, 40), (74, 40), (74, 58)], BLUE, 4)
    c.circle((74, 70), 12, BLUE, WHITE, 5)
    c.line([(46, 40), (46, 30)], ORANGE, 3)
    _name_tag(c, (26, 8, 70, 30))


def write_panel_name(c):
    """«Имя панели»: щит с дверцей, над ним — бирка с именем."""
    c.rect((22, 40, 74, 88), BLUE, WHITE, 5, 4)
    c.line([(48, 46), (48, 82)], BLUE, 3)
    c.circle((42, 64), 2.5, None, BLUE)
    c.circle((54, 64), 2.5, None, BLUE)
    _name_tag(c, (14, 8, 82, 32))
    c.line([(48, 32), (48, 40)], ORANGE, 3)


def language(c):
    """«Язык»: глобус — параллели и меридианы, один меридиан оранжевый."""
    cx, cy, r = 48, 48, 34
    c.circle((cx, cy), r, BLUE, WHITE, 5)
    c.line([(cx - r + 2, cy), (cx + r - 2, cy)], BLUE, 3.5)
    for dy in (-17, 17):
        half = math.sqrt(r * r - dy * dy) - 2
        c.line([(cx - half, cy + dy), (cx + half, cy + dy)], BLUE, 3)
    c.d.ellipse([(cx - 15) * K, (cy - r) * K, (cx + 15) * K, (cy + r) * K],
                outline=ORANGE, width=int(4 * K))
    c.line([(cx, cy - r + 2), (cx, cy + r - 2)], BLUE, 3)


def link_views(c):
    """One host view connected to three linked model views."""
    c.rect((6, 30, 36, 68), BLUE, WHITE, 4, 3)
    c.line([(12, 42), (29, 42)], BLUE, 3)
    c.line([(12, 52), (26, 52)], BLUE, 3)
    c.line([(36, 49), (48, 49)], ORANGE, 4)
    c.line([(48, 19), (48, 79)], ORANGE, 4)
    for y in (19, 49, 79):
        c.line([(48, y), (60, y)], ORANGE, 4)
        c.rect((60, y - 11, 89, y + 11), BLUE, WHITE, 3, 2)
        c.line([(66, y), (82, y)], ORANGE, 3)


def hide_linked_elements(c):
    """Linked model, filter funnel and orange hide slash."""
    c.rect((8, 18, 53, 76), BLUE, WHITE, 4, 3)
    c.rect((18, 9, 63, 67), BLUE, WHITE, 4, 3)
    c.line([(25, 24), (52, 24)], BLUE, 3)
    c.line([(25, 36), (45, 36)], BLUE, 3)
    c.line([(51, 45), (87, 45), (74, 62), (74, 78), (64, 84), (64, 62), (51, 45)], BLUE, 4)
    c.line([(40, 82), (87, 27)], ORANGE, 6)


def route_quantities(c):
    """Pipe routes above a measuring ruler and a quantity table."""
    c.line([(13, 14), (13, 39), (48, 39), (48, 17), (80, 17)], BLUE, 6)
    c.line([(24, 14), (24, 28), (59, 28), (59, 39), (82, 39)], ORANGE, 5)
    c.rect((10, 52, 86, 83), BLUE, WHITE, 3, 2)
    c.line([(10, 64), (86, 64)], BLUE, 3)
    for x in (24, 38, 52, 66, 80):
        c.line([(x, 53), (x, 59)], ORANGE, 2)
    c.line([(57, 65), (57, 82)], BLUE, 3)
    c.line([(17, 74), (47, 74)], BLUE, 3)
    c.line([(65, 74), (78, 74)], ORANGE, 3)


def fire_enclosure(c):
    c.rect((12, 17, 84, 78), ORANGE, WHITE, 6, 3)
    for y in (37, 60):
        c.line([(27, y - 8), (27, y), (68, y), (68, y - 8)], BLUE, 4)


def fire_trays(c):
    fire_enclosure(c)
    c.line([(48, 5), (48, 27)], ORANGE, 5)
    c.line([(39, 19), (48, 28), (57, 19)], ORANGE, 4)


def fire_tray_list(c):
    fire_enclosure(c)
    c.rect((43, 42, 88, 85), BLUE, WHITE, 3, 4)
    for y in (52, 63, 74):
        c.circle((52, y), 2, ORANGE, ORANGE, 1)
        c.line([(60, y), (79, y)], BLUE, 3)


def fire_mark(c):
    fire_enclosure(c)
    c.rect((53, 55, 88, 87), BLUE, WHITE, 3, 3)
    c.line([(59, 70), (68, 79), (82, 62)], ORANGE, 5)


def vis_opening_tasks(c):
    tray_opening_boxes(c)
    c.badge((72, 73), 17)
    c.line([(63, 73), (79, 73), (73, 67)], ORANGE, 4)
    c.line([(79, 73), (73, 79)], ORANGE, 4)


def vis_box_3d(c):
    """A VIS opening box framed by a 3D view."""
    for (x, y, dx, dy) in ((10, 18, 1, 1), (86, 18, -1, 1),
                           (10, 78, 1, -1), (86, 78, -1, -1)):
        c.line([(x, y + 12 * dy), (x, y), (x + 12 * dx, y)], BLUE, 5)

    box_top = [(48, 28), (70, 39), (48, 50), (26, 39)]
    box_left = [(26, 39), (48, 50), (48, 72), (26, 61)]
    box_right = [(48, 50), (70, 39), (70, 61), (48, 72)]
    c.polygon(box_left, WHITE)
    c.polygon(box_right, PALE_ORANGE)
    c.polygon(box_top, PALE_ORANGE)
    for face in (box_top, box_left, box_right):
        c.line(list(face) + [face[0]], BLUE, 4)
    c.line([(48, 50), (48, 72)], ORANGE, 5)
    c.circle((48, 50), 3.5, None, ORANGE)


def kr_opening_tasks(c):
    c.rect((16, 12, 80, 84), BLUE, WHITE, 4, 1)
    c.rect((30, 30, 66, 62), ORANGE, WHITE, 4, 1)
    c.line([(52, 76), (62, 85), (84, 62)], ORANGE, 6)


def datum_filter(c):
    for x in (24, 48, 72):
        c.dashed((x, 17), (x, 75), BLUE, 3)
        c.circle((x, 15), 7, BLUE, WHITE, 2)
    for y in (36, 57, 77):
        c.line([(15, y), (80, y)], BLUE, 3)
    c.rect((48, 48, 87, 87), ORANGE, WHITE, 3, 5)
    c.line([(56, 68), (65, 77), (80, 58)], ORANGE, 5)


def model_filter(c):
    # Stacked worksets and linked model outlines with a visibility check.
    for y in (20, 32, 44):
        c.line([(12, y), (31, y - 8), (50, y), (31, y + 8), (12, y)], BLUE, 3)
    c.rect((51, 16, 76, 46), BLUE, WHITE, 3, 2)
    c.rect((61, 26, 86, 56), BLUE, WHITE, 3, 2)
    c.rect((25, 60, 72, 87), ORANGE, WHITE, 3, 4)
    c.line([(36, 72), (46, 81), (63, 64)], ORANGE, 5)


def generic_model_to_detail_line(c):
    """Convert a model line into an annotation line."""
    c.line([(10, 27), (36, 27)], BLUE, 5)
    c.line([(10, 49), (36, 49)], BLUE, 5)
    c.line([(10, 71), (36, 71)], BLUE, 5)
    c.line([(42, 49), (68, 49)], ORANGE, 5)
    c.polygon([(68, 41), (68, 57), (84, 49)], fill=ORANGE)
    c.line([(56, 71), (84, 71)], BLUE, 5)


def detail_line_to_generic_model(c):
    """Convert an annotation line into a Generic Model line."""
    c.line([(10, 27), (36, 27)], BLUE, 5)
    c.line([(10, 49), (36, 49)], BLUE, 5)
    c.line([(10, 71), (36, 71)], BLUE, 5)
    c.line([(42, 49), (68, 49)], ORANGE, 5)
    c.polygon([(68, 41), (68, 57), (84, 49)], fill=ORANGE)
    c.rect((56, 63, 84, 79), BLUE, WHITE, 3, 2)


def export_views(c):
    c.rect((15, 13, 61, 72), BLUE, WHITE, 4)
    c.line([(24, 25), (49, 25)], BLUE, 3)
    c.line([(24, 35), (43, 35)], BLUE, 3)
    c.line([(24, 47), (36, 47)], BLUE, 3)
    c.line([(48, 57), (76, 57), (76, 78)], ORANGE, 5)
    c.line([(66, 70), (76, 81), (86, 70)], ORANGE, 5)


def merge_pdf(c):
    c.rect((15, 15, 39, 48), BLUE, WHITE, 3)
    c.rect((57, 15, 81, 48), BLUE, WHITE, 3)
    c.line([(27, 52), (39, 64), (48, 64)], ORANGE, 4)
    c.line([(69, 52), (57, 64), (48, 64)], ORANGE, 4)
    c.rect((36, 67, 60, 86), BLUE, WHITE, 3)


def change_clouds(c):
    # Облако изменений как на чертеже: прямоугольное облако со скруглёнными
    # углами, выноска вниз к ярлыку с номером изменения.
    c.rect((10, 12, 86, 54), BLUE, WHITE, 5, 13)
    c.line([(40, 54), (56, 72)], BLUE, 3.5)
    c.rect((52, 70, 88, 88), ORANGE, WHITE, 4, 2.5)
    font = None
    for name in ("arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(name, 17 * K)
            break
        except IOError:
            continue
    if font is None:
        font = ImageFont.load_default()
    c.d.text((70 * K, 79.5 * K), u"12", font=font, fill=BLUE, anchor="mm")


def service_graph(c):
    _graph(c)
    for x, y in ((57, 72), (68, 61), (79, 49)):
        c.line([(x, 81), (x, y)], ORANGE, 7)


def service_mark(c):
    c.line([(14, 23), (14, 48), (73, 48), (73, 76)], BLUE, 5)
    for center in ((14, 23), (73, 76)):
        c.circle(center, 8, BLUE, WHITE, 4)
    _name_tag(c, (33, 14, 80, 36))
    c.line([(55, 36), (55, 48)], ORANGE, 3)
    c.line([(11, 77), (51, 77)], BLUE, 4)
    for x in range(11, 52, 10):
        c.line([(x, 77), (x, 65 if x % 20 == 11 else 71)], BLUE, 3)


def circuit_manager(c):
    c.rect((12, 12, 84, 84), BLUE, WHITE, 5, 8)
    c.line([(16, 29), (80, 29)], BLUE, 4)
    c.line([(29, 42), (29, 70), (40, 70)], BLUE, 4)
    c.line([(29, 43), (40, 43)], BLUE, 4)
    for y, color in ((43, BLUE), (70, ORANGE)):
        c.circle((43, y), 6, color, color, 3)
        c.line([(57, y), (71, y)], color, 5)


def rack_layout(c):
    c.rect((18, 8, 78, 88), BLUE, WHITE, 5, 6)
    for y in (18, 35, 67):
        color = ORANGE if y == 35 else BLUE
        c.rect((26, y, 70, y + 11), color, color, 2, 2)
        for x in range(32, 68, 8):
            c.line([(x, y + 4), (x, y + 7)], WHITE, 3)
    c.line([(27, 57), (69, 57)], BLUE, 3)


def isolator_circuits(c):
    # Изолятор в линии шлейфа и ответвление на устройства.
    c.line([(11, 26), (85, 26)])
    c.line([(48, 36), (48, 56)])
    c.line([(19, 72), (19, 56), (77, 56), (77, 72)])
    c.polygon([(48, 9), (65, 26), (48, 43), (31, 26)], WHITE, ORANGE, 5)
    c.line([(43, 31), (53, 21)], BLUE, 4)
    for x in (19, 77):
        c.circle((x, 74), 10, BLUE, WHITE, 5)


def cable_length(c, loop=False):
    # Общая линейка для измерения шлейфа и маркируемой цепи.
    c.rect((10, 64, 86, 85), BLUE, WHITE, 4, 2)
    for i, x in enumerate(range(21, 80, 9)):
        c.line([(x, 65), (x, 75 if i % 2 == 0 else 70)], BLUE, 3)
    if loop:
        c.rect((13, 14, 83, 53), BLUE, WHITE, 5, 14)
        for x, y in ((16, 33), (59, 16), (59, 51)):
            c.circle((x, y), 8, ORANGE, WHITE, 5)
    else:
        c.line([(23, 24), (43, 24), (43, 44), (60, 44)])
        c.rect((10, 14, 30, 34), BLUE, WHITE, 5)
        _name_tag(c, (54, 29, 86, 55))


def draw_fire_enclosure(c):
    fire_enclosure(c)
    # Карандаш поверх поперечного сечения.
    c.polygon([(43, 85), (48, 66), (77, 37), (90, 50), (61, 79)],
              ORANGE, WHITE, 7)
    c.polygon([(43, 85), (48, 66), (77, 37), (90, 50), (61, 79)],
              ORANGE, BLUE, 4)
    c.line([(49, 66), (61, 78)], BLUE, 4)


def ar_opening_tasks(c):
    # Проём в кладке и тот же знак приёмки, что у КР.
    c.rect((11, 13, 85, 79), BLUE, WHITE, 4, 1)
    for y in (30, 46, 62):
        c.line([(13, y), (83, y)], BLUE, 3)
    for x in (29, 66):
        c.line([(x, 14), (x, 30)], BLUE, 3)
    c.line([(29, 62), (29, 77)], BLUE, 3)
    c.rect((27, 25, 69, 67), WHITE, WHITE, 2)
    c.rect((30, 28, 66, 64), ORANGE, WHITE, 5, 1)
    tick = [(52, 75), (62, 85), (85, 61)]
    c.line(tick, WHITE, 12)
    c.line(tick, ORANGE, 6)


def bind_parameters(c):
    # Строки параметров привязываются к двум категориям.
    c.rect((10, 16, 46, 80), BLUE, WHITE, 5, 4)
    for y in (32, 48, 64):
        c.line([(20, y), (35, y)], BLUE, 4)
    c.line([(46, 48), (57, 48)], ORANGE, 5)
    c.line([(68, 23), (57, 23), (57, 73), (68, 73)], ORANGE, 5)
    c.rect((66, 13, 86, 33), BLUE, WHITE, 5, 2)
    c.circle((76, 73), 10, BLUE, WHITE, 5)


def assign_cables(c):
    # Маркированный кабель с разделанными жилами.
    c.rect((9, 47, 55, 69), BLUE, WHITE, 5, 5)
    for y, dy in ((51, -14), (58, 0), (65, 14)):
        c.line([(54, y), (63, y), (74, y + dy), (86, y + dy)], BLUE, 4)
        c.line([(80, y + dy), (86, y + dy)], ORANGE, 5)
    c.line([(31, 34), (31, 47)], ORANGE, 4)
    _name_tag(c, (11, 10, 52, 35))


def tray_bypass(c):
    # Вид сбоку — две грани лотка над круглой трубой.
    for y in (0, 13):
        c.line([(9, 48 + y), (20, 48 + y), (36, 20 + y),
                (60, 20 + y), (76, 48 + y), (87, 48 + y)], BLUE, 5)
    c.circle((48, 65), 15, ORANGE, WHITE, 6)


def circuit_load(c):
    # Шкала нагрузки со стрелкой и молнией.
    c.d.arc([11*K, 16*K, 85*K, 90*K], 155, 385, fill=BLUE, width=6*K)
    for angle in range(180, 361, 45):
        a = math.radians(angle)
        c.line([(48 + r * math.cos(a), 53 + r * math.sin(a))
                for r in (25, 33)], BLUE, 4)
    c.line([(48, 53), (68, 40)], ORANGE, 6)
    c.circle((48, 53), 6, None, ORANGE)
    c.polygon([(45, 64), (60, 64), (50, 73), (61, 73),
               (39, 90), (44, 78), (34, 78)], ORANGE)


def engineering(c, mode):
    c.rect((15, 17, 69, 73), r=6)
    for y in (30, 43, 56):
        c.line([(23, y), (58, y)], w=3)
    if mode == 1:
        c.magnifier()
    elif mode == 2:
        c.line([(46, 62), (76, 62), (67, 53)], ORANGE, 5)
        c.line([(76, 76), (46, 76), (55, 85)], ORANGE, 5)
    elif mode == 3:
        c.line([(43, 68), (57, 81), (83, 49)], ORANGE, 7)
    else:
        c.circle((65, 65), 14, ORANGE, w=6)


def family_manager(c):
    c.line([(14, 70), (14, 21), (36, 21), (43, 29), (78, 29), (78, 40)])
    c.polygon([(14, 73), (23, 40), (85, 40), (76, 73)], WHITE, BLUE)
    c.polygon([(37, 51), (55, 42), (73, 51), (73, 70), (55, 80), (37, 70)], ORANGE, BLUE, 4)
    c.line([(37, 51), (55, 60), (73, 51)], BLUE, 4)
    c.line([(55, 60), (55, 79)], BLUE, 4)


def security_check(c):
    c.rect((12, 14, 46, 79), w=5)
    c.line([(20, 27), (38, 27)], w=4)
    for y in (41, 54, 67):
        c.circle((24, y), 3, ORANGE, ORANGE)
    c.magnifier((58, 53), 17, 15)


def security_connections(c):
    c.rect((12, 19, 38, 77), w=5)
    for y in (31, 48, 65):
        c.circle((25, y), 3, ORANGE, ORANGE)
        c.line([(38, y), (52, y), (52, 48), (73, 48)], w=4)
    c.line([(52, 31), (52, 18), (73, 18)], w=4)
    c.line([(52, 65), (52, 78), (73, 78)], w=4)
    for y in (18, 48, 78):
        c.circle((76, y), 8, ORANGE, w=5)


def security_mark(c):
    c.rect((13, 16, 46, 79), w=5)
    c.line([(22, 30), (37, 30)], w=4)
    c.circle((29, 59), 6, ORANGE)
    c.polygon([(43, 41), (60, 41), (84, 65), (65, 84), (43, 61)], fill=ORANGE)
    c.circle((54, 53), 3, BLUE, BLUE)


def security_notes(c):
    c.rect((24, 13, 79, 81), w=5)
    for y in (29, 47, 65):
        c.line([(36, y), (67, y)], w=4)
        c.line([(14, y), (27, y)], ORANGE, w=6)


def security_frame(c):
    c.rect((10, 15, 86, 81), w=4)
    c.line([(10, 29), (86, 29)], w=4)
    c.line([(48, 65), (48, 44), (25, 44), (25, 55)], w=4)
    c.line([(48, 44), (71, 44), (71, 55)], w=4)
    for x, y in ((25, 55), (48, 65), (71, 55)):
        c.rect((x-6, y-6, x+6, y+6), ORANGE, ORANGE)


def absolute_elevation(c):
    # Elevation marker at the centre of a vertical dimension.
    c.line([(14, 17), (41, 17)])
    c.line([(14, 79), (41, 79)])
    c.line([(27, 21), (27, 75)])
    c.line([(19, 30), (27, 21), (35, 30)])
    c.line([(19, 66), (27, 75), (35, 66)])
    c.line([(41, 49), (83, 49)])
    c.polygon([(46, 28), (78, 28), (62, 49)], ORANGE, ORANGE, 3)
    c.line([(62, 54), (62, 63), (82, 63)], ORANGE, 4)


def bottom_elevations(c):
    # Centre of a box, level marker and project datum.
    c.rect((15, 16, 49, 52))
    c.dashed((10, 34), (51, 34), BLUE, w=3)
    c.line([(50, 34), (82, 34)])
    c.polygon([(54, 14), (80, 14), (67, 34)], ORANGE, ORANGE, 3)
    c.line([(13, 78), (82, 78)])
    c.line([(32, 35), (32, 77)], ORANGE, 4)
    c.line([(24, 44), (32, 35), (40, 44)], ORANGE, 4)
    c.line([(24, 68), (32, 77), (40, 68)], ORANGE, 4)
    c.dashed((53, 62), (82, 62), BLUE, w=3)


ICONS = [
    ("Tools.panel/BottomElevations.pushbutton", bottom_elevations),
    ("Tools.panel/AbsoluteElevation.pushbutton", absolute_elevation),
    ("Tools.panel/VisibilityDiagnostics.pushbutton", visibility_diagnostics),
    ("SKUD.panel/InspectSecurity.pushbutton", security_check),
    ("SKUD.panel/BuildSecurityCircuits.pushbutton", security_connections),
    ("SKUD.panel/MarkSecurityDevices.pushbutton", security_mark),
    ("SKUD.panel/CircuitNoteToGeneric.pushbutton", security_notes),
    ("SKUD.panel/BuildSecuritySchematic.pushbutton", security_frame),
    ("ToolsFamilies.panel/LoadFamiliesFromCatalog.pushbutton", family_manager),
    ("Tools.panel/Engineering.pushbutton", lambda c: engineering(c, 0)),
    ("Tools.panel/ScanEngineering.pushbutton", lambda c: engineering(c, 1)),
    ("Tools.panel/SyncEngineering.pushbutton", lambda c: engineering(c, 2)),
    ("Tools.panel/CheckEngineering.pushbutton", lambda c: engineering(c, 3)),
    ("CircuitsSPS.panel/BuildIsolatorCircuitsSPS.pushbutton", isolator_circuits),
    ("CircuitsSPA.panel/CalcLoopLengthsSPA.pushbutton", lambda c: cable_length(c, loop=True)),
    ("SOUE.panel/CalcLoopLengths.pushbutton", lambda c: cable_length(c, loop=True)),
    ("SPS.panel/CalcLoopLengths.pushbutton", lambda c: cable_length(c, loop=True)),
    ("SKUD.panel/CalcSkudLengths.pushbutton", cable_length),
    ("SCS.panel/SetupParameters.pushbutton", bind_parameters),
    ("SKUD.panel/SetupParameters.pushbutton", bind_parameters),
    ("SKUD.panel/AssignCircuitsAndCables.pushbutton", assign_cables),
    ("Tools.panel/TrayBypass.pushbutton", tray_bypass),
    ("ToolsCables.panel/CircuitLoad.pushbutton", circuit_load),
    ("FireBoxes.panel/AddFireBox.pushbutton", fire_enclosure),
    ("SCS.panel/RackLayout.pushbutton", rack_layout),
    ("CircuitsGeneric.panel/CircuitManager.pushbutton", circuit_manager),
    ("Tools.panel/ServiceCircuitGraph.pushbutton", service_graph),
    ("Tools.panel/ServiceCircuitCalculateAndMark.pushbutton", service_mark),
    ("Tools.panel/ARTaskAnnotations.pushbutton", ar_task_annotations),
    ("Schematic.panel/UgoLegends.pushbutton", ugo_legends),
    ("Schematic.panel/TagDetails.pushbutton", tag_details),
    ("ToolsExport.panel/ExportViews.pushbutton", export_views),
    ("ToolsExport.panel/MergePDF.pushbutton", merge_pdf),
    ("Tools.panel/LinkWorksets.pushbutton", link_worksets),
    ("Tools.panel/DatumFilter.pushbutton", datum_filter),
    ("Tools.panel/ModelFilter.pushbutton", model_filter),
    ("Tools.panel/GenericModelToDetailLine.pushbutton", generic_model_to_detail_line),
    ("Tools.panel/GenericModelToLine.pushbutton", detail_line_to_generic_model),
    ("OpeningTasks.panel/ARInterface.pushbutton", ar_opening_tasks),
    ("OpeningTasks.panel/VISInterface.pushbutton", vis_opening_tasks),
    ("Tools.panel/VISBox3D.pushbutton", vis_box_3d),
    ("OpeningTasks.panel/KRInterface.pushbutton", kr_opening_tasks),
    ("FireBoxes.panel/DrawFireBox.pushbutton", draw_fire_enclosure),
    ("FireBoxes.panel/AddInternalTrays.pushbutton", fire_trays),
    ("FireBoxes.panel/MarkInsideFireBox.pushbutton", fire_mark),
    ("FireBoxes.panel/ListFireBoxTrays.pushbutton", fire_tray_list),
    ("ToolsCables.panel/RouteQuantities.pushbutton", route_quantities),
    ("Tools.panel/HideLinkedElements.pushbutton", hide_linked_elements),
    ("Tools.panel/LinkViews.pushbutton", link_views),
    ("_Themes.panel/Help.stack/Language.pushbutton", language),
    ("CircuitsDelete.panel/HighlightNoCircuit.pushbutton", highlight_no_circuit),
    ("SCS.panel/BuildScsSchematic.pushbutton", schematic_scs),
    ("SKUD.panel/BuildSkudSchematic.pushbutton", schematic_skud),
    ("SKUD.panel/AssignSkudRooms.pushbutton", door_room),
    ("CircuitsSPA.panel/BuildLoopCircuitsSPA.pushbutton", loop_circuits),
    ("CircuitsSPS.panel/BuildLoopCircuitsSPS.pushbutton", loop_circuits),
    ("SOUE.panel/BuildLoopCircuits.pushbutton", loop_circuits),
    ("SOT.panel/CameraFov.pushbutton", camera_fov),
    ("SOT.panel/CameraPreviewView.pushbutton", camera_view),
    ("SKUD.panel/InspectSchematicDevices.pushbutton", diag_schematic),
    ("SPS.panel/InspectConnectors.pushbutton", diag_connectors),
    ("_Themes.panel/Help.stack/Feedback.pushbutton", feedback),
    ("_Themes.panel/Actions.stack/Search.pushbutton", ribbon_search),
    ("_Themes.panel/Actions.stack/MyPanels.pushbutton", favorites),
    ("LOI.panel/UpdateLevelName.pushbutton", level_name),
    ("Tools.panel/SpellCheck.pushbutton", spell_check),
    ("Tools.panel/ARLevelSnapshot.pushbutton", ar_levels),
    ("Tools.panel/ARLevelCompare.pushbutton", lambda c: ar_levels(c, compare=True)),
    ("Tools.panel/DocumentationCheck.pushbutton", documentation_check),
    ("Tools.panel/CropView.pushbutton", crop_view),
    ("Tools.panel/Rotate3DView.pushbutton", rotate_3d_view),
    ("Tools.panel/AlignViewRange.pushbutton", align_view_range),
    ("Tools.panel/LevelViews.pushbutton", level_views),
    ("ToolsRooms.panel/FragmentExplication.pushbutton", fragment_explication),
    ("ToolsRooms.panel/UpdateExplication.pushbutton", update_explication),
    ("Tools.panel/DwgToDrafting.pushbutton", dwg_to_drafting),
    ("LOI.panel/CheckLOI.pushbutton", check_loi),
    ("SOUE.panel/PlaceTypicalFloor.pushbutton", soue_floor),
    ("Tools.panel/FopParameters.pushbutton", fop_parameters),
    ("Tools.panel/Greeting.pushbutton", greeting),
    ("SPS.panel/DetectorsToSlab.pushbutton", detectors_to_slab),
    ("SPS.panel/DetectorAccess.pushbutton", detector_access),
    ("Tools.panel/ParkingMarks.pushbutton", parking_marks),
    ("Tools.panel/TagTrays.pushbutton", tag_trays),
    ("ToolsTraySection.panel/TrayConnection.pushbutton", tray_connection),
    ("FireBoxes.panel/AssignTrayWorkset.pushbutton", assign_tray_workset),
    ("Tools.panel/CompareLinkDatums.pushbutton", compare_link_datums),
    ("Tools.panel/TrayOpeningBoxes.pushbutton", tray_opening_boxes),
    ("CircuitsGeneric.panel/WriteLoadName.pushbutton", write_load_name),
    ("CircuitsGeneric.panel/WritePanelName.pushbutton", write_panel_name),
    ("Tools.panel/ChangeClouds.pushbutton", change_clouds),
]


def render(fn):
    c = Canvas()
    fn(c)
    return c


def route_line_tray(c):
    """Route line with the repeated open U-shaped tray symbol."""
    _route_baseline(c, 56)
    for x in (24, 48, 72):
        _route_line(c, [(x - 7, 49), (x - 7, 63), (x + 7, 63), (x + 7, 49)])


def route_line_pipe(c):
    """Route line with the repeated closed hexagonal pipe symbol."""
    _route_baseline(c, 47)
    for x in (24, 48, 72):
        _route_hexagon(c, x, 34, 6)


def route_line_box(c):
    """Route line with the repeated closed rectangular box symbol."""
    _route_baseline(c, 56)
    for x in (24, 48, 72):
        _route_line(c, [(x - 8, 48), (x + 8, 48), (x + 8, 64),
                        (x - 8, 64), (x - 8, 48)])


def route_line_open_pipe(c):
    """Route line with pipe hexagons and diagonal marks crossing the line."""
    _route_baseline(c, 47)
    for x in (24, 48, 72):
        _route_hexagon(c, x, 34, 6)
    for x in (17, 31, 41, 55, 65, 79):
        _route_line(c, [(x - 3, 52), (x + 3, 42)], ORANGE, 2.5)


def _route_line(c, points, color=ROUTE_INK, width=2.5):
    c.line(points, color, width)


def _route_baseline(c, y):
    _route_line(c, [(7, y), (89, y)], ORANGE, 3)


def _route_hexagon(c, cx, cy, radius):
    points = [
        (cx - radius * 0.85, cy - radius * 0.5),
        (cx - radius * 0.85, cy + radius * 0.5),
        (cx, cy + radius),
        (cx + radius * 0.85, cy + radius * 0.5),
        (cx + radius * 0.85, cy - radius * 0.5),
        (cx, cy - radius),
        (cx - radius * 0.85, cy - radius * 0.5),
    ]
    _route_line(c, points, ROUTE_INK, 2.5)


ICONS.extend([
    ("RouteLinesCall.panel/LineInTray.pushbutton", route_line_tray),
    ("RouteLinesData.panel/LineInTray.pushbutton", route_line_tray),
    ("RouteLinesSecurity.panel/LineInTray.pushbutton", route_line_tray),
    ("RouteLinesFire.panel/LineInTray.pushbutton", route_line_tray),
    ("RouteLinesControl.panel/LineInTray.pushbutton", route_line_tray),
    ("RouteLinesCall.panel/LineInPipe.pushbutton", route_line_pipe),
    ("RouteLinesData.panel/LineInPipe.pushbutton", route_line_pipe),
    ("RouteLinesSecurity.panel/LineInPipe.pushbutton", route_line_pipe),
    ("RouteLinesFire.panel/LineInPipe.pushbutton", route_line_pipe),
    ("RouteLinesControl.panel/LineInPipe.pushbutton", route_line_pipe),
    ("RouteLinesCall.panel/LineInBox.pushbutton", route_line_box),
    ("RouteLinesData.panel/LineInBox.pushbutton", route_line_box),
    ("RouteLinesSecurity.panel/LineInBox.pushbutton", route_line_box),
    ("RouteLinesFire.panel/LineInBox.pushbutton", route_line_box),
    ("RouteLinesControl.panel/LineInBox.pushbutton", route_line_box),
    ("RouteLinesCall.panel/LineInPipeOpen.pushbutton", route_line_open_pipe),
    ("RouteLinesData.panel/LineInPipeOpen.pushbutton", route_line_open_pipe),
    ("RouteLinesSecurity.panel/LineInPipeOpen.pushbutton", route_line_open_pipe),
    ("RouteLinesFire.panel/LineInPipeOpen.pushbutton", route_line_open_pipe),
    ("RouteLinesControl.panel/LineInPipeOpen.pushbutton", route_line_open_pipe),
])


def route_access_zone(c):
    # Cable tray cross section with a dashed volume above its open top.
    c.line([(22, 53), (22, 75), (74, 75), (74, 53)], BLUE, 5)
    for a, b in [((22, 48), (22, 23)), ((22, 23), (74, 23)),
                 ((74, 23), (74, 48)), ((22, 48), (74, 48))]:
        c.dashed(a, b, ORANGE, w=3)


ICONS.append(("FireBoxes.panel/AccessZones.pushbutton", route_access_zone))


def main(argv):
    if "--preview" in argv:
        out = argv[argv.index("--preview") + 1]
        sheet = Image.new("RGB", (len(ICONS) * 110, 110), (255, 255, 255))
        for i, (_, fn) in enumerate(ICONS):
            im = render(fn).im.resize((96, 96), Image.LANCZOS)
            sheet.paste(im, (i * 110 + 7, 7), im)
        sheet.save(out)
        return
    for rel, fn in ICONS:
        folder = os.path.join(TAB, *rel.split("/"))
        render(fn).save(os.path.join(folder, "icon.png"))
        dark = os.path.join(folder, "icon.dark.png")
        if os.path.exists(dark):
            os.remove(dark)
    subprocess.check_call([sys.executable, os.path.join(HERE, "restyle_icons.py")])


if __name__ == "__main__":
    main(sys.argv[1:])
