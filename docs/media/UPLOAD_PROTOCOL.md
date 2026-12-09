# Upload Protocol

1. Client initiates upload with filename, asset type, byte size, checksum, owner reference, purpose and optional idempotency key.
2. Server validates authentication, ownership, extension, size and active-upload quota.
3. Server creates unpredictable session and private staging key.
4. Client uploads ordered chunks with per-chunk SHA-256 checksums.
5. Duplicate identical chunks are idempotent; conflicting duplicates are rejected.
6. Completion requires contiguous parts, exact assembled size and final SHA-256 match.
7. Server validates actual file bytes, creates asset metadata and queues scanning/processing.
8. Interrupted sessions can resume until expiry. Expired/cancelled/completed sessions reject writes.

PostgreSQL is authoritative. Redis is not required for upload state correctness.
