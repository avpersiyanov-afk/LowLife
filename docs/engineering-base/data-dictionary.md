# Столбцы

Звёздочка означает NOT NULL. Ссылка ведёт на первичный ключ.

## annotation_templates · Аннотации

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_types · Кабели

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- mark* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## circuit_types · Цепи

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## connection_roles · Назначения подключений

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## customers · Заказчики

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## departments · Отделы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_classes · Классы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- parent — VARCHAR(36) → equipment_classes.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## history · Служебная

- entity* — TEXT
- record* — VARCHAR(36)
- version* — INTEGER
- snapshot* — JSON

## installation_methods · Монтаж

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_categories · Категории ошибок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## knowledge_articles · База знаний

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- body* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## manufacturers · Производители

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## naming_templates · Наименования

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_definitions · Параметры

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- guid — TEXT
- builtin — TEXT
- forge_type — TEXT
- data_type — TEXT
- kind — TEXT
- unit — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_roles · Назначения параметров

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- data_type — TEXT
- kind — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## releases · Служебная

- id* — INTEGER
- digest* — VARCHAR(64)
- snapshot* — JSON
- author — TEXT
- created — TEXT

## requirement_sources · Источники

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- kind* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_categories · Категории

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- builtin — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## roles · Права доступа

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## systems · Системы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- parent — VARCHAR(36) → systems.id
- kind — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## access_groups · Группы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → roles.id
- sid — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_products · Марки кабеля

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- kind* — VARCHAR(36) → cable_types.id
- manufacturer — VARCHAR(36) → manufacturers.id
- cores — INTEGER
- pairs — INTEGER
- area_mm2 — FLOAT
- conductor_mm — FLOAT
- outer_mm — FLOAT
- mass_kg_km — FLOAT
- material — TEXT
- execution — TEXT
- purpose — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_groups · Группы проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## drawing_rules · Оформление

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system — VARCHAR(36) → systems.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_roles · Роли

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- class_id* — VARCHAR(36) → equipment_classes.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## materials · Материалы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- manufacturer — VARCHAR(36) → manufacturers.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_aliases · Имена параметров

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- parameter* — VARCHAR(36) → parameter_definitions.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_requirements · Обязательность

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → parameter_roles.id
- required — BOOLEAN
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_value_rules · Значения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → parameter_roles.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## permissions · Полномочия

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → roles.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## projects · Проекты

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- customer — VARCHAR(36) → customers.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirement_documents · Документы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- origin* — VARCHAR(36) → requirement_sources.id
- customer — VARCHAR(36) → customers.id
- url — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## routing_systems · Трассы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## schematic_groups · Группы схем

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_templates · Решения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## task_templates · Шаблоны заданий

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- department — VARCHAR(36) → departments.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## users · Сотрудники

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- department — VARCHAR(36) → departments.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## buildings · Корпуса

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_aliases · Аналоги

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- cable* — VARCHAR(36) → cable_products.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_catalog_mappings · Спецификации

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- cable* — VARCHAR(36) → cable_products.id
- system* — VARCHAR(36) → systems.id
- schedule_key* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_characteristics · Электрические свойства

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- cable* — VARCHAR(36) → cable_products.id
- value — TEXT
- unit — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_profiles · Профили проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment · Изделия

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → equipment_roles.id
- manufacturer — VARCHAR(36) → manufacturers.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## legacy_mappings · Проектные пары

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- designation — TEXT
- node_family — TEXT
- node_type — TEXT
- model_family — TEXT
- model_type — TEXT
- enabled — BOOLEAN
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## migration_inputs · Импорт

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- kind* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## parameter_bindings · Привязки

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- role* — VARCHAR(36) → parameter_roles.id
- parameter* — VARCHAR(36) → parameter_definitions.id
- project — VARCHAR(36) → projects.id
- category — VARCHAR(36) → revit_categories.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## pins · Служебная

- project* — VARCHAR(36) → projects.id
- release_id* — INTEGER → releases.id

