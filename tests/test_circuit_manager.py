# -*- coding: utf-8 -*-
import pytest

from lowlife import circuit_manager_core as core


def member(uid, number, name, mark=u""):
    return core.Member(uid, number, name, u"Связь", u"Этаж 2", mark, u"Секция Б")


def rows():
    p = member("p", 123, u"ШС-2")
    other = member("other", 456, p.name)
    dev = member("dev", 3000000001, u"Розетка", u"РТ-1")
    return [core.Circuit("a", 900, u"3", u"Линия", u"Data", p, [dev], u"UTP", u""),
            core.Circuit("b", 901, u"4", u"", u"FireAlarm", other, [], u"", u""),
            core.Circuit("c", 902, u"5", u"Ввод", u"Data", None, [p], u"", u"")]


def test_scope_includes_sources_loads_and_circuit_itself():
    a, b, c = data = rows()
    assert core.filter_rows(data, selection={"p"}) == [a, c]
    assert core.filter_rows(data, selection={"dev", "b"}) == [a, b]
    assert core.filter_rows(data, selection=set()) == []
    assert core.filter_rows(data, selection={"other"}, system="Data") == []


def _window_class(module, name, **ns):
    import ast
    from pathlib import Path

    path = Path(__file__).parents[1] / "lib/lowlife" / (module + ".py")
    cls = next(node for node in ast.parse(path.read_text(encoding="utf-8")).body
               if isinstance(node, ast.ClassDef) and node.name == name)
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), "exec"), ns)
    return ns[name]


def test_manager_follows_single_related_element_only():
    from types import SimpleNamespace as NS

    w = object.__new__(_window_class("circuit_manager_ui", "Manager", core=core, tr=lambda s, en=None: s))
    w.document = NS(GetElement=lambda eid: NS(UniqueId=eid))
    w.closed = False
    w.ready = True
    w.editor = NS(data=None)
    w.pending = w.last_selection = None
    w.rows = rows()
    w.hint = ""
    w.circuits = NS(Items=NS(Count=0))
    w.feedback = NS(Text="")
    resets = []

    def reset(scope):
        resets.append(scope)
        w.circuits.Items.Count = len(core.filter_rows(w.rows, selection=scope))
        w.circuits.SelectedIndex = -1

    w._reset = reset
    w._follow_selection(["dev"])
    assert resets == [{"dev"}] and w.circuits.SelectedIndex == 0
    for selection in (["dev"], [], ["free"], ["dev", "p"]):
        w._follow_selection(selection)
    assert len(resets) == 1 and w.feedback.Text
    w.editor.data = True
    w._follow_selection(["other"])
    w.editor.data = None
    w.pending = ("source",)
    w._follow_selection(["a"])
    w.pending = None
    w._follow_selection(["a"])
    assert len(resets) == 1
    w._follow_selection(["p"])
    assert w.feedback.Text == w.hint
    assert resets[-1] == {"p"} and w.circuits.Items.Count == 2
    assert w.circuits.SelectedIndex == -1
    w._show_selection(["dev", "b"])
    assert resets[-1] == {"dev", "b"}


def test_search_uses_all_columns_members_and_keyboard_layout():
    a, b, c = data = rows()
    for query in (u"UTP линия", u"3000000001", u"рТ-1", u"hjptnrf", u"розетка этаж Б"):
        assert core.filter_rows(data, query) == [a]
    assert core.filter_rows(data, u"901") == [b]
    assert core.filter_rows(data, u"шс-2", system="Data", issue=1) == [c]
    assert core.filter_rows(data, issue=2) == [b]
    assert core.filter_rows(data, issue=3) == [b]


def test_panel_identity_and_natural_order():
    data = rows()
    data.append(core.Circuit("d", 903, u"", u"", u"Data", member("ten", 8, u"ШС-10"), [], u"", u""))
    groups = core.panel_groups(data + data[:1])
    assert groups[0][0] is None
    assert groups[-1] == ("ten", u"ШС-10", 1)
    assert set(groups[1:3]) == {("p", u"ШС-2 · ID 123", 2), ("other", u"ШС-2 · ID 456", 1)}


