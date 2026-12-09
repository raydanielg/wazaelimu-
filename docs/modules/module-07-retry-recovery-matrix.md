# Retry and recovery matrix

| Condition | Classification | Recovery |
|---|---|---|
| network timeout, provider timeout, rate limit | temporary | bounded exponential retry with jitter |
| provider unavailable/5xx | temporary | bounded retry; investigate provider health |
| invalid destination, missing device token | permanent | fail attempt; do not retry without correction |
| expired message/payload | permanent | expire; no retry |
| duplicate provider callback | replay/no-op | unique event row makes processing idempotent |
| stuck processing row after worker crash | recoverable | cleanup returns stale rows to pending/queued |
| outbox permanently failing after max attempts | operational | dead-letter and manual investigation |
| malformed event/context | permanent producer error | reject before persistence |

Retry uses exponential backoff capped at one hour plus small jitter and a maximum of five attempts. Provider calls are performed outside database row locks. The implementation intentionally distinguishes accepted, delivered and failed states rather than treating provider acceptance as final delivery.
