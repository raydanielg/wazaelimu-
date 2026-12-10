# Initial Repository Audit

Audit baseline: the existing modular monolith under `backend/apps`, including the pre-existing Module 12 Commerce implementation.

| Module | Existing owner/boundary | Payment integration finding |
| --- | --- | --- |
| 01 Core & platform | Configuration registry, feature flags, module registry, audit events, request correlation | Reused Core module registry, audit event and correlation patterns; provider secret values are not placed in editable platform settings. |
| 02 Identity | Authentication and `User` | Uses the existing user UUID as a reference; no Payments user model. |
| 03 Access Control | Permission catalog, roles and authorization service | Payment permissions registered in the existing catalog; no payment RBAC tables. |
| 04 Users | User profile/preferences | No duplicate profile records. |
| 05 Creators | Creator profiles and verification | Commerce order item snapshots remain the creator boundary; Payments does not calculate commissions. |
| 06 Organizations | Organizations/legal entities/memberships | No duplicate organization or merchant legal entity. |
| 07 Notifications | Notification delivery and callback handling; classified NOT READY | Existing callback code is notification-specific and is not reused as payment signature verification. Payment status does not depend on notification delivery. |
| 08 Education | Taxonomy/curriculum | No payment-owned taxonomy. |
| 09 Resources | Resource publication and pricing metadata | Commerce order snapshot remains authoritative for purchase amount/currency; Payments does not mutate Resources. |
| 10 Media | Media/file storage | No payment-owned evidence storage. |
| 11 Moderation | Review, rights and takedown workflow | No duplicate moderation or publication state. |
| 12 Commerce | Checkout, quote, Order, OrderItem, order status, purchase history, receipts, order outbox | Existing payment adapter was unavailable. `OrderPaymentReference` remains a Commerce projection/reference; this module owns actual `PaymentAttempt` rows and calls Commerce's verified-event projection boundary. |

No Finance ledger or Entitlements app/service was present in this repository snapshot. Commerce exposes an unresolved Finance policy seam, a pending Entitlements integration seam, and a durable order outbox. No provider adapter, payment account/secret configuration, merchant onboarding evidence, sandbox test, or production credential was present before Module 13 work.

Unrelated pre-existing working-tree changes to `.gitignore`, `.dockerignore`, the Core welcome page, `config/views.py`, existing Commerce and its docs, and the Module 11 report were preserved.
