# Resource Security

Controls implemented:

- Default-deny protected endpoints through Module 03.
- Server-side object ownership checks.
- Creator/publisher eligibility validation.
- Django validation errors converted to structured 400 responses.
- HTML tags stripped from user-controlled descriptive metadata.
- Taxonomy IDs validated server-side.
- Explicit currency validation and decimal pricing.
- Idempotent submission reference.
- Internal moderation endpoint service-token check and replay deduplication.
- Public catalogue filters exclude drafts, submitted, suspended and archived resources.
- Media references contain UUIDs only and readiness fails closed.
- Audit/event records avoid secrets and file contents.

Known gaps: no rate limiting dedicated to resource creation yet; internal moderation auth is not timestamped HMAC; institutional ownership is not implemented; no student/minor privacy classifier beyond moderation integration.
