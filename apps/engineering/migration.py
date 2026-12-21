"""Idempotent translation of an explicitly exported Revit settings bundle."""

from lowlife.documentation_mapping import signature, FIELDS
from lowlife.documentation_history import digest
from lowlife.engineering_core import SYSTEMS
from .database import tables, record, save
import sqlalchemy as sa


def convert(db, payload, project, actor):
    model = payload["model"]
    if (
        project != payload["project"]
        or record(db, "project_models", model)["project"] != project
    ):
        raise ValueError("source model")
    report = []
    memo = {}

    def ensure(key, identity, name, **values):
        code = "M-" + digest([project, key, identity])[:28]
        if code in memo:
            return memo[code]
        data = dict(values, name=name, code=code, source="migration")
        old = db.execute(sa.select(tables[key]).filter_by(code=code)).mappings().first()
        if old:
            action = "skip" if all(old[k] == v for k, v in data.items()) else "conflict"
            uid = old.id
        else:
            action = "draft"
            uid = save(db, key, data, actor, "editor")["id"]
        memo[code] = uid
        report.append([action, key, name, code])
        return uid

    bindings = tables["model_family_bindings"]

    def symbol(item, purpose):
        identity = [model, item["unique_id"]]
        existing = db.scalar(
            sa.select(bindings.c.symbol).filter_by(
                model=model, unique_id=item["unique_id"]
            )
        )
        if existing:
            return existing
        bic = item["category"]
        cat = tables["revit_categories"]
        category = db.scalar(sa.select(cat.c.id).filter_by(builtin=bic)) or ensure(
            "revit_categories", bic, bic, builtin=bic
        )
        family = ensure(
            "revit_families",
            [purpose, bic, item["family"]],
            item["family"],
            category=category,
            purpose=purpose,
        )
        uid = ensure("revit_family_types", identity, item["name"], family=family)
        ensure(
            "model_family_bindings",
            identity,
            item["name"],
            model=model,
            symbol=uid,
            unique_id=item["unique_id"],
        )
        return uid

    for r in payload["pairs"]:
        code = SYSTEMS.get(r["system"], {"SOUE": "СОУЭ", "SPA": "СПА"}.get(r["system"]))
        system = db.scalar(sa.select(tables["systems"].c.id).filter_by(code=code))
        a, b = symbol(r["model"], "model"), symbol(r["node"], "schematic")
        ensure(
            "equipment_schematic_mappings",
            [model, system, r["model"]["unique_id"], r["category"]],
            r["category"],
            model=model,
            project=project,
            system=system,
            model_type=a,
            node=b,
            preferred=True,
            allowed=True,
            attributes=dict(category=r["category"]),
        )
    for r in payload["documentation"]:
        sig = signature(r)
        origin = r.get("origin") or list(sig)
        ensure(
            "legacy_mappings",
            [model, origin],
            sig[0] or "—",
            project=project,
            enabled=r["enabled"],
            attributes=dict(origin=origin, signature=list(sig), model=model),
            **dict(zip(FIELDS, sig)),
        )
    for code, systems in payload["parameters"].items():
        role = db.scalar(sa.select(tables["parameter_roles"].c.id).filter_by(code=code))
        if not role:
            raise ValueError("unknown parameter role")
        for value in sorted(set(systems.values())):
            parameter = ensure("parameter_definitions", value, value)
            ensure(
                "parameter_bindings",
                [code, value],
                value,
                project=project,
                role=role,
                parameter=parameter,
                attributes=dict(
                    systems=sorted(k for k, v in systems.items() if v == value)
                ),
            )
    from lowlife.circuit_load import conductor_parts

    for schedule in payload["cables"]:
        if schedule.get("catalog") is not True:
            continue
        for label in schedule["keys"]:
            if not label.strip():
                continue
            parts = conductor_parts(label)
            mark = parts.get("mark") or label
            kind = ensure("cable_types", mark, mark, mark=mark)
            ensure(
                "cable_products",
                [schedule["schedule"], label],
                label,
                kind=kind,
                attributes=dict(
                    schedule=schedule["schedule"],
                    schedule_key=label,
                    proposed_section_mm2=parts.get("section_mm2"),
                ),
            )
    legends = payload["legends"]
    from lowlife.ugo_core import selected_rows

    for group in legends.get("groups", []):
        section = ensure(
            "legend_lists",
            [model, group["name"]],
            group["name"],
            model=model,
            systems=group.get("systems") or "",
        )
        for item in legends.get("types", []):
            uid = item["unique_id"]
            saved = legends["rows"][uid]
            if not selected_rows([saved], group):
                continue
            ref = symbol(item, "schematic")
            ensure(
                "legend_members",
                [model, group["name"], uid],
                item["name"],
                symbol=ref,
                list_id=section,
                label=saved.get("label"),
                systems=saved.get("systems") or "",
            )
    profile = {}
    for k in ("offset_mm", "gap_mm", "shelf_mm", "cluster_mm"):
        if payload["tags"].get(k):
            value = float(str(payload["tags"][k]).replace(",", "."))
            if value > 0:
                profile[k] = value
    if profile:
        ensure(
            "tag_profiles",
            model,
            "Revit",
            model=model,
            attach_to_family=bool(payload["tags"].get("attach_to_family")),
            **profile,
        )
    for k in ("cables", "tags", "legends", "missing"):
        ensure(
            "migration_inputs",
            [model, k],
            k,
            project=project,
            kind=k,
            attributes=dict(model=model, values=payload[k]),
        )
    return report
