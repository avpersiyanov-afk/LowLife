# -*- coding: utf-8 -*-
import math

import pytest

from lowlife import access_zones_core as core
from lowlife.fire_boxes_core import frame

START = (0, 0, 0)
END = (1000, 0, 0)
RIGHT, UP = frame(START, END)


def test_horizontal_tray_has_150mm_over_full_width_and_length():
    points, direction, depth = core.zone_profile(START, END, RIGHT, UP, 600, 300, tray_depth=150)
    assert sorted(set(p[0] for p in points)) == [0, 1000]
    assert sorted(set(p[1] for p in points)) == [-300, 300]
    assert all(p[2] == 150 for p in points)
    assert direction == (0, 0, 1)
    assert depth == 150


def test_sloped_tray_zone_is_still_150mm_vertically_above_top():
    end = (1000, 0, 1000)
    right, up = frame(START, end)
    points, direction, depth = core.zone_profile(START, end, right, up, 600, 300, tray_depth=150)
    assert points[0][2] == pytest.approx(150 / math.sqrt(2))
    assert points[-1][2] - points[0][2] == pytest.approx(1000)
    assert direction == (0, 0, 1)
    assert depth == 150


@pytest.mark.parametrize("side, axis, low, high", [
    ("right", 1, -900, -300), ("left", 1, 300, 900),
    ("top", 2, 150, 450), ("bottom", 2, -450, -150),
])
def test_osk_zone_is_flush_and_same_size(side, axis, low, high):
    points, direction, depth = core.zone_profile(START, END, RIGHT, UP, 600, 300, side=side)
    assert sorted(set(p[axis] for p in points)) == [low, high]
    assert direction == (1, 0, 0)
    assert depth == 1000


def test_unselected_and_degenerate_zones_are_not_created():
    top = (0, 0, 1000)
    right, up = frame(START, top)
    assert core.zone_profile(START, top, right, up, 600, 300, tray_depth=150) is None
    assert core.zone_profile(START, END, RIGHT, UP, 0, 300, side="bottom") is None
    assert core.zone_profile(START, END, RIGHT, UP, 600, 300) is None


def test_explicit_osk_face_survives_automated_rebuild_of_same_element():
    assert core.service_face("bottom", [("right", True)]) == ("right", True)
    assert core.service_face("bottom", [("right", False)]) == ("bottom", False)
    assert core.service_face("left", [("right", True)], True) == ("left", True)
    assert core.service_face(None, [("right", False)]) == ("right", False)
    assert core.service_face(None, []) == (None, False)
