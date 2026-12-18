# Связи

```mermaid
erDiagram
    annotation_templates {
        varchar id PK
    }
    cable_types {
        varchar id PK
    }
    circuit_types {
        varchar id PK
    }
    connection_roles {
        varchar id PK
    }
    customers {
        varchar id PK
    }
    departments {
        varchar id PK
    }
    equipment_classes {
        varchar id PK
    }
    equipment_classes |o--o{ equipment_classes : parent
    history {
        text entity PK
        varchar record PK
        integer version PK
    }
    installation_methods {
        varchar id PK
    }
    issue_categories {
        varchar id PK
    }
    knowledge_articles {
        varchar id PK
    }
    manufacturers {
        varchar id PK
    }
    naming_templates {
        varchar id PK
    }
    parameter_definitions {
        varchar id PK
    }
    parameter_roles {
        varchar id PK
    }
    releases {
        integer id PK
    }
    requirement_sources {
        varchar id PK
    }
    revit_categories {
        varchar id PK
    }
    roles {
        varchar id PK
    }
    systems {
        varchar id PK
    }
    systems |o--o{ systems : parent
    access_groups {
        varchar id PK
    }
    roles ||--o{ access_groups : role
    cable_products {
        varchar id PK
    }
    cable_types ||--o{ cable_products : kind
    manufacturers |o--o{ cable_products : manufacturer
    check_groups {
        varchar id PK
    }
    systems |o--o{ check_groups : system
    drawing_rules {
        varchar id PK
    }
    systems |o--o{ drawing_rules : system
    equipment_roles {
        varchar id PK
    }
    equipment_classes ||--o{ equipment_roles : class_id
    materials {
        varchar id PK
    }
    manufacturers |o--o{ materials : manufacturer
    parameter_aliases {
        varchar id PK
    }
    parameter_definitions ||--o{ parameter_aliases : parameter
    parameter_requirements {
        varchar id PK
    }
    parameter_roles ||--o{ parameter_requirements : role
    parameter_value_rules {
        varchar id PK
    }
    parameter_roles ||--o{ parameter_value_rules : role
    permissions {
        varchar id PK
    }
    roles ||--o{ permissions : role
    projects {
        varchar id PK
    }
    customers |o--o{ projects : customer
    requirement_documents {
        varchar id PK
    }
    requirement_sources ||--o{ requirement_documents : origin
    customers |o--o{ requirement_documents : customer
    routing_systems {
        varchar id PK
    }
    systems ||--o{ routing_systems : system
    schematic_groups {
        varchar id PK
    }
    systems ||--o{ schematic_groups : system
    solution_templates {
        varchar id PK
    }
    systems ||--o{ solution_templates : system
    task_templates {
        varchar id PK
    }
    departments |o--o{ task_templates : department
    users {
        varchar id PK
    }
    departments |o--o{ users : department
    buildings {
        varchar id PK
    }
    projects ||--o{ buildings : project
    cable_aliases {
        varchar id PK
    }
    cable_products ||--o{ cable_aliases : cable
    cable_catalog_mappings {
        varchar id PK
    }
    cable_products ||--o{ cable_catalog_mappings : cable
    systems ||--o{ cable_catalog_mappings : system
    cable_characteristics {
        varchar id PK
    }
    cable_products ||--o{ cable_characteristics : cable
    check_profiles {
        varchar id PK
    }
    projects ||--o{ check_profiles : project
    equipment {
        varchar id PK
    }
    equipment_roles ||--o{ equipment : role
    manufacturers |o--o{ equipment : manufacturer
    legacy_mappings {
        varchar id PK
    }
    projects ||--o{ legacy_mappings : project
    migration_inputs {
        varchar id PK
    }
    projects ||--o{ migration_inputs : project
    parameter_bindings {
        varchar id PK
    }
    parameter_roles ||--o{ parameter_bindings : role
    parameter_definitions ||--o{ parameter_bindings : parameter
    projects |o--o{ parameter_bindings : project
    revit_categories |o--o{ parameter_bindings : category
    pins {
        varchar project PK
    }
    projects ||--o{ pins : project
    releases ||--o{ pins : release_id
    project_disciplines {
        varchar id PK
    }
    projects ||--o{ project_disciplines : project
    systems ||--o{ project_disciplines : system
    project_models {
        varchar id PK
    }
    projects ||--o{ project_models : project
    project_profiles {
        varchar id PK
    }
    projects ||--o{ project_profiles : project
    project_stages {
        varchar id PK
    }
    projects ||--o{ project_stages : project
    requirement_revisions {
        varchar id PK
    }
    requirement_documents ||--o{ requirement_revisions : document
    revit_families {
        varchar id PK
    }
    revit_categories ||--o{ revit_families : category
    equipment_roles |o--o{ revit_families : role
    routing_types {
        varchar id PK
    }
    routing_systems ||--o{ routing_types : route
    solution_versions {
        varchar id PK
    }
    solution_templates ||--o{ solution_versions : solution
    schematic_groups |o--o{ solution_versions : group_id
    task_dependencies {
        varchar id PK
    }
    task_templates ||--o{ task_dependencies : template
    task_templates ||--o{ task_dependencies : dependency
    user_roles {
        varchar id PK
    }
    users ||--o{ user_roles : employee
    roles ||--o{ user_roles : role
    check_runs {
        varchar id PK
    }
    project_models ||--o{ check_runs : model
    clearance_rules {
        varchar id PK
    }
    routing_types ||--o{ clearance_rules : route
    equipment_aliases {
        varchar id PK
    }
    equipment ||--o{ equipment_aliases : product
    equipment_characteristics {
        varchar id PK
    }
    equipment ||--o{ equipment_characteristics : product
    equipment_connections {
        varchar id PK
    }
    equipment ||--o{ equipment_connections : product
    connection_roles ||--o{ equipment_connections : role
    circuit_types |o--o{ equipment_connections : circuit
    equipment_parameters {
        varchar id PK
    }
    equipment ||--o{ equipment_parameters : product
    parameter_roles ||--o{ equipment_parameters : role
    equipment_relations {
        varchar id PK
    }
    equipment ||--o{ equipment_relations : product
    equipment ||--o{ equipment_relations : related
    equipment_systems {
        varchar id PK
    }
    equipment ||--o{ equipment_systems : product
    systems ||--o{ equipment_systems : system
    legend_lists {
        varchar id PK
    }
    project_models ||--o{ legend_lists : model
    mapping_rules {
        varchar id PK
    }
    customers |o--o{ mapping_rules : customer
    projects |o--o{ mapping_rules : project
    project_models |o--o{ mapping_rules : model
    mapping_rules |o--o{ mapping_rules : overrides
    model_systems {
        varchar id PK
    }
    project_models ||--o{ model_systems : model
    systems ||--o{ model_systems : system
    opening_rules {
        varchar id PK
    }
    routing_types ||--o{ opening_rules : route
    project_overrides {
        varchar id PK
    }
    project_profiles ||--o{ project_overrides : profile
    requirements {
        varchar id PK
    }
    requirement_revisions ||--o{ requirements : edition
    equipment |o--o{ requirements : product
    revit_family_parameters {
        varchar id PK
    }
    revit_families ||--o{ revit_family_parameters : family
    parameter_definitions ||--o{ revit_family_parameters : parameter
    revit_family_types {
        varchar id PK
    }
    revit_families ||--o{ revit_family_types : family
    equipment_roles |o--o{ revit_family_types : role
    revit_family_versions {
        varchar id PK
    }
    revit_families ||--o{ revit_family_versions : family
    routing_compatibility_rules {
        varchar id PK
    }
    routing_types ||--o{ routing_compatibility_rules : route
    installation_methods ||--o{ routing_compatibility_rules : method
    routing_constraints {
        varchar id PK
    }
    routing_types ||--o{ routing_constraints : route
    sections {
        varchar id PK
    }
    buildings ||--o{ sections : building
    solution_components {
        varchar id PK
    }
    solution_versions ||--o{ solution_components : edition
    equipment |o--o{ solution_components : product
    equipment_roles |o--o{ solution_components : role
    solution_versions |o--o{ solution_components : nested
    solution_conditions {
        varchar id PK
    }
    solution_versions ||--o{ solution_conditions : edition
    solution_documents {
        varchar id PK
    }
    solution_versions ||--o{ solution_documents : edition
    tag_profiles {
        varchar id PK
    }
    project_models ||--o{ tag_profiles : model
    task_rules {
        varchar id PK
    }
    task_templates ||--o{ task_rules : template
    equipment_roles |o--o{ task_rules : role
    solution_versions |o--o{ task_rules : edition
    assignments {
        varchar id PK
    }
    task_templates |o--o{ assignments : template
    equipment |o--o{ assignments : product
    projects ||--o{ assignments : project
    solution_versions |o--o{ assignments : edition
    departments |o--o{ assignments : department
    requirements |o--o{ assignments : requirement
    cable_selection_rules {
        varchar id PK
    }
    equipment_connections ||--o{ cable_selection_rules : port
    systems ||--o{ cable_selection_rules : system
    cable_products ||--o{ cable_selection_rules : cable
    requirements ||--o{ cable_selection_rules : requirement
    checks {
        varchar id PK
    }
    requirements |o--o{ checks : requirement
    check_groups |o--o{ checks : group_id
    connection_rules {
        varchar id PK
    }
    equipment_connections ||--o{ connection_rules : port
    equipment_schematic_mappings {
        varchar id PK
    }
    systems ||--o{ equipment_schematic_mappings : system
    revit_family_types ||--o{ equipment_schematic_mappings : model_type
    revit_family_types |o--o{ equipment_schematic_mappings : node
    schematic_groups |o--o{ equipment_schematic_mappings : group_id
    equipment_roles |o--o{ equipment_schematic_mappings : role
    projects |o--o{ equipment_schematic_mappings : project
    customers |o--o{ equipment_schematic_mappings : customer
    project_models |o--o{ equipment_schematic_mappings : model
    equipment_schematic_mappings |o--o{ equipment_schematic_mappings : overrides
    equipment_tag_mappings {
        varchar id PK
    }
    equipment ||--o{ equipment_tag_mappings : product
    revit_family_types ||--o{ equipment_tag_mappings : tag
    legend_members {
        varchar id PK
    }
    legend_lists ||--o{ legend_members : list_id
    revit_family_types ||--o{ legend_members : symbol
    levels {
        varchar id PK
    }
    sections ||--o{ levels : section
    model_family_bindings {
        varchar id PK
    }
    project_models ||--o{ model_family_bindings : model
    revit_family_types ||--o{ model_family_bindings : symbol
    product_types {
        varchar id PK
    }
    equipment ||--o{ product_types : product
    revit_family_types ||--o{ product_types : symbol
    requirement_exceptions {
        varchar id PK
    }
    requirements ||--o{ requirement_exceptions : requirement
    projects ||--o{ requirement_exceptions : project
    requirement_links {
        varchar id PK
    }
    requirements ||--o{ requirement_links : requirement
    requirements ||--o{ requirement_links : related
    requirement_scopes {
        varchar id PK
    }
    requirements ||--o{ requirement_scopes : requirement
    systems |o--o{ requirement_scopes : system
    projects |o--o{ requirement_scopes : project
    revit_family_aliases {
        varchar id PK
    }
    revit_families ||--o{ revit_family_aliases : family
    revit_family_types |o--o{ revit_family_aliases : symbol
    schematic_members {
        varchar id PK
    }
    schematic_groups ||--o{ schematic_members : group_id
    revit_family_types ||--o{ schematic_members : node
    solution_connections {
        varchar id PK
    }
    solution_components ||--o{ solution_connections : start_id
    solution_components ||--o{ solution_connections : end_id
    cable_products |o--o{ solution_connections : cable
    solution_requirements {
        varchar id PK
    }
    solution_versions ||--o{ solution_requirements : edition
    requirements ||--o{ solution_requirements : requirement
    solution_variants {
        varchar id PK
    }
    solution_components ||--o{ solution_variants : component
    equipment ||--o{ solution_variants : product
    task_requirements {
        varchar id PK
    }
    task_templates ||--o{ task_requirements : template
    requirements ||--o{ task_requirements : requirement
    unidentified {
        varchar id PK
    }
    project_models ||--o{ unidentified : model
    revit_family_types |o--o{ unidentified : symbol
    check_applicability {
        varchar id PK
    }
    checks ||--o{ check_applicability : rule
    projects |o--o{ check_applicability : project
    customers |o--o{ check_applicability : customer
    systems |o--o{ check_applicability : system
    equipment_roles |o--o{ check_applicability : role
    equipment_classes |o--o{ check_applicability : class_id
    revit_families |o--o{ check_applicability : family
    revit_family_types |o--o{ check_applicability : symbol
    solution_templates |o--o{ check_applicability : solution
    parameter_roles |o--o{ check_applicability : parameter
    check_exceptions {
        varchar id PK
    }
    checks ||--o{ check_exceptions : rule
    projects ||--o{ check_exceptions : project
    check_requirements {
        varchar id PK
    }
    checks ||--o{ check_requirements : rule
    requirements ||--o{ check_requirements : requirement
    check_versions {
        varchar id PK
    }
    checks ||--o{ check_versions : rule
    instances {
        varchar id PK
    }
    model_family_bindings ||--o{ instances : binding
    issues {
        varchar id PK
    }
    projects ||--o{ issues : project
    systems |o--o{ issues : system
    project_stages |o--o{ issues : stage
    issue_categories |o--o{ issues : category
    equipment |o--o{ issues : product
    checks |o--o{ issues : rule
    schematic_parameter_mappings {
        varchar id PK
    }
    equipment_schematic_mappings ||--o{ schematic_parameter_mappings : mapping
    parameter_roles ||--o{ schematic_parameter_mappings : origin
    parameter_roles ||--o{ schematic_parameter_mappings : destination
    solution_checks {
        varchar id PK
    }
    solution_versions ||--o{ solution_checks : edition
    checks ||--o{ solution_checks : rule
    task_revisions {
        varchar id PK
    }
    assignments ||--o{ task_revisions : task
    check_parameters {
        varchar id PK
    }
    check_versions ||--o{ check_parameters : edition
    parameter_roles |o--o{ check_parameters : parameter
    check_results {
        varchar id PK
    }
    check_runs ||--o{ check_results : run
    check_versions ||--o{ check_results : edition
    requirements |o--o{ check_results : requirement
    issue_attachments {
        varchar id PK
    }
    issues ||--o{ issue_attachments : issue
    issue_causes {
        varchar id PK
    }
    issues ||--o{ issue_causes : issue
    issue_check_links {
        varchar id PK
    }
    issues ||--o{ issue_check_links : issue
    checks ||--o{ issue_check_links : rule
    issue_comments {
        varchar id PK
    }
    issues ||--o{ issue_comments : issue
    issue_occurrences {
        varchar id PK
    }
    issues ||--o{ issue_occurrences : issue
    instances |o--o{ issue_occurrences : instance
    revit_families |o--o{ issue_occurrences : family
    issue_solutions {
        varchar id PK
    }
    issues ||--o{ issue_solutions : issue
    knowledge_links {
        varchar id PK
    }
    knowledge_articles ||--o{ knowledge_links : article
    issues |o--o{ knowledge_links : issue
    requirements |o--o{ knowledge_links : requirement
```
