# Module 03 Operations

## Bootstrap

```bash
python manage.py migrate
python manage.py bootstrap_rbac
python manage.py verify_rbac
```

`bootstrap_rbac` is idempotent. It seeds 69 baseline permissions, six system roles, seven scope definitions and baseline mappings without elevating users. Existing custom roles are preserved.

## Verification

`verify_rbac` exits non-zero when it finds:

- Duplicate or missing baseline permission codes.
- Missing/inactive/unprotected system roles.
- Missing scope definitions.
- Active assignments tied to inactive users/roles, invalid approval state or expired windows.
- Custom roles carrying the protected privileged-role grant permission.
- Pending approvals attached to terminal assignments.
- Redis cache health failure.

## Export

```bash
python manage.py export_permissions --output /tmp/rbac-matrix.json
```

## First super administrator

Normal bootstrap intentionally does not create a super administrator assignment. Use the documented break-glass command only after out-of-band approval:

```bash
WAZA_RBAC_BREAKGLASS_CONFIRM=PROVISION_FIRST_SUPERADMIN \
python manage.py provision_superadmin --email admin@example.com --reason "change ticket"
```

After the first super administrator is active, all further privileged grants must use the API approval workflow.

## Background tasks

- `expire_role_assignments_task`: marks expired active/suspended assignments and invalidates users.
- `permission_cache_health_task`: bounded Redis health check.
- `identify_stale_role_approvals_task`: reports old pending approvals.
- `authorization_integrity_report_task`: runs registry verification.

Celery expiry is supplemental. Revocation itself is transactional and does not depend on a delayed task.

## Cache behavior

- Effective permission payload key concept: `rbac:user:{user_id}:v{version}:effective`.
- Version key concept: `rbac:user-version:{user_id}`.
- TTL is currently 30 seconds.
- Mutations bump user versions using `transaction.on_commit`.
- Cache misses use PostgreSQL. Evaluation errors fail closed.

The intended revocation guarantee is immediate after the revocation transaction commits, bounded only by request concurrency and infrastructure correctness. The test suite validates post-commit invalidation.

## Admin posture

Django admin exposes search/filter/read-only inspection for sensitive history. Assignments, approvals, mappings, revisions and audit records are read-only. Role and permission writes route through service classes where practical. REST APIs and commands remain the controlled operational paths.
