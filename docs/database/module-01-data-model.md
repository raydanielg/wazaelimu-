# Module 01 — Data Model

## General database rules

- PostgreSQL is the permanent source of truth.
- Core tables use UUID primary keys.
- Timestamps are timezone-aware and stored in UTC by Django.
- Frequently queried fields are indexed.
- JSON values are validated in services before persistence.
- Sensitive setting revisions contain redacted fingerprints rather than readable values.
- Migrations are reversible and non-destructive.

## `identity_user`

Minimal custom user foundation:

- `id` UUID primary key;
- standard Django user fields required for compatibility;
- unique nullable `email`;
- unique nullable `phone_number`;
- `created_at`, `updated_at`.

This table intentionally does not implement Module 02 authentication workflows.

## `core_settingcategory`

Fields:

- `id` UUID primary key;
- `name`;
- unique indexed `slug`;
- `description`;
- non-negative `display_order`;
- `is_system`;
- `is_active`;
- timestamps.

Rules:

- protected system categories cannot be deleted through ordinary model or API operations;
- settings reference categories with `on_delete=PROTECT`.

## `core_platformsetting`

Fields:

- `id` UUID primary key;
- `category_id` foreign key to `SettingCategory`;
- unique indexed `key`;
- `name`, `description`;
- `data_type`;
- JSON `default_value`, `current_value`;
- JSON `validation_schema`;
- visibility/editability/required/sensitive/active flags;
- `cache_ttl`;
- optimistic `version`;
- nullable `created_by`, `updated_by` user references;
- timestamps.

Indexes support key/activity, category/visibility and public/sensitive lookups. Custom Django permissions required by Module 01 are declared on this model.

Deletion of required or non-editable settings is blocked by ordinary model/API operations.

## `core_settingrevision`

Append-only revision records:

- `id` UUID primary key;
- `setting_id` foreign key;
- `version`;
- JSON `previous_value`, `new_value`;
- `change_reason`;
- nullable `actor`;
- `source`;
- `correlation_id`;
- `created_at`.

A unique constraint covers `(setting, version)`. Revisions are read-only through APIs/admin. Model-level `save` and `delete` reject ordinary mutation of existing rows.

## `core_featureflag`

Fields:

- `id` UUID primary key;
- `name`;
- unique indexed `key`;
- `description`;
- `is_enabled`;
- `environment`;
- `rollout_percentage`;
- JSON `targeting_rules`;
- optional `starts_at`, `ends_at`;
- safe `default_value`;
- `is_public`;
- timestamps.

A database check constrains rollout to 0–100. Targeting rules are restricted to stable identifiers and never execute arbitrary expressions.

## `core_moduleregistry`

Fields:

- `id` UUID primary key;
- unique indexed `code`;
- `name`, `description`, `version`;
- `group`;
- technical `app_label`;
- `installation_status`, `operational_status`, `initialization_status`;
- `is_enabled`, `is_critical`;
- `display_order`;
- API/documentation references;
- timestamps.

This is registry metadata. It does not dynamically install or execute Django applications.

## `core_moduledependency`

Normalized dependency edge:

- `module_id` references the dependent module;
- `depends_on_id` references the required module with `on_delete=PROTECT`.

Constraints prevent duplicate edges and self-dependencies. Service logic detects cycles before committing dependency changes.

## `core_platformpolicy`

Fields:

- `id` UUID primary key;
- unique indexed dot-capable `key`;
- `name`, `description`, `policy_type`;
- JSON `configuration`;
- `version`;
- `is_active`;
- `effective_from`, `effective_until`;
- timestamps.

## `core_platformpolicyrevision`

Append-only policy history:

- `policy_id`;
- `version`;
- previous/new configurations;
- reason, actor and correlation ID;
- unique `(policy, version)` constraint.

## `core_maintenancewindow`

Fields:

- `id` UUID primary key;
- `title`, `reason`, internal and public messages;
- `maintenance_type`;
- JSON `affected_scopes`;
- JSON `allowed_route_prefixes`;
- `starts_at`, `expected_ends_at`, `actual_ended_at`;
- `status`;
- `is_emergency`;
- created/activated/deactivated user references;
- timestamps.

Indexes support active-window and time-window lookups. Services control state transitions and reject multiple simultaneously active windows.

## `core_configurationauditevent`

Configuration-specific audit records:

- nullable `actor`;
- indexed `action`, `object_type`;
- `object_id` string;
- sanitized JSON `safe_metadata`;
- `correlation_id`;
- optional `source_ip`;
- `created_at`.

This table is append-only through the API/admin contract and is designed for future aggregation by the central audit module.

## Migration status

Current reviewed migrations:

1. `identity.0001_initial` — custom user foundation.
2. `core.0001_initial` — initial Core tables.
3. `core.0002_initial` — relationships, indexes and constraints.
4. `core.0003_alter_featureflag_key_alter_platformpolicy_key` — dot-capable keys.
5. `core.0004_maintenancewindow_allowed_route_prefixes` — controlled operational route exemptions.

No migration drops existing production tables or data.
