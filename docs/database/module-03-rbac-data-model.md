# Module 03 RBAC Data Model

Migration: `apps/access_control/migrations/0001_initial.py`.

## Tables/models

### Permission

UUID primary key. Important fields: globally unique `code`, `module_code`, `resource_type`, `action`, category, active/system/sensitive flags, `requires_mfa`, `requires_recent_authentication`, timestamps.

### Role

UUID primary key. Important fields: unique `code`, type (`system`/`custom`), system/privileged/assignable/active flags, MFA and recent-authentication requirements, positive integer version, display order, actor references and timestamps.

### RolePermission

Explicit role-to-permission mapping with unique `(role, permission)` constraint. Both sides use `PROTECT` deletion behavior. Records `granted_by`.

### UserRoleAssignment

UUID primary key. Links `AUTH_USER_MODEL` to a role and a `(scope_type, scope_id)` pair. Tracks status (`pending`, `active`, `suspended`, `expired`, `revoked`, `rejected`), assignment reason, validity window, activation/revocation metadata and approval status.

Important constraints/indexes:

- Unique active assignment for `(user, role, scope_type, scope_id)`.
- `valid_until` must be null or later than `valid_from`.
- Indexes on user/status/expiry, role/status/scope and scope tuple.

Historical assignments are not hard-deleted by service operations.

### RoleAssignmentApproval

One-to-one approval record for an assignment. Tracks requester, reviewer, decision (`pending`, `approved`, `rejected`, `cancelled`), reason, timestamps and expiry.

### RoleRevision

Append-only configuration snapshot for each role version. Unique `(role, version)`.

### ScopeDefinition

Registered scope type metadata. Initial scope types are global, self, resource, organization, institution, department and assigned queue.

### AuthorizationPolicy

Configurable authorization policy store. `rbac.assignment_approval` can customize which roles require approval; privileged roles remain protected by default.

### AuthorizationAuditEvent

Append-only audit event with actor, target user, action, role/permission references, scope, result, reason, correlation id, sanitized metadata and creation time. It intentionally has no update timestamp and ordinary admin users cannot edit or delete it.

## Referential integrity

- User references point to `settings.AUTH_USER_MODEL`.
- Roles and permissions use `PROTECT` in mappings to prevent accidental destruction of authorization history.
- Actor references use `SET_NULL` so audit/history survives account deletion.
