import base64
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from apps.engineering.api import create
from apps.engineering.database import connect
from apps.engineering.demo import seed
from apps.engineering.storage import backup
from lowlife.engineering_client import Cache, choose
from lowlife.engineering_core import resolve, condition, transfer, check_graph
from lowlife.engineering_revit import Context
from lowlife.settings_core import JsonStore

P = "/api/v1/"
secret = "a" * 48


@pytest.fixture
def service(tmp_path):
    e = connect("sqlite:///" + str(tmp_path / "test.sqlite"))
    app = create(e, tmp_path, secret)
    seed(e)
    with TestClient(
        app,
        headers={
            "X-Gateway": secret,
            "X-Role": "admin",
            "X-Principal": base64.b64encode(b"office/test").decode(),
            "X-LowLife": "1",
        },
    ) as c:
        yield c, e
    e.dispose()


def rows(c, k):
    return c.get(P + "rows/" + k).json()["rows"]


def publish(c):
    diff = c.get(P + "compare")
    assert diff.status_code == 200, diff.text
    r = c.post(P + "publish?expected=" + diff.json()["digest"], json={})
    assert r.status_code == 200, r.text
    return r.json()


def test_reader_end_to_end(service, tmp_path):
    c, e = service
    project = rows(c, "projects")[0]["id"]
    cfg = dict(project=project, model=rows(c, "project_models")[0]["id"], system="СКУД")
    assert publish(c) == 1
    cache = Cache(
        "https://office",
        project,
        lambda name, share: JsonStore(str(tmp_path / name), share=share),
    )
    c.headers["X-Principal"] = base64.b64encode(b"office/second").decode()

    def request(url):
        return c.get(url.split("office")[1]).json()

    cache.sync(request)
    ctx = Context(cfg, cache.read(), "approved", "SKUD")
    (uid,) = ctx.identify(
        dict(
            category="OST_SecurityDevices",
            family="Demo · Оборудование",
            name="Оборудование R-01",
        )
    )
    assert not ctx.identify(
        dict(category="Other", family="Demo · Оборудование", name="Оборудование R-01")
    )
    result = ctx.decisions(uid)
    assert result["state"] == "exact" and result["reason"]
    rule = result["selected"]
    assert ctx.rows[rule["node"]]["name"] == "Узел R-01"
    assert ctx.documentation()[("R", "Demo · Узел", "Узел R-01")] == [
        ("Demo · Оборудование", "Оборудование R-01")
    ]
    p = rows(c, "schematic_parameter_mappings")[0]
    assert ctx.parameters(rule["id"], {p["origin"]: "R1"}, "forward") == [
        (p["destination"], "R1")
    ]
    assert ctx.parameters(rule["id"], {}, "reverse") == []
    assert ctx.rows[rows(c, "equipment_tag_mappings")[0]["tag"]]["name"] == "Марка R-01"
    change = dict(
        entity=rule["entity"], id=rule["id"], version=1, data={"priority": 45}
    )
    assert c.post(P + "changes", json=[change]).status_code == 200
    assert publish(c) == 2
    assert cache.sync(request)["number"] == 1
    assert (
        c.post(
            P + "pin?project=" + project + "&number=2&expected=1", json={}
        ).status_code
        == 200
    )
    assert cache.sync(request)["rows"][rule["id"]]["priority"] == 45
    assert c.post(P + "release_state?number=1&archive=true", json={}).json() == [1]
    assert (
        c.post(
            P + "pin?project=" + project + "&number=1&expected=2", json={}
        ).status_code
        == 409
    )
    assert c.post(P + "release_state?number=1&archive=false", json={}).json() == []
    with pytest.raises(ValueError):
        cache.sync(lambda url: dict(request(url), digest="invalid"))
    assert cache.read()["number"] == 2
    Path(cache.slots[0].path()).write_text("broken")
    assert cache.read()["number"] == 1
    assert (
        c.post(P + "changes", json=[dict(change, version=2, restore=1)]).json()[0][
            "priority"
        ]
        == 10
    )
    assert len(c.get(P + "history/" + rule["entity"] + "/" + rule["id"]).json()) == 3


