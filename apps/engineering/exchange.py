import csv
import io
import json
import zipfile
import sqlalchemy as sa
from fastapi import Request, HTTPException, Response, Body
from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from lowlife.documentation_mapping import signature, FIELDS
from lowlife.documentation_history import digest
from lowlife.text_search import matches
from lowlife.engineering_core import resolve
from .database import tables, save, integrity
from .publication import snapshot
from .storage import write

P = "/api/v1"


def decode(data, fmt):
    if fmt == "xlsx":
        file = io.BytesIO(data)
        try:
            with zipfile.ZipFile(file) as z:
                if (
                    len(z.infolist()) > 300
                    or sum(i.file_size for i in z.infolist()) > 32000000
                ):
                    raise ValueError("xlsx size")
            sheet = load_workbook(file, read_only=True, keep_links=False).worksheets[0]
            rows = sheet.iter_rows(
                max_col=min(sheet.max_column or 64, 64), values_only=True
            )
            keys = list(next(rows))
            while keys and keys[-1] is None:
                keys.pop()
            if any(not k for k in keys):
                raise ValueError("headers")
            return [dict(zip(keys, row)) for row in rows]
        except Exception as exc:
            raise ValueError("Invalid XLSX") from exc
    text = data.decode("utf-8-sig")
    if fmt == "json":
        return json.loads(text)
    return list(
        csv.DictReader(io.StringIO(text), delimiter="\t" if fmt == "tsv" else ",")
    )


