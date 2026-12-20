# -*- coding: utf-8 -*-
import json
from lowlife import documentation_html as atlas
from lowlife import documentation_history as hist
from lowlife import documentation_check_core as core


def test_status_roundtrip():
    issue = ("uid", ["frame", "A", "1", "3", "outside", ""])
    scopes = {"frame": "same"}
    first, a = hist.compare({}, [issue], scopes)
    again, b = hist.compare(first, [issue], scopes)
    assert a[0][0] != b[0][0]
    for scope in ({}, {"frame": "different"}):
        pending, c = hist.compare(again, [], scope)
        assert not pending["uid"]["closed"]
    done, d = hist.compare(pending, [], scopes)
    assert done["uid"]["closed"]
    assert hist.compare(done, [], scopes)[1] == []
    back, e = hist.compare(done, [issue], scopes)
    assert not back["uid"]["closed"]
    assert len({x[0][0] for x in (a, b, c, d, e)}) == 5


def test_partial_run_does_not_close_other_issues():
    now, _ = hist.compare({}, [("one", ["a"]), ("two", ["b"])], {"a": "x", "b": "y"})
    state, _ = hist.compare(now, [], {"b": "y"})
    assert not state["one"]["closed"] and state["two"]["closed"]


def test_atlas_escaping_and_units():
    name = u"План </script><script>alert(1)</script>"
    html = atlas.render(name, [], [], {}, [])
    assert html.count("</script>") == 1
    data = html.split("issues,status,changes,L]=")[1].split(";\n")[0]
    assert json.loads(data)[0] == name
    assert atlas.bounds((1, 2, 3, 5)) == [304.8, -1524, 609.6, 914.4]
    assert atlas.paper(0, -1) == [0, 304.8]


def test_optional_checks_only():
    assert {c.key for c in core.extra_options()} == core.EXTRA_IDS | core.CAB_IDS
    assert core.CAB_IDS == {"CAB-101", "CAB-102", "CAB-103"}
    assert core.EXTRA_IDS <= core.OPT_IN_CHECKS
    assert {int(k[4:]) for k in core.EXTRA_IDS if k.startswith("GEN")} == {101,103,105,106,108,109,110,111}
    assert sorted(k for k in core.EXTRA_IDS if not k.startswith("GEN")) == ["SCH-101", "SCH-103"]


def test_primary_group_uses_pair_and_prefers_confirmed_graphics():
    from types import SimpleNamespace as Stub
    rows = [Stub(key=k, rule=k) for k in ("overlap", "graphic_overlap", "overlap", "legend")]
    locations = [Stub(target="one", sheet="A", linked=None)] * len(rows)
    findings = [Stub(peer=Stub(UniqueId=k)) for k in ("two", "two", "three", "four")]
    assert hist.primary_groups(rows, locations, findings) == [2, 2, 3, 4]


def test_document_profiles_are_exact_then_project_then_default(tmp_path, monkeypatch):
    from lowlife import documentation_check_settings as settings
    from lowlife import settings_core
    monkeypatch.setattr(settings_core, "settings_folder", lambda: str(tmp_path))
    assert settings.project_settings("24-model") is settings.SETTINGS
    project = tmp_path / "LowLifeDocumentationCheck_24.json"
    project.write_text('{"kit_filter":"project"}')
    assert settings.project_settings("24-model").store.read()["kit_filter"] == "project"
    assert settings.project_settings("240-model") is settings.SETTINGS
    model = tmp_path / "LowLifeDocumentationCheck_24-model.json"
    model.write_text('{"kit_filter":"exact"}')
    assert settings.project_settings("24-model").store.read()["kit_filter"] == "exact"


def test_incomplete_nodes_share_a_group_only_on_the_same_diagram():
    from types import SimpleNamespace as Stub
    rows = [Stub(key="schematic")] * 4
    locations = [Stub(view=v) for v in ("one", "one", "two", "one")]
    findings = [Stub(field=(k,)) for k in ("kit", "kit", "kit", "match")]
    assert hist.primary_groups(rows, locations, findings) == [1, 1, 3, 4]


def test_cable_checks_are_model_wide_and_opt_in():
    from lowlife.documentation_registry_core import needs_sheets
    assert not needs_sheets(core.CAB_IDS)
    assert needs_sheets(core.CAB_IDS | {"GEN-105"})
    assert core.CAB_IDS <= core.OPT_IN_CHECKS


