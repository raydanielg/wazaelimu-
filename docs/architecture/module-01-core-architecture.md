# Module 01 — Core System & Platform Management Architecture

## Purpose

Module 01 is the foundational control plane for Waza Elimu. It manages safe platform configuration, configuration history, feature availability, module registration, platform policies, maintenance windows, operational health and configuration-specific audit events.

It is intentionally implemented as part of a modular monolith. It does not implement identity workflows, RBAC, education, marketplace, payments, finance or content business logic.

## Architectural style

The backend uses a layered modular-monolith architecture:

- **Models** define durable PostgreSQL state and database constraints.
- **Validators** enforce type-specific and schema-level input rules.
- **Services** own write operations, transactions, concurrency checks, state transitions, audit writes and cache invalidation.
- **Selectors** centralize reusable query construction.
- **API views** translate HTTP requests/responses and delegate business operations to services.
- **Permissions** enforce server-side access boundaries and are designed for replacement or composition by Module 03.
- **Middleware** adds request correlation and maintenance enforcement.
- **Celery tasks** perform asynchronous maintenance activation, expiry, cache warming and integrity checks.

Business logic is not placed in serializers or API views. Signals are not used for critical business logic.

## Applications

### `apps.core`

Owns all Module 01 functionality:

- settings categories and typed settings;
- immutable setting and policy revisions;
- feature flags;
- module registry and normalized dependencies;
- maintenance windows;
- configuration audit events;
- public and administrative APIs;
- cache coordination;
- bootstrap and verification commands.

### `apps.identity`

Contains only the migration-safe custom `User` foundation. `AUTH_USER_MODEL` is established before the first migration. Authentication, OTP, JWT and account workflows are reserved for Module 02.

### `apps.access_control`

Reserved namespace for Module 03. It is not installed as an operational Django application and implements no access-control business logic.

### `apps.common`

Contains shared response, pagination, exception and validation infrastructure. It must remain generic and must not become a repository for module-specific business logic.

## Data and control flow

### Configuration update flow

1. An administrative request is authenticated and authorized.
2. The API serializer validates request shape.
3. `SettingsService.update_setting` locks the target row with `select_for_update`.
4. The service checks editability and the client-supplied `expected_version`.
5. The value is normalized and validated according to its data type and validation schema.
6. The setting version is incremented.
7. An immutable `SettingRevision` is appended.
8. A sanitized `ConfigurationAuditEvent` is appended.
9. The transaction commits.
10. Cache invalidation and version-aware cache writes run through `transaction.on_commit`.

A stale version produces HTTP 409 with `SETTING_VERSION_CONFLICT`.

### Feature flag evaluation flow

1. `FeatureFlagService` loads a compact flag configuration through Redis when available.
2. Missing data falls back to PostgreSQL.
3. Evaluation checks enablement, environment, time window, explicit stable targets and deterministic percentage rollout.
4. If evaluation itself fails, the caller-provided safe default is returned and the error is logged.
5. Flags never replace backend authorization.

### Maintenance request flow

1. `MaintenanceMiddleware` checks exempt health/schema/public-maintenance routes.
2. `MaintenanceService` checks active windows using Redis as a short-lived coordination cache and PostgreSQL as the durable record.
3. Per-window `allowed_route_prefixes` are honored.
4. Staff users or users holding `core.activate_maintenance` may bypass after server-side authentication.
5. Other API clients receive HTTP 503 with `PLATFORM_MAINTENANCE` and no internal details.

## Cache design

Redis is used only for derived, disposable state:

- public settings snapshots;
- version-aware setting values;
- compact feature flag configurations;
- active maintenance identifiers.

PostgreSQL remains the source of truth. Sensitive settings are not cached in readable form. Invalidation occurs after successful database commits.

## Concurrency and transactions

Sensitive writes use explicit transactions. Setting updates use row locking and optimistic version checks. Maintenance transitions use row locking. Revision tables are append-only at the model/API/admin interface level and have uniqueness constraints.

## Background processing

Celery beat schedules:

- due maintenance activation every minute;
- maintenance expiry every five minutes;
- cache warming every ten minutes;
- configuration/module integrity checks every fifteen minutes.

Tasks are intended to be idempotent and retry with bounded retry counts.

## Future integration contract

Future modules should use services rather than direct table mutation:

- `SettingsService` for approved platform configuration;
- `FeatureFlagService` for availability evaluation;
- `PolicyService` for policies;
- `ModuleRegistryService` for registry/dependency inspection;
- `MaintenanceService` for maintenance state;
- standard exceptions and response helpers for consistent APIs.

Reserved integration points exist for Modules 02, 03, 07, 44, 48 and 50. Those modules are registered as reserved/not operational where appropriate; they are not falsely marked implemented.

## Known architectural limitations

- Module 01 uses Django permissions and superuser/staff boundaries until Module 03 provides full RBAC.
- The central audit trail is configuration-specific; Module 44 will provide organization-wide audit querying and retention.
- Redis failure degrades to database reads but can increase latency.
- Basic authentication is enabled for development/review API access; production authentication is expected to be replaced or complemented by Module 02.
