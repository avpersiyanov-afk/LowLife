# -*- coding: utf-8 -*-
"""Signed tray fitting measurements. Planning examples use millimetres."""
import math
from types import SimpleNamespace as Obj

import pytest

from lowlife import tray_bypass_core as core
from test_tray_bypass_transactions import trial


PIPE = dict(mode="vertical", start=3000, end=3100, vertical_min=-25, vertical_max=25)
RISER = dict(mode="side", start=6800, end=6900, perp_min=-25, perp_max=25)
UP, DOWN, LEFT, RIGHT = ("vertical", 1), ("vertical", -1), ("side", 1), ("side", -1)


def routes(measure, hits=(PIPE,), width=300, height=100):
    return core.automatic_routes((0, 0, 0), (10000, 0, 0), (0, 1, 0),
                                 hits, width / 2., 50, height / 2., measure=measure)


@pytest.mark.parametrize("hit,keys,axis", [(PIPE, (UP, DOWN), 2), (RISER, (LEFT, RIGHT), 1)])
@pytest.mark.parametrize("width,height", [(100, 50), (300, 100), (450, 150), (600, 200)])
def test_asymmetric_bends_use_route_sign_and_both_bridge_ends(hit, keys, axis, width, height):
    trims = {keys[0]: (15, 20, 30, 40, 35, 18), keys[1]: (14, 33, 12, 24, 21, 17)}
    paths = list(routes(lambda a: trims if a == 45 else None, [hit], width, height))
    assert len(paths) == 2
    half = (height if axis == 2 else width) / 2.
    for (angle, points), key in zip(paths, keys):
        assert angle == 45
        assert points[2][axis] == key[1] * (half + 75)
        assert points[2][0] + trims[key][2] == pytest.approx(hit["start"] - 50 - half)
        assert points[3][0] - trims[key][3] == pytest.approx(hit["end"] + 50 + half)
        assert (points[0], points[-1]) == ((0, 0, 0), (10000, 0, 0))


@pytest.mark.parametrize("bad", [None, (10,), (None, 0), (float("nan"), 1),
                                 (1, float("inf")), (-1, 1), (10, 140, 8, 8, 1, 10),
                                 (10, 1, 8, 8, 140, 10)])
def test_failed_or_short_probe_skips_one_sign_only(bad):
    paths = list(routes(lambda a: {UP: bad, DOWN: (10, 20)} if a == 45 else None))
    assert len(paths) == 1
    assert paths[0][0] == 45 and paths[0][1][2][2] < 0


def test_missing_mode_does_not_get_zero_trims_or_drop_an_obstacle():
    calls = []

    def measure(angle):
        calls.append(angle)
        return {45: {UP: (10, 5)}, 60: {UP: None, DOWN: None, LEFT: (10, 5)},
                30: {DOWN: (20, 30), RIGHT: (10, 20)}}[angle]

    angle, points = next(routes(measure, [PIPE, RISER]))
    assert calls == [45, 60, 30] and angle == 30
    assert len(points) == 10 and points[2][2] < 0 and points[6][1] < 0


def test_all_failed_is_distinct_from_no_fittings():
    calls = []
    assert not list(routes(lambda a: calls.append(a) or {UP: None, DOWN: None}))
    assert calls == [45, 60, 30, 15]
    assert list(routes(lambda a: {})) == list(routes(None))


@pytest.mark.parametrize("start,large", [(280, (75, 5, 5, 5, 5, 1)),
                                         (9620, (1, 5, 5, 5, 5, 75))])
def test_outer_stock_is_checked_at_the_correct_end(start, large):
    hit = dict(PIPE, start=start, end=start + 100)
    paths = list(routes(lambda a: {UP: large, DOWN: large[::-1]} if a == 45 else None, [hit]))
    assert len(paths) == 1 and paths[0][1][2][2] < 0


