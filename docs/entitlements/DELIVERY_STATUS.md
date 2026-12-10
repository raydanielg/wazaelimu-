# Module 14 Delivery Status

## Delivered in this increment

- New `entitlements` Django app, initial migration, UUID grant/permission/history/inbox/exception/outbox/library models, constraints and indexes.
- Verified-capture consumer that reads the Module 13 outbox and checks captured PaymentAttempt, provider transaction reference, amount, currency, customer, Module 12 paid Order/payment projection, and resource/version mapping before atomically granting access.
- Idempotent inbox handling and conflicting-payload exception records; Module 14 grant and library projection are created together.
- Access decision service with account ownership, permission-specific access, validity, entitlement lifecycle, Core feature gating, Resource publication/visibility/version, and Moderation takedown checks.
- Customer library/entitlement and access-check APIs; service-token internal APIs; RBAC/MFA-controlled admin search/detail/suspend/restore/revoke and event/exception APIs.
- Confirmed-refund consumer with safe `manual_review` default and configurable full-refund revoke/retain behavior. Partial item mapping remains an exception.
- Resource lifecycle polling and My Library projection refresh; expiry and reconciliation/rebuild management commands default to dry-run.
- Module 10 protected resource-media delivery checks the entitlement at token issue and token redemption. The delivery token does not contain storage paths.
- Core audit adapter, durable entitlement outbox, Celery polling/expiry/projection tasks, implementation/audit/API/security/integration documentation.

## Verification evidence

- Entitlements tests: 13 passed in the final targeted run.
- Module 10 media regression tests: 27 passed.
- Commerce, Payments, Resources, Moderation and Access Control regression tests: 119 passed.
- Combined cross-module acceptance run: 159 passed across Entitlements, Module 10 Media, Commerce, Payments, Resources, Moderation, and Access Control. A final Entitlements-only rerun after the last library-filter change passed 13/13.
- No skips or failures in the final successful runs.
- Django system check: passed.
- `makemigrations --check --dry-run`: no model drift.
- Ruff and `git diff --check`: passed.
- Test/migration verification used SQLite. PostgreSQL-backed lock/concurrency behavior was not tested.
- Performance/load testing, production provider certification, and independent security review were not executed.
- OpenAPI validation completed with 0 errors and 63 unique warnings, all remaining warnings outside Module 14.

## Integration readiness

- Module 12 Commerce: implemented read-only order/item/payment-reference validation. Existing Commerce outbox ownership remains unchanged.
- Module 13 Payments: implemented durable outbox capture/refund consumption and verification. Provider onboarding/certification remains outside this module.
- Module 09 Resources: implemented resource/version resolution, live publication checks, and lifecycle event projection refresh.
- Module 11 Moderation: active takedown restrictions block access synchronously; lifecycle events refresh projections.
- Module 10 Media: implemented entitlement checks at token issuance and redemption through a narrow adapter.
- Finance: not integrated; no ledger or balance changes. Refund entitlement policy defaults to manual review.
- Module 07 Notifications: not integrated and remains NOT READY; no delivery dependency.

## Outstanding requirements and risks

- No authoritative Commerce bundle constituent mapping exists; unsupported non-resource lines fail closed. Free access, institutional/seat licensing, and manual grant APIs are not implemented.
- Partial refunds cannot be mapped to a specific OrderItem/resource; they are queued for investigation. Refund retention/proration and archive policy require product/legal approval.
- Entitlement outbox events are persisted, but no shared downstream event-bus consumer registration/acknowledgment contract currently exists.
- Internal HTTP integrations use caller-specific static service tokens; deployment rotation, TLS enforcement, and independent security review remain required.
- There is no PostgreSQL concurrency/load evidence. SQLite cannot verify production row-lock behavior.
- The feature flag `entitlements.enabled` defaults off. Do not enable production grants until policy approval, PostgreSQL testing, security review, and provider/operational readiness are complete.

## Classification

`PARTIALLY IMPLEMENTED`
