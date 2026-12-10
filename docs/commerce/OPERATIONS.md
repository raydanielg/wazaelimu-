# Operations

Commands:

```sh
python manage.py bootstrap_commerce
python manage.py verify_commerce
python manage.py reconcile_orders --limit 500
python manage.py reconcile_orders --order-reference ORD...
```

`reconcile_orders` is report-only and makes no corrections. The verifier checks item totals, item currencies, and presence of order history. There is no scheduled expiry task, outbox worker, Payments status inquiry, Finance acknowledgement, Entitlements acknowledgement, retry/dead-letter dashboard, or alerting threshold yet. Do not automatically expire or rewrite historical orders.

The test environment currently uses SQLite for the focused suite because the configured PostgreSQL test database is absent; concurrency and performance verification must be run against PostgreSQL before staging.