def test_different_signs_can_share_short_intermediate_stock():
    # 430 mm between protected intervals. Only + exit followed by - entry fits.
    hits = [PIPE, dict(PIPE, start=3630, end=3730)]
    trims = {UP: (130, 50, 130, 10, 50, 10), DOWN: (10, 50, 10, 130, 50, 130)}
    paths = list(routes(lambda a: trims if a == 45 else None, hits))
    assert len(paths) == 1
    points = paths[0][1]
    assert len(points) == 10 and points[2][2] > 0 > points[6][2]
    assert points[5][0] - points[4][0] - 20 == pytest.approx(40)


def test_failed_sign_not_used_to_split_close_groups():
    hits = [PIPE, dict(PIPE, start=3600, end=3700)]
    paths = list(routes(lambda a: {UP: None, DOWN: (80, 60)} if a == 45 else None, hits))
    assert len(paths) == 1 and len(paths[0][1]) == 6 and paths[0][1][2][2] < 0


def test_signed_candidates_keep_cost_order_and_four_route_limit():
    hits = [dict(PIPE, start=x, end=x + 100, vertical_max=i * 10)
            for i, x in enumerate((2000, 5000, 8000), 1)]
    paths = list(routes(lambda a: {UP: (20, 10), DOWN: (10, 20)}, hits))
    assert [a for a, _ in paths] == [45] * 4 + [60] * 4 + [30] * 4 + [15] * 4
    costs = [sum(abs(p[i][2]) for i in (2, 6, 10)) for _, p in paths[:4]]
    assert costs == sorted(costs)


class XYZ(tuple):
    def __new__(cls, x, y, z):
        return tuple.__new__(cls, (x, y, z))

    def Multiply(self, n):
        return XYZ(*(x * n for x in self))

    def Add(self, other):
        return XYZ(*(x + y for x, y in zip(self, other)))

    def Subtract(self, other):
        return self.Add(other.Multiply(-1))

    def DistanceTo(self, other):
        return math.sqrt(sum(x * x for x in self.Subtract(other)))


XYZ.BasisZ = XYZ(0, 0, 1)


@pytest.fixture
def probe(trial):
    doc, build = trial
    api = build.__globals__
    db, fire = api["DB"], api["fire_boxes"]
    db.XYZ = XYZ
    curve = Obj(Direction=XYZ(1, 0, 0), Evaluate=lambda *args: XYZ(0, 0, 0))
    tray = Obj(Location=Obj(Curve=curve), Width=.5, Height=.25, GetTypeId=lambda: 2)
    kind = Obj(IsWithFitting=True)
    state = Obj(doc=doc, api=api, tray=tray, kind=kind, build=build, log=[], probes=[],
                failed={}, rollback=None, measure=api["_measure_bends"])
    doc.GetElement = lambda key: {1: tray, 2: kind}[key]
    doc.Regenerate = lambda: None
    api["_side_vector"] = lambda t: XYZ(0, 1, 0)
    fire.coords = tuple

    class ProbeTransaction(db.Transaction):
        def Start(self):
            state.log.append("start")
            return super().Start()

        def RollBack(self):
            state.log.append("rollback")
            super().RollBack()
            return state.rollback or self.status

        def Dispose(self):
            state.log.append("dispose")
            super().Dispose()

    db.Transaction = ProbeTransaction

    def fail(stage):
        failed_stage, error = state.failed.get(state.key, (None, None))
        if stage == failed_stage:
            raise error("probe failure")

    def create(document, original, points):
        assert original is tray and document.tray == "original"
        document.tray = "temporary"
        pts = [XYZ(*p) for p in points]
        dy, dz = pts[2].Subtract(pts[1])[1:]
        state.key = ("side" if dy else "vertical", 1 if (dy or dz) > 0 else -1)
        state.probes.append((state.key, pts[0].DistanceTo(pts[1])))
        fail("create")
        n = .01 if state.key[1] == 1 else .02
        legs = []
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            left, right = [(0, 1), (0, 2), (3, 4), (0, 5), (6, 0)][i]
            ends = (a.Add(XYZ(left * n, 0, 0)), b.Subtract(XYZ(right * n, 0, 0)))
            leg = Obj(Length=a.DistanceTo(b) - (left + right) * n,
                      GetEndPoint=lambda j, pair=ends: (fail("read"), pair[j])[1])
            legs.append(Obj(Location=Obj(Curve=leg)))
        return legs

    api["_create_segments"] = create
    fire.join = lambda *args: fail("join")
    return state


