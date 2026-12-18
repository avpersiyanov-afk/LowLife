from datetime import datetime, timezone
from pathlib import Path
import base64
import secrets
import logging
import json
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
import sqlalchemy as sa
from lowlife.text_search import query_variants, score
from lowlife.engineering_core import resolve
from lowlife.documentation_history import digest
from .database import tables, history, save, integrity, SECURITY, record, MAPPING
from .schema_v1 import releases, pins, labels
from .publication import snapshot, candidate, compare, pin
from .storage import initialize, write, backup

ROOT = Path(__file__).parent
PREFIX = "/api/v1"
readonly = {"id", "created", "modified", "editor", "author", "version"}


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alias: str | None = None
    entity: str
    id: str | None = None
    version: int = 0
    data: dict = Field(default_factory=dict)
    restore: int | None = None


def create(engine, folder, secret="", demo=False, demo_port=8765):
    if not demo and (len(secret) < 32 or not secret.isascii()):
        raise RuntimeError("Configure gateway secret")
    initialize(engine, folder)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=PREFIX + "/openapi.json")

    @app.middleware("http")
    async def guard(req: Request, next_call):
        h = req.headers
        if demo:
            if h.get("host") not in (
                f"127.0.0.1:{demo_port}",
                f"localhost:{demo_port}",
            ):
                return Response(status_code=403)
            req.state.actor, req.state.role = "Demo", "admin"
        else:
            if not secrets.compare_digest(
                h.get("x-gateway", "").encode(), secret.encode()
            ):
                return Response(status_code=401)
            try:
                req.state.actor = base64.b64decode(
                    h.get("x-principal", ""), validate=True
                ).decode()
            except ValueError:
                return Response(status_code=403)
            req.state.role = h.get("x-role")
            if not req.state.actor or req.state.role not in (
                "editor",
                "approver",
                "admin",
                "agent",
            ):
                return Response(status_code=403)
        if req.method != "GET":
            if (
                h.get("x-lowlife") != "1"
                or h.get("sec-fetch-site", "same-origin") != "same-origin"
            ):
                return Response(status_code=403)
            if (
                not h.get("content-length", "").isdigit()
                or int(h["content-length"]) > 8388608
            ):
                return Response(status_code=413)
        if req.state.role == "agent" and not req.url.path.startswith(
            PREFIX + "/agent/"
        ):
            return Response(status_code=403)
        res = await next_call(req)
        res.headers["X-Content-Type-Options"] = "nosniff"
        res.headers["Cache-Control"] = "no-store"
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
        )
        logging.info(
            "%s %s %s %s", req.state.actor, req.method, req.url.path, res.status_code
        )
        return res

    @app.exception_handler(ValueError)
    async def invalid(req, exc):
        return JSONResponse({"detail": str(exc)}, 422)

    @app.exception_handler(sa.exc.IntegrityError)
    async def duplicate(req, exc):
        return JSONResponse({"detail": "Constraint conflict"}, 409)

    def access(req, key=None, approve=False):
        if key is not None and key not in tables:
            raise HTTPException(404)
        if (key in SECURITY and req.state.role != "admin") or (
            approve and req.state.role not in ("admin", "approver")
        ):
            raise HTTPException(403)

    from .publication import archived

    @app.post(PREFIX + "/release_state")
    def state(req: Request, number: int, archive: bool):
        access(req, approve=True)
        with write(engine, folder) as db:
            if number <= 0 or not snapshot(db, number):
                raise HTTPException(404)
            if archive and (
                number == db.scalar(sa.select(sa.func.max(releases.c.id)))
                or db.scalar(sa.select(pins.c.project).filter_by(release_id=number))
            ):
                raise HTTPException(409, "Release in use")
            key = dict(entity="release_state", record=str(number))
            version = db.scalar(
                sa.select(sa.func.count()).select_from(history).filter_by(**key)
            )
            db.execute(
                history.insert().values(
                    **key,
                    version=version + 1,
                    snapshot=dict(
                        number=number,
                        archived=archive,
                        editor=req.state.actor,
                        modified=datetime.now(timezone.utc).isoformat(),
                    ),
                )
            )
            return sorted(archived(db))

    @app.get(PREFIX + "/info")
    def info(req: Request):
        with engine.connect() as db:
            return dict(
                actor=req.state.actor,
                role=req.state.role,
                demo=demo,
                database=engine.dialect.name,
                archived=sorted(archived(db)),
                releases=[
                    dict(x)
                    for x in db.execute(
                        sa.select(
                            releases.c.id, releases.c.author, releases.c.created
                        ).order_by(releases.c.id.desc())
                    ).mappings()
                ],
                pins=dict(db.execute(sa.select(pins)).all()),
                tables={
                    k: dict(
                        title=labels[k],
                        fields={
                            c.name: dict(
                                type=c.info["kind"],
                                required=not c.nullable,
                                readonly=c.name in readonly,
                            )
                            for c in t.c
                        },
                    )
                    for k, t in tables.items()
                    if k not in SECURITY or req.state.role == "admin"
                },
            )

    @app.get(PREFIX + "/rows/{key}")
    def rows(
        req: Request,
        key: str,
        q: str = "",
        sort: str = "code",
        desc: bool = False,
        offset: int = 0,
        limit: int = 100,
        filters: str = "{}",
        purpose: str = "",
        lookup: bool = False,
    ):
        access(req, key)
        t = tables[key]
        fields = json.loads(filters)
        if (
            sort not in t.c
            or not isinstance(fields, dict)
            or not set(fields) <= set(t.c.keys())
        ):
            raise ValueError("column")
        stmt = sa.select(t)
        if key == "revit_family_types" and purpose:
            families = tables["revit_families"]
            stmt = stmt.where(
                t.c.family.in_(sa.select(families.c.id).filter_by(purpose=purpose))
            )
        if lookup:
            stmt = stmt.with_only_columns(t.c.id, t.c.code, t.c.name).where(
                t.c.status != "archived"
            )
        if len(q) > 256:
            raise ValueError("search length")
        for k, v in fields.items():
            stmt = stmt.where(
                sa.cast(t.c[k], sa.String).contains(str(v), autoescape=True)
            )
        order = (
            sa.cast(t.c[sort], sa.String)
            if t.c[sort].info["kind"] == "json"
            else t.c[sort]
        )
        stmt = stmt.order_by(order.desc() if desc else order, t.c.id)
        start = max(0, offset)
        size = min(500, max(1, limit))
        with engine.connect() as db:
            if q:
                variants = query_variants(q)
                total = 0
                page = []
                for row in db.execution_options(yield_per=500).execute(stmt).mappings():
                    if (
                        score(
                            " ".join(str(x) for x in row.values() if x is not None),
                            q,
                            variants,
                        )
                        is None
                    ):
                        continue
                    if start <= total < start + size:
                        page.append(dict(row))
                    total += 1
                return dict(rows=page, total=total)
            return dict(
                rows=[
                    dict(r)
                    for r in db.execute(stmt.offset(start).limit(size)).mappings()
                ],
                total=db.scalar(
                    sa.select(sa.func.count()).select_from(
                        stmt.order_by(None).subquery()
                    )
                ),
            )

    @app.get(PREFIX + "/record/{key}/{uid}")
    def one(req: Request, key: str, uid: str):
        access(req, key)
        with engine.connect() as db:
            return record(db, key, uid)

    @app.get(PREFIX + "/history/{key}/{uid}")
    def revisions(req: Request, key: str, uid: str):
        access(req, key if key != "pins" else None)
        with engine.connect() as db:
            return list(
                db.scalars(
                    sa.select(history.c.snapshot)
                    .filter_by(entity=key, record=uid)
                    .order_by(history.c.version.desc())
                )
            )

    @app.post(PREFIX + "/changes")
    def changes(req: Request, items: list[Change], preview: bool = False):
        if not 1 <= len(items) <= 10000:
            raise ValueError("batch size")
        for item in items:
            access(req, item.entity)
            if item.entity in ("check_results", "check_runs"):
                raise HTTPException(403, "Use /runs")
        with write(engine, folder, len(items) > 1 and not preview) as db:
            result = []
            aliases = {}
            for item in items:
                data = dict(item.data)
                for fk in tables[item.entity].foreign_keys:
                    val = data.get(fk.parent.name)
                    if isinstance(val, str) and val.startswith("@"):
                        if (
                            val not in aliases
                            or aliases[val][0] != fk.column.table.name
                        ):
                            raise ValueError("unknown reference " + val)
                        data[fk.parent.name] = aliases[val][1]
                if item.restore:
                    data = db.scalar(
                        sa.select(history.c.snapshot).filter_by(
                            entity=item.entity, record=item.id, version=item.restore
                        )
                    )
                    if not data:
                        raise HTTPException(404)
                    data = {k: v for k, v in data.items() if k not in readonly}
                if readonly.intersection(data):
                    raise ValueError("read only")
                result.append(
                    save(
                        db,
                        item.entity,
                        data,
                        req.state.actor,
                        req.state.role,
                        item.id,
                        item.version,
                    )
                )
                if item.alias:
                    if "@" + item.alias in aliases:
                        raise ValueError("duplicate alias")
                    aliases["@" + item.alias] = (item.entity, result[-1]["id"])
            integrity(db)
            if preview:
                db.rollback()
            return result

    @app.get(PREFIX + "/compare")
    @app.get(PREFIX + "/agent/compare_versions")
    def diff(req: Request, start: int | None = None, end: int | None = None):
        with engine.connect() as db:
            if req.state.role == "agent" and not end:
                raise HTTPException(403)
            delta = compare(
                snapshot(db, start), snapshot(db, end) if end else candidate(db)
            )
            delta["projects"] = [
                r.name for r in db.execute(sa.select(tables["projects"].c.name))
            ]
            from .insights import CONSUMERS

            delta["buttons"] = sorted(
                {b for k, _ in delta["affected"] for b in CONSUMERS.get(k, [])}
            )
            return delta

    @app.post(PREFIX + "/publish")
    def publish(req: Request, expected: str):
        access(req, approve=True)
        with write(engine, folder) as db:
            data = candidate(db)
            if digest(data) != expected:
                raise HTTPException(409)
            now = datetime.now(timezone.utc).isoformat()
            number = db.execute(
                releases.insert().values(
                    snapshot=data, digest=expected, author=req.state.actor, created=now
                )
            ).inserted_primary_key[0]
            current = set(db.scalars(sa.select(pins.c.project)))
            for uid, r in data.items():
                if r["entity"] == "projects" and uid not in current:
                    pin(db, uid, number, 0, req.state.actor, now)
            return number

    @app.post(PREFIX + "/pin")
    def move(req: Request, project: str, number: int, expected: int):
        access(req, approve=True)
        with write(engine, folder) as db:
            if number in archived(db):
                raise HTTPException(409, "Archived release")
            pin(
                db,
                project,
                number,
                expected,
                req.state.actor,
                datetime.now(timezone.utc).isoformat(),
            )
            return number

    @app.get(PREFIX + "/sync")
    def sync(project: str, base: int = 0):
        with engine.connect() as db:
            number = db.scalar(sa.select(pins.c.release_id).filter_by(project=project))
            if not number:
                raise HTTPException(404, "Unpublished project")
            data = snapshot(db, number)
            prior = snapshot(db, base)
            return dict(
                project=project,
                number=number,
                base=base,
                digest=digest(data),
                rows={k: r for k, r in data.items() if prior.get(k) != r},
                removed=sorted(prior.keys() - data.keys()),
            )

    @app.post(PREFIX + "/backup")
    def archive(req: Request):
        if req.state.role != "admin":
            raise HTTPException(403)
        return backup(engine, folder)

    @app.post(PREFIX + "/resolve")
    def explain(
        facts: dict, mode: str = "build", entity: str = "equipment_schematic_mappings"
    ):
        if entity not in (
            "mapping_rules",
            "equipment_schematic_mappings",
            "cable_selection_rules",
        ):
            raise HTTPException(422)
        with engine.connect() as db:
            if entity == "cable_selection_rules":
                from lowlife.engineering_core import Catalog

                return Catalog(candidate(db)).cable(
                    facts.get("product"), facts.get("connection_role"), facts
                )
            table = tables[entity]
            stmt = sa.select(table)
            if entity == MAPPING and facts.get("model_type"):
                stmt = stmt.where(table.c.model_type == facts["model_type"])
            return resolve([dict(r) for r in db.execute(stmt).mappings()], facts, mode)

    from . import insights, runs

    runs.register(app, engine, folder)

    insights.register(app, engine, access)
    from .exchange import register

    register(app, engine, folder, access)
    app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
    return app
