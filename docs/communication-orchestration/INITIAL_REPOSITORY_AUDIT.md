# Module 18 Repository Audit

## Boundary decision

Module 07 (`apps.notifications`) is an existing delivery module, not merely a stub. It owns `NotificationEventDefinition`, templates and versions, `NotificationMessage`, delivery attempts, its own outbox, schedules, device tokens, suppression records, provider callbacks and notification audit events. Module 18 must create workflow executions and durable communication intents only; it must not mirror any of those delivery records.

Module 04 owns `users.NotificationPreference` and `UserPreference`. The Module 07 preference adapter reads these directly. Missing preference rows currently default to enabled in the adapter, although profile initialization creates in-app enabled and other channels disabled. Module 07 suppression and channel-selection rules remain authoritative for actual delivery.

## Existing Module 07 behavior and limitations

- `NotificationService.dispatch()` is the in-process delivery contract. It validates event ownership against Module 07's event catalog/definition, checks required template variables, account state, preferences/suppressions and contact/device availability, then transactionally creates a notification message, channel attempts and Module 07 outbox entries.
- `POST /api/v1/notifications/internal/events/` authenticates using one shared `NOTIFICATION_INTERNAL_SERVICE_TOKEN`, then accepts a caller-supplied recipient user ID, source module and context. This is not a source-specific service identity or signed-event contract, so Module 18 does not use it for production handoff.
- The notification outbox dispatch task uses Celery, row locks, bounded retries and dead-letter status. Module 07 has delivery status fields and a provider receipt webhook with signature/replay handling.
- Provider implementation is not production-certified: default provider selection is console; SMTP is configurable without delivery receipts or idempotency; SMS uses a generic webhook bridge; FCM explicitly raises as unconfigured. In-app is marked delivered immediately. External provider acceptance and final delivery are not consistently distinguished at the message aggregate level.
- Templates are versioned and escaped, but bootstrap can publish placeholder templates. The notification service always suppresses marketing categories today. There is no quiet-hour implementation in the Module 04 adapter.
- Identity OTP uses a dedicated Module 07 adapter with encrypted short-lived payload delivery; Module 18 will not handle security secrets or OTP workflows.

## Event/outbox infrastructure

There is no platform-wide event bus or shared outbox abstraction. Several owning modules have independent durable outboxes: Commerce, Payments, Entitlements, Reader/Player, Sharing/Embedding and Ratings/Reviews. Identity mostly records security events and OTP jobs, while Resource/Moderation events use their own models. Their payload and delivery state contracts differ, so Module 18 cannot safely treat them as interchangeable without explicit adapters.

The initial Module 18 boundary is a validated, authenticated event-ingestion service with its own idempotent inbox. This inbox is a consumer receipt ledger, not a replacement event bus. Source modules are not broadly rewritten to publish into it. Explicit source adapters/producer integration remain required before claiming automatic end-to-end coverage for every business event.

## Supporting infrastructure and integrations

- Django/DRF, PostgreSQL, Redis and Celery are configured in the existing project.
- Module 03 provides `AuthorizationService`; Module 07 uses it for user/admin API permissions. Core audit records support correlation IDs and sanitized metadata.
- Module 05 creator ownership, Module 06 organization membership, Module 09 resources, Module 12 orders, Module 13 payment events, Module 14 entitlements, Module 15 consumption, Module 16 sharing and Module 17 review events remain authoritative.
- Existing producers include `CommerceOutboxEvent`, `PaymentEventOutbox`, `EntitlementOutboxEvent`, `ConsumptionOutboxEvent`, `SharingOutboxEvent`, and `RatingOutboxEvent`. No shared delivery callback for Module 18 exists.
- Module 18 can safely resolve transaction recipients from authoritative Commerce/Payments records; creator, institution and payout resolution require their own verified record contracts and are not inferred from client-provided user IDs.

## Risks and migration notes

- Do not call the Module 07 HTTP internal endpoint with a static shared token and claim strong service authentication.
- Do not invoke external providers or interpret a Module 07 accepted/queued response as delivered.
- Do not enable promotional workflows: no approved marketing consent/guardian policy was found, and Module 07 currently suppresses marketing.
- No template bodies or duplicate channel preference fields are added in Module 18.
- A new app migration can depend only on `AUTH_USER_MODEL` plus its own tables; integration references to Module 07 notification IDs remain opaque strings to avoid cross-owner foreign keys.
- Existing non-Module-18 worktree modifications were present during the audit and are preserved.

## Recommended initial scope

Implement workflow definitions, audit/version history, trusted event inbox, recipient/eligibility services, execution records and durable intents. Keep Module 07 handoff disabled by default; when the explicit non-production gate is enabled, call its in-process `NotificationService` contract and record only acceptance/suppression, never delivery. Document absent producer wiring and policy dependencies rather than inventing them.
