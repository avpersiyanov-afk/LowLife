"""Synthetic fixtures. Only called for the isolated loopback demo."""

import sqlalchemy as sa
from .database import tables, save, integrity


def seed(engine):
    with engine.begin() as db:
        if db.scalar(sa.select(tables["projects"].c.id)):
            return

        def add(key, code, name, **kw):
            return save(
                db,
                key,
                dict(code=code, name=name, source="demo", status="approved", **kw),
                "Demo",
                "admin",
            )["id"]

        system = db.scalar(sa.select(tables["systems"].c.id).filter_by(code="СКУД"))
        project = add("projects", "LAB", "Учебный корпус")
        add("project_models", "LAB-01", "Учебная модель", project=project)
        klass = add("equipment_classes", "ACS", "Контроль доступа")
        role = add("equipment_roles", "READER", "Считыватель карт", class_id=klass)
        product = add(
            "equipment",
            "R-01",
            "Считыватель",
            role=role,
            description="Входная группа · учебный пример",
        )
        add(
            "equipment_systems",
            "SYS-R",
            "Контроль доступа",
            product=product,
            system=system,
        )
        symbols = []
        for purpose, label, cat in [
            ("model", "Оборудование", "OST_SecurityDevices"),
            ("schematic", "Узел", "OST_DetailComponents"),
            ("tag", "Марка", "OST_SecurityDeviceTags"),
        ]:
            category = add("revit_categories", cat, label, builtin=cat)
            family = add(
                "revit_families",
                purpose,
                "Demo · " + label,
                category=category,
                purpose=purpose,
            )
            symbols.append(
                add("revit_family_types", purpose, label + " R-01", family=family)
            )
        add(
            "product_types",
            "R-M",
            "Тип считывателя",
            product=product,
            symbol=symbols[0],
        )
        add(
            "equipment_tag_mappings",
            "R-T",
            "Марка на плане",
            product=product,
            tag=symbols[2],
        )
        pair = add(
            "equipment_schematic_mappings",
            "R-S",
            "Считыватель → узел",
            system=system,
            model_type=symbols[0],
            node=symbols[1],
            preferred=True,
            allowed=True,
            priority=10,
            attributes={"category": "Считыватель", "designation": "R"},
        )
        a = add("parameter_roles", "SRC", "Адрес устройства")
        b = add("parameter_roles", "DST", "Адрес на схеме")
        add(
            "schematic_parameter_mappings",
            "R-P",
            "Адрес",
            origin=a,
            destination=b,
            mapping=pair,
            direction="forward",
            operation="copy",
        )
        solution = add("solution_templates", "ACCESS", "Точка прохода", system=system)
        edition = add(
            "solution_versions",
            "ACCESS-1",
            "Базовая комплектация",
            solution=solution,
            revision=1,
        )
        add(
            "solution_components",
            "ACCESS-R",
            "Считыватель",
            edition=edition,
            product=product,
            quantity=1,
            kind="required",
        )
        for i, name in enumerate(
            [
                "Контроллер",
                "Кнопка выхода",
                "Извещатель открытия",
                "Электромагнитный замок",
                "Блок питания",
                "Интерфейсный модуль",
            ]
        ):
            other = add("equipment_roles", "ROLE-" + str(i), name, class_id=klass)
            add("equipment", "ACS-0" + str(i + 1), name, role=other)
        integrity(db)
