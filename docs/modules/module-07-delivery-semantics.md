# Module 07 delivery semantics

## Durable acceptance

Dispatch creates a notification message, one delivery attempt per selected channel and durable PostgreSQL outbox rows in one transaction. Only after commit is the outbox worker enqueued. A caller receiving `202`/success therefore has a durable accepted notification, not merely an in-memory task.

## Idempotency

`NotificationMessage.idempotency_key` is globally unique. A repeated event with the same key returns the existing message rather than creating duplicate user-visible notifications. Provider adapters receive stable references where supported.

## Attempt and message states

Attempts progress through `queued`, `processing`, `accepted`, `delivered`, `failed`, `retry_scheduled`, `cancelled`, `expired` or `dead_letter`. Message state is derived from channel attempts: complete when all non-failure terminal states are acceptable, partial when some channels succeeded and others failed, failed when all failed, otherwise processing.

## Scheduling

A future `scheduled_at` stores the outbox `next_attempt_at` in the future. The worker only claims due rows. Administrative schedules use `NotificationSchedule`; due schedules dispatch events and then become completed. Cancellation prevents future execution only; it does not recall an already accepted provider message unless the provider supports cancellation.

## Expiry

Messages expire 72 hours after creation or after their scheduled time. Expired messages do not render protected payloads after expiry.

## Delivery receipts

Provider webhooks are signed, replay-protected by unique provider event ID and optionally timestamp-validated. They update attempt state only for known provider references and do not expose raw payload contents.
