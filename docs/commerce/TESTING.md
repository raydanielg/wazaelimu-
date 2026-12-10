# Commerce Testing

Run focused service tests:

```sh
pytest apps/commerce/tests
ruff check apps/commerce
python manage.py check --settings=config.settings.test
python manage.py makemigrations --check --dry-run --settings=config.settings.test
```

The current suite covers checkout idempotency, immutable resource/version/creator snapshots, changed-price reconfirmation, suspended-resource rejection, captured-payment idempotency, and amount mismatch. It is not a complete concurrency, security, provider, Finance, Entitlements, or cross-module acceptance suite. PostgreSQL-backed concurrency tests and performance tests remain to be executed.
