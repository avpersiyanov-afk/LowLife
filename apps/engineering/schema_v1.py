"""Immutable schema for revision 001. ! required, references name the target table."""

import sqlalchemy as sa

SPEC = """
systems Системы parent:systems kind
projects Проекты customer:customers
customers Заказчики
project_models Модели project:projects! external_uid
model_systems Системы_модели model:project_models! system:systems!
project_stages Стадии project:projects!
project_disciplines Разделы project:projects! system:systems!
project_profiles Профили project:projects!
project_overrides Исключения profile:project_profiles! conditions:json
buildings Корпуса project:projects!
sections Секции building:buildings!
levels Уровни section:sections! elevation:number
departments Отделы
users Сотрудники department:departments
roles Права_доступа
permissions Полномочия role:roles!
access_groups Группы role:roles! sid
user_roles Назначения employee:users! role:roles!
equipment_classes Классы parent:equipment_classes
equipment_roles Роли class_id:equipment_classes!
manufacturers Производители
equipment Изделия role:equipment_roles! manufacturer:manufacturers
materials Материалы manufacturer:manufacturers
equipment_systems Системы_изделия product:equipment! system:systems!
equipment_aliases Синонимы product:equipment!
equipment_characteristics Характеристики product:equipment! value unit
equipment_relations Связи product:equipment! related:equipment! kind
revit_categories Категории builtin
revit_families Семейства category:revit_categories! purpose! role:equipment_roles library_path fingerprint
revit_family_types Типоразмеры family:revit_families! role:equipment_roles fingerprint
revit_family_versions Версии_семейств family:revit_families! fingerprint
revit_family_aliases Имена_семейств family:revit_families! symbol:revit_family_types
revit_family_parameters Параметры_семейств family:revit_families! parameter:parameter_definitions!
model_family_bindings Типы_в_модели model:project_models! symbol:revit_family_types! unique_id!
instances Экземпляры binding:model_family_bindings! unique_id!
product_types Представления product:equipment! symbol:revit_family_types! conditions:json
schematic_groups Группы_схем system:systems!
schematic_members Состав_группы group_id:schematic_groups! node:revit_family_types!
equipment_schematic_mappings Сопоставления system:systems! model_type:revit_family_types! node:revit_family_types group_id:schematic_groups role:equipment_roles designation purpose project:projects conditions:json priority:int customer:customers model:project_models overrides:equipment_schematic_mappings valid_from valid_to preferred:bool allowed:bool
parameter_roles Назначения_параметров data_type kind
parameter_definitions Параметры guid builtin forge_type data_type kind unit
parameter_aliases Имена_параметров parameter:parameter_definitions!
parameter_bindings Привязки role:parameter_roles! parameter:parameter_definitions! project:projects category:revit_categories
parameter_requirements Обязательность role:parameter_roles! required:bool conditions:json
parameter_value_rules Значения role:parameter_roles! conditions:json
equipment_parameters Параметры_изделий product:equipment! role:parameter_roles! value
schematic_parameter_mappings Передача mapping:equipment_schematic_mappings! origin:parameter_roles! destination:parameter_roles! direction! operation!
equipment_tag_mappings Марки product:equipment! tag:revit_family_types! view_kind scale:int conditions:json
annotation_templates Аннотации template!
drawing_rules Оформление system:systems conditions:json
naming_templates Наименования template!
cable_types Кабели mark!
cable_products Марки_кабеля kind:cable_types! manufacturer:manufacturers cores:int pairs:int area_mm2:number conductor_mm:number outer_mm:number mass_kg_km:number material execution purpose
cable_characteristics Электрические_свойства cable:cable_products! value unit
cable_aliases Аналоги cable:cable_products!
cable_catalog_mappings Спецификации cable:cable_products! system:systems! schedule_key!
circuit_types Цепи
connection_roles Назначения_подключений
equipment_connections Подключения product:equipment! role:connection_roles! circuit:circuit_types
connection_rules Правила_соединения port:equipment_connections! conditions:json
cable_selection_rules Выбор_кабеля port:equipment_connections! system:systems! cable:cable_products! requirement:requirements! conditions:json priority:int
routing_systems Трассы system:systems!
routing_types Типы_трасс route:routing_systems! kind width_mm:number height_mm:number diameter_mm:number fill_percent:number
installation_methods Монтаж
routing_compatibility_rules Совместимость route:routing_types! method:installation_methods! conditions:json
clearance_rules Зоны_доступа route:routing_types! conditions:json
opening_rules Отверстия route:routing_types! conditions:json
routing_constraints Ограничения route:routing_types! conditions:json
solution_templates Решения system:systems!
solution_versions Редакции_решений solution:solution_templates! revision:int! group_id:schematic_groups
solution_components Компоненты edition:solution_versions! product:equipment role:equipment_roles nested:solution_versions quantity:int! kind!
solution_connections Соединения start_id:solution_components! end_id:solution_components! cable:cable_products
solution_conditions Применимость edition:solution_versions! conditions:json
solution_variants Варианты component:solution_components! product:equipment!
solution_documents Документация edition:solution_versions! url!
solution_checks Контроль edition:solution_versions! rule:checks!
solution_requirements Требования_решения edition:solution_versions! requirement:requirements!
requirement_sources Источники kind!
requirement_documents Документы origin:requirement_sources! customer:customers url
requirement_revisions Редакции document:requirement_documents!
requirements Требования edition:requirement_revisions! body! clause owner product:equipment kind url valid_from valid_to
requirement_scopes Области requirement:requirements! system:systems project:projects conditions:json
requirement_exceptions Отступления requirement:requirements! project:projects!
requirement_links Ссылки requirement:requirements! related:requirements!
check_groups Группы_проверок system:systems
checks Проверки requirement:requirements handler group_id:check_groups
check_versions Версии_проверок rule:checks! method! revision:int!
check_parameters Настройки_проверок edition:check_versions! parameter:parameter_roles
check_applicability Применение_проверок rule:checks! project:projects customer:customers system:systems role:equipment_roles class_id:equipment_classes family:revit_families symbol:revit_family_types solution:solution_templates parameter:parameter_roles
check_requirements Основания rule:checks! requirement:requirements!
check_profiles Профили_проверок project:projects!
check_runs Запуски model:project_models! release_id:int! started!
check_results Результаты run:check_runs! edition:check_versions! element_id unique_id view_name sheet actual expected severity requirement:requirements
check_exceptions Исключения_проверок rule:checks! project:projects!
issue_categories Категории_ошибок
issue_occurrences Повторения issue:issues! instance:instances family:revit_families
issue_causes Причины issue:issues!
issue_solutions Исправления issue:issues!
issue_comments Обсуждение issue:issues!
issue_attachments Вложения issue:issues! url!
issue_check_links Проверки_ошибок issue:issues! rule:checks!
knowledge_articles База_знаний body!
knowledge_links Связи_статей article:knowledge_articles! issue:issues requirement:requirements
task_templates Шаблоны_заданий department:departments
task_requirements Условия_заданий template:task_templates! requirement:requirements!
task_dependencies Зависимости template:task_templates! dependency:task_templates!
task_rules Правила_заданий template:task_templates! role:equipment_roles edition:solution_versions
task_revisions Версии_заданий task:assignments! revision:int!
unidentified Неопознанные model:project_models! unique_id! family_name! category! symbol:revit_family_types
legacy_mappings Проектные_пары project:projects! designation node_family node_type model_family model_type enabled:bool
migration_inputs Импорт project:projects! kind!
mapping_rules Универсальные_правила relation! kind! origin! destination! direction! customer:customers project:projects model:project_models overrides:mapping_rules valid_from valid_to conditions:json priority:int
issues Замечания project:projects! system:systems stage:project_stages owner category:issue_categories product:equipment rule:checks cause remedy occurrences:int
assignments Задания template:task_templates product:equipment project:projects! edition:solution_versions department:departments requirement:requirements
"""
types = dict(
    text=sa.Text, number=sa.Float, int=sa.Integer, bool=sa.Boolean, json=sa.JSON
)
meta = sa.MetaData()
labels = {}
tables = {}
unique = dict(
    unidentified=["model", "unique_id"],
    solution_versions=["solution", "revision"],
    model_family_bindings=["model", "unique_id"],
    model_systems=["model", "system"],
    equipment_systems=["product", "system"],
)


