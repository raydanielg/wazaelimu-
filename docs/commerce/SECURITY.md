# Commerce Security

- Prices and currencies are loaded from Module 09; clients cannot supply totals.
- Public references are random prefixed UUID-derived values; customer reads always filter by authenticated customer.
- Checkout idempotency has a database uniqueness constraint per customer.
- Order creation locks session and quote and snapshots terms before payment initiation.
- Paid status is not writable through customer APIs and requires an attempt-linked canonical event with exact amount/currency.
- Payment evidence is deduplicated by source event ID; mismatches set reconciliation-required.
- Order history, receipt, and payment evidence are append-only; payment credentials and provider payloads are not stored.
- Module 03 is the sole authorization service.

Residual controls before launch: authenticate Payments event transport, add outbox dispatch/consumer acknowledgements, concurrency test against PostgreSQL, rate-limit coupon attempts before coupons are enabled, complete reconciliation/alerting, and review internal operational authorization.
