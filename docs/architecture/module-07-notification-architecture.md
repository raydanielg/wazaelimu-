# Module 07 Notification Architecture

Module 07 is implemented as `apps.notifications`. It provides a central event-driven
notification service using PostgreSQL-backed durable records. Business modules call
`NotificationService.dispatch()` or the protected internal event endpoint. The service
validates registered events, resolves category metadata, applies Module 04 preferences,
checks verified destinations, selects channels, creates one logical
`NotificationMessage`, creates channel `NotificationDeliveryAttempt` rows and durable
`NotificationOutbox` rows transactionally, then schedules Celery processing after commit.

The design is at-least-once with database idempotency. It does not claim exactly-once
external delivery. Provider acknowledgement is represented as `accepted`; confirmed
delivery is changed only by verified provider callback data.

Owned channels are in-app, email, SMS and push. In-app persistence is local delivery.
Console providers are development adapters. SMTP and FCM production adapters exist only
as deployment integration points and are not provider-certified.

Module ownership boundaries are preserved: identity, authentication, RBAC, user
preferences, organization membership and business workflows remain in Modules 01-06.
