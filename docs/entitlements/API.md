# Entitlements API

All responses use the shared success/error envelope and correlation ID. Customer routes require authentication and Module 03 permission checks.

| Route | Purpose |
|---|---|
| `GET /api/v1/me/library/` | Own library; supports `search`, `resource_type`, `status`, `creator`, and `ordering=title` filters with shared pagination |
| `GET /api/v1/me/library/{uuid}/` | Own library entry; cross-owner lookup returns 404 |
| `GET /api/v1/me/entitlements/` | Own entitlement summaries |
| `GET /api/v1/me/entitlements/{uuid}/` | Own entitlement summary |
| `GET /api/v1/me/entitlements/{uuid}/history/` | Own append-only entitlement history |
| `POST /api/v1/resources/{uuid}/access-check/` | Checks requested `read`, `stream`, `download`, `embed`, or `institutional` access |
| `POST /api/v1/internal/entitlements/events/payment-captured/` | Payments service passes a durable event UUID, not client-supplied payment facts |
| `POST /api/v1/internal/entitlements/events/refund-completed/` | Payments service passes confirmed refund event UUID |
| `POST /api/v1/internal/entitlements/events/resource-restricted/` | Resources service passes authoritative ResourceEvent UUID |
| `POST /api/v1/internal/entitlements/access-decision/` | Media service checks user/resource/version/action |
| `GET /api/v1/admin/entitlements/` | Authorized operations search |
| `GET /api/v1/admin/entitlements/{uuid}/` | Entitlement and append-only event history |
| `POST /api/v1/admin/entitlements/{uuid}/{suspend,restore,revoke}/` | RBAC-protected action requiring reason code and reason |
| `GET /api/v1/admin/entitlements/events/` | Paginated history |
| `GET /api/v1/admin/entitlements/exceptions/` | Open safe integration exceptions |
| `POST /api/v1/admin/entitlements/exceptions/{uuid}/resolve/` | MFA/recent-auth protected exception resolution with a required reason |

Internal routes reject requests when the caller-specific token is absent or invalid. They do not accept direct entitlement creation or permission mutation.
