# Testing

Tests use an in-memory fake adapter only; this is not a provider integration. Run:

```sh
pytest apps/payments/tests apps/commerce/tests -q
ruff check apps/payments
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate
```

Sandbox and production provider certification, real callback signatures, provider inquiry/refund tests, PostgreSQL concurrency, and load tests are not executed.
