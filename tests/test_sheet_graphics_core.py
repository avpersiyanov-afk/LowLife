# -*- coding: utf-8 -*-

from lowlife.sheet_graphics_core import Graphics, find_contact, shape, uncertain_contact


REGION = (0, 0, 10, 10)


def test_overlapping_envelopes_of_separate_strokes_are_clear():
    first = shape(((1, 1), (8, 8)), width=0.1)
    second = shape(((1, 3), (8, 10)), width=0.1)
    assert find_contact([first], [second], REGION) is None


def test_strokes_cross_or_overlap_by_their_printed_width():
    horizontal = shape(((1, 4), (7, 4)), width=0.2)
    vertical = shape(((3, 1), (3, 8)), width=0.05)
    parallel = shape(((1, 4.12), (7, 4.12)), width=0.1)
    separate = shape(((1, 4.17), (7, 4.17)), width=0.1)
    assert find_contact([horizontal], [vertical], REGION)
    assert find_contact([horizontal], [parallel], REGION)
    assert find_contact([horizontal], [separate], REGION) is None


def test_crossing_outside_the_candidate_rectangle_is_ignored():
    first = shape(((0, 2), (10, 2)), width=0.1)
    second = shape(((0, 4), (10, 0)), width=0.1)
    assert find_contact([first], [second], (0, 0, 4, 4)) is None
    assert find_contact([first], [second], (4, 1, 6, 3))


def test_filled_region_intersects_a_short_stroke_entirely_inside():
    fill = shape(((2, 2), (8, 2), (8, 6), (2, 6)), filled=True)
    line = shape(((3, 4), (7, 4)), width=0.1)
    assert find_contact([fill], [line], (4, 3, 6, 5))


def test_uncaptured_text_area_has_to_meet_graphics_on_the_other_view():
    text = Graphics((), ((4, 4, 6, 6),))
    empty_margin = Graphics([shape(((2, 3), (8, 3)), width=0.1)], ())
    through_text = Graphics([shape(((2, 5), (8, 5)), width=0.1)], ())
    assert not uncertain_contact(text, empty_margin, REGION)
    assert uncertain_contact(text, through_text, REGION)
    assert find_contact(text.shapes, through_text.shapes, REGION) is None