@pytest.mark.parametrize("stage", ["create", "join", "read"])
@pytest.mark.parametrize("bad", [UP, DOWN, LEFT, RIGHT])
def test_each_probe_is_isolated_and_returns_its_own_six_trims(probe, stage, bad):
    probe.failed[bad] = (stage, ValueError)
    result = probe.measure(probe.doc, 1, ["vertical", "side"], 45)
    assert [key for key, _ in probe.probes] == [UP, DOWN, LEFT, RIGHT]
    assert probe.log == ["start", "rollback", "dispose"] * 4
    assert result[bad] is None and probe.doc.tray == "original"
    for key in {UP, DOWN, LEFT, RIGHT} - {bad}:
        n = .01 if key[1] == 1 else .02
        assert result[key] == pytest.approx(tuple(i * n for i in range(1, 7)))


def test_missing_pyrevit_command_context_does_not_stop_retry(probe, monkeypatch):
    from pyrevit import script

    def missing_context():
        raise TypeError("argument of type 'NoneType' is not iterable")

    monkeypatch.setattr(script, "get_logger", missing_context)
    probe.failed[UP] = ("join", ValueError)
    angle, points = next(routes(lambda a: probe.measure(probe.doc, 1, ["vertical"], a)))
    assert angle == 45 and points[2][2] < 0
    assert probe.log == ["start", "rollback", "dispose"] * 2


def test_stock_recalculated_for_current_width_height_and_fitting_type(probe):
    for w, h in [(.2, .1), (2., .1), (.4, 1.)]:
        probe.tray.Width, probe.tray.Height = w, h
        probe.measure(probe.doc, 1, ["side"], 30)
        assert probe.probes[-1][1] == pytest.approx(max(8 * max(w, h), 1500. / 304.8))
    probe.kind.IsWithFitting = False
    assert probe.measure(probe.doc, 1, ["side"], 30) == {}
    assert len(probe.probes) == 6 and len(probe.log) == 18


@pytest.mark.parametrize("error", [KeyboardInterrupt, ArithmeticError, SystemError,
                                   BufferError, PermissionError, ReferenceError])
def test_fatal_probe_does_not_try_another_direction_or_angle(probe, error):
    probe.failed[UP] = ("join", error)
    with pytest.raises(error):
        next(routes(lambda a: probe.measure(probe.doc, 1, ["vertical"], a)))
    assert probe.log == ["start", "rollback", "dispose"]
    assert probe.doc.tray == "original"


def test_incomplete_rollback_stops_even_after_local_failure(probe):
    probe.failed[UP] = ("create", ValueError)
    probe.rollback = "pending"
    with pytest.raises(RuntimeError):
        probe.measure(probe.doc, 1, ["vertical"], 45)
    assert probe.log == ["start", "rollback", "dispose"]


def test_probe_then_rejected_build_then_opposite_sign_at_same_angle(probe):
    calls = []

    def measure(angle):
        calls.append(angle)
        return probe.measure(probe.doc, 1, ["vertical"], angle)

    def replace(doc, tray, points, sources):
        assert doc.tray == "original" and sources == ["strict"]
        doc.tray = points[2][2]
        doc.attempts.append(doc.tray)
        if doc.tray > 0:
            raise ValueError("clash")
        return [tray]

    probe.api["_replace_route"] = replace
    assert probe.build(probe.doc, 1, routes(measure), ["strict"]) == [probe.tray]
    assert calls == [45] and probe.doc.attempts == [125, -125]
    assert probe.log == ["start", "rollback", "dispose"] * 3 + ["start", "dispose"]


