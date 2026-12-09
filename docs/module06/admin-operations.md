# Administrative operations

Admin APIs provide queues and controlled actions for:

- organization application review
- institution application review
- organization/institution suspension and restoration
- verification evidence and case decisions
- tenant audit inspection
- installation and hierarchy verification

Administrative permissions are registered through Module 03 bootstrap. Sensitive
actions are marked sensitive and can require MFA/recent authentication depending on
permission metadata and role configuration. Separation-of-duties conflicts remain the
responsibility of Module 03 policy/role governance; Module 06 additionally blocks
applicant self-approval and creator/self-review cases.

## Operational commands

```bash
python manage.py bootstrap_organization_management
python manage.py verify_organization_management
python manage.py validate_organization_hierarchy
python manage.py backfill_organization_rbac --dry-run
python manage.py backfill_organization_rbac
```
