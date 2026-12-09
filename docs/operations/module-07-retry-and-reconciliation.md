# Retry and Reconciliation

Retries are bounded and use exponential backoff with jitter. Temporary provider/network/rate-limit failures can be retried. Invalid destinations, expired messages and permanent rejections must not retry indefinitely. Outbox workers recover stale processing claims. Repeatedly failing rows enter dead-letter state for operator review.

Reconciliation reports inconsistent or unknown state but deliberately does not treat uncertainty as safe to resend, especially for sensitive communications.
