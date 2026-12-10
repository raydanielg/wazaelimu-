# Commerce API

Base URL: `/api/v1/commerce/`. Responses follow the shared `success/data/meta` envelope. Authentication is required; Module 03 permission codes and ownership checks apply.

| Method | Endpoint | Behavior |
|---|---|---|
| POST | `/checkout/` | Create/reuse a checkout by `Idempotency-Key` header or body key; body accepts only `resource_reference` and idempotency key |
| GET | `/checkout/{reference}/` | Read own checkout |
| POST | `/checkout/{reference}/quote/` | Recalculate a quote; customer must reconfirm |
| POST | `/checkout/{reference}/confirm/` | Confirm server quote and create pending order; ignores no client totals because none are accepted |
| POST | `/checkout/{reference}/cancel/` | Cancel own draft/pending order through domain service |
| GET | `/orders/` | Paginated own order history |
| GET | `/orders/{reference}/` | Own order detail with item snapshots |
| GET | `/orders/{reference}/history/` | Customer-safe order status history |
| GET | `/orders/{reference}/receipt/` | Return or issue a receipt after verified payment |
| GET | `/orders/{reference}/payment-status/` | Safe attempt status through Payments; currently unavailable when a Payments attempt exists |

No endpoint accepts an order status, amount, currency, payment reference, or provider callback. Administrative, discount-management, bundle, refund-request, and public payment-event endpoints are not implemented.
