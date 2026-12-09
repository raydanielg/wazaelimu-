# Operations

```bash
python manage.py bootstrap_moderation
python manage.py verify_moderation
python manage.py reconcile_moderation
```

`bootstrap_moderation` is idempotent. `verify_moderation` fails if required permissions/checklist integrity basics are missing. `reconcile_moderation` defaults to report-only detection. Pass `--enqueue` to queue non-destructive missing-intake and pending/failed decision synchronization recovery tasks; it never performs destructive corrections.

Decision synchronization celery tasks use bounded autoretry with backoff. Failed deterministic states remain visible through `resource_sync_status=failed` and reconciliation.

Operational gaps: queue projection rebuild and rich exports are not separate implemented commands yet; reporting is currently an overview endpoint rather than a full export suite.
