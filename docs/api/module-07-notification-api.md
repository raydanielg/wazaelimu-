# Module 07 API

Mounted at `/api/v1/notifications/`.

Implemented authenticated endpoints include inbox list/detail/read/unread/read-all/dismiss,
history, unread count, category catalog, device registration/list/update/token refresh/delete/revoke-all.

Protected internal endpoints:

- `POST /internal/events/` requires `X-Service-Token` matching `NOTIFICATION_INTERNAL_SERVICE_TOKEN`.
- `POST /internal/identity-delivery/` requires the same service token and is reserved for Module 02.

Admin endpoints include dashboard, message list/cancel, delivery list/retry, template list/create/update/version/publish/history/preview, provider capabilities and analytics.

Provider webhooks use `POST /webhooks/{provider}/delivery-receipts/` with HMAC SHA-256 signature `X-Notification-Signature` and provider-specific secrets from deployment settings.
