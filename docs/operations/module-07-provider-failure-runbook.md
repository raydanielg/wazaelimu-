# Provider Failure Runbook

1. Inspect dashboard/outbox backlog and dead-letter counts.
2. Confirm provider configuration and credentials outside the database.
3. Run `reconcile_notifications`; do not resend uncertain deliveries blindly.
4. Use `retry_failed_notifications` only for temporary failure classes.
5. For confirmed invalid push tokens, revoke/deactivate device records.
6. Investigate webhook signature failures before lowering security.
7. Provider `accepted` means submission acknowledgement only, not recipient delivery.
