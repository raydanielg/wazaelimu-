# Module 02 — OTP and MFA Controls

## OTP design

OTP codes are six-digit cryptographically random numeric codes by default. The plaintext code exists only in memory and the delivery channel. Persistent state contains an HMAC-SHA256 digest using the server secret.

Implemented controls:

- purpose binding (`email_verification`, `phone_verification`, `password_reset`, `email_change`, `phone_change`, `login_verification`);
- normalized destination binding;
- configurable expiry, default 600 seconds;
- maximum five verification attempts per challenge;
- resend cooldown default 60 seconds;
- maximum five resends;
- single-use consumption;
- replacement of older pending challenges for the same destination/purpose;
- row locking during verification;
- committed attempt counters even when verification fails;
- expiry cleanup through Celery and `purge_expired_otps`.

A password-reset OTP cannot verify an email-change or registration purpose because the active challenge lookup includes the purpose.

## OTP delivery

Development/testing can use a console adapter. Production uses:

- Django email backend for email;
- an HTTPS webhook bridge for SMS.

The SMS bridge is intentionally provider-independent. The deployment supplies `IDENTITY_SMS_WEBHOOK_URL` and optionally `IDENTITY_SMS_API_TOKEN`; provider credentials remain outside the repository.

Production OTP delivery is performed by Celery tasks. The plaintext OTP is Fernet-encrypted before being placed in the task payload. Tasks use bounded retries, avoid delivery for non-pending challenges and mark the challenge failed after repeated failure.

`ENVIRONMENT=production` hard-disables console OTP delivery and development OTP exposure even if development toggles are accidentally set.

## MFA enrollment

1. The user must be authenticated with a session created within the last 30 minutes.
2. `POST /mfa/setup/` generates a pending TOTP secret.
3. The API returns the standard `otpauth://` provisioning URI once for enrollment.
4. The user submits a current TOTP to `/mfa/confirm/`.
5. The device is activated and `mfa_enabled` is set.
6. Ten recovery codes are generated and shown once.
7. Only HMAC digests of recovery codes are stored.

TOTP secrets are Fernet-encrypted using `IDENTITY_MFA_ENCRYPTION_KEY`. Production requires this key. Secrets are not exposed in admin and are never returned after setup.

## MFA login

1. Password authentication succeeds.
2. If `mfa_enabled` or `mfa_required` is true, the API returns a short-lived `mfa_challenge` instead of full credentials.
3. `/mfa/complete-login/` verifies TOTP or a recovery code.
4. The challenge is consumed once in Redis.
5. A session marked MFA-verified is created and full credentials are issued.

Recovery codes are single-use. Repeated failures are throttled at the API layer.

## MFA disable and recovery regeneration

Both operations require a recent session and valid step-up verification. If `mfa_required` is true, self-service disable is rejected. Full privileged-role enforcement is deferred to Module 03.

## Current notification boundary

Security notifications for password changes, reset completion, MFA changes, contact changes, suspicious activity and lockout are dispatched through a Celery integration point. This is not a replacement for Module 07; it is the minimum safe notification hook.