@pytest.mark.parametrize("targets, removing", [
    (set(), False), ({"panel"}, False), ({"a", "new"}, False),
    ({"missing"}, True), ({"a", "b"}, True)])
def test_membership_rejects_empty_stale_circular_and_last_device(targets, removing):
    with pytest.raises(ValueError):
        core.edit_members({"a", "b"}, targets, "panel", removing)


def test_membership_is_exact_and_non_mutating():
    old = {"a", "b"}
    assert core.edit_members(old, {"b"}, "panel", True) == {"a"}
    assert core.edit_members(old, {"c", "d"}, None, False) == {"a", "b", "c", "d"}
    assert old == {"a", "b"}


def test_load_name_mask_accepts_a_constant_and_preserves_values():
    assert core.load_name(u" {1} / {2} ", u"Зона {2}", u"7") == u"Зона {2} / 7"
    assert core.load_name(u"Свет", u"", u"") == u"Свет"
    with pytest.raises(ValueError):
        core.load_name(u"{2}", u"Текст", u"")


def test_sheet_requires_one_source():
    a, b, c = rows()
    assert core.panel_key([], "p") == core.panel_key([a], "*") == "p"
    assert not core.panel_key([], "*")
    assert not core.panel_key([a, b], "*")
    assert not core.panel_key([c], "p")


def test_modeless_review_uses_identity_and_checks_written_values():
    a, b, _ = rows()
    initial = core.PanelData([a, b], {"a": 1, "b": 2}, {"x": {"a": "1"}}, {"y": "2"})
    after = core.PanelData([b, a], {"a": 1, "b": 2}, {"x": {"a": "1"}}, {"y": "3"})
    initial.check_current(after, {"a": {"x": "5"}}, {})
    with pytest.raises(ValueError):
        initial.check_current(after, {}, {"y": "4"})
    after.fields.clear()
    with pytest.raises(ValueError):
        initial.check_current(after, {"a": {"x": "5"}}, {})
    after.original["a"] = 3
    with pytest.raises(ValueError):
        initial.check_current(after, {}, {})


def test_modeless_edit_rejects_replaced_circuit_and_changed_load():
    initial = core.PanelData(rows(), {}, {}, {})
    data = rows()
    data[0].name = u"Изменили на плане"
    with pytest.raises(ValueError):
        initial.check_current(core.PanelData(data, {}, {}, {}), {}, {})
    with pytest.raises(ValueError):
        initial.check_current(core.PanelData(data[1:], {}, {}, {}), {}, {})


def test_slot_exchange_records_both_numbers_and_keeps_source_unchanged():
    old = {"a": 1, "b": 2, "c": 4}
    moves, expected = core.slot_moves(old, {"b": u" 01 ", "a": u""})
    assert moves == [("b", 2, 1, "a")]
    assert expected == {"a": 2, "b": 1, "c": 4}
    assert old["a"] == 1
    assert core.slot_moves(old, {"a": u"3"})[0] == [("a", 1, 3, None)]
    assert core.slot_moves(old, {"c": u"4"}) == ([], old)


def test_three_way_swap_tracks_moved_sources():
    moves, expected = core.slot_moves({"a": 1, "b": 2, "c": 3},
                                      {"a": u"2", "b": u"3", "c": u"1"})
    assert expected == {"a": 2, "b": 3, "c": 1}
    assert len(moves) == 2
    assert moves[1][1] == 3