def register(app, engine, folder, access):
    @app.get(P + "/excel/{key}")
    def excel(req: Request, key: str):
        access(req, key)
        book = Workbook(write_only=True)
        page = book.create_sheet("LowLife")
        stream = io.BytesIO()
        with engine.connect() as db:
            cols = tables[key].c.keys()
            page.append(cols)
            for row in db.execute(sa.select(tables[key])):
                cells = []
                for v in row:
                    if isinstance(v, dict):
                        v = json.dumps(v, ensure_ascii=False)
                    c = WriteOnlyCell(page, value=v)
                    if isinstance(v, str):
                        c.data_type = "s"
                    cells.append(c)
                page.append(cells)
        book.save(stream)
        return Response(
            stream.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=" + key + ".xlsx"},
        )

    @app.post(P + "/import/{key}")
    def ingest(
        req: Request,
        key: str,
        fmt: str,
        project: str = "",
        apply: bool = False,
        expected: str = "",
        data: bytes = Body(media_type="application/octet-stream"),
    ):
        access(req, key)
        if key in ("check_runs", "check_results"):
            raise HTTPException(403, "Use /runs")
        payload = decode(data, fmt)
        if isinstance(payload, dict):
            payload = payload.get("rows", [payload])
        if not isinstance(payload, list) or not 1 <= len(payload) <= 10000:
            raise ValueError("rows")
        report = []
        with write(engine, folder, apply) as db:
            t = tables[key]
            if (
                key == "migration_inputs"
                and isinstance(payload[0], dict)
                and payload[0].get("schema") == "lowlife-1"
            ):
                from .migration import convert

                if len(payload) != 1:
                    raise ValueError("single bundle required")
                try:
                    report = convert(db, payload[0], project, req.state.actor)
                except (KeyError, AttributeError, TypeError) as exc:
                    raise ValueError("invalid bundle") from exc
                payload = []
            for raw in payload:
                if not isinstance(raw, dict):
                    raise ValueError("row")
                if key == "legacy_mappings":
                    sig = signature(raw)
                    origin = raw.get("origin") or list(sig)
                    values = dict(zip(FIELDS, sig))
                    values.update(
                        project=project,
                        enabled=raw.get("enabled", False),
                        name=sig[0] or "—",
                        attributes=dict(origin=origin, signature=list(sig)),
                        code=digest([project, origin]),
                    )
                elif key == "migration_inputs":
                    values = dict(
                        project=project,
                        name=fmt,
                        kind=fmt,
                        attributes=raw,
                        code=digest([project, raw]),
                    )
                else:
                    values = {}
                    for k, v in raw.items():
                        if k in (
                            "id",
                            "version",
                            "editor",
                            "author",
                            "created",
                            "modified",
                            "status",
                            "source",
                        ) or v in ("", None):
                            continue
                        if k not in t.c:
                            raise ValueError(str(k))
                        if isinstance(v, str) and t.c[k].info["kind"] in (
                            "int",
                            "number",
                            "bool",
                            "json",
                        ):
                            v = json.loads(v)
                        values[k] = v
                if not values.get("code"):
                    raise ValueError("code")
                old = (
                    db.execute(sa.select(t).filter_by(code=values["code"]))
                    .mappings()
                    .first()
                )
                if old:
                    action = (
                        "skip"
                        if all(old[k] == v for k, v in values.items())
                        else "conflict"
                    )
                else:
                    save(
                        db,
                        key,
                        dict(values, source="import"),
                        req.state.actor,
                        req.state.role,
                    )
                    action = "draft"
                report.append([action, values["code"]])
            integrity(db)
            token = digest([report, project, key, fmt, digest(data.hex())])
            if not apply:
                db.rollback()
            elif expected != token or any(x[0] == "conflict" for x in report):
                raise HTTPException(409, "Import changed or conflicts remain")
        return dict(report=report, token=token)

    @app.post(P + "/agent/{operation}")
    def agent(req: Request, operation: str, params: dict, number: int | None = None):
        proposals = {
            "propose_mapping": "equipment_schematic_mappings",
            "propose_solution": "solution_templates",
            "propose_check": "checks",
        }
        if operation in proposals:
            with write(engine, folder) as db:
                row = save(
                    db,
                    proposals[operation],
                    dict(params, status="proposed", source="agent"),
                    req.state.actor,
                    "editor",
                )
                integrity(db)
                return row
        with engine.connect() as db:
            rows = snapshot(db, number)
        if operation in ("expand_solution", "audit_solution", "select_cable", "applicable_requirements"):
            from lowlife.engineering_core import Catalog
            from lowlife.engineering_checks import current_requirement

            catalog = Catalog(rows)
            if operation == "applicable_requirements":
                return [
                    r
                    for r in catalog.by_kind["requirements"]
                    if current_requirement(catalog, r["id"], params)
                ]
            if operation == "audit_solution":
                inventory = params.get("inventory")
                edition = params.get("edition")
                if (not isinstance(edition, str) or not isinstance(inventory, dict)
                        or len(inventory) > 10000 or any(not isinstance(p, str) for p in inventory.values())):
                    raise HTTPException(422, "edition / inventory")
                try:
                    facts = {k: v for k, v in params.items() if k != "inventory"}
                    if facts.get("project"):
                        project = rows.get(facts["project"]) if isinstance(facts["project"], str) else None
                        if not project or project["entity"] != "projects" or not project["active"]:
                            raise ValueError("project")
                        facts["customer"] = project.get("customer")
                    report = catalog.audit_solution(edition, facts, inventory)
                    for part in report["parts"]:
                        part["name"] = rows[part["component"]]["name"]
                        part["path"] = [rows[uid]["code"] for uid in part["editions"]]
                    return report
                except ValueError as exc:
                    raise HTTPException(422, str(exc)) from exc
            if operation == "expand_solution":
                uid = params.get("edition")
                if (
                    rows.get(uid, {}).get("entity") != "solution_versions"
                    or not rows[uid]["active"]
                ):
                    raise HTTPException(404)
                return [
                    dict(item, name=rows[item["component"]]["name"])
                    for item in catalog.components(uid, params)
                ]
            return catalog.cable(
                params.get("product"), params.get("connection_role"), params
            )
        if operation == "get_applicable_checks" and params.get("product"):
            from lowlife.engineering_core import Catalog

            applicable = Catalog(rows).applicable(params["product"])
            return [
                x
                for x in applicable
                if all(
                    not x.get(k) or x[k] == params.get(k)
                    for k in (
                        "project",
                        "customer",
                        "system",
                        "family",
                        "symbol",
                        "solution",
                        "parameter",
                    )
                )
            ]
        if operation == "get_dependencies":
            return [
                r
                for r in rows.values()
                if params.get("id") and params["id"] in r.values()
            ]
        if operation in ("resolve_schematic_family", "explain_mapping"):
            return resolve(
                [
                    r
                    for r in rows.values()
                    if r["entity"] == "equipment_schematic_mappings"
                ],
                params,
            )
        key = {
            "search_equipment": "equipment",
            "get_equipment": "equipment",
            "resolve_family": "revit_family_types",
            "resolve_parameters": "parameter_bindings",
            "get_connection_rules": "connection_rules",
            "get_typical_solution": "solution_templates",
            "get_applicable_checks": "check_applicability",
            "get_requirements": "requirements",
            "get_project_profile": "project_profiles",
            "find_similar_issues": "issues",
        }.get(operation)
        if not key:
            raise HTTPException(404)
        q = params.pop("q", "")
        return [
            r
            for r in rows.values()
            if r["entity"] == key
            and r["active"]
            and matches(r["name"], q)
            and all(r.get(k) == v for k, v in params.items())
        ]

    @app.post(P + "/scan")
    def scan(req: Request, project: str, model: str, items: list[dict]):
        from .database import record

        if not 1 <= len(items) <= 10000:
            raise ValueError("scan size")
        with write(engine, folder, True) as db:
            if record(db, "project_models", model)["project"] != project:
                raise ValueError("wrong model")
            t = tables["unidentified"]
            known = set(db.scalars(sa.select(t.c.unique_id).filter_by(model=model)))
            created = 0
            for item in items:
                uid = item["unique_id"]
                if uid in known:
                    continue
                values = dict(
                    code=digest([model, uid]),
                    name=item["name"],
                    model=model,
                    unique_id=uid,
                    category=item["category"],
                    family_name=item["family"],
                    source="scan",
                    attributes={"used": bool(item.get("used"))},
                )
                save(db, "unidentified", values, req.state.actor, "editor")
                known.add(uid)
                created += 1
            return dict(created=created)

    @app.post(P + "/recognize/{uid}")
    def recognize(req: Request, uid: str, version: int, symbol: str):
        from .database import record

        access(req, approve=True)
        with write(engine, folder) as db:
            x = record(db, "unidentified", uid)
            target = record(db, "revit_family_types", symbol)
            family = record(db, "revit_families", target["family"])
            category = record(db, "revit_categories", family["category"])
            if x["category"] not in (category["builtin"], category["name"]):
                raise ValueError("category mismatch")
            if target["status"] != "approved" or not target["active"]:
                raise ValueError("unapproved type")
            save(
                db,
                "unidentified",
                dict(status="approved", symbol=symbol),
                req.state.actor,
                req.state.role,
                uid,
                version,
            )
            result = save(
                db,
                "model_family_bindings",
                dict(
                    code=x["code"],
                    name=x["name"],
                    symbol=symbol,
                    model=x["model"],
                    unique_id=x["unique_id"],
                    status="approved",
                    source="scan",
                ),
                req.state.actor,
                req.state.role,
            )
            integrity(db)
            return result
