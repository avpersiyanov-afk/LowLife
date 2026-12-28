# -*- coding: utf-8 -*-
import pytest
from lowlife import skud_security_core as core
from lowlife import skud_security_layout as layout


def device(num, role, count=2, wire=u""):
    return core.Device(num, u"Семейство", role, count, wire, u"B")


def rule(role, family=u"", name=u""):
    return core.Rule(role, family, name, u"УГО", role, u"", u"")


def test_order_shared_detector_and_dual_release():
    items = [device(3, core.DETECTOR), device(2, core.INTERCOM),
             device(5, core.RELEASE_BUTTON), device(7, core.EXIT_BUTTON),
             device(6, core.RELEASE_BUTTON), device(1, core.READER),
             device(8, core.DETECTOR), device(4, core.LOCK)]
    plans = core.connection_plan(items, {4: 5}, True)
    assert [p.ports for p in plans] == [
        [(1, 1)], [(2, 1)], [(2, 2)], [(7, 1)], [(7, 2)], [(3, 1), (8, 1)],
        [(4, 1), (5, 1)], [(5, 2), (6, 2)]]
    assert [p.pair for p in plans] == [None, 2, 2, 7, 7, None, None, None]
    assert plans[-1].wire == u"B"
    assert len(core.connection_plan(items, {}, False)) == 7


def test_auto_pair_and_conductor_conflict():
    plans = core.connection_plan([device(4, None), device(9, None, 1)], {}, False)
    assert [p.pair for p in plans] == [4, 4, None]
    with pytest.raises(ValueError):
        core.connection_plan([device(1, core.DETECTOR, wire=u"A"),
                              device(2, core.DETECTOR, wire=u"C")], {}, False)


def test_numeric_suffixes():
    assert core.adjacent(u"П.1-09", u"П.1-10")
    assert not core.adjacent(u"П.1-09", u"П.2-10")
    assert not core.adjacent(u"П.1-09", u"П.1-11")
    assert not core.adjacent(None, u"1")


def test_address_by_access_point_not_by_circuit():
    rows = [(1, u"Д1", [(7, "Z"), (8, "B")]), (2, u"Д1", [(8, "B")]),
            (3, u"Д2", [(10, "Z")])]
    addresses, loads = core.address_plan("A", rows)
    assert addresses == {7: "A.1", 8: "A.1", 10: "A.2"}
    assert loads == {1: "B.A.1; Z.A.1", 2: "B.A.1", 3: "Z.A.2"}
    with pytest.raises(ValueError):
        core.address_plan("A", rows + [(4, "X", [(7, "Z")])])
    with pytest.raises(ValueError):
        core.address_plan("A", rows + [(4, "", [(9, "Z")])])


def test_blank_notes_by_designation_count_each_device_once():
    rows = [(1, "", [(1, "X")]), (2, "", [(1, "X")]), (3, "", [(2, "X"), (3, "Y")])]
    assert core.address_plan("B", rows)[0] == {1: "B.1", 2: "B.2", 3: "B.1"}


def test_line_operations_keep_other_values():
    assert core.note_lines("A\nAB", "A", False) == "A\nAB"
    assert core.note_lines("A\nAB\nA", "A", True) == "AB"
    assert core.note_lines("", u"Вход", False) == u"Вход"
    assert core.note_lines("A\r\nB", "C", True) == "A\r\nB"
    for bad in [" ", "A\nB"]:
        with pytest.raises(ValueError):
            core.note_lines("B", bad, False)


def test_rule_specificity_and_duplicate():
    default = rule(core.LOCK, u"Замок")
    special = rule(core.RELEASE_BUTTON, u"Замок", u"Кнопка")
    rules = core.index_rules([default, special])
    assert core.find_rule(rules, u"замок ", u"КНОПКА") == special
    assert core.find_rule(rules, u"замок", "") == default
    assert core.find_rule(rules, "X", "") is None
    with pytest.raises(ValueError):
        core.index_rules([default, default])


def test_room_merge_preserves_box_per_lock_and_offsets():
    rules = core.index_rules([rule(core.BOX), rule(core.RELAY)])
    layouts = []
    for i in [1, 2]:
        ctrl = [layout.symbol(rule(core.CONTROLLER), 0, 0)] if i == 2 else []
        items, lines = layout.block({i: (i, rule(core.LOCK))}, {5: [i]}, rules, ctrl)
        layouts.append(layout.GroupLayout("A", items, lines, [(0, "X")] if not ctrl else [], 77))
    merged, = layout.merge_layouts_by_room(layouts)
    assert merged.frame_width_mm == 157
    assert [(i.x, i.source) for i in merged.placements if i.role == core.BOX] == [(10, 2), (90, 1)]
    assert merged.controller_notes == [(80, "X")]
    assert merged.line_specs[len(lines)][1][0][0] == (82.5, 2.5)


def test_detector_layout_prefers_shared_circuit_and_no_duplicates():
    rules = core.index_rules([rule(core.BOX)])
    devices = {i: (i, rule(core.DETECTOR)) for i in [1, 2, 3]}
    items, _ = layout.block(devices, {10: [1], 20: [1, 2], 30: [3]}, rules, [])
    assert [(item.x, item.y) for item in items if item.role == core.DETECTOR] == [
        (10, 35.5), (37, 35.5), (10, -14.5)]