@pytest.mark.parametrize("field,cell,row,text,expected", [
    ("Load", "commit", "commit", u"Сеть", u"Сеть"),
    ("Extra0", "commit", "commit", u"10", u"10"),
    ("Target", "commit", "commit", u"5", u"old"),
    ("Load", "cancel", "commit", u"Сеть", u"old"),
    ("Load", "commit", "cancel", u"Сеть", u"old"),
    ("Load", "commit", "commit", u"same", u"old"),
])
def test_batch_edit_uses_initial_selection_and_committed_text(field, cell, row, text, expected):
    from types import SimpleNamespace as NS

    editor = _window_class("circuit_panel_ui", "PanelEditor",
                           DataGridEditAction=NS(Commit="commit"), _cell=str)
    e = object.__new__(editor)
    e.data, e.extra, e.batch = True, {"parameter": "Extra0"}, {}

    class Selection(list):
        Count = 2

    source = {field: "same"}
    other = {field: "old"}
    grid = NS(SelectedItems=Selection([source, NS(Row=other)]))
    args = NS(Row=NS(Item=source), Column=NS(Binding=NS(Path=NS(Path=field))),
              EditingElement=NS(Text=text), EditAction=cell)
    e._begin_cell(grid, args)
    grid.SelectedItems.clear()
    e._end_cell(grid, args)
    assert other[field] == "old"
    args.EditAction = row
    e._end_row(grid, args)
    assert other[field] == expected and not e.batch


def test_panel_layout_resolves_only_unique_parameters_and_keeps_order():
    available = {"Number", "Load", "A [ID 1]", "A [ID 2]", "B [ID 3]"}
    layout = [["Number", 134, False], ["B [ID 20]", 232, False], ["Load", 1, True],
              ["A [ID 2]", 180, False], ["A [ID 21]", 160, False], ["C [ID 7]", 190, False]]
    columns, missing = core.panel_layout(layout, available)
    assert columns == [("Number", 134, False), ("B [ID 3]", 232, False),
                       ("Load", 1, True), ("A [ID 2]", 180, False)]
    assert missing == ["A [ID 21]", "C [ID 7]"]
    columns, missing = core.panel_layout(layout, {"Number", "Load", "A [ID 2]"})
    assert columns == [("Number", 134, False), ("Load", 1, True), ("A [ID 2]", 180, False)]
    assert missing == ["B [ID 20]", "A [ID 21]", "C [ID 7]"]


@pytest.mark.parametrize("layout", [[], [["Load", -1, False]], [["Load", "nan", False]],
                                    [["Load", 100, False], ["Load", 1, True]], [["Load"]]])
def test_invalid_layout_is_rejected_before_removing_columns(layout):
    with pytest.raises(ValueError):
        core.panel_layout(layout, {"Load"})


def test_shift_panel_rows_as_a_block_across_gaps_and_back():
    original = {"d": 8, "b": 3, "a": 1, "c": 5}
    selected = {"c", "b"}
    up = core.shift_slots(original, selected, -1)
    assert up == {"b": 1, "c": 3, "a": 5, "d": 8}
    assert core.shift_slots(up, selected, -1) == up
    assert core.shift_slots(up, selected, 1) == original
    down = core.shift_slots(original, selected, 1)
    assert down == {"a": 1, "d": 3, "b": 5, "c": 8}
    assert core.shift_slots(down, selected, 1) == down
    assert core.slot_moves(original, down)[1] == down


def test_shift_separate_rows_keeps_their_relative_order():
    original = {"a": 1, "b": 2, "c": 3, "d": 4}
    assert core.shift_slots(original, {"a", "c"}, -1) == {"a": 1, "c": 2, "b": 3, "d": 4}
    assert core.shift_slots(original, {"c"}, 1) == {"a": 1, "b": 2, "d": 3, "c": 4}


@pytest.mark.parametrize("requests", [{"a": u"0"}, {"b": u"-1"}, {"a": u"1.2"},
                                      {"a": u"4", "b": u"04"}, {"a": u"Щ-5"}])
def test_invalid_or_duplicate_destinations(requests):
    with pytest.raises(ValueError):
        core.slot_moves({"a": 1, "b": 2}, requests)
    with pytest.raises(ValueError):
        core.slot_moves({"a": 1, "b": 1}, {})
