# Order Lifecycle

SRS statuses are represented in the model: `draft`, `pending_payment`, `paid`, `failed`, `expired`, `cancelled`, `partially_refunded`, `refunded`, and `disputed`.

Implemented transitions:

- Order creation: `draft` then `pending_payment`.
- Authenticated Payments canonical event: `pending_payment -> paid` only for exact amount/currency and matching attempt reference.
- Definitive Payments failure: `pending_payment -> failed`.
- Retry after a definitive failed/expired attempt: `failed -> pending_payment`, then a new sequenced attempt may be linked.
- Customer cancellation is limited to `draft -> cancelled`; pending orders require Payments reconciliation, which is not installed.
- Trusted dispute projection: `paid|partially_refunded|disputed -> disputed`.
- Trusted completed refund projection: `paid|partially_refunded -> partially_refunded|refunded`, bounded by original order total.

Stale, unknown, mismatched, and unsupported events are retained as payment evidence; amount/currency/refund mismatches flag the order for reconciliation and do not grant access. Timeout/expired events do not prove failure or automatically expire an order. Order expiry reconciliation, dispute resolution, automatic retry transitions, and refund allocation across multi-item orders remain unimplemented.
