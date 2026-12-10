# Module 12 — Commerce & Order Management

## Status

Implemented foundation; **NOT READY** for staging or production. Checkout endpoints and durable Commerce records exist, but the Payments, Finance, and Entitlements modules are not present in this repository. Commerce is registered disabled by `bootstrap_commerce`; no provider is configured and the outbox has no active dispatcher.

## Ownership

Commerce owns checkout sessions, quotes, immutable order/item snapshots, status projections, payment-attempt references, receipt representations, and a Commerce-scoped outbox. Resources and published versions remain owned by Module 09; creator and publisher identities remain owned by Module 05. There is no Commerce PaymentAttempt, financial ledger, commission engine, or entitlement model.

## Local setup

```sh
python manage.py migrate
python manage.py bootstrap_core
python manage.py bootstrap_commerce
python manage.py verify_commerce
```

`bootstrap_commerce` registers the module as disabled/degraded. Enablement is intentionally not performed by the command. The `commerce.checkout.enabled` Module 01 feature flag defaults off; `COMMERCE_CHECKOUT_ENABLED` is a safe fallback only if the flag is absent. Resource price and currency are resolved from Module 09's current published resource record and validated against configured supported currencies (currently inherited from Core/resource configuration, defaulting to `TZS`).

## APIs

Implemented customer endpoints are listed in [API.md](API.md). Customer endpoints require authentication, Module 03 permission checks, and customer ownership filters. No public order-status mutation or mark-as-paid API exists.

## Dependencies and known gaps

- Payments: adapter contract only; there is no PaymentAttempt service/provider integration or authenticated event transport.
- Finance: commission policy response is explicitly `unresolved`; no ledger is implemented.
- Entitlements: Commerce emits a durable paid-order event envelope but no consumer/grant integration is installed.
- Existing Core audit records are used for order creation; append-only order history and payment evidence provide Commerce lifecycle history.
- DiscountCampaign and Coupon persistence exists, but redemption validation/administration is not enabled. Bundles and multi-item checkout are deferred.
- Receipt response is a purchase receipt representation, not a tax invoice or PDF.

See [DECISIONS.md](DECISIONS.md) before enabling commercial flows.
