# Notification Security

Controls implemented:

- owner-only inbox and device access;
- Module 03 permission checks for admin operations;
- HMAC service token for internal ingestion;
- HMAC-SHA256 webhook signatures and database-backed replay deduplication;
- encrypted device tokens with digest-only lookup;
- sensitive legal/OTP-style payloads are never written to ordinary template context;
- provider acknowledgement is not represented as confirmed delivery;
- marketing categories are suppressed until an approved consent service exists;
- template rendering uses declarative format variables, not arbitrary code execution;
- HTML variables are escaped;
- notification callbacks mutate only notification delivery state.

Remaining hardening work includes production secrets rotation, provider-specific timestamp validation, full rate limiting and certified provider sandbox tests.
