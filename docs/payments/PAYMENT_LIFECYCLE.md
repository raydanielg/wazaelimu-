# Payment Lifecycle

Canonical attempt states: created, initiating, pending, requires_customer_action, authorized, processing, captured, failed, expired, cancelled, reversed, disputed. Only a configured server adapter or verified provider result can project terminal states. State history is append-only; invalid transitions are ignored and ambiguous conditions remain reconciliation-required.

Captured is distinct from an order projection and an entitlement grant. Commerce updates its Order only through its own status service. A success redirect cannot capture an attempt.