def test_full_sheet_cannot_silently_fall_back_to_view_outlines():
    import pytest
    with pytest.raises(ValueError, match="A-42"):
        atlas.render("Model", [{"name": "A-42", "image": None}], [], {}, [])


def test_print_uses_full_sheet_including_sheets_without_viewports():
    page = dict(name="A-01", uid="uid", image="iVBORw0KGgo=", views=[], box=[-594, -420, 594, 420])
    html = atlas.render("Model", [page], [], {}, [])
    assert page["image"] in html
    assert "window.print()" in html
    assert "@page{size:" in html
    assert "svg.clean circle" in html


def test_node_problem_distinguishes_blank_from_absent():
    reason, action, expected, actual, missing = core.node_match_problem("Kit", " ", "Address", "A-12", "K-1")
    assert missing == ("Kit",)
    assert "Kit" in reason and "Address" not in reason
    assert "K-1" in action and "A-12" in actual
    assert "Kit" in expected and "Address" in expected
    absent = core.node_match_problem("Kit", None, "Address", "A-12", "K-1")
    assert absent[0] != reason and absent[1] != action and absent[3] != actual
    both = core.node_match_problem("Kit", None, "Address", "", "K-1")
    assert both[4] == ("Kit", "Address")
    assert "Kit" in both[0] and "Address" in both[0]
    assert "K-1" not in core.node_match_problem("Kit", "K-2", "Address", "", "K-1")[1]


def test_history_scope_ignores_drafts_and_unrelated_diagram_options():
    checks = ["schematic", "frame", "SCH-103"]
    def scopes(rows, limits=None):
        config = {} if rows is None else {"mapping_rows": rows}
        return hist.check_scopes(checks, limits or {}, config, [], [], ["sheet"], None)

    draft = dict(enabled=False, designation="X", node_family="Diagram", node_type="Box",
                 model_family="Equipment", model_type="A")
    initial = scopes(None)
    assert scopes([draft]) == initial
    active = dict(draft, enabled=True)
    enabled = scopes([active])
    assert enabled["frame"] == initial["frame"]
    assert enabled["schematic"] != initial["schematic"]
    assert enabled == scopes([dict(active, hits=42), draft])
    assert "SCH-103" not in scopes([active], {"SCH-103": "incomplete"})


def test_scopes_require_sheets_but_allow_model_only_checks():
    scopes = hist.check_scopes(["frame", "CAB-103"], {}, {}, [], [], [], None)
    assert set(scopes) == {"CAB-103"}


def test_search_accepts_words_in_different_columns_and_keeps_source_indices():
    from lowlife.documentation_report import Row, filtered_indices
    empty = Row(*([""] * len(Row._fields)))
    rows = [empty, empty._replace(kit="Alpha", element_id="421", detail="Box X5"), empty]
    assert filtered_indices(rows, query="x5 421") == [1]
    assert filtered_indices(rows, kit="Beta", query="421") == []
    assert filtered_indices(rows, query="  ") == [0, 1, 2]


def test_cards_distinguish_partial_geometry_and_confirmed_clash():
    from lowlife import documentation_report as report
    from types import SimpleNamespace as Stub
    row = report.Row(*([""] * len(report.Row._fields)))._replace(key="graphic_overlap", element_id="101")
    cards = report.result_cards([row, row], [Stub(point=None), Stub(point=(0, 0))])
    assert [card["rank"] for card in cards] == [2, 0]
    assert cards[0]["action"] != cards[1]["action"]
    assert "101" in report.card_text(row, cards[0])
    assert report.grouped_indices([0, 1], [1, 1], cards) == [[1, 0]]
    assert report.grouped_indices([0], [1, 1], cards) == [[0]]


def test_missing_device_sets_group_only_by_plan_family_and_kit():
    from types import SimpleNamespace as Stub
    rows = [Stub(key="GEN-105", family=family, kit=kit)
            for family, kit in [("A", "K"), ("A", "K"), ("A", "K"), ("B", "K"), ("A", "L")]]
    locations = [Stub(view=view, target=i) for i, view in enumerate("11211")]
    assert hist.primary_groups(rows, locations, [None]*5) == [1, 1, 3, 4, 5]
