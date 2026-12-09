# Module 03 Developer Integration Guide

## Basic permission check

```python
from apps.access_control.services.authorization_service import AuthorizationService

allowed = AuthorizationService().has_permission(
    user,
    "content.resources.create",
    request,
)
```

Pass the DRF request whenever available so MFA and recent-authentication requirements can be enforced.

## Scoped check

```python
allowed = AuthorizationService().has_scoped_permission(
    user,
    "content.resources.approve",
    {"type": "assigned_queue", "id": queue_id},
    request,
)
```

## Object/ownership check

```python
allowed = AuthorizationService().can_access_object(
    user,
    "content.own_resources.update",
    resource,
    request,
)
```

Modules with non-standard ownership must register an ownership resolver:

```python
from apps.access_control.services.scope_service import ScopeService

ScopeService().register_ownership_resolver(
    "content.resource",
    lambda resource: resource.creator_user_id,
)
```

## Scope resolver

```python
ScopeService().register_scope_resolver(
    "institution",
    lambda institution_id: Institution.objects.filter(
        id=institution_id,
        is_active=True,
    ).exists(),
)
```

Resolvers must be authoritative, side-effect free and fast. Do not parse trust decisions from client input.

## DRF integration

Reusable classes are in `apps.access_control.permissions.base`:

- `IsAuthenticatedAndActive`
- `HasRBACPermission`
- `HasAnyRBACPermission`
- `HasAllRBACPermissions`
- `HasScopedPermission`
- `HasObjectOwnership`
- `RequiresMFA`
- `RequiresRecentAuthentication`
- `IsSuperAdministrator`

Example:

```python
class ResourceView(APIView):
    permission_classes = (IsAuthenticated, HasRBACPermission)
    required_permission = "content.resources.view"
```

Object-level retrieval must call `can_access_object`; list endpoints must filter the queryset server-side.

## Non-DRF decorator

```python
from apps.access_control.decorators.require_permission import require_permission

@require_permission("finance.ledger.view")
def export_ledger(user, ...):
    ...
```

## Rules for future modules

1. Register permissions through `PermissionService.register_permission` or batch registration.
2. Do not create a separate authorization engine.
3. Do not read RBAC tables directly for business decisions.
4. Do not store permissions in JWT claims.
5. Do not treat authentication, account ownership of an ID or a role name as authorization.
6. Register ownership and scope resolvers before accepting scoped assignments.
