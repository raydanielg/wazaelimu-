# Refunds

Refund request persistence, idempotency, cumulative amount reservation, attempt tracking, and provider completion projection are present. Every refund remains `pending_approval` until a Finance-owned approval adapter verifies an approval reference. The installed Finance adapter intentionally fails closed; provider execution is unusable without both Finance approval and a certified refund-capable provider. Full/partial capability flags are not enabled by database metadata alone.
