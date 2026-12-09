# Delivery Operations

Operational commands:

- `bootstrap_notifications` — idempotently registers categories, event definitions, templates, permissions and administrator grants.
- `verify_notifications` — validates category/template/permission registration.
- `retry_failed_notifications` — retries only eligible bounded temporary failures.
- `reconcile_notifications` — reports unknown deliveries, stuck claims and retryable failures without blindly resending.
- `cleanup_expired_notifications` — expires stale messages and recovers stale worker claims.

Celery tasks process durable outbox rows, execute schedules, retry eligible failures and clean expired/stale records. Redis/Celery is not the source of truth; PostgreSQL rows are.
