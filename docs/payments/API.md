# API

- `GET /api/v1/payments/methods/`: authenticated, active methods only; requires `payments.methods.read`.
- `POST /api/v1/payments/attempts/`: authenticated customer selects an active method for their own Commerce order; amount/currency are loaded server-side.
- `GET /api/v1/payments/attempts/{reference}/`: own-attempt only.
- `POST /api/v1/payments/attempts/{reference}/refresh-status/`: own-attempt only and throttled.
- `POST /api/v1/payments/internal/attempts/`: service-token protected Commerce contract; disabled if token is not configured.
- `POST /api/v1/payments/webhooks/{provider_code}/{account_code}/`: provider adapter verified; responds only after event persistence.

No refund, dispute-evidence, provider-admin, payout, or reconciliation dashboard API is enabled.
