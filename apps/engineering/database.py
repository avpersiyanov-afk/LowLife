import os
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone, date
import sqlalchemy as sa
from alembic import command, config
from fastapi import HTTPException
from lowlife.engineering_core import check_graph, condition, KINDS, OPERATIONS
from .schema_v1 import tables, history, types

SECURITY = "users roles permissions access_groups user_roles".split()
MAPPING = "equipment_schematic_mappings"


def connect(url):
    parsed = sa.engine.make_url(url)
    if parsed.get_backend_name() == "sqlite":
        path = Path(parsed.database).resolve()
        if (
            parsed.query
            or str(path).startswith(("\\\\", "//"))
            or str(parsed.database).startswith("file:")
        ):
            raise ValueError("Local SQLite only")
        if os.name == "nt":
            import ctypes

            if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4:
                raise ValueError("Network drive")
    engine = sa.create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":

        @sa.event.listens_for(engine, "connect")
        def foreign_keys(db, _):
            db.execute("pragma foreign_keys=on")

    return engine


def migrate(engine):
    cfg = config.Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent))
    with engine.begin() as db:
        if engine.dialect.name == "sqlite":
            db.exec_driver_sql("BEGIN IMMEDIATE")
        cfg.attributes["connection"] = db
        command.upgrade(cfg, "head")
        from lowlife.fop_catalog import CATALOG
        from lowlife.engineering_checks import registry, BUILTIN

        for code, group, title in registry.REGISTRY:
            if db.scalar(sa.select(tables["checks"].c.id).filter_by(code=code)):
                continue
            state = (
                "pending"
                if code in registry.PENDING
                else "skipped"
                if code in registry.SKIPPED
                else "implemented"
            )
            rule = save(
                db,
                "checks",
                dict(
                    code=code,
                    name=title,
                    source="documentation_registry_core",
                    handler=BUILTIN,
                    attributes=dict(group=group, implementation=state),
                ),
                "setup",
                "admin",
            )
            save(
                db,
                "check_versions",
                dict(
                    code=code + "-1",
                    name=title,
                    source="documentation_registry_core",
                    method="Revit API",
                    rule=rule["id"],
                    revision=1,
                ),
                "setup",
                "admin",
            )

        for spec in CATALOG:
            if not db.scalar(
                sa.select(tables["parameter_roles"].c.id).filter_by(code=spec.key)
            ):
                save(
                    db,
                    "parameter_roles",
                    dict(
                        code=spec.key,
                        name=spec.label,
                        data_type=spec.data_type,
                        kind=spec.kind,
                        source="fop_catalog",
                        status="approved",
                    ),
                    "setup",
                    "admin",
                )
        for code in "Общие СКС СКУД СОТ СПС СОУЭ СПА КНС СОТС СС1".split():
            if not db.scalar(sa.select(tables["systems"].c.id).filter_by(code=code)):
                save(
                    db,
                    "systems",
                    dict(name=code, code=code, status="approved"),
                    "setup",
                    "admin",
                )


def record(db, key, uid):
    row = db.execute(sa.select(tables[key]).filter_by(id=uid)).mappings().first()
    if not row:
        raise HTTPException(422, "Missing reference " + key)
    return dict(row)


def validate(db, key, row):
    t = tables[key]
    for c in t.c:
        val = row.get(c.name)
        if val is None:
            if not c.nullable:
                raise ValueError(c.name)
            continue
        kind = c.info["kind"]
        expected = types.get(kind, sa.Text)().python_type if kind != "json" else dict
        if kind == "number" and type(val) is int:
            continue
        if type(val) != expected or (
            expected is str and not c.nullable and not val.strip()
        ):
            raise ValueError(c.name)
    if key in ("requirements", MAPPING, "mapping_rules"):
        start = (
            date.fromisoformat(row["valid_from"]) if row.get("valid_from") else date.min
        )
        end = date.fromisoformat(row["valid_to"]) if row.get("valid_to") else date.max
        if start > end:
            raise ValueError("dates")
    if "conditions" in t.c:
        condition(row.get("conditions") or {}, {})
    if key == "mapping_rules" and (
        row["kind"] not in KINDS or row["direction"] not in ("forward", "reverse")
    ):
        raise ValueError("kind / direction")
    if key == "checks" and row.get("handler"):
        from lowlife.engineering_checks import algorithm

        algorithm(row["code"], row["handler"], row.get("attributes"))
    if key in (MAPPING, "mapping_rules"):
        if row.get("model") and not row.get("project"):
            raise ValueError("model needs project")
        row["scope"] = next(
            (k for k in ("model", "project", "customer") if row.get(k)), "corporate"
        )
    if key == "project_overrides":
        from lowlife.engineering_core import profile_values

        profile_values(row.get("attributes") or {})
    if key == "revit_families" and row["purpose"] not in ("model", "schematic", "tag"):
        raise ValueError("purpose")
    if key == MAPPING and bool(row.get("node")) == bool(row.get("group_id")):
        raise ValueError("node XOR group_id")
    if (
        key == "solution_components"
        and sum(bool(row.get(k)) for k in ("product", "role", "nested")) != 1
    ):
        raise ValueError("product / role / nested")
    if key == "solution_components":
        from lowlife.engineering_core import validate_component

        validate_component(row)
    if key == "schematic_parameter_mappings":
        if row["operation"] not in OPERATIONS or row["direction"] not in (
            "forward",
            "reverse",
        ):
            raise ValueError("operation / direction")
    if (row.get("fill_percent") or 0) > 100:
        raise ValueError("fill_percent")


