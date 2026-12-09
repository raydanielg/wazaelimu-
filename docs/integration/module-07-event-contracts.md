# Notification Event Contracts

Trusted backend modules submit stable event codes. Required context variables are defined in `EVENT_CATALOG` and synchronized into `NotificationEventDefinition` by `bootstrap_notifications`.

Required fields: `event_code`, `source_module`, `recipient_user_id`, `idempotency_key`, `context`; optional `source_event_id` and locale. The source module must match the registered owner. Client-originated payment/payout success events are not trusted.

The implemented catalog covers identity, creator, publisher, organization, institution, content, order, payment, finance and platform event families listed in the module specification. Events for not-yet-implemented modules are registration contracts only; no business state is fabricated by Module 07.
