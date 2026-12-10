# Webhook Security

The endpoint verifies through a provider-specific adapter over the original raw bytes and headers. The adapter must establish signature, timestamp policy, replay status, event identity, and merchant identity. The shared layer additionally requires an aware timestamp, matching configured merchant, provider event ID, and replay approval; it does not invent a signing algorithm or a universal skew window.

Only sanitized canonical fields and a SHA-256 payload hash are persisted. Rejections are stored without raw payload. Provider event ID and idempotency constraints protect duplicates. No provider adapter is installed; the endpoint is not production-usable until one is certified.
