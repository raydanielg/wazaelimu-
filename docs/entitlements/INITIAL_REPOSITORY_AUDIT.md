# Module 14 Repository Audit

## Existing components reused

- Django/DRF modular monolith, UUID-based domain models, shared pagination and response envelopes, request correlation middleware, Core audit events, and Celery/Redis are already present.
- Module 02 provides the UUID `User`; Module 03 provides permission registration and authorization services.
- Module 12 owns `Order` and `OrderItem`. Paid orders produce a `commerce.order.paid` outbox event with the order reference, customer reference, item line references, resource/version references, and purchase-time display snapshots.
- Module 13 owns `PaymentAttempt`, verified capture/refund processing, and a durable `PaymentEventOutbox`. A captured event includes the payment attempt/order/customer references, amount, currency, verified source, occurrence time, and correlation ID.
- Module 09 owns `Resource`, `ResourceVersion`, resource media references, lifecycle/visibility state, and lifecycle events. Module 11 owns takedown restrictions. Module 10 owns media assets, storage, and delivery tokens.
- The Module 10 delivery service explicitly reserves protected original delivery for a future trusted entitlement authorization. This module will supply the decision at both token issuance and token redemption, without issuing storage URLs itself.
- Module 07 remains NOT READY and is not a required dependency for granting access.

## New work required

- Module 14-owned entitlement, permission, event/inbox, operational exception, outbox, and My Library projection models.
- A capture consumer that verifies the corresponding Payments outbox, captured attempt, paid Commerce order, customer, totals, and OrderItem/resource/version references before granting access.
- Central policy/access services, confirmed-refund treatment, lifecycle restriction synchronization, secure customer/internal/admin APIs, and a Module 10 authorization adapter.

## Gaps and safety decisions

- Finance and a full institutional licensing/seat-allocation service are absent. Refund treatment therefore defaults to `manual_review`; institutional scopes fail closed; no Finance data is created or changed.
- Commerce currently creates resource line items; no authoritative bundle constituent mapping is available. Unknown/non-resource line items must be rejected and placed in an exception queue, not guessed.
- Commerce snapshots do not carry access-type grants. The safe default is `read` only; streaming, download, embed, and institutional access require explicit Core configuration.
- Free-resource entitlement policy, time-limited licence defaults, archive treatment, refund retention/proration, and legal access treatment remain product/legal decisions. Null `valid_until` means lifetime by the SRS; no arbitrary expiry is introduced.
- Resource publication/restriction is checked synchronously against Modules 09/11 for every protected access decision, independent of event/task lag.

## Ownership and migration risks

- No duplicate User, Resource, Order, OrderItem, PaymentAttempt, MediaAsset, ModerationCase, Finance ledger, or notification models are introduced.
- Cross-module references to Commerce, Payments, Resources, and Moderation use stable UUID/reference identifiers and narrow integration adapters; only the owner user is a Django FK.
- New tables are isolated under app label `entitlements`; the migration depends on the configured user model and existing owner app migrations.
