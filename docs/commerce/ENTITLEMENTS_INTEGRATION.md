# Entitlements Integration

Entitlements is absent from this repository. Commerce does not create or revoke access grants. A verified capture records a durable `commerce.order.paid` event with customer, line, resource, version, amount, currency, and payment-attempt references. The Entitlement adapter currently reports `pending_integration`; no consumer, grant idempotency confirmation, retry task, or My Library status query exists.

Payment success and access availability remain separate states. Refund/takedown access policy requires Product, Legal, and Entitlements decisions.
