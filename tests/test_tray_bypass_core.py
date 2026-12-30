import pytest

from lowlife.tray_bypass_core import automatic_routes, plan_bypass, route_crossing
from lowlife.tray_connection_core import slope_angle_deg


@pytest.mark.parametrize("height,trim,expected", [(50, 27.8, 395.6), (100, 48.5, 537)])
def test_cut_includes_bend_trims_and_keeps_clear_straight_over_pipe(height, trim, expected):
    pipe = dict(start=4900, end=4920, mode="vertical", vertical_min=-10, vertical_max=10)
    angle, points = next(automatic_routes(
        (0, 0, 0), (10000, 0, 0), (0, 1, 0), [pipe], 150, 50, height / 2.,
        measure=lambda a: {"vertical": (trim, 2 * trim)}))
    assert angle == 45
    assert points[4][0] - points[1][0] == pytest.approx(expected)
    assert points[3][0] - points[2][0] - 2 * trim == pytest.approx(120 + height)


def test_short_ramps_use_shallower_bends_without_lifting_tray_further():
    pipe = dict(start=4900, end=4920, mode="vertical", vertical_min=-10, vertical_max=10)
    trims = {45: (89.9, 179.8), 60: (123.4, 246.7), 30: (59.9, 119.9)}
    angle, points = next(automatic_routes(
        (0, 0, 0), (10000, 0, 0), (0, 1, 0), [pipe], 150, 50, 100,
        measure=lambda a: {"vertical": trims[a]}))
    assert angle == 30
    assert abs(points[2][2]) == 160
    assert points[4][0] - points[1][0] == pytest.approx(994.05626, abs=.01)


def test_bend_trim_cannot_consume_end_of_tray():
    pipe = dict(start=270, end=290, mode="vertical", vertical_min=-10, vertical_max=10)
    assert not list(automatic_routes(
        (0, 0, 0), (10000, 0, 0), (0, 1, 0), [pipe], 150, 50, 50,
        measure=lambda a: {"vertical": (50, 100)}))


def test_neighbouring_pipes_share_cut_when_inner_bends_would_overlap():
    pipes = [dict(start=x, end=x + 20, mode="vertical", vertical_min=-10, vertical_max=10)
             for x in (4000, 4520)]
    routes = list(automatic_routes(
        (0, 0, 0), (10000, 0, 0), (0, 1, 0), pipes, 150, 50, 50,
        measure=lambda a: {"vertical": (48.5, 97)} if a == 45 else None))
    assert routes
    points = routes[0][1]
    assert len(points) == 6
    assert points[4][0] - points[1][0] == pytest.approx(1057)


def test_automatic_routes_try_nearest_then_opposite_before_changing_angle():
    pipe = dict(start=4, end=5, mode="vertical", vertical_min=-.2, vertical_max=.5)
    routes = list(automatic_routes((0, 0, 0), (10, 0, 0), (0, 1, 0),
                                   [pipe], .2, .05, .1))
    assert [angle for angle, _ in routes[:2]] == [45, 45]
    assert routes[0][1][2][2] < 0 < routes[1][1][2][2]
    assert len(set(tuple(points) for _, points in routes)) == len(routes)
    for angle, points in routes:
        assert slope_angle_deg(points[1], points[2]) == pytest.approx(angle)


def test_automatic_routes_skip_angles_that_do_not_fit():
    riser = dict(start=.55, end=1, perp_min=-.2, perp_max=.2)
    args = ((0, 0, 0), (10, 0, 0), (0, 1, 0))
    angle, points = next(automatic_routes(*args + ([riser], .2, .05, .1)))
    assert angle == 60
    assert 0 < points[1][0] < points[2][0]
    for hits in ([], [dict(riser, start=.15)]):
        assert not list(automatic_routes(*args + (hits, .2, .05, .1)))


def test_automatic_routes_choose_sides_independently_for_separate_groups():
    riser = dict(start=3, end=4, perp_min=-.2, perp_max=.1)
    other = dict(start=7, end=8, perp_min=-.1, perp_max=.2)
    routes = [p for a, p in automatic_routes(
        (0, 0, 0), (12, 0, 0), (0, 1, 0), [riser, other], .2, .05, .1)
              if a == 45]
    assert routes[0][2][1] > 0 > routes[0][6][1]
    assert len(set((p[2][1], p[6][1]) for p in routes)) == 4


@pytest.mark.parametrize("sign", [-1, 1])
def test_horizontal_pipe_hits_tray_edge_and_gets_two_ramps(sign):
    hit = route_crossing((5, -2, .14), (5, 2, .14), (.2, 0, .2),
                         10, .4, .1, 3)
    assert hit["mode"] == "vertical"
    route = plan_bypass((0, 0, 3), (10, 0, 3), (0, 1, 0), [hit], .2, .05,
                        tray_half_height=.05, vertical_side=sign, angle_deg=30)
    assert len(route) == 6
    assert (route[2][2] - 3) * sign > 0
    assert route[2][2] == route[3][2]
    for i in (1, 3):
        assert slope_angle_deg(route[i], route[i+1]) == pytest.approx(30)
    assert route_crossing((5, -2, .16), (5, 2, .16), (.2, 0, .2),
                          10, .4, .1, 3) is None


