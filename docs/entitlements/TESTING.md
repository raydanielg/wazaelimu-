# Testing and Readiness

The Module 14 test module covers verified capture grant/idempotency, pending-event denial, conflicting duplicate detection, permission-specific access, cross-account denial, suspension, synchronous expiry denial, confirmed-refund manual review, and live resource restriction. Run it with:

```sh
pytest apps/entitlements/tests -q
```

Also run the existing Commerce, Payments, RBAC, Resources, Moderation and Media Management regression suites. Concurrency behavior relies on PostgreSQL row locks and unique constraints; SQLite tests are not evidence of PostgreSQL concurrency performance. No load test or production provider/institutional integration test has been run.

Feature flag `entitlements.enabled` defaults off. Do not enable production access before provider certification, Finance policy approval, service-token rotation review, PostgreSQL concurrency testing, and Media delivery security review.

Recorded results for this increment: 13 Entitlements tests passed; 27 Module 10 media regressions passed; 119 Commerce/Payments/Resources/Moderation/Access Control regressions passed (159 combined). Django checks, migration drift check, Ruff, and `git diff --check` passed. OpenAPI validation completed with zero errors and 63 unique warnings, all outside Module 14. Runs used SQLite; PostgreSQL concurrency and load testing were not executed. See `DELIVERY_STATUS.md`.