def test_permissions_and_race(service):
    c, e = service
    assert c.get(P + "info", headers={"X-Gateway": "x"}).status_code == 401
    assert c.post(P + "changes", headers={"X-LowLife": "0"}, json=[]).status_code == 403
    assert (
        c.post(
            P + "publish?expected=x", headers={"X-Role": "editor"}, json={}
        ).status_code
        == 403
    )
    assert c.get(P + "rows/users", headers={"X-Role": "editor"}).status_code == 403
    assert (
        c.post(P + "changes", headers={"X-Role": "agent"}, json=[]).status_code == 403
    )
    a = rows(c, "equipment")[0]
    change = dict(entity="equipment", id=a["id"], version=1, data=dict(name="changed"))
    assert (
        c.post(P + "changes", headers={"X-Role": "editor"}, json=[change]).status_code
        == 403
    )
    with ThreadPoolExecutor(4) as pool:
        assert sorted(
            pool.map(
                lambda i: c.post(P + "changes", json=[change]).status_code, range(4)
            )
        ) == [200, 409, 409, 409]


def test_import_history(service, tmp_path):
    c, e = service
    project = rows(c, "projects")[0]["id"]
    row = dict(
        enabled=False,
        node_family="N",
        node_type="A",
        model_family="B",
        model_type="C",
        designation="R",
        origin=["R", "N", "A", "old", "C"],
        hits=200,
        blank=3,
    )
    url = P + "import/legacy_mappings?fmt=json&project=" + project

    def send(url):
        return c.post(
            url,
            content=json.dumps(dict(rows=[row])),
            headers={"Content-Type": "application/octet-stream"},
        ).json()

    token = send(url)["token"]
    assert not rows(c, "legacy_mappings")
    assert send(url + "&apply=true&expected=" + token)["report"][0][0] == "draft"
    assert send(url)["report"][0][0] == "skip"
    (x,) = rows(c, "legacy_mappings")
    assert (
        x["attributes"]["origin"] == row["origin"]
        and not x["enabled"]
        and "hits" not in x["attributes"]
    )
    name = backup(e, tmp_path)
    with (
        sqlite3.connect(tmp_path / name) as source,
        sqlite3.connect(tmp_path / "restored.sqlite") as restored,
    ):
        source.backup(restored)
        assert restored.execute("select count(*) from legacy_mappings").fetchone() == (
            1,
        )
        assert restored.execute("pragma integrity_check").fetchone()[0] == "ok"


def test_solution_cycle(service):
    c, e = service
    edition = rows(c, "solution_versions")[0]["id"]
    change = dict(
        entity="solution_components",
        data=dict(
            name="Loop",
            code="loop",
            quantity=1,
            kind="required",
            nested=edition,
            edition=edition,
        ),
    )
    assert c.post(P + "changes", json=[change]).status_code == 422
    assert len(rows(c, "solution_components")) == 1
    with pytest.raises(ValueError):
        check_graph([(1, 2), (2, 3), (3, 1)])


def test_conditions_and_precedence():
    base = dict(
        status="approved", id="a", node="A", preferred=True, allowed=True, priority=10
    )
    other = dict(base, id="b", node="B")
    assert resolve([base, other], {})["selected"] is None
    assert len(resolve([base, other], {}, "check")["matches"]) == 2
    assert (
        resolve(
            [base, dict(other, scope="project", project="p", priority=1)],
            {"project": "p"},
        )["selected"]["node"]
        == "B"
    )
    assert not resolve([base, dict(other, overrides="a", active=False)], {})["matches"]
    assert not resolve(
        [dict(base, status="draft"), dict(other, valid_to="2020-01-01")], {}
    )["matches"]
    assert condition(
        {"AND": [{"OR": [{"a": {"mask": "R*"}}, {"b": 1}]}, {"NOT": {"b": 2}}]},
        {"a": "R-01"},
    )
    with pytest.raises(ValueError):
        condition({"a": {"regex": "(a+)+$"}}, {"a": "a"})
    assert choose("fallback", 1, None, None) == 1
    assert choose("compare", 1, 2, lambda a, b: None) == 1