def test_shared_releases_use_specific_second_ports(monkeypatch):
    """Adding owners with AddToCircuit may disconnect the first lock socket in Revit."""
    import runpy
    import sys
    from pathlib import Path
    from types import SimpleNamespace as Obj

    class Ids(list):
        Add = list.append

    class Ports(list):
        Insert = list.append

    class Circuit(object):
        @staticmethod
        def Create(port, kind):
            circuit = Circuit()
            circuit.members = [port]
            return circuit

        def Add(self, ports):
            self.members.extend(ports)

        def SelectPanel(self, panel):
            self.panel = panel

    class Kind(object):
        pass

    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB', Obj(ElementId=int, Domain=None, ConnectorSet=Ports))
    monkeypatch.setitem(sys.modules, 'Autodesk.Revit.DB.Electrical',
                        Obj(ElectricalSystem=Circuit, ElectricalSystemType=Kind))
    monkeypatch.setitem(sys.modules, 'System.Collections.Generic', Obj(List={int: Ids}))
    path = Path(__file__).parents[1] / 'lib/lowlife/electrical_circuits.py'
    create = runpy.run_path(str(path))['create_circuit']
    security = Kind()
    members = [Obj(Id=10), Obj(Id=20)]
    sockets = [Obj(Owner=e, Id=2, ElectricalSystemType=security) for e in members]
    system, error = create(None, 'P', members, security, ports=sockets)
    assert error is None and system.panel == 'P'
    assert system.members == sockets
    assert create(None, 'P', members, security, ports=sockets[::-1])[0] is None


def test_original_family_order_first_load_and_repeated_port():
    rows = [(33, u"", [(4, "Z"), (8, "B")]), (22, u"A", [(8, "B")]),
            (11, u"B", [(7, "Z")]), (55, u"A", [(10, "Z")])]
    addresses, loads = core.address_plan("A", rows, {4: "F", 7: "F", 8: "G", 10: "H"})
    assert addresses == {7: "A.1", 8: "A.1", 4: "A.2", 10: "A.1"}
    assert loads == {11: "Z.A.1", 22: "B.A.1", 33: "Z.A.2", 55: "Z.A.1"}


def test_multiple_releases_share_both_circuits():
    devices = [device(5, core.LOCK), device(6, core.RELEASE_BUTTON), device(7, core.RELEASE_BUTTON)]
    plans = core.connection_plan(devices, {5: [6, 7]}, False)
    assert [p.ports for p in plans] == [[(5, 1), (6, 1), (7, 1)], [(6, 2), (7, 2)]]


def test_import_legacy_keeps_wires_and_type_priority():
    old = rule(core.LONG_READER, "Reader")._replace(wire1="A", wire2="B")
    current = core.index_rules([old, rule(core.BOX)])
    saved = {"rules": [dict(role="reader", model_family="Reader", model_type=None,
                            detail_family="Symbol", detail_type="Card"),
                       dict(role="release_button", model_family="Reader", model_type="Button",
                            detail_family="Symbol", detail_type="Release")],
             "tag": dict(family="Tag", type_name="Type")}
    merged = core.merge_group_mapping(current, saved)
    assert core.find_rule(merged, "Reader", "") == old._replace(detail_family="Symbol", detail_type="Card")
    assert core.find_rule(merged, "Reader", "Button").role == core.RELEASE_BUTTON
    assert merged[core.TAG, ""].detail_type == "Type"
    assert len(merged) == 4 and len(current) == 2


def test_frame_plan_moved_replaced_protected_or_deleted():
    old = {room: dict(signature="same", width=80) for room in "ABCDEFG"}
    states = {room: ("ok", [i * 80, 5, 0]) for i, room in enumerate("ABCDEFG")}
    states.update(B=("modified", [80, 5, 0]), C=("gone", [160, 5, 0]),
                  D=("gone", [240, 5, 0]), E=("modified", [320, 5, 0]))
    wanted = [("A", "same", 80), ("B", "new", 80), ("C", "same", 80),
              ("G", "new", 80), ("H", "new", 80)]
    actions = core.frame_plan(old, states, wanted, [0, 0, 0])
    assert [actions[r]["op"] for r in "ABCDEFGH"] == [
        "keep", "protect", "add", "forget", "protect", "remove", "replace", "add"]
    assert actions["G"]["origin"] == [480, 5, 0]
    assert actions["H"]["origin"] == [560, 0, 0]


def test_wider_frame_does_not_displace_unchanged_neighbour():
    old = {room: dict(signature="same", width=80) for room in "AB"}
    states = {"A": ("ok", [0, 0, 0]), "B": ("ok", [80, 5, 0])}
    plan = core.frame_plan(old, states, [("A", "wide", 160), ("B", "same", 80)], [0, 0, 0])
    assert plan["B"] == {"op": "keep"}
    assert plan["A"]["origin"] == [160, 0, 0]
    assert core.frame_plan({}, {}, [("A", "a", 80)], [-50, 5, 1])["A"]["origin"] == [-50, 5, 1]


def test_new_frame_leaves_space_for_other_controllers():
    actions = core.frame_plan({}, {}, [("R", "v1", 80)], [10, 0, 0], [(10, 170)])
    assert actions["R"]["origin"] == [170, 0, 0]
