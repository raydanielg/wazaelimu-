# Checkout Workflow

Checkout is one resource per order. Initiation requires an authenticated customer, a valid resource UUID, and an idempotency key. Repeating the same key/resource returns the same session; reusing that key for another resource conflicts.

Quotes are generated only from server-side resource data, include the current published-version reference, explicit currency, and a bounded expiry. There are no active discounts or extra fees. Confirmation locks the session and quote, checks ownership and expiry, revalidates eligibility, price, currency, and version, then creates order/item snapshots plus status history and outbox rows atomically.

The response does not assert that payment has started. A pending order is durable before the `commerce.payment.initiation_requested` envelope is committed. The Payments adapter currently returns a clear unavailable response and is not dispatched by a worker. Customer confirmation never marks an order paid.

If the resource price or version changes after quote, confirmation conflicts. The customer must request and confirm a replacement quote.