## project_disciplines · Разделы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## project_models · Модели

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- external_uid — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## project_profiles · Профили

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## project_stages · Стадии

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirement_revisions · Редакции

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- document* — VARCHAR(36) → requirement_documents.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_families · Семейства

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- category* — VARCHAR(36) → revit_categories.id
- purpose* — TEXT
- role — VARCHAR(36) → equipment_roles.id
- library_path — TEXT
- fingerprint — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## routing_types · Типы трасс

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- route* — VARCHAR(36) → routing_systems.id
- kind — TEXT
- width_mm — FLOAT
- height_mm — FLOAT
- diameter_mm — FLOAT
- fill_percent — FLOAT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_versions · Редакции решений

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- solution* — VARCHAR(36) → solution_templates.id
- revision* — INTEGER
- group_id — VARCHAR(36) → schematic_groups.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## task_dependencies · Зависимости

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template* — VARCHAR(36) → task_templates.id
- dependency* — VARCHAR(36) → task_templates.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## user_roles · Назначения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- employee* — VARCHAR(36) → users.id
- role* — VARCHAR(36) → roles.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_runs · Запуски

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- release_id* — INTEGER
- started* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## clearance_rules · Зоны доступа

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- route* — VARCHAR(36) → routing_types.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_aliases · Синонимы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_characteristics · Характеристики

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- value — TEXT
- unit — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_connections · Подключения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- role* — VARCHAR(36) → connection_roles.id
- circuit — VARCHAR(36) → circuit_types.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_parameters · Параметры изделий

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- role* — VARCHAR(36) → parameter_roles.id
- value — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_relations · Связи

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- related* — VARCHAR(36) → equipment.id
- kind — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_systems · Системы изделия

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## legend_lists · Списки легенд

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- systems — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## mapping_rules · Универсальные правила

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- relation* — TEXT
- kind* — TEXT
- origin* — TEXT
- destination* — TEXT
- direction* — TEXT
- customer — VARCHAR(36) → customers.id
- project — VARCHAR(36) → projects.id
- model — VARCHAR(36) → project_models.id
- overrides — VARCHAR(36) → mapping_rules.id
- valid_from — TEXT
- valid_to — TEXT
- conditions — JSON
- priority — INTEGER
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## model_systems · Системы модели

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- system* — VARCHAR(36) → systems.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## opening_rules · Отверстия

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- route* — VARCHAR(36) → routing_types.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## project_overrides · Исключения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- profile* — VARCHAR(36) → project_profiles.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirements · Требования

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → requirement_revisions.id
- body* — TEXT
- clause — TEXT
- owner — TEXT
- product — VARCHAR(36) → equipment.id
- kind — TEXT
- url — TEXT
- valid_from — TEXT
- valid_to — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_family_parameters · Параметры семейств

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- family* — VARCHAR(36) → revit_families.id
- parameter* — VARCHAR(36) → parameter_definitions.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_family_types · Типоразмеры

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- family* — VARCHAR(36) → revit_families.id
- role — VARCHAR(36) → equipment_roles.id
- fingerprint — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_family_versions · Версии семейств

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- family* — VARCHAR(36) → revit_families.id
- fingerprint — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## routing_compatibility_rules · Совместимость

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- route* — VARCHAR(36) → routing_types.id
- method* — VARCHAR(36) → installation_methods.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## routing_constraints · Ограничения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- route* — VARCHAR(36) → routing_types.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## sections · Секции

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- building* — VARCHAR(36) → buildings.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_components · Компоненты

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → solution_versions.id
- product — VARCHAR(36) → equipment.id
- role — VARCHAR(36) → equipment_roles.id
- nested — VARCHAR(36) → solution_versions.id
- quantity* — INTEGER
- kind* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_conditions · Применимость

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → solution_versions.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_documents · Документация

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → solution_versions.id
- url* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## tag_profiles · Профили марок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- offset_mm — FLOAT
- gap_mm — FLOAT
- shelf_mm — FLOAT
- cluster_mm — FLOAT
- attach_to_family — BOOLEAN
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## task_rules · Правила заданий

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template* — VARCHAR(36) → task_templates.id
- role — VARCHAR(36) → equipment_roles.id
- edition — VARCHAR(36) → solution_versions.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## assignments · Задания

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template — VARCHAR(36) → task_templates.id
- product — VARCHAR(36) → equipment.id
- project* — VARCHAR(36) → projects.id
- edition — VARCHAR(36) → solution_versions.id
- department — VARCHAR(36) → departments.id
- requirement — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## cable_selection_rules · Выбор кабеля

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- port* — VARCHAR(36) → equipment_connections.id
- system* — VARCHAR(36) → systems.id
- cable* — VARCHAR(36) → cable_products.id
- requirement* — VARCHAR(36) → requirements.id
- conditions — JSON
- priority — INTEGER
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## checks · Проверки

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- requirement — VARCHAR(36) → requirements.id
- handler — TEXT
- group_id — VARCHAR(36) → check_groups.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## connection_rules · Правила соединения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- port* — VARCHAR(36) → equipment_connections.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_schematic_mappings · Сопоставления

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- system* — VARCHAR(36) → systems.id
- model_type* — VARCHAR(36) → revit_family_types.id
- node — VARCHAR(36) → revit_family_types.id
- group_id — VARCHAR(36) → schematic_groups.id
- role — VARCHAR(36) → equipment_roles.id
- designation — TEXT
- purpose — TEXT
- project — VARCHAR(36) → projects.id
- conditions — JSON
- priority — INTEGER
- customer — VARCHAR(36) → customers.id
- model — VARCHAR(36) → project_models.id
- overrides — VARCHAR(36) → equipment_schematic_mappings.id
- valid_from — TEXT
- valid_to — TEXT
- preferred — BOOLEAN
- allowed — BOOLEAN
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## equipment_tag_mappings · Марки

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- tag* — VARCHAR(36) → revit_family_types.id
- view_kind — TEXT
- scale — INTEGER
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## legend_members · Строки легенд

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- list_id* — VARCHAR(36) → legend_lists.id
- symbol* — VARCHAR(36) → revit_family_types.id
- label — TEXT
- systems — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## levels · Уровни

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- section* — VARCHAR(36) → sections.id
- elevation — FLOAT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## model_family_bindings · Типы в модели

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- symbol* — VARCHAR(36) → revit_family_types.id
- unique_id* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## product_types · Представления

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- product* — VARCHAR(36) → equipment.id
- symbol* — VARCHAR(36) → revit_family_types.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirement_exceptions · Отступления

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- requirement* — VARCHAR(36) → requirements.id
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirement_links · Ссылки

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- requirement* — VARCHAR(36) → requirements.id
- related* — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## requirement_scopes · Области

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- requirement* — VARCHAR(36) → requirements.id
- system — VARCHAR(36) → systems.id
- project — VARCHAR(36) → projects.id
- conditions — JSON
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## revit_family_aliases · Имена семейств

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- family* — VARCHAR(36) → revit_families.id
- symbol — VARCHAR(36) → revit_family_types.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## schematic_members · Состав группы

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- group_id* — VARCHAR(36) → schematic_groups.id
- node* — VARCHAR(36) → revit_family_types.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_connections · Соединения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- start_id* — VARCHAR(36) → solution_components.id
- end_id* — VARCHAR(36) → solution_components.id
- cable — VARCHAR(36) → cable_products.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_requirements · Требования решения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → solution_versions.id
- requirement* — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_variants · Варианты

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- component* — VARCHAR(36) → solution_components.id
- product* — VARCHAR(36) → equipment.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## task_requirements · Условия заданий

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- template* — VARCHAR(36) → task_templates.id
- requirement* — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## unidentified · Неопознанные

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- model* — VARCHAR(36) → project_models.id
- unique_id* — TEXT
- family_name* — TEXT
- category* — TEXT
- symbol — VARCHAR(36) → revit_family_types.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_applicability · Применение проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- rule* — VARCHAR(36) → checks.id
- project — VARCHAR(36) → projects.id
- customer — VARCHAR(36) → customers.id
- system — VARCHAR(36) → systems.id
- role — VARCHAR(36) → equipment_roles.id
- class_id — VARCHAR(36) → equipment_classes.id
- family — VARCHAR(36) → revit_families.id
- symbol — VARCHAR(36) → revit_family_types.id
- solution — VARCHAR(36) → solution_templates.id
- parameter — VARCHAR(36) → parameter_roles.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_exceptions · Исключения проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- rule* — VARCHAR(36) → checks.id
- project* — VARCHAR(36) → projects.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_requirements · Основания

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- rule* — VARCHAR(36) → checks.id
- requirement* — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_versions · Версии проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- rule* — VARCHAR(36) → checks.id
- method* — TEXT
- revision* — INTEGER
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## instances · Экземпляры

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- binding* — VARCHAR(36) → model_family_bindings.id
- unique_id* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issues · Замечания

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- project* — VARCHAR(36) → projects.id
- system — VARCHAR(36) → systems.id
- stage — VARCHAR(36) → project_stages.id
- owner — TEXT
- category — VARCHAR(36) → issue_categories.id
- product — VARCHAR(36) → equipment.id
- rule — VARCHAR(36) → checks.id
- cause — TEXT
- remedy — TEXT
- occurrences — INTEGER
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## schematic_parameter_mappings · Передача

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- mapping* — VARCHAR(36) → equipment_schematic_mappings.id
- origin* — VARCHAR(36) → parameter_roles.id
- destination* — VARCHAR(36) → parameter_roles.id
- direction* — TEXT
- operation* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## solution_checks · Контроль

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → solution_versions.id
- rule* — VARCHAR(36) → checks.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## task_revisions · Версии заданий

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- task* — VARCHAR(36) → assignments.id
- revision* — INTEGER
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_parameters · Настройки проверок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- edition* — VARCHAR(36) → check_versions.id
- parameter — VARCHAR(36) → parameter_roles.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## check_results · Результаты

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- run* — VARCHAR(36) → check_runs.id
- edition* — VARCHAR(36) → check_versions.id
- element_id — TEXT
- unique_id — TEXT
- view_name — TEXT
- sheet — TEXT
- actual — TEXT
- expected — TEXT
- severity — TEXT
- requirement — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_attachments · Вложения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- url* — TEXT
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_causes · Причины

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_check_links · Проверки ошибок

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- rule* — VARCHAR(36) → checks.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_comments · Обсуждение

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_occurrences · Повторения

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- instance — VARCHAR(36) → instances.id
- family — VARCHAR(36) → revit_families.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## issue_solutions · Исправления

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- issue* — VARCHAR(36) → issues.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT

## knowledge_links · Связи статей

- id* — VARCHAR(36)
- code* — TEXT
- name* — TEXT
- description — TEXT
- status* — TEXT
- active* — BOOLEAN
- source — TEXT
- scope — TEXT
- comments — TEXT
- attributes — JSON
- article* — VARCHAR(36) → knowledge_articles.id
- issue — VARCHAR(36) → issues.id
- requirement — VARCHAR(36) → requirements.id
- version* — INTEGER
- created* — TEXT
- modified* — TEXT
- author* — TEXT
- editor* — TEXT
