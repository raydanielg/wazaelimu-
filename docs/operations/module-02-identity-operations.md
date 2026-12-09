# Module 02 — Identity Operations

## Required services

- PostgreSQL;
- Redis;
- Django API process;
- Celery worker;
- Celery beat for scheduled cleanup.

## Environment configuration

Important variables are documented in `.env.example`:

- `IDENTITY_ACCESS_TOKEN_MINUTES` default 10;
- `IDENTITY_REFRESH_TOKEN_DAYS` default 7;
- `IDENTITY_OTP_TTL_SECONDS` default 600;
- `IDENTITY_JWT_SIGNING_KEY` or `IDENTITY_JWT_SIGNING_KEYS`;
- `IDENTITY_JWT_ISSUER`, `IDENTITY_JWT_AUDIENCE` optional;
- `IDENTITY_MFA_ENCRYPTION_KEY` required in production;
- `IDENTITY_SMS_WEBHOOK_URL`, `IDENTITY_SMS_API_TOKEN` for the SMS bridge;
- `IDENTITY_OTP_CONSOLE_DELIVERY`, `IDENTITY_EXPOSE_DEVELOPMENT_OTP` development-only toggles.

Production settings fail closed without the MFA encryption key and JWT signing configuration.

## Celery tasks

Task package exports ensure worker registration.

Scheduled tasks configured in beat:

- `apps.identity.tasks.otp_tasks.expire_otps_task` every 5 minutes;
- `apps.identity.tasks.session_tasks.expire_sessions_task` every 15 minutes;
- `apps.identity.tasks.security_tasks.clean_expired_reset_grants_task` hourly.

On-demand/background tasks:

- `send_verification_otp_task`;
- `send_password_reset_otp_task`;
- `send_identity_security_notification_task`;
- `clean_old_security_events_task` (available but not currently scheduled).

## Management commands

```bash
python manage.py verify_identity
python manage.py purge_expired_otps
python manage.py expire_sessions
```

`verify_identity` confirms required tables exist and prints object counts without exposing secrets.

## Operational checks

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --file /tmp/waza-schema.yml
pytest
ruff check apps config
```

## Monitoring expectations

Monitor at minimum:

- OTP delivery task retries/failures;
- security notification failures;
- refresh-reuse events (`suspicious_login`);
- account lockout frequency;
- authentication 401/403/429 rates;
- expired session/OTP cleanup counts;
- Redis availability and latency;
- PostgreSQL lock contention around OTP/refresh rows.

## Incident response

### Suspected refresh-token replay

1. Confirm `suspicious_login` events with reason `refresh_reuse_detected`.
2. The affected family is automatically revoked.
3. Consider revoking all user sessions if account compromise is possible.
4. Rotate client credentials and review device/session history.

### OTP provider outage

1. Inspect Celery retries and provider bridge logs.
2. Challenges repeatedly failing delivery are marked `failed` after bounded retries.
3. Users can request a controlled resend after provider recovery.
4. Do not manually disclose OTPs; generate a new challenge through the normal flow.

### MFA key rotation

TOTP ciphertext is encrypted with the active `IDENTITY_MFA_ENCRYPTION_KEY`. The current implementation does not include multi-key decrypt rotation for existing ciphertext. Plan a controlled key migration before rotating that key in production.

### JWT key rotation

Configure `IDENTITY_JWT_SIGNING_KEYS` as comma-separated `kid:secret` values. Put the new signing key first while retaining the old key until existing access/MFA challenge tokens expire. Refresh credentials are opaque database records and do not depend on JWT keys.

## Data retention

No production retention schedule is enforced beyond cleanup of expired OTPs, sessions and old reset grants. IP-address and security-event retention require product/legal approval. `clean_old_security_events_task` exists but is intentionally unscheduled until that policy is approved.