def register_table(line):
    key, label, *fields = line.split()
    labels[key] = label.replace("_", " ")
    cols = [sa.Column("id", sa.String(36), primary_key=True, info=dict(kind="text"))]
    for field in [
        "code!",
        "name!",
        "description",
        "status!",
        "active:bool!",
        "source",
        "scope",
        "comments",
        "attributes:json",
        *fields,
        "version:int!",
        "created!",
        "modified!",
        "author!",
        "editor!",
    ]:
        name, _, kind = field.rstrip("!").partition(":")
        kind = kind or "text"
        args = (
            [types[kind]]
            if kind in types
            else [sa.String(36), sa.ForeignKey(kind + ".id")]
        )
        cols.append(
            sa.Column(
                name,
                *args,
                nullable=not field.endswith("!"),
                unique=name == "code",
                index=kind not in types,
                info=dict(kind=kind),
            )
        )
        if kind in ("number", "int") and name not in ("elevation", "priority"):
            cols.append(sa.CheckConstraint(name + " > 0"))
    if key in unique:
        cols.append(sa.UniqueConstraint(*unique[key]))
    tables[key] = sa.Table(
        key,
        meta,
        *cols,
        sa.CheckConstraint(
            "status in ('draft','proposed','review','approved','rejected','disabled','archived')"
        ),
    )


for definition in SPEC.strip().splitlines():
    register_table(definition)
releases = sa.Table(
    "releases",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("digest", sa.String(64), nullable=False),
    sa.Column("snapshot", sa.JSON, nullable=False),
    sa.Column("author", sa.Text),
    sa.Column("created", sa.Text),
)
pins = sa.Table(
    "pins",
    meta,
    sa.Column("project", sa.ForeignKey("projects.id"), primary_key=True),
    sa.Column("release_id", sa.ForeignKey("releases.id"), nullable=False),
)
history = sa.Table(
    "history",
    meta,
    sa.Column("entity", sa.Text, primary_key=True),
    sa.Column("record", sa.String(36), primary_key=True),
    sa.Column("version", sa.Integer, primary_key=True),
    sa.Column("snapshot", sa.JSON, nullable=False),
)

BASE_TABLES = tuple(meta.sorted_tables)
LEGENDS = """
legend_lists Списки_легенд model:project_models! systems
legend_members Строки_легенд list_id:legend_lists! symbol:revit_family_types! label systems
tag_profiles Профили_марок model:project_models! offset_mm:number gap_mm:number shelf_mm:number cluster_mm:number attach_to_family:bool
"""
unique["legend_members"] = ["list_id", "symbol"]
for definition in LEGENDS.strip().splitlines():
    register_table(definition)
LEGEND_TABLES = tuple(t for t in meta.sorted_tables if t not in BASE_TABLES)
