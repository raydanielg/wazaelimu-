# Module 14 — Entitlements & My Library

Module 14 stores authoritative account-scoped resource grants and a rebuildable My Library projection. It does not own users, resources, orders, payment attempts, media storage, or finance records.

## Enablement and policy

All access and grants are denied until the Core feature flag `entitlements.enabled` is configured and enabled. Core PlatformSettings may configure:

- `entitlements.purchase_access_types`: safe default `["read"]`; download, stream and embed require explicit policy.
- `entitlements.default_validity_days`: absent means no scheduled expiry; only positive configured values are accepted.
- `entitlements.refund_access_policy`: safe default `manual_review`; `revoke` only applies to full-order refunds, `retain` preserves access, and partial proration remains manual review.

Checkout only currently creates resource line items. Unknown/bundle mappings are placed in an exception queue and do not create grants. Free grants and institutional seat/domain licensing are not operational.

## Integration flow

Celery polls Module 13's durable `PaymentEventOutbox` for `payment.captured`. The consumer verifies the referenced PaymentAttempt is captured and matches provider reference, order, customer, amount and currency; it also requires Module 12's Order and OrderPaymentReference to be confirmed paid/captured. It resolves each OrderItem against Module 09 Resource/ResourceVersion records, then atomically writes Entitlement, EntitlementPermission, history, LibraryEntry, inbox result and an entitlement outbox event.

If the Commerce payment projection has not run yet, the event is retained as failed/retryable and no grant is created. Duplicate event IDs are idempotent; a duplicate with a different payload hash raises an integrity exception.

## Access and media delivery

`EntitlementAccessService` is the authoritative decision function. It checks owner, scope, status, validity window, requested permission, Core enablement, current Resource publication/visibility, requested version, and active Module 11 takedown restrictions. Expiry is denied synchronously even before the expiry task runs.

Module 10 calls the decision at protected media token issuance and again at token redemption. Module 14 returns decisions and never creates storage URLs. Public preview behavior remains owned by Module 10.

## APIs

- `GET /api/v1/me/library/` and `GET /api/v1/me/library/{id}/`
- `GET /api/v1/me/entitlements/` and `GET /api/v1/me/entitlements/{id}/`
- `POST /api/v1/resources/{resource_id}/access-check/`
- Authenticated service endpoints under `/api/v1/internal/entitlements/`
- RBAC- and reason-controlled administration under `/api/v1/admin/entitlements/`

Internal service tokens are separate per caller: `ENTITLEMENTS_PAYMENTS_SERVICE_TOKEN`, `ENTITLEMENTS_RESOURCES_SERVICE_TOKEN`, and `ENTITLEMENTS_MEDIA_SERVICE_TOKEN`. Keep them in deployment secret configuration. Missing tokens fail closed.

## Operations

Run migrations and bootstrap Module 01/03 before enabling the feature flag. Celery expiry, payment/refund event polling, resource lifecycle sync and projection verification are scheduled in settings. Entitlement outbox events remain durable for downstream consumers; Module 07 notifications are not a dependency.

See `INITIAL_REPOSITORY_AUDIT.md`, `SECURITY.md`, `API.md`, `INTEGRATIONS.md`, and `TESTING.md` for current limitations and evidence.

Dry-run repair commands are `python manage.py expire_entitlements`,
`python manage.py rebuild_library_projection`, and `python manage.py reconcile_entitlements`.
Use `--apply` only after reviewing the reported scope; reconciliation queues retries and does not delete history.
