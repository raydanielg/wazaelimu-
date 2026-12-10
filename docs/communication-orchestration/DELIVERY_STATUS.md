# Module 18 Delivery Status

## Classification: PARTIALLY IMPLEMENTED

Implemented: draft/versioned workflow definitions, audit history, trusted payment-event inbox, authoritative payment/refund recipient resolution, Module 04 preference checks, eligibility/suppression records, durable intents, admin/operations APIs, a fail-closed Module 07 adapter, Celery poll/retry tasks and operational commands.

Not complete: only Payments events are polled; Module 09/11, creator/publisher, identity, entitlement, reader/player, sharing and ratings sources are not wired. Payout events have no Finance source contract in this repository. The Module 07 handoff remains disabled by default and is not a production-authenticated cross-service contract. Provider delivery, provider certification, delivery reconciliation and outbox monitoring remain Module 07 responsibilities and are incomplete.

## Integration matrix

| Area | Status |
|---|---|
| Module 01 settings/feature gate | Handoff setting defaults disabled |
| Module 02 identity | Recipient FK/status checked; OTP and secrets excluded |
| Module 03 RBAC | Admin workflow/read/retry/metrics permissions registered |
| Module 04 preferences | Reads existing notification preferences; no duplicate model |
| Module 05/06 recipients | Not integrated |
| Module 07 | Existing in-process service contract behind disabled gate; no direct provider calls |
| Module 09/11 resources/moderation | Not wired; existing notification catalog entries are not treated as event producers |
| Module 12/13 commerce/payments | Payment outbox polling; resolver cross-checks authoritative order/payment/refund |
| Module 14 entitlements | Not wired |
| Module 15 reader/player | Not wired |
| Module 16 sharing | Not wired |
| Module 17 reviews | Not wired |
| Event transport | Per-module outboxes exist; no shared bus, M18 adds only its consumer inbox |

## Tests and readiness

See the final task report for actual test output. This is not production-ready: provider readiness remains with Module 07, no marketing workflow can be enabled, and non-payment event producers remain disconnected. Production deployment also requires source-specific secrets, an approved operational runbook, RBAC bootstrap, outbox lag monitoring and a Module 07 security/readiness review.