@pytest.mark.parametrize("sign", [-1, 1])
def test_risers_group_on_rotated_tray(sign):
    hits = [route_crossing((x, 0, -5), (x, 0, 5), (.2, .2, 0),
                           10, .4, .1, 3) for x in (4, 4.4)]
    assert all(hit["mode"] == "side" for hit in hits)
    route = plan_bypass((0, 0, 3), (0, 10, 3), (-1, 0, 0), hits, .2, .05,
                        horizontal_side=sign, angle_deg=45)
    assert len(route) == 6
    assert route[2][0] == pytest.approx(-sign * .35)
    assert all(p[2] == 3 for p in route)
    assert all(a[1] < b[1] for a, b in zip(route, route[1:]))


def test_reject_short_end_and_overlapping_mixed_ramps():
    riser = dict(start=4, end=5, perp_min=-.2, perp_max=.2)
    pipe = dict(start=5.1, end=6, mode="vertical", vertical_min=-.2, vertical_max=.2)
    for hits in ([dict(riser, start=.15)], [riser, pipe]):
        with pytest.raises(ValueError):
            plan_bypass((0, 0, 0), (10, 0, 0), (0, 1, 0), hits, .2, .05,
                        tray_half_height=.05, angle_deg=45)


def test_plan_bypass_uses_free_side_and_preserves_endpoints():
    route = plan_bypass(
        (0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 6.0, "perp_min": -0.5, "perp_max": 0.5}],
        0.25, 0.1)
    assert route[0] == (0.0, 0.0, 0.0)
    assert route[-1] == (10.0, 0.0, 0.0)
    assert route[2][1] > 0.0
    assert route[2][1] == route[3][1]


def test_plan_bypass_merges_overlapping_crossings():
    route = plan_bypass(
        (0.0, 0.0, 0.0), (20.0, 0.0, 0.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 8.0, "perp_min": -0.2, "perp_max": 0.2},
         {"start": 7.0, "end": 12.0, "perp_min": -0.4, "perp_max": 0.4}],
        0.25, 0.1)
    assert len(route) == 6
    assert route[1][0] == 3.9
    assert route[4][0] == 12.1


def test_plan_bypass_without_crossings_is_unchanged():
    assert plan_bypass((0, 0, 0), (2, 0, 0), (0, 1, 0), [], 0.2, 0.1) == [
        (0, 0, 0), (2, 0, 0)]


def test_tray_crossing_uses_vertical_detour():
    route = plan_bypass(
        (0.0, 0.0, 2.0), (10.0, 0.0, 2.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 6.0, "mode": "vertical",
          "vertical_min": 1.0, "vertical_max": 3.0}],
        0.25, 0.1, tray_half_height=0.25)
    assert route[2][2] > 2.0
    assert route[2][2] == route[3][2]


def test_nearby_crossings_are_one_detour_group():
    route = plan_bypass(
        (0.0, 0.0, 0.0), (15.0, 0.0, 0.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 5.0, "perp_min": -0.2, "perp_max": 0.2},
         {"start": 5.4, "end": 6.0, "perp_min": -0.2, "perp_max": 0.2}],
        0.25, 0.1)
    assert len(route) == 6
    assert route[1][0] == 3.9
    assert route[4][0] == 6.1


def test_horizontal_side_can_be_forced_to_right():
    route = plan_bypass(
        (0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 6.0, "perp_min": -0.5, "perp_max": 0.5}],
        0.25, 0.1, horizontal_side=-1)
    assert route[2][1] < 0.0


def test_vertical_side_can_be_forced_below():
    route = plan_bypass(
        (0.0, 0.0, 2.0), (10.0, 0.0, 2.0), (0.0, 1.0, 0.0),
        [{"start": 4.0, "end": 6.0, "mode": "vertical",
          "vertical_min": 1.0, "vertical_max": 3.0}],
        0.25, 0.1, tray_half_height=0.25, vertical_side=-1)
    assert route[2][2] < 2.0



def test_column_and_overhead_pipes_need_separate_horizontal_and_vertical_bends():
    pipes = [dict(mode="vertical", start=1432, end=2120, vertical_min=-71, vertical_max=21)]
    upper = [dict(mode="vertical", start=a, end=b, vertical_min=lo, vertical_max=hi)
             for a, b, lo, hi in [(1029, 1207, 41, 202), (1322, 1450, 30, 141),
                                  (1803, 1981, 96, 257), (3093, 3211, 71, 179)]]
    column = dict(mode="side", start=1658, end=2611, perp_min=8, perp_max=963)
    routes = automatic_routes((0, 0, 0), (0, 4480, 0), (-1, 0, 0), pipes,
                              50, 50, 25, columns=[column], nearby=upper,
                              measure=lambda angle: {"vertical": (28, 56), "side": (49, 98)})
    angle, points = next((a, p) for a, p in routes if len(p) == 10 and p[4][2] > 0)
    assert angle == 45
    assert len(points) == 10
    assert points[0] == (0, 0, 0) and points[-1] == (0, 4480, 0)
    assert all(p[0] == 92 for p in points[2:8])
    assert points[4][2] == points[5][2] == 332
    assert points[4][1] < 1029 and 2120 < points[5][1] < 3093
    assert all(a[1] < b[1] and (a[0] == b[0] or a[2] == b[2])
               for a, b in zip(points, points[1:]))
