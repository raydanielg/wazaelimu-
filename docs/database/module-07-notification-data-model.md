# Module 07 Data Model

Tables use UUID primary keys and PostgreSQL constraints/indexes:

- `NotificationCategory`: category/channel/priority/consent metadata.
- `NotificationEventDefinition`: trusted event registry, owner module, required variables, supported channels and expiry policy.
- `NotificationTemplate` and immutable published `NotificationTemplateVersion`.
- `NotificationMessage`: logical recipient message, safe context, inbox snapshot, state, read/dismiss timestamps and idempotency key.
- `NotificationDeliveryAttempt`: per-channel provider state; `accepted` is distinct from `delivered`.
- `NotificationOutbox`: durable work queue with claim, retry and dead-letter state.
- `NotificationDevice`: encrypted push token plus fingerprint, ownership, platform, activity and revocation state.
- `NotificationProviderEvent`: idempotent verified webhook receipts.
- `NotificationSchedule`, `NotificationSuppression`, `NotificationAuditEvent`.

The logical-message unique constraint is `(source_module,event_code,idempotency_key,recipient_user)`, preventing duplicate logical notifications for repeated trusted event submission.
