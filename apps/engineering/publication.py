import sqlalchemy as sa
from fastapi import HTTPException
from lowlife.documentation_history import digest
from .database import SECURITY, tables, history
from .schema_v1 import releases, pins


def snapshot(db, number=None):
    if number == 0:
        return {}
    q = sa.select(releases.c.snapshot).order_by(releases.c.id.desc()).limit(1)
    data = db.scalar(q.where(releases.c.id == number) if number else q)
    if data is None and number:
        raise HTTPException(404, "Unknown release")
    return data or {}


def candidate(db):
    result = snapshot(db).copy()
    for key, t in tables.items():
        if key in SECURITY or key in (
            "migration_inputs",
            "unidentified",
            "check_runs",
            "check_results",
        ):
            continue
        for row in db.execute(
            sa.select(t).where(t.c.status.in_(["approved", "archived", "disabled"]))
        ).mappings():
            if row.status == "approved":
                result[row.id] = dict(row, entity=key)
            else:
                result.pop(row.id, None)
    from lowlife.engineering_core import check_graph

    for entity, a, b in [
        ("solution_components", "edition", "nested"),
        ("task_dependencies", "template", "dependency"),
        ("systems", "id", "parent"),
        ("equipment_classes", "id", "parent"),
        ("mapping_rules", "id", "overrides"),
        ("equipment_schematic_mappings", "id", "overrides"),
    ]:
        check_graph(
            (r[a], r[b]) for r in result.values() if r["entity"] == entity and r.get(b)
        )
    for r in result.values():
        for fk in tables[r["entity"]].foreign_keys:
            val = r[fk.parent.name]
            if val and (
                val not in result
                or (
                    r["active"]
                    and not result[val]["active"]
                    and fk.parent.name != "overrides"
                )
            ):
                raise HTTPException(
                    422, "Unpublished reference " + r["code"] + " → " + fk.parent.name
                )
    return result


def compare(before, after):
    changed = {k for k in after.keys() & before.keys() if after[k] != before[k]}
    affected = changed | (before.keys() ^ after.keys())
    rows = {**before, **after}
    previous = -1
    while previous != len(affected):
        previous = len(affected)
        affected.update(
            k
            for k, r in rows.items()
            if any(
                r.get(f.parent.name) in affected
                for f in tables[r["entity"]].foreign_keys
            )
        )
    return dict(
        added=sorted(after.keys() - before.keys()),
        removed=sorted(before.keys() - after.keys()),
        changed=sorted(changed),
        affected=[(rows[k]["entity"], rows[k]["name"]) for k in sorted(affected)],
        digest=digest(after),
    )


def pin(db, project, number, expected, actor, now):
    if (
        project not in snapshot(db, number)
        or snapshot(db, number)[project]["entity"] != "projects"
    ):
        raise HTTPException(422, "Project missing from release")
    old = db.scalar(sa.select(pins.c.release_id).filter_by(project=project))
    if (old or 0) != expected:
        raise HTTPException(409)
    if old:
        db.execute(pins.update().filter_by(project=project).values(release_id=number))
    else:
        db.execute(pins.insert().values(project=project, release_id=number))
    ver = db.scalar(
        sa.select(sa.func.count())
        .select_from(history)
        .filter_by(entity="pins", record=project)
    )
    db.execute(
        history.insert().values(
            entity="pins",
            record=project,
            version=ver + 1,
            snapshot=dict(
                project=project,
                previous=old,
                release_id=number,
                editor=actor,
                modified=now,
            ),
        )
    )


def archived(db):
    result = set()
    for change in db.scalars(
        sa.select(history.c.snapshot)
        .filter_by(entity="release_state")
        .order_by(history.c.version)
    ):
        if change["archived"]:
            result.add(change["number"])
        else:
            result.discard(change["number"])
    return result
