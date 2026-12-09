# Module 03 Dependency Assessment

This document records the repository dependency audit used for the Module 03 implementation.

## Module 01 — Core System

Confirmed reusable capabilities:

- `FeatureFlagService`, `PolicyService`, `CacheService`, settings, platform policy, module registry and configuration audit services.
- Standard API envelope in `apps.common.responses.standard` and `StandardResultsPagination`.
- Request correlation middleware and `get_correlation_id`.
- `ModuleRegistry` entry for `access-control` originally marked reserved/not installed.

Module 03 reuses correlation, response, pagination, audit metadata sanitisation and module registry infrastructure. It does not duplicate core configuration services.

## Module 02 — Identity & Authentication

Confirmed reusable capabilities:

- `AUTH_USER_MODEL = "identity.User"`; no second user model was created.
- UUID user primary key, account status, MFA flags and token version.
- `AuthSession` with revocation state and `mfa_verified_at`.
- `JWTSessionAuthentication`, which attaches `request.auth_session` and validated JWT claims.
- Login, refresh-token rotation, session revocation and MFA verification flows.
- Identity security events, although their fixed event vocabulary does not include RBAC-specific events.

Module 03 consumes `request.auth_session` for MFA and recent-authentication enforcement. It implements its own append-only `AuthorizationAuditEvent` because identity security-event types do not cover authorization decisions.

## Repository constraints

- PostgreSQL is the authoritative database; RBAC uses UUID keys, constraints and indexes.
- Redis is used only as a cache. The database remains authoritative.
- Django admin is not treated as a security boundary exemption.
- The repository is not a git working tree, so verification is file-system and test based.

## Missing or future dependencies

- Organization, institution, department, content resource and moderation queue ownership resolvers belong to future business modules. Module 03 provides resolver registration interfaces and fails closed when no authoritative resolver exists.
- Notification delivery for assignment approvals is a future Module 07 integration; notification must not block authorization transactions.
- Central Audit Trail Module 44 is not implemented. `AuthorizationAuditEvent` is the Module 03 append-only local audit store and integration source.
- Entitlements, sales, payouts and content objects are future modules. Only generic ownership/scope interfaces are implemented here.
