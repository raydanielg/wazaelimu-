# Module 03 RBAC API

Base path: `/api/v1/access/`. All endpoints use the standard Waza Elimu response envelope and bearer JWT authentication from Module 02. List endpoints use standard pagination.

OpenAPI locations:

- `/api/schema/`
- `/api/docs/`
- `/api/redoc/`

Tags: Roles, Permissions, Role Assignments, Role Approvals, Scope Management, Current User Access, Authorization Audit.

## Permission catalog

| Method/path | Required permission | Purpose |
|---|---|---|
| `GET /permissions/` | `access.permissions.list` | Paginated permission registry. |
| `GET /permissions/{id}/` | `access.permissions.view` | Permission detail. |
| `GET /permissions/modules/` | `access.permissions.list` | Distinct module codes. |
| `POST /permissions/register/` | `access.permissions.register` | Idempotently register permission. |
| `POST /permissions/verify/` | `access.permissions.verify` | Registry validation summary. |

Registration does not unexpectedly overwrite an existing permission's administrator-approved mutable configuration.

## Roles

| Method/path | Required permission | Purpose |
|---|---|---|
| `GET /roles/` | `access.roles.list` | Paginated roles. |
| `POST /roles/` | `access.roles.create` | Create custom role. |
| `GET /roles/{id}/` | `access.roles.view` | Role detail. |
| `PATCH /roles/{id}/` | `access.roles.update` plus system-role protection | Update custom role or authorized system-role mutable fields. |
| `POST /roles/{id}/activate/` | `access.roles.activate` | Activate role. |
| `POST /roles/{id}/deactivate/` | `access.roles.deactivate` | Deactivate role, except protected emergency path. |
| `POST /roles/{id}/clone/` | `access.roles.clone` | Clone eligible custom role. |
| `GET /roles/{id}/permissions/` | `access.roles.view` | Role permission mappings. |
| `POST /roles/{id}/permissions/` | `access.roles.assign` | Atomic batch mapping by permission codes. |
| `DELETE /roles/{id}/permissions/{permission_id}/` | `access.roles.revoke` | Remove mapping. |
| `GET /roles/{id}/history/` | `access.roles.audit` | Role revision history. |

System roles cannot be cloned. Client attempts to mass-assign `is_system` or `role_type` are ignored.

## Assignments

| Method/path | Required permission | Purpose |
|---|---|---|
| `GET /assignments/` | `access.assignments.list` | Paginated assignments. |
| `POST /assignments/` | `access.assignments.assign` or `access.privileged_roles.assign` | Create assignment. |
| `GET /assignments/{id}/` | owner or `access.assignments.view` | Assignment detail. |
| `POST /assignments/{id}/revoke/` | revocation permission plus privileged protection | Revoke. |
| `POST /assignments/{id}/suspend/` | suspension permission plus privileged protection | Suspend active assignment. |
| `POST /assignments/{id}/restore/` | restore permission plus privileged protection | Restore suspended unexpired assignment. |
| `GET /users/{user_id}/roles/` | self or `access.assignments.view` | User assignment list. |
| `GET /users/{user_id}/permissions/` | self or `access.assignments.view` | Effective permission codes. |

Privileged assignments return `pending` until approved. Non-privileged assignments are active immediately when authorized.

## Approvals

| Method/path | Required permission | Purpose |
|---|---|---|
| `GET /approvals/` | `access.approvals.list` | Paginated approvals. |
| `GET /approvals/{id}/` | `access.approvals.view` | Approval detail. |
| `POST /approvals/{id}/approve/` | `access.approvals.approve` | Independent approval. |
| `POST /approvals/{id}/reject/` | `access.approvals.reject` | Independent rejection. |

## Current user access

| Method/path | Purpose |
|---|---|
| `GET /me/roles/` | Own assignments. |
| `GET /me/permissions/` | Own effective global permission codes. |
| `GET /me/access-summary/` | Own roles and effective permission codes. |
| `POST /me/check-permission/` | Boolean check for a permission, optionally scoped. |

These endpoints do not expose internal policy reasoning or other users' privileged access details.

## Scopes

| Method/path | Required permission |
|---|---|
| `GET /scopes/` | `access.scopes.list` |
| `POST /scopes/register/` | `access.scopes.register` |
| `GET /scopes/{id}/` | `access.scopes.view` |

## Audit

| Method/path | Required permission |
|---|---|
| `GET /audit/` | `access.audit.list` |
| `GET /audit/{id}/` | `access.audit.view` |

## Error shape

```json
{
  "success": false,
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "You do not have permission to perform this action.",
    "details": {}
  },
  "meta": {"correlation_id": "request-id"}
}
```