def test_scan_is_idempotent(service):
    c, e = service
    project = rows(c, "projects")[0]["id"]
    model = rows(c, "project_models")[0]["id"]
    url = P + "scan?project=" + project + "&model=" + model
    payload = [dict(name="Demo", unique_id="abc", category="C", family="F")]
    assert [c.post(url, json=payload).json()["created"] for i in range(2)] == [1, 0]


def test_recognize_and_links(service):
    c, e = service
    project = rows(c, "projects")[0]["id"]
    model = rows(c, "project_models")[0]["id"]
    payload = [
        dict(name="Demo", unique_id="abc", category="OST_SecurityDevices", family="F")
    ]
    assert (
        c.post(
            P + "scan?project=" + project + "&model=" + model, json=payload
        ).status_code
        == 200
    )
    uid = rows(c, "unidentified")[0]["id"]
    symbols = {x["code"]: x["id"] for x in rows(c, "revit_family_types")}
    path = P + "recognize/" + uid + "?version=1&symbol="
    assert c.post(path + symbols["tag"], json={}).status_code == 422
    assert c.post(path + symbols["model"], json={}).status_code == 200
    assert publish(c) == 1
    data = c.get(P + "sync?project=" + project).json()
    ctx = Context(dict(project=project, model=model), data, "approved", "SKUD")
    assert ctx.identify(payload[0]) == [symbols["model"]]
    assert not ctx.catalog.identify(payload[0], "different-model")
    product = rows(c, "product_types")[0]["product"]
    related = c.get(P + "dependencies/equipment/" + product).json()
    assert {
        "solution_templates",
        "equipment_schematic_mappings",
        "equipment_tag_mappings",
    } <= {x["entity"] for x in related}
    assert (
        c.post(P + "names", json={"equipment": [product]}).json()["equipment"][product]
        == "Считыватель"
    )


