# Deployment, migration and backfill runbook

## Fresh installation

1. Apply database migrations:

   ```bash
   python manage.py migrate
   ```

2. Bootstrap core and RBAC dependencies if not already installed.
3. Run Module 06 bootstrap:

   ```bash
   python manage.py bootstrap_organization_management
   ```

4. Verify installation:

   ```bash
   python manage.py verify_organization_management
   python manage.py validate_organization_hierarchy
   ```

## Upgrade with existing memberships

Use dry-run first:

```bash
python manage.py backfill_organization_rbac --dry-run
python manage.py backfill_organization_rbac
```

Then run hierarchy validation and the Module 06 test suite.

## Scheduled maintenance

Configure Celery beat/worker schedules for:

- `organizations.expire_invitations`
- `organizations.expire_verification_cases`
- `organizations.rebuild_permission_caches`
- `organizations.validate_hierarchy_integrity`

## Rollback cautions

Do not hard-delete tenant, membership or audit rows as a rollback shortcut. Prefer
closing/revoking records and disabling the module through the core registry. Because
Module 03 scope choices were extended, rolling back migrations requires a reviewed
data migration plan.
