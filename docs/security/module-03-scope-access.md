# Module 03 Scope and Object Access

## Scope types

- `global`: platform-wide assignment.
- `self`: ownership-mediated access.
- `resource`: a future module resource instance.
- `organization`: future organization boundary.
- `institution`: future institution boundary.
- `department`: future department boundary.
- `assigned_queue`: future moderation/review queue boundary.

## Resolver model

Scope IDs are UUIDs plus validated scope types. They are not foreign keys across independent modules. Future modules register authoritative resolvers:

```python
ScopeService().register_scope_resolver("institution", resolver)
ScopeService().register_ownership_resolver("content.resource", resolver)
```

A resolver must return true only when the scope exists and is active in the owning module. Until a resolver is registered, non-global/non-self assignment creation fails closed.

## Object access evaluation

`can_access_object(user, permission_code, obj)`:

1. Resolves ownership using a module-specific ownership resolver or conventional owner fields.
2. Denies creator self-approval for moderation/publishing actions.
3. Denies ownership-centric permissions for non-owners.
4. Checks a self-scoped grant for owners.
5. Checks the object's resource/tenant scope.
6. Applies role, permission, assignment, conflict, MFA and recent-authentication rules.

A global role assignment intentionally matches all scopes. Scope-restricted assignments match only the same type and UUID.

## Cross-scope access

Missing scope, mismatched scope type or mismatched scope ID denies access. Knowing a UUID is not sufficient. Future business modules must enforce queryset filtering in addition to object checks so unauthorized objects are not exposed through list counts or search results.
