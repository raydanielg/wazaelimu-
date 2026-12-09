# Module 03 RBAC Architecture

## Purpose

Module 03 is the central server-side authorization engine for Waza Elimu. Authentication establishes who the user is; RBAC decides what that user may do, on which object and in which scope. Authentication alone never grants authorization.

## Architecture

```text
Module 02 authentication
        |
        v
JWTSessionAuthentication + AuthSession
        |
        v
DRF permission/service checks
        |
        v
AuthorizationService
  +-- Permission registry
  +-- Role and role-permission mappings
  +-- User role assignments
  +-- Scope resolver registry
  +-- Ownership resolver registry
  +-- Separation-of-duties rules
  +-- MFA/recent-authentication checks
  +-- Redis permission cache
  +-- Authorization audit events
        |
        v
PostgreSQL authoritative state
```

## Design principles implemented

- Default deny for authenticated and unauthenticated users.
- Database-driven permissions, roles and assignments.
- Multiple independently revocable roles per user.
- UUID scope references with server-side resolver registration.
- Explicit object ownership checks through resolver interfaces.
- Privileged roles require the protected `access.privileged_roles.assign` permission.
- Privileged assignments use maker-checker approval.
- Privileged and sensitive operations can require MFA/recent authentication.
- Role and assignment changes invalidate affected cache entries after transaction commit.
- Sensitive denials and administrative changes are written to append-only audit events.
- Cache misses fall back to PostgreSQL; cache unavailability never creates a grant.

## Main components

- `PermissionService`: idempotent permission registration and validation.
- `RoleService`: custom roles, system-role protection, permission mapping, cloning and revisions.
- `RoleAssignmentService`: assignment lifecycle, revocation, suspension, restoration and expiry.
- `ApprovalService`: maker-checker approval/rejection.
- `AuthorizationService`: effective permission evaluation, scoped checks, object access, diagnostics.
- `PermissionCacheService`: versioned user effective-permission cache.
- `ScopeService` and `OwnershipService`: future-module resolver integration points.
- `AuthorizationAuditService`: sanitized local authorization audit trail.

## Enforcement layers

1. DRF endpoints call the authorization service before exposing or mutating RBAC data.
2. Reusable DRF permission classes exist in `apps.access_control.permissions.base`.
3. Non-DRF code can use `AuthorizationService` or `@require_permission`.
4. List endpoints filter and paginate queryset results server-side.
5. Django admin is read-only for assignments, approvals, role-permission mappings, revisions and audit events.

## Future module contract

Business modules must register permission codes and may register authoritative scope/ownership resolvers. They must call `AuthorizationService`; they must not query RBAC tables directly to make business authorization decisions.