def test_excel_and_replay(service):
    c, e = service
    data = c.get(P + "excel/equipment").content
    result = c.post(
        P + "import/equipment?fmt=xlsx",
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert result.status_code == 200, result.text
    assert all(r[0] == "skip" for r in result.json()["report"])
    assert (
        c.post(
            P + "import/equipment?fmt=xlsx",
            content=b"broken",
            headers={"Content-Type": "application/octet-stream"},
        ).status_code
        == 422
    )
    assert c.get(P + "rows/equipment", params={"q": "Считыватель"}).json()["total"] == 1


@pytest.mark.parametrize(
    "operation,attributes,expected",
    [
        ("copy", {}, "12"),
        ("join", {"extra": ["b"]}, "12 3"),
        ("split", {"separator": "1", "index": 1}, "2"),
        ("convert", {"factor": 2}, 24),
        ("lookup", {"lookup": {"12": "ok"}}, "ok"),
        ("sum", {"extra": ["b"]}, 15),
        ("template", {"template": "R-{0}"}, "R-12"),
    ],
)
def test_transfer(operation, attributes, expected):
    rule = dict(
        origin="a",
        destination="x",
        operation=operation,
        attributes=attributes,
        status="approved",
        direction="forward",
    )
    assert transfer(rule, {"a": "12", "b": 3}, "forward") == ("x", expected)
    assert transfer(rule, {}, "reverse") is None


def test_scoped_migration(service):
    c, e = service
    project = rows(c, "projects")[0]["id"]
    model = rows(c, "project_models")[0]["id"]
    item = dict(
        category="OST_SecurityDevices", family="Generic", name="AX", unique_id="u1"
    )
    node = dict(item, category="OST_DetailComponents", unique_id="u2")
    pair = dict(system="SKUD", model=item, node=node, category="Demo")
    bundle = dict(
        schema="lowlife-1",
        model=model,
        project=project,
        pairs=[pair],
        documentation=[],
        parameters={"designation_param": {"SKUD": "X-test"}},
        cables=[dict(schedule="demo", catalog=True, keys=["Test 0.5 мм²"])],
        tags=dict(offset_mm=10),
        legends=dict(
            types=[node],
            rows={"u2": dict(groups="demo", label="")},
            groups=[dict(name="demo")],
        ),
        missing=[],
    )

    def send(suffix=""):
        result = c.post(
            P + "import/migration_inputs?fmt=json&project=" + project + suffix,
            content=json.dumps(bundle),
            headers={"Content-Type": "application/octet-stream"},
        )
        assert result.status_code == 200, result.text
        return result.json()

    token = send()["token"]
    assert not rows(c, "model_family_bindings")
    send("&apply=true&expected=" + token)
    assert len(rows(c, "model_family_bindings")) == 2
    assert rows(c, "tag_profiles")[0]["offset_mm"] == 10
    assert rows(c, "legend_members")[0]["label"] == ""
    assert rows(c, "cable_products")[0]["area_mm2"] is None
    assert all(r[0] == "skip" for r in send()["report"])


def test_published_review_isolated(service):
    c, e = service
    assert publish(c) == 1
    r = rows(c, "equipment")[0]
    change = dict(
        entity="equipment",
        id=r["id"],
        version=1,
        data={"name": "new", "status": "review"},
    )
    assert (
        c.post(P + "changes", headers={"X-Role": "editor"}, json=[change]).status_code
        == 200
    )
    assert c.get(P + "compare").json()["changed"] == []
    assert c.get(P + "overview").status_code == 200
    assert (
        c.post(
            P + "changes",
            headers={"X-Role": "editor"},
            json=[dict(change, version=2, data={"status": "archived"})],
        ).status_code
        == 403
    )


def test_registry_and_replay(service):
    c, e = service
    from lowlife.documentation_registry_core import REGISTRY_IDS, PENDING, SKIPPED
    from uuid import uuid4

    assert {x["code"] for x in rows(c, "checks")} == REGISTRY_IDS

    def add(handler, attrs):
        return c.post(
            P + "changes",
            json=[
                dict(
                    entity="checks",
                    alias="check",
                    data=dict(
                        code="LAB-000",
                        name="Example",
                        handler=handler,
                        attributes=attrs,
                        status="approved",
                    ),
                ),
                dict(
                    entity="check_versions",
                    data=dict(
                        code="LAB-V1",
                        name="Example",
                        rule="@check",
                        revision=1,
                        method="Revit API",
                        status="approved",
                    ),
                ),
            ],
        )

    assert add("python", {}).status_code == 422
    assert (
        add("sheet.parameter", dict(scope="sheet", operation="filled")).status_code
        == 422
    )
    assert (
        add(
            "sheet.parameter",
            dict(scope="sheet", operation="filled", parameter="Synthetic"),
        ).status_code
        == 200
    )
    model = rows(c, "project_models")[0]["id"]
    release = publish(c)
    report = dict(
        token=str(uuid4()),
        release=release,
        model=model,
        started="2026-12-18T10:00:00",
        keys=["custom:lab-000"],
        results=[dict(key="custom:lab-000", element_id=2**40, actual="")],
    )
    res = c.post(P + "runs", json=report)
    assert res.status_code == 200, res.text
    assert c.post(P + "runs", json=report).json()["duplicate"]
    assert c.post(P + "runs", json=dict(report, results=[])).status_code == 409
    assert (
        c.post(
            P + "runs",
            json=dict(
                report, token=str(uuid4()), keys=list(PENDING | SKIPPED), results=[]
            ),
        ).status_code
        == 422
    )
    (row,) = c.get(P + "runs/" + res.json()["id"]).json()["results"]
    assert row["replay"] is False and row["element_id"] == str(2**40)
    assert (
        c.post(P + "changes", json=[dict(entity="check_results", data={})]).status_code
        == 403
    )
    assert not c.get(P + "compare").json()["added"]


def test_nested_solution_and_cable_requirements():
    from lowlife.engineering_core import Catalog

    def r(uid, entity, **values):
        return dict(id=uid, entity=entity, status="approved", active=True, **values)

    records = [
        r("p", "equipment_connections", product="reader", role="signal"),
        r("q", "equipment_connections", product="reader", role="power"),
        r("req", "requirements", valid_from="2025-01-01", valid_to="2026-12-31"),
        r("scope", "requirement_scopes", requirement="req", system="s"),
        r("exception", "requirement_exceptions", requirement="req", project="excluded"),
        r(
            "rule",
            "cable_selection_rules",
            port="p",
            cable="wire",
            system="s",
            requirement="req",
            conditions={"outdoor": True},
        ),
        r(
            "kit",
            "solution_components",
            edition="a",
            nested="b",
            quantity=3,
            kind="required",
        ),
        r(
            "component",
            "solution_components",
            edition="b",
            role="reader",
            quantity=2,
            kind="optional",
        ),
        r("option", "solution_variants", component="component", product="allowed"),
    ]
    catalog = Catalog({r["id"]: r for r in records})
    (component,) = catalog.components("a", {})
    assert (
        component["quantity"] == 6
        and component["optional"]
        and component["variants"] == ["allowed"]
    )
    facts = dict(date="2026-12-18", outdoor=True, system="s", project="ok")
    assert catalog.cable("reader", "signal", facts)["selected"]["cable"] == "wire"
    assert not catalog.cable("reader", "power", facts)["selected"]
    for override in [
        dict(outdoor=False),
        dict(system="other"),
        dict(date="2027-01-01"),
        dict(project="excluded"),
    ]:
        assert not catalog.cable("reader", "signal", dict(facts, **override))[
            "selected"
        ]
    catalog.by_kind["equipment_connections"].append(dict(records[0], id="other"))
    assert catalog.cable("reader", "signal", facts)["ambiguous"]


def test_profiles_do_not_leak(tmp_path, monkeypatch):
    from lowlife import engineering_revit as adapter, settings_core
    from types import SimpleNamespace

    monkeypatch.setattr(settings_core, "settings_folder", lambda: str(tmp_path))

    def document(uid):
        return SimpleNamespace(ProjectInformation=SimpleNamespace(UniqueId=uid), PathName=uid+'.rvt')

    a, b = document("A"), document("B")
    adapter.profile_store(a).write(dict(project="1", document="A", scope_token=adapter.profile_token(a)))
    adapter.profile_store(b).write(dict(project="2", document="B", scope_token=adapter.profile_token(b)))
    assert adapter.connection(a)["project"] == "1"
    assert adapter.connection(b)["project"] == "2"
    clone = document("A")
    clone.PathName = "copy.rvt"
    assert not adapter.connection(clone)
    adapter.profile_store(clone).write(adapter.connection(a))
    assert not adapter.connection(clone)
    clone.PathName = "a.RVT"
    assert adapter.connection(clone)["project"] == "1"
    clone.IsDetached = True
    assert not adapter.connection(clone)
    clone.IsDetached = False
    clone.PathName = ""
    assert not adapter.connection(clone)


def test_references_and_filter(service):
    c, e = service
    rows_ = c.get(
        P + "rows/revit_family_types", params=dict(purpose="schematic", lookup=True)
    ).json()["rows"]
    assert [r["code"] for r in rows_] == ["schematic"]
    assert set(rows_[0]) == {"id", "name", "code"}
    assert c.get(P + "rows/equipment", params=dict(q="cx s", lookup=True)).is_success
    assert c.get(P + "rows/equipment", params=dict(q="x" * 257)).status_code == 422


def test_project_override_guard_and_conflict():
    from lowlife.engineering_core import Catalog, profile_values

    with pytest.raises(ValueError):
        profile_values(dict(tool="OpeningVIS", values={"opening_project": "other"}))
    with pytest.raises(ValueError):
        profile_values(dict(tool="TrayOpeningBoxes", values={"size_extra_mm": -1}))
    attrs = dict(tool="CheckLOI", values={"labels_text": "Demo"})
    profile = dict(
        id="a",
        active=True,
        project="p",
        code="profile",
        status="approved",
        entity="project_profiles",
    )
    override = dict(
        id="b",
        entity="project_overrides",
        profile="a",
        status="approved",
        active=True,
        attributes=attrs,
    )
    catalog = Catalog({"a": profile, "b": override})
    assert not catalog.overrides("profile", "CheckLOI", {"project": "other"})
    assert catalog.overrides("profile", "CheckLOI", {"project": "p"}) == attrs["values"]
    catalog.by_kind["project_overrides"].append(
        dict(override, attributes=dict(attrs, values=dict(labels_text="Conflict")))
    )
    with pytest.raises(ValueError):
        catalog.overrides("profile", "CheckLOI", {"project": "p"})

def test_audit_solution_release(service):
    c, _ = service
    publish(c)
    edition = rows(c, "solution_versions")[0]
    template = rows(c, "solution_templates")[0]
    component = rows(c, "solution_components")[0]
    url = P + "agent/audit_solution"
    body = dict(edition=edition["id"], system=template["system"], inventory={})
    assert c.post(url, json=body).json()["missing"] == 1
    body["inventory"] = {"one": component["product"], "other": "unknown"}
    report = c.post(url, json=body).json()
    assert report["missing"] == 0
    assert report["unresolved"] == ["other"]
    assert report["parts"][0]["instances"] == ["one"]
    assert report["parts"][0]["path"] == [edition["code"]]
    for override in (dict(system="wrong"), dict(inventory={"bad": []}), dict(edition="bad")):
        assert c.post(url, json=dict(body, **override)).status_code == 422


def test_audit_solution_shared_variants():
    from lowlife.engineering_core import Catalog

    records = {}
    def add(uid, entity, **kw):
        records[uid] = dict(id=uid, entity=entity, active=True, status="approved", **kw)

    add("s", "solution_templates", system="access")
    add("v", "solution_versions", solution="s")
    add("sub", "solution_versions", solution="s")
    add("nested", "solution_components", edition="v", nested="sub", quantity=1, kind="required")
    for p in "abcd":
        add(p, "equipment", role="reader")
    for part, options in [("A", "ab"), ("B", "ac"), ("C", "ac")]:
        add(part, "solution_components", edition="sub", quantity=1, kind="required", role="reader")
        for p in options:
            add(part+p, "solution_variants", component=part, product=p)
    add("optional", "solution_components", edition="v", quantity=1, kind="optional", product="a")
    check = Catalog(records).audit_solution
    facts = dict(system="access")
    report = check("v", facts, {i:i for i in "abcd"})
    assert report["unused"] == ["d"] and not report["missing"]
    assigned = {p["component"]:p["instances"] for p in report["parts"]}
    assert assigned["A"] == ["b"] and not assigned["optional"]
    assert sorted(assigned["B"] + assigned["C"]) == ["a", "c"]
    records["nested"]["quantity"] = 2
    assert check("v", facts, {"i":"a"})["missing"] == 5


@pytest.mark.parametrize("quantity,kind", [(0, "required"), (-1, "optional"), (1, "typo")])
def test_solution_invalid_components(service, quantity, kind):
    c, _ = service
    data = dict(code="invalid", name="Invalid", quantity=quantity, kind=kind,
                edition=rows(c, "solution_versions")[0]["id"], product=rows(c, "equipment")[0]["id"])
    response = c.post(P + "changes", json=[dict(entity="solution_components", data=data)])
    assert response.status_code == 422
