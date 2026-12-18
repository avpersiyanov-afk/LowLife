"""Immutable check results, tied to the exact published snapshot."""

from datetime import datetime
from uuid import UUID
from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
import sqlalchemy as sa
from lowlife.engineering_checks import eligible
from lowlife.engineering_core import Catalog
from lowlife.documentation_check_core import rule_matches
from lowlife.documentation_history import digest
from .database import tables, save, record
from .publication import snapshot
from .storage import write


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    element_id: int | None = None
    unique_id: str = ""
    sheet: str = ""
    view_name: str = ""
    actual: str | None = None
    expected: str | None = None
    description: str = ""
    severity: str = "review"


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: UUID
    release: int = Field(gt=0)
    model: str
    system: str | None = None
    started: datetime
    keys: list[str] = Field(min_length=1, max_length=500)
    results: list[Observation] = Field(max_length=10000)


def context(db, release, model, system, day):
    data = snapshot(db, release)
    m = data.get(model)
    if not m or m["entity"] != "project_models" or not m["active"]:
        raise HTTPException(422, "Unknown model for this release")
    project = m["project"]
    if system and data.get(system, {}).get("entity") != "systems":
        raise HTTPException(422, "Unknown system")
    facts = dict(
        project=project,
        customer=data[project].get("customer"),
        system=system,
        model=model,
        date=day,
    )
    catalog = Catalog(data)
    return data, eligible(catalog, facts)


def register(app, engine, folder):
    @app.post("/api/v1/runs")
    def submit(req: Request, report: Report):
        token = str(report.token)
        signature = digest(report.model_dump(mode="json"))
        with write(engine, folder, len(report.results) > 1) as db:
            prior = (
                db.execute(sa.select(tables["check_runs"]).filter_by(code=token))
                .mappings()
                .first()
            )
            if prior:
                if (
                    prior["attributes"]["digest"] != signature
                    or prior.author != req.state.actor
                ):
                    raise HTTPException(409)
                return dict(id=prior.id, duplicate=True)
            data, available = context(
                db,
                report.release,
                report.model,
                report.system,
                report.started.date().isoformat(),
            )
            if not set(report.keys) <= available.keys() or any(
                x.key not in report.keys for x in report.results
            ):
                raise ValueError("Unregistered check or incompatible scope")
            run = save(
                db,
                "check_runs",
                dict(
                    code=token,
                    name=report.started.isoformat(),
                    model=report.model,
                    release_id=report.release,
                    started=report.started.isoformat(),
                    source="audit",
                    attributes=dict(
                        digest=signature,
                        system=report.system,
                        keys=report.keys,
                        editions={k: available[k][0]["id"] for k in report.keys},
                    ),
                ),
                req.state.actor,
                "editor",
            )
            for pos, x in enumerate(report.results):
                edition, rule = available[x.key]
                values = x.model_dump(exclude={"key"})
                if x.element_id is not None:
                    values["element_id"] = str(x.element_id)
                check = data[edition["rule"]]
                save(
                    db,
                    "check_results",
                    dict(
                        values,
                        code=token + "-" + str(pos),
                        name=check["code"],
                        run=run["id"],
                        source="audit",
                        edition=edition["id"],
                        requirement=check.get("requirement"),
                        attributes=dict(key=x.key),
                    ),
                    req.state.actor,
                    "editor",
                )
            return dict(id=run["id"], duplicate=False)

    @app.get("/api/v1/runs/{uid}")
    def replay(uid: str):
        with engine.connect() as db:
            run = record(db, "check_runs", uid)
            info = run["attributes"]
            data, available = context(
                db, run["release_id"], run["model"], info["system"], run["started"][:10]
            )
            rows = []
            for row in db.execute(
                sa.select(tables["check_results"]).filter_by(run=uid)
            ).mappings():
                key = row["attributes"]["key"]
                edition, rule = available[key]
                rows.append(
                    dict(
                        row,
                        revision=edition["revision"],
                        check=data[edition["rule"]]["code"],
                        replay=rule_matches(rule, row.actual is not None, row.actual)
                        if rule
                        else None,
                    )
                )
            return dict(run=run, results=rows)