@pytest.mark.parametrize("failure", ["start", "end", "collision"])
def test_real_replacement_preserves_both_external_connections_on_retry(trial, failure):
    doc, build = trial
    api, db = build.__globals__, build.__globals__["DB"]
    fire = api["fire_boxes"]
    db.XYZ = XYZ
    db.Line = Obj(CreateBound=lambda a, b: (a, b))
    db.ConnectorType = Obj(End="end")
    api["_replace_route"] = doc.replace
    api["_id_int"] = int
    original = Obj(Id=1, Location=Obj(Curve="original"))
    left, right = [Obj(Owner=Obj(Id=i), ConnectorType="end") for i in (101, 102)]
    links = {1: left, 5: right}
    doc.GetElement = lambda key: original
    doc.Regenerate = lambda: None
    checked = []

    class ConnectedTransaction(db.Transaction):
        def Start(self):
            assert links == {1: left, 5: right} and original.Location.Curve == "original"
            return super().Start()

        def RollBack(self):
            links.clear()
            links.update({1: left, 5: right})
            original.Location.Curve = "original"
            return super().RollBack()

    db.Transaction = ConnectedTransaction

    def connector(el, point):
        key = 1 if point[0] == 0 else (5 if el is original else el.Id + 10)
        return Obj(Owner=el, AllRefs=[links[key]] if key in links else [],
                   IsConnectedTo=lambda ref: links.get(key) is ref,
                   DisconnectFrom=lambda ref: links.pop(key),
                   ConnectTo=lambda ref: links.update({key: ref}) if not (
                       doc.tray > 0 and failure == "end") else None)

    def create(document, tray, points):
        assert 5 not in links
        document.tray = points[1][2]
        document.attempts.append(document.tray)
        if document.tray > 0 and failure == "start":
            links.pop(1)
        return [Obj(Id=i) for i in range(2, 6)]

    def check(elements, sources):
        assert links == {1: left, 15: right}
        assert [el.Id for el in elements[:5]] == list(range(1, 6))
        assert {el.Id for el in elements[5:]} == {12, 13, 14, 15}
        assert sources == ["host", "link"]
        checked.append(doc.tray)
        if doc.tray > 0:
            raise ValueError("clash")

    fire.nearest_connector = connector
    fire.join = lambda d, pair, p: Obj(Id=10 + pair[1].Id, pair=pair)
    fire.fitting_members = lambda f: {f.Id: f}
    fire.connected_curves = lambda f, members: {el.Id: el for el in f.pair}
    api["_create_segments"], api["_check_route"] = create, check
    candidates = routes(lambda a: {UP: (20, 10), DOWN: (10, 20)} if a == 45 else None)
    result = build(doc, 1, candidates, ["host", "link"])
    assert doc.attempts == [125, -125] and result[0] is original
    assert checked == ([125, -125] if failure == "collision" else [-125])
    assert links == {1: left, 15: right}


def test_local_join_failure_still_yields_a_mixed_45_degree_route(probe):
    probe.failed = {UP: ("join", ValueError), RIGHT: ("create", ValueError)}
    calls = []

    def measure(angle):
        calls.append(angle)
        return probe.measure(probe.doc, 1, ["vertical", "side"], angle)

    angle, points = next(routes(measure, [PIPE, RISER]))
    assert angle == 45 and calls == [45]
    assert points[2][2] < 0 and points[6][1] > 0
    assert probe.log == ["start", "rollback", "dispose"] * 4
    assert probe.doc.tray == "original"


def test_rejected_transaction_start_is_fatal(probe):
    probe.api["DB"].Transaction.Start = lambda tx: probe.log.append("reject") or "error"
    with pytest.raises(RuntimeError):
        probe.measure(probe.doc, 1, ["vertical"], 45)
    assert probe.log == ["reject", "dispose"] and not probe.probes
