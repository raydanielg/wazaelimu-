# Testing

Focused test module:

```bash
python manage.py test  # not used; project uses pytest
pytest apps/moderation/tests/test_module11.py -q --no-cov
```

Focused coverage includes bootstrap, intake idempotency, quarantined media, media-pending recovery, inactive taxonomy, self-review prevention, checklist validation, incomplete approval blocking, decision feedback requirements, Module 09 synchronization, duplicate decision protection, unassigned decision denial, creator feedback IDOR, appeal independence, rights complaint permissions, internal token authentication, unauthenticated API denial, admin MFA assignment, takedown restrict/restore integration and reporting authorization.

Exact verified results are recorded in `docs/modules/module-11-final-implementation-report.md`; do not treat this document alone as evidence.
