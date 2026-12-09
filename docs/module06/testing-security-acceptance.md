# Testing, security and acceptance verification

## Automated coverage added

Module 06 includes tests for:

- organization application lifecycle and idempotent submission
- duplicate application constraints
- self-approval prevention
- institution approval and scoped RBAC creation
- branch uniqueness/primary invariants
- legal entity encryption, uniqueness and verification reset
- invitation token acceptance and single-use behavior
- ownership transfer invariants
- membership suspend/reinstate/type reconciliation
- cross-tenant denial for organization, legal entity and institution operations
- sensitive legal identifier masking
- safe audit payload coverage
- public profile field minimization
- select-for-update nullable outer join regression
- maintenance task execution and hierarchy integrity
- publisher/creator Module 05 relationship references
- verification evidence/case workflow

## Security posture

- cross-tenant object access is explicitly denied
- no direct role assignment API exists
- ownership cannot be patched
- tokens are stored as hashes only
- legal registration/tax values are encrypted at rest
- audit excludes secrets by design
- media and notification integrations fail closed until owning modules exist

## Known limitations

- Module 07 notification delivery is an adapter stub and does not deliver invitations.
  In development, token values may be exposed in debug responses for integration testing.
- Module 11 evidence media upload/scan/private access is unavailable by design.
- Institution application reviewer assignment/change-request endpoints are less granular
  than organization review endpoints.
- Production hardening still requires deployment-level rate limiting, retention policy
  configuration and module 07/11 implementations.

## Verification commands used

```bash
python manage.py check
python manage.py migrate --noinput
python manage.py bootstrap_organization_management
python manage.py verify_organization_management
python manage.py validate_organization_hierarchy
ruff check apps/organizations
pytest apps/organizations/tests -q --no-cov
```
