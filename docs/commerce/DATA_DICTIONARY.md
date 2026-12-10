# Commerce Data Dictionary

All primary keys are UUIDs. Monetary values use `DecimalField` with explicit currency. Resource, version, creator, publisher, payment attempt, and Finance policy IDs are stable external references rather than Commerce-owned records.

| Model | Purpose | Integrity |
|---|---|---|
| `CheckoutSession` | Customer-bound purchase attempt | Unique `(customer, idempotency_key)`; expires independently; points to quote |
| `PricingQuote` | Time-limited server price | Nonnegative subtotal/discount/total; confirmed quote commercial fields immutable |
| `Order` | Historical commercial purchase | Unique safe reference; one checkout and quote per order; snapshots immutable; nonnegative totals |
| `OrderItem` | Resource line snapshot | Append-only; unique `(order, resource_reference)` in initial one-item policy; positive quantity and reconciled line value |
| `OrderStatusHistory` | Append-only state transitions | Unique source event where present |
| `OrderPaymentReference` | External Payments attempt link | Unique payment attempt reference and per-order sequence |
| `PaymentStatusEvent` | Evidence of canonical payment event | Unique source event ID; amount/currency/outcome recorded; does not own provider verification |
| `CommerceOutboxEvent` | Commerce-specific durable event envelope | Unique event ID and idempotency key; dispatch bookkeeping is mutable |
| `Receipt` | Immutable customer receipt snapshot | One per order; unique reference and number; only issued after captured payment |
| `DiscountCampaign`, `Coupon`, `CouponRedemption` | Disabled promotion persistence | Campaigns draft by default; coupon inactive by default; no live redemption API |

Order snapshots preserve title, resource version/type, owner and creator/publisher identity references, displayed creator/publisher name, price, currency, and commission policy response. Finance policy is currently explicitly unresolved.
