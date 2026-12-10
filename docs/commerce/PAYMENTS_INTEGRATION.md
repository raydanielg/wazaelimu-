# Payments Integration

Payments owns PaymentAttempt, provider credentials/adapters, provider callback verification, status inquiries, and refund execution. Commerce stores only external attempt references.

Required internal contract: Payments initiates with order reference, customer reference, amount, currency, idempotency key, and correlation ID; it returns a PaymentAttempt reference. Payments verifies provider callbacks and publishes canonical event IDs/types with order and attempt references, amount, currency, occurrence time, and correlation ID.

`OrderStatusService.process_verified_payment_event` is a service-level consumer seam. It must be called only after Payments authenticates the canonical event. No public callback endpoint or signature verifier exists here. The current adapter is unavailable, and order payment initiation is only represented by a durable outbox request. Do not enable customer checkout/payment collection until a trusted Payments consumer, retry policy, and reconciliation flow are deployed.
