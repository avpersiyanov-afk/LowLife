"""Read models for the engineering card, change review and navigation."""

from collections import Counter, defaultdict
import sqlalchemy as sa
from fastapi import Request
from .database import SECURITY, tables, record, history, MAPPING

P = "/api/v1"
CONSUMERS = {
    MAPPING: [
        "BuildScsSchematic",
        "BuildSotSchematic",
        "BuildSkudSchematic",
        "BuildSpsSchematic",
        "DocumentationCheck",
    ],
    "legacy_mappings": ["DocumentationCheck"],
    "equipment_tag_mappings": ["TagEquipment"],
    "tag_profiles": ["TagEquipment"],
    "cable_selection_rules": ["AssignCircuitsAndCables"],
    "cable_catalog_mappings": ["AssignCircuitsAndCables"],
    "checks": ["DocumentationCheck"],
    "check_versions": ["DocumentationCheck"],
    "legend_lists": ["UgoLegends"],
    "legend_members": ["UgoLegends"],
    "parameter_bindings": [
        "BuildScsSchematic",
        "BuildSkudSchematic",
        "BuildSotSchematic",
        "BuildSpsSchematic",
    ],
    "product_types": ["TagEquipment", "AssignCircuitsAndCables"],
    "project_overrides": [
        "CheckLOI",
        "TrayOpeningBoxes",
        "ARTaskAnnotations",
        "OpeningVIS",
    ],
    "schematic_parameter_mappings": ["CheckEngineering"],
}


def dependencies(db, key, uid, hops=3):
    """Expand incoming links, follow outgoing links once for navigation only."""
    frontier = {key: {uid}}
    visited = {uid}
    related = defaultdict(set)
    root = record(db, key, uid)
    for fk in tables[key].foreign_keys:
        if root.get(fk.parent.name):
            related[fk.column.table.name].add(root[fk.parent.name])
    result = []
    for level in range(hops):
        new = defaultdict(set)
        for t in tables.values():
            if t.name in SECURITY:
                continue
            tests = [
                fk.parent.in_(frontier[fk.column.table.name])
                for fk in t.foreign_keys
                if fk.column.table.name in frontier
            ]
            if not tests:
                continue
            for row in db.execute(
                sa.select(t).where(sa.or_(*tests)).limit(501)
            ).mappings():
                if row.id in visited:
                    continue
                visited.add(row.id)
                result.append(
                    dict(
                        entity=t.name,
                        id=row.id,
                        name=row.name,
                        level=level + 1,
                        status=row.status,
                    )
                )
                new[t.name].add(row.id)
                for fk in t.foreign_keys:
                    val = row[fk.parent.name]
                    if not val or val in visited:
                        continue
                    target = fk.column.table.name
                    related[target].add(val)
                    if target in (
                        "revit_family_types",
                        "solution_versions",
                        "equipment_roles",
                        "solution_templates",
                        "equipment_connections",
                    ):
                        new[target].add(val)
        frontier = new
        if not new:
            break
    if related["solution_versions"]:
        editions = tables["solution_versions"]
        related["solution_templates"].update(
            db.scalars(
                sa.select(editions.c.solution).where(
                    editions.c.id.in_(related["solution_versions"])
                )
            )
        )
    for k, ids in related.items():
        if k not in SECURITY:
            for x in db.execute(
                sa.select(tables[k]).where(tables[k].c.id.in_(ids - visited))
            ):
                result.append(
                    dict(entity=k, id=x.id, name=x.name, status=x.status, level=0)
                )
    return result


def register(app, engine, access):
    @app.get(P + "/dependencies/{key}/{uid}")
    def impacts(req: Request, key: str, uid: str):
        access(req, key)
        with engine.connect() as db:
            record(db, key, uid)
            return dependencies(db, key, uid, 5)

    @app.get(P + "/overview")
    def overview(req: Request):
        with engine.connect() as db:
            counts = {}
            drafts = []
            for key, t in tables.items():
                if key in SECURITY:
                    continue
                if key in (
                    "projects",
                    "equipment",
                    "revit_family_types",
                    MAPPING,
                    "issues",
                    "unidentified",
                ):
                    counts[key] = db.scalar(
                        sa.select(sa.func.count())
                        .select_from(t)
                        .where(t.c.status != "archived")
                    )
                for r in db.execute(
                    sa.select(t.c.id, t.c.name, t.c.status, t.c.author)
                    .where(
                        t.c.status.in_(["review", "proposed"])
                        | ((t.c.status == "draft") & (t.c.author == req.state.actor))
                    )
                    .limit(100)
                ):
                    drafts.append(
                        dict(id=r.id, name=r.name, status=r.status, entity=key)
                    )
            recent = []
            q = sa.select(history.c.entity, history.c.snapshot).where(
                history.c.entity.not_in(SECURITY + ["pins", "release_state"])
            )
            for k, x in db.execute(
                q.order_by(history.c.snapshot["modified"].as_string().desc()).limit(30)
            ):
                recent.append(
                    dict(
                        entity=k,
                        id=x["id"],
                        name=x["name"],
                        status=x["status"],
                        editor=x["editor"],
                        version=x["version"],
                    )
                )
            issues = tables["issues"]
            by_system = Counter()
            by_project = Counter()
            missing = 0
            linked = set(db.scalars(sa.select(tables["issue_check_links"].c.issue)))
            for x in db.execute(sa.select(issues)):
                by_system[x.system] += x.occurrences or 1
                by_project[x.project] += x.occurrences or 1
                if not x.rule and x.id not in linked:
                    missing += 1

            def named(counter, k):
                names = dict(
                    db.execute(sa.select(tables[k].c.id, tables[k].c.name)).all()
                )
                return [(names.get(i, "—"), n) for i, n in counter.most_common()]

            return dict(
                counts=counts,
                drafts=drafts,
                recent=recent,
                unlinked=missing,
                systems=named(by_system, "systems"),
                projects=named(by_project, "projects"),
            )

    @app.get(P + "/conflicts")
    def conflicts():
        t = tables[MAPPING]
        groups = defaultdict(list)
        with engine.connect() as db:
            for row in db.execute(
                sa.select(t).filter_by(active=True, preferred=True, status="approved")
            ).mappings():
                groups[
                    row.model_type,
                    row.system,
                    row.priority or 0,
                    row.scope,
                    row.customer,
                    row.project,
                    row.model,
                ].append(dict(row))
        return [
            v
            for v in groups.values()
            if len(set((x["node"], x["group_id"]) for x in v)) > 1
        ]

    @app.post(P + "/names")
    def names(req: Request, requests: dict[str, list[str]]):
        result = {}
        with engine.connect() as db:
            for key, ids in requests.items():
                access(req, key)
                if len(ids) > 5000:
                    raise ValueError("too many IDs")
                t = tables[key]
                result[key] = dict(
                    db.execute(sa.select(t.c.id, t.c.name).where(t.c.id.in_(ids))).all()
                )
        return result
