# Module 01 — Dependencies and Future Module Contract

## Registered initial modules

### Implemented in Module 01

| Code | Status | Purpose |
| --- | --- | --- |
| `core` | installed / operational / critical | Core configuration, feature flags, module registry, policies and maintenance |

### Reserved only

The bootstrap registers metadata for future integration points but does not mark their business functionality implemented or operational:

| Code | Future module | Dependencies |
| --- | --- | --- |
| `identity` | Module 02 — Identity & Authentication | `core` |
| `access-control` | Module 03 — Roles, Permissions & Access Control | `core`, `identity` |
| `notifications` | Module 07 — Notifications | `core`, `identity` |
| `central-audit` | Module 44 — Central Audit Trail | `core`, `identity`, `access-control` |
| `localization-currency` | Module 48 — Localization & Multi-Currency | `core` |
| `monitoring-health` | Module 50 — Monitoring & Health Management | `core` |

Reserved records use `installation_status=reserved` and `operational_status=not_installed` unless a real implementation is later installed and verified.

## Dependency rules

- Module codes are unique.
- Self-dependencies are prohibited.
- Missing dependency registration is rejected.
- Circular dependencies are detected before committing changes.
- Critical modules cannot be disabled through ordinary operations.
- A dependency cannot be disabled while active dependents remain enabled.
- Registry metadata never imports or executes arbitrary Python code.
- Disabling registry metadata does not uninstall Django apps or delete data.

## Stable service interfaces for future modules

### SettingsService

Use for approved platform configuration:

- `get_setting(key, default=None)`
- `get_public_settings()`
- `get_private_setting(key)`
- `create_setting(data, actor)`
- `update_setting(key, value, actor, reason, expected_version)`
- `get_setting_history(key)`
- `rollback_setting(key, version, actor, reason)`
- `validate_setting(key, value)`
- `invalidate_setting_cache(key)`

### FeatureFlagService

Use for controlled availability:

- `evaluate_flag(key, context=None, default=False)`
- `enable_flag(key, actor)`
- `disable_flag(key, actor)`
- `update_rollout(key, percentage, actor)`
- `validate_targeting_rules(rules)`
- `get_flag_configuration(key)`

Feature flags are not authorization controls.

### ModuleRegistryService

Use for registry inspection and metadata management:

- `register_module(data)`
- `get_module(code)`
- `list_modules(filters=None)`
- `validate_dependencies(code)`
- `detect_circular_dependencies()`
- `get_dependency_tree(code)`
- `update_module_status(code, status, actor)`
- `verify_registered_modules()`

### PolicyService

Use instead of reading raw policy tables:

- `get_policy(key)`
- `evaluate_policy(key, context=None)`
- `validate_policy_configuration(key, configuration)`
- `update_policy(key, configuration, actor, reason)`
- `get_policy_history(key)`

### MaintenanceService

Use for platform availability state:

- `schedule_maintenance(data, actor)`
- `activate_maintenance(id, actor)`
- `deactivate_maintenance(id, actor)`
- `get_active_maintenance(scope=None)`
- `evaluate_maintenance(request_context)`
- `expire_maintenance_windows()`

### ConfigurationAuditService

Use for configuration-specific audit events. Module 44 will define the central audit contract.

## Rules for future modules

Future modules must:

- own their models, migrations, services, APIs, permissions and tests;
- consume Core through documented services;
- use standard response, exception, pagination and correlation conventions;
- enforce authorization independently of feature flags;
- avoid circular imports;
- use transactions for multi-record writes;
- avoid direct mutation of Core tables.

Future modules must not:

- read sensitive settings directly;
- treat Redis as the source of truth;
- dynamically execute registry-controlled Python paths;
- bypass Core service validation;
- store secrets in editable settings or audit metadata.
