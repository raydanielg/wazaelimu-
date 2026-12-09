# Module 01 — Security Design

## Security posture

Module 01 is security-critical because it controls platform configuration, feature availability and maintenance behavior. The implementation follows deny-by-default administrative access, server-side validation, durable auditing and safe failure behavior.

## Authentication boundary

- Administrative endpoints require an authenticated actor.
- Anonymous administrative requests return HTTP 401.
- Authentication workflows, MFA, tokens and account lifecycle are reserved for Module 02.
- The current foundation uses Django authentication primitives, including session authentication and development/review basic authentication.

## Authorization boundary

Authorization is enforced server-side on every administrative endpoint. Being authenticated is not sufficient.

Module 01 defines these permission codenames:

- `core.view_public_configuration`
- `core.view_private_configuration`
- `core.create_configuration`
- `core.update_configuration`
- `core.delete_configuration`
- `core.view_configuration_history`
- `core.rollback_configuration`
- `core.manage_feature_flags`
- `core.evaluate_feature_flags`
- `core.view_module_registry`
- `core.manage_module_registry`
- `core.manage_platform_policies`
- `core.schedule_maintenance`
- `core.activate_maintenance`
- `core.deactivate_maintenance`
- `core.view_operational_health`
- `core.view_configuration_audit`

Superusers are allowed during the Module 01 foundation. Non-superusers must hold the exact permission. Module 03 is expected to provide the complete RBAC provider behind this interface.

## Configuration protection

- Secret values must not be stored as editable platform settings.
- Sensitive settings must contain references such as `env:VARIABLE_NAME` or `secret:provider/path`.
- Sensitive values are redacted in serializers and revision history.
- Redacted sensitive history cannot be rolled back because the original value is intentionally unavailable.
- Sensitive values are not written to the readable settings cache.
- Public configuration excludes private and sensitive settings.
- Setting keys are restricted to lowercase dot-separated namespaces.
- JSON is parsed as data only; no Python expressions are evaluated.

## Validation and injection resistance

- Django ORM parameterized queries are used.
- Type-specific validation exists for string, integer, decimal, boolean, JSON, URL, email, date, datetime and enum values.
- Optional JSON Schema validation is server-side.
- Policy schemas reject prohibited keys such as passwords, secrets, tokens, private keys and executable names.
- Feature targeting accepts only `user_ids`, `institution_ids`, `roles` and `audit_evaluations` with strict types.
- Correlation IDs supplied by clients must match a constrained length/format or are replaced.

## Maintenance bypass security

Maintenance bypass is not based on an arbitrary self-declared header. The request must represent a server-authenticated staff user or a user holding `core.activate_maintenance`. Health, schema and public maintenance/status endpoints are explicitly exempt. Individual windows may also declare controlled `allowed_route_prefixes` for operational traffic.

The bypass exists to preserve recovery operations and does not grant authorization for unrelated business actions.

## Audit protection

- Configuration changes, feature flag changes, module changes and maintenance transitions write sanitized audit events.
- Metadata keys containing password, secret, token, private key or credential markers are redacted.
- Long strings and deep structures are truncated.
- Audit and revision APIs are read-only.
- Append-only models reject ordinary instance update/delete attempts.
- Correlation IDs connect audit events to requests without logging sensitive payloads.

## API security controls

Configured controls include:

- strict environment-driven CORS and CSRF trusted origins;
- anonymous and authenticated throttles;
- request body size limit;
- consistent error responses without raw exception/database details;
- correlation IDs;
- production secure cookies, HTTPS redirect, HSTS, content-type nosniff and frame denial;
- debug disabled in production;
- production failure when the insecure development secret key is still in use.

## Public information exposure controls

Public health and configuration endpoints intentionally exclude:

- database/Redis credentials;
- internal hostnames;
- environment variables;
- stack traces;
- private settings;
- targeting rules;
- internal maintenance descriptions.

Privileged diagnostics are separate endpoints requiring `core.view_operational_health`.

## Feature flag security

Feature flags control availability only. They must not be treated as permission checks. Backend authorization remains independent. Private flags and targeting data are absent from public feature responses. Evaluation failures fall back to the caller-provided safe default and are logged.

## Dependency security

Runtime dependencies are pinned in `requirements/base.txt`; test/development dependencies are pinned separately. The project avoids unnecessary packages. Dependency vulnerability scanning should be run in CI using pip-audit or an equivalent scanner before release.

## Security test coverage

Automated tests cover:

- anonymous administrative access;
- authenticated non-privileged access;
- least-privilege permission enforcement;
- sensitive value redaction;
- malicious JSON/mass-assignment behavior;
- untrusted maintenance bypass headers;
- append-only audit tampering;
- targeting-rule leakage;
- version conflicts and protected deletions.

## Known limitations and required future work

- Full RBAC, object-level institutional scoping and delegated administration require Module 03.
- MFA enforcement and token/session lifecycle require Module 02.
- Central immutable audit retention, tamper-evident chaining and compliance exports require Module 44.
- Production deployments must use an external secrets manager and HTTPS termination.
- Rate limiting is currently application-local through DRF/Redis-backed throttling and should be complemented by edge/WAF limits for high-volume public traffic.
