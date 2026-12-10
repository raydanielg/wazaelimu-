# Commerce Architecture

The purchase flow separates resource catalogue data, server-calculated quote, checkout session, durable order, payment attempt reference, canonical payment event, financial posting, and access grant. The order is committed before payment initiation is requested.

## Current orchestration

1. `ResourceAdapter` verifies that the Module 09 resource and current version are published/public and that the Module 05 owner is active and approved.
2. `PricingService` resolves the Module 09 price and currency, rejects unsupported/invalid amounts, and records Finance's policy response as `unresolved` rather than inventing commission.
3. `CheckoutService` stores a customer-owned checkout and quote under a per-customer idempotency constraint.
4. `OrderCreationService` revalidates current price and published version, snapshots purchase facts, creates `Order`, `OrderItem`, history, and outbox records in one database transaction.
5. A `commerce.payment.initiation_requested` event is persisted only after the durable order record exists. A Payments consumer is not installed; no payment attempt is fabricated.
6. `OrderStatusService.process_verified_payment_event` projects canonical Payments events only when called by the authenticated Payments integration. No public callback route is exposed.
7. `commerce.order.paid` is durably recorded for Finance/Entitlements consumers. Consumers and retries are not yet installed.

The Commerce outbox is narrowly scoped to order/payment lifecycle messages. It is not Module 07's notification outbox or a general event bus.

## Cross-module constraints

- Module 09 owns Resource and ResourceVersion; Commerce stores UUID references and title/version snapshots.
- Module 05 owns creator/publisher records; Commerce stores references and display snapshots.
- Payments owns attempt state and provider verification.
- Finance owns commission rules and all ledger postings.
- Entitlements owns access grants and revocations.
- Notifications are not a completion dependency.
