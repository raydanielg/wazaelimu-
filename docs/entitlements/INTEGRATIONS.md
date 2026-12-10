# Integration Contracts and Status

- Module 12 Commerce: the payment event consumer requires a paid Order, captured OrderPaymentReference, matching owner/total/currency and supported resource line items. Orders and OrderItems are never modified.
- Module 13 Payments: a capture/refund event UUID is resolved from its durable outbox; status, source, amount, currency, provider reference, order and customer are cross-checked. Pending/failed payment events cannot grant.
- Module 09 Resources: resource/version existence is validated at grant time. Current publication and visibility are rechecked for each access decision. Lifecycle events refresh library availability.
- Module 11 Moderation: active restricted TakedownCase records block access synchronously. Resource suspension/restoration events synchronize projection state.
- Module 10 Media: delivery adapter checks resource-linked asset access both when issuing and resolving a short-lived token. Storage URLs remain Media-owned.
- Finance: absent. Confirmed full-refund policy is configurable; default is `manual_review`. No ledger changes occur.
- Module 07 Notifications: remains NOT READY; entitlement work does not wait on delivery.
- Reader/Player and progress: absent; no progress fields are invented.

Bundle mapping, free-access entitlements, institutional memberships/seats, partial-refund-to-item mapping, and archive-retention policy are not available from current authoritative contracts and fail closed or require manual review.