def integrity(db):
    for key in ("systems", "equipment_classes", "solution_components"):
        t = tables[key].c
        a, b = (
            (t.edition, t.nested) if key == "solution_components" else (t.id, t.parent)
        )
        check_graph(
            db.execute(sa.select(a, b).where(b.is_not(None), t.status != "archived"))
        )
    for k, a, b in [
        ("task_dependencies", "template", "dependency"),
        (MAPPING, "id", "overrides"),
        ("mapping_rules", "id", "overrides"),
    ]:
        c = tables[k].c
        check_graph(db.execute(sa.select(c[a], c[b]).where(c[b].is_not(None))))
    for key in (
        MAPPING,
        "schematic_members",
        "equipment_tag_mappings",
        "product_types",
    ):
        t = tables[key]
        for col, purpose in [
            ("model_type", "model"),
            ("symbol", "model"),
            ("node", "schematic"),
            ("tag", "tag"),
        ]:
            if col in t.c:
                s, f = tables["revit_family_types"], tables["revit_families"]
                bad = (
                    sa.select(t.c.id)
                    .join_from(t, s, t.c[col] == s.c.id)
                    .join(f, s.c.family == f.c.id)
                )
                if db.scalar(
                    bad.where(f.c.purpose != purpose, t.c.status != "archived").limit(1)
                ):
                    raise ValueError(col + " requires " + purpose)
    a = tables["solution_components"]
    b = a.alias()
    t = tables["solution_connections"]
    if db.scalar(
        sa.select(t.c.id)
        .join_from(t, a, t.c.start_id == a.c.id)
        .join(b, t.c.end_id == b.c.id)
        .where(a.c.edition != b.c.edition)
        .limit(1)
    ):
        raise ValueError("edition")


def save(db, key, data, actor, role, uid=None, version=0):
    t = tables[key]
    old = record(db, key, uid) if uid else {}
    if version != old.get("version", 0):
        raise HTTPException(409, "Version conflict")
    if key in SECURITY and role != "admin":
        raise HTTPException(403)
    if key == "mapping_rules" and role == "agent":
        raise HTTPException(403)
    if role == "editor":
        status = data.get("status", old.get("status", "draft"))
        if status not in ("draft", "proposed", "review", "rejected"):
            raise HTTPException(403)
        if old.get("status") == "approved" and status != "review":
            raise HTTPException(403, "Submit approved edits for review")
    if set(data) - set(t.c.keys()):
        raise ValueError("unknown field")
    now = datetime.now(timezone.utc).isoformat()
    row = dict(
        {"status": "draft", "active": True, "scope": "corporate", "source": "web"},
        **old,
    )
    row.update(data)
    row.update(
        id=uid or str(uuid4()),
        version=version + 1,
        modified=now,
        editor=actor,
        created=old.get("created", now),
        author=old.get("author", actor),
    )
    validate(db, key, row)
    if key in (MAPPING, "mapping_rules"):
        if row.get("model") and record(db, "project_models", row["model"])[
            "project"
        ] != row.get("project"):
            raise ValueError("wrong project")
        if (
            row.get("customer")
            and row.get("project")
            and record(db, "projects", row["project"])["customer"] != row["customer"]
        ):
            raise ValueError("wrong customer")
        if row.get("overrides"):
            from lowlife.engineering_core import SCOPES

            original = record(db, key, row["overrides"])
            if SCOPES.index(original["scope"]) >= SCOPES.index(row["scope"]):
                raise ValueError("override must have a narrower scope")
            for k in ("model_type", "relation", "origin", "system"):
                if original.get(k) != row.get(k):
                    raise ValueError("override changes source")
    if uid:
        if (
            db.execute(
                t.update().filter_by(id=uid, version=version).values(**row)
            ).rowcount
            != 1
        ):
            raise HTTPException(409)
    else:
        db.execute(t.insert().values(**row))
    db.execute(
        history.insert().values(
            entity=key, record=row["id"], version=version + 1, snapshot=row
        )
    )
    return row
