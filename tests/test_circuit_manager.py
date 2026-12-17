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
