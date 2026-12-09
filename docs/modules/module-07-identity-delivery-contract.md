# Identity secure delivery contract

Purpose: centralized delivery of OTP, password-reset and MFA-related secrets without weakening Module 02 secrecy controls.

Request fields:

- `recipient_user_id` — resolved internal user;
- `purpose` — `otp`, `password_reset` or `mfa`;
- `channel` — `email` or `sms` only;
- `protected_payload` — the exact secret-bearing message supplied by Module 02;
- expiry metadata supplied internally by the service.

Rules:

1. Only authenticated internal services may call the endpoint.
2. In-app inbox is never used for OTP/password-reset secret delivery.
3. The payload is encrypted at rest and decrypted only by the delivery worker.
4. The payload is not placed into notification templates, in-app snapshots or audit metadata.
5. Expired protected payloads must not be sent.
6. Destination verification policy can be relaxed only for account verification/password recovery, because the user may not yet have a verified contact recorded.
7. Delivery failure does not expose whether an account exists to public callers; account-enumeration control remains the responsibility of Module 02 endpoints.

Module 02's production/non-console OTP adapter now routes through this contract. Console development delivery remains available only outside production.
