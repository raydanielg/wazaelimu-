# Data Dictionary

- `PaymentProvider`, `ProviderAccount`, `PaymentMethodDefinition`: provider metadata, merchant/environment references, secret *references*, capabilities, and configured methods.
- `PaymentAttempt`: Commerce order/customer references, exact amount/currency, idempotency key, sequence, provider reference, action-safe response, status and timestamps.
- `ProviderTransaction`: provider transaction facts linked to an attempt.
- `WebhookEvent`: provider event identity, verification booleans, payload hash, sanitized canonical payload, retry/processing state. Raw body and credentials are not stored.
- `PaymentStatusHistory`, `RefundStatusHistory`: append-only transition evidence.
- `Refund`, `RefundAttempt`, `PaymentDispute`: execution/projection records; approval requires an unavailable Finance contract.
- `ProviderReconciliationRun`, `PaymentReconciliationException`: provider discrepancy reports; no ledger correction.
- `PayoutExecutionReference`: Finance-originated provider execution reference only.
- `PaymentEventOutbox`: durable versioned canonical event.

All primary keys are UUIDs. Monetary values use `DecimalField`; provider references are scoped by account and constrained unique.
