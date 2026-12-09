# Module 01 — API Reference

Base path: `/api/v1/core/`

OpenAPI locations:

- schema: `/api/schema/`
- Swagger UI: `/api/docs/`
- ReDoc: `/api/redoc/`

The generated OpenAPI 3.0 schema currently contains 36 Core paths and validates successfully with drf-spectacular.

## Response contract

Successful response:

```json
{
  "success": true,
  "message": "Configuration updated successfully.",
  "data": {"key": "platform.name", "value": "Waza Elimu", "version": 2},
  "meta": {"correlation_id": "request-correlation-id"}
}
```

Error response:

```json
{
  "success": false,
  "error": {
    "code": "SETTING_VERSION_CONFLICT",
    "message": "This setting has been modified by another administrator.",
    "details": {}
  },
  "meta": {"correlation_id": "request-correlation-id"}
}
```

Every response includes a validated or generated correlation ID in metadata and the `X-Correlation-ID` response header.

Collections use the standard paginated response shape with `meta.pagination`.

## HTTP status usage

- 200 successful read/update/action;
- 201 created;
- 204 deletion where allowed;
- 400 validation failure;
- 401 unauthenticated;
- 403 authenticated but forbidden;
- 404 missing object;
- 409 state/version conflict;
- 429 throttled;
- 500 unexpected internal error;
- 503 maintenance or unavailable dependency.

## Public endpoints

These endpoints allow anonymous access but expose only approved public-safe data.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/public/config/` | Public, non-sensitive platform settings |
| GET | `/public/features/` | Public-safe feature availability without targeting rules |
| GET | `/public/status/` | Public availability, environment and application version |
| GET | `/public/maintenance/` | Public maintenance status/message |
| GET | `/health/live/` | Liveness |
| GET | `/health/ready/` | Readiness with dependency availability |

Public endpoints never include private settings, sensitive values, credentials, internal hostnames, stack traces or targeting rules.

## Settings categories

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/categories/` | `core.view_private_configuration` |
| POST | `/admin/categories/` | `core.create_configuration` |
| GET | `/admin/categories/{id}/` | `core.view_private_configuration` |
| PATCH/PUT | `/admin/categories/{id}/` | `core.update_configuration` |
| DELETE | `/admin/categories/{id}/` | `core.delete_configuration` |

System categories are protected from ordinary deletion.

## Platform settings

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/settings/` | `core.view_private_configuration` |
| POST | `/admin/settings/` | `core.create_configuration` |
| GET | `/admin/settings/{id}/` | `core.view_private_configuration` |
| PATCH/PUT | `/admin/settings/{id}/` | `core.update_configuration` |
| DELETE | `/admin/settings/{id}/` | `core.delete_configuration` |
| GET | `/admin/settings/{id}/history/` | `core.view_configuration_history` |
| POST | `/admin/settings/{id}/rollback/` | `core.rollback_configuration` |

Update body:

```json
{
  "value": "Waza Elimu",
  "expected_version": 1,
  "reason": "Correct platform display name"
}
```

Rollback body:

```json
{"version": 1, "reason": "Restore approved configuration"}
```

Sensitive values are represented as `{"redacted": true}` in API responses and revision history. Rollback of sensitive settings is rejected because the original value is not recoverable from redacted history.

## Feature flags

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/feature-flags/` | `core.manage_feature_flags` |
| POST | `/admin/feature-flags/` | `core.manage_feature_flags` |
| GET | `/admin/feature-flags/{id}/` | `core.manage_feature_flags` |
| PATCH/PUT | `/admin/feature-flags/{id}/` | `core.manage_feature_flags` |
| DELETE | `/admin/feature-flags/{id}/` | `core.manage_feature_flags` |
| POST | `/admin/feature-flags/{id}/enable/` | `core.manage_feature_flags` |
| POST | `/admin/feature-flags/{id}/disable/` | `core.manage_feature_flags` |
| POST | `/admin/feature-flags/{id}/evaluate/` | `core.evaluate_feature_flags` |

Evaluation body:

```json
{
  "context": {"user_id": "stable-user-id", "institution_id": "stable-institution-id"},
  "default": false
}
```

Targeting rules are administrative data and are not exposed by public feature endpoints.

## Module registry

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/modules/` | `core.view_module_registry` |
| GET | `/admin/modules/{code}/` | `core.view_module_registry` |
| GET | `/admin/modules/{code}/dependencies/` | `core.view_module_registry` |
| GET | `/admin/modules/{code}/health/` | `core.view_operational_health` |
| POST | `/admin/modules/{code}/enable/` | `core.manage_module_registry` |
| POST | `/admin/modules/{code}/disable/` | `core.manage_module_registry` |
| POST | `/admin/modules/verify/` | `core.manage_module_registry` |

Critical modules and dependencies with active dependents cannot be disabled through ordinary operations.

## Platform policies

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/policies/` | `core.manage_platform_policies` |
| POST | `/admin/policies/` | `core.manage_platform_policies` |
| GET | `/admin/policies/{id}/` | `core.manage_platform_policies` |
| PATCH/PUT | `/admin/policies/{id}/` | `core.manage_platform_policies` |
| DELETE | `/admin/policies/{id}/` | `core.manage_platform_policies` |
| GET | `/admin/policies/{id}/history/` | `core.manage_platform_policies` |

Policy JSON is validated server-side against strict schemas for known policy types and unsafe keys are rejected.

## Maintenance

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/maintenance/` | `core.schedule_maintenance` |
| POST | `/admin/maintenance/` | `core.schedule_maintenance` |
| GET | `/admin/maintenance/active/` | `core.schedule_maintenance` |
| GET | `/admin/maintenance/{id}/` | `core.schedule_maintenance` |
| POST | `/admin/maintenance/{id}/activate/` | `core.activate_maintenance` |
| POST | `/admin/maintenance/{id}/deactivate/` | `core.deactivate_maintenance` |

Maintenance windows support `affected_scopes` and `allowed_route_prefixes`. During active maintenance ordinary clients receive:

```json
{
  "success": false,
  "error": {
    "code": "PLATFORM_MAINTENANCE",
    "message": "Waza Elimu is temporarily unavailable.",
    "details": {
      "retryable": true,
      "maintenance": {"status": "active", "expected_completion": null}
    }
  },
  "meta": {"correlation_id": "request-correlation-id"}
}
```

Internal descriptions are not included in public maintenance responses.

## Operations and audit

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/admin/health/` | `core.view_operational_health` |
| GET | `/admin/configuration/status/` | `core.view_operational_health` |
| GET | `/admin/configuration/audit/` | `core.view_configuration_audit` |
| GET | `/admin/configuration/audit/{id}/` | `core.view_configuration_audit` |

The audit API is read-only.

## Filtering and sorting

django-filter backends are enabled. Examples:

- `/admin/settings/?key__icontains=platform&is_public=true`
- `/admin/settings/?category__slug=general`
- `/admin/feature-flags/?environment=production&is_enabled=true`
- `/admin/modules/?group=operations&installation_status=reserved`

Ordering examples:

- `?ordering=key`
- `?ordering=-updated_at`
