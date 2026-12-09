# Module 02 — Identity Data Model

## Migration history

- `identity.0001_initial`: pre-existing custom user foundation from Module 01.
- `identity.0002_authsession_mfadevice_otpchallenge_and_more`: additive identity security schema.
- `identity.0003_alter_securityevent_event_type`: adds the `account_unlocked` security event choice.

No user table was dropped or recreated. `python manage.py makemigrations --check --dry-run` reports `No changes detected` after migration generation.

## `identity_user`

The existing `User` model was preserved and extended.

Important fields:

- `id` UUID primary key;
- `email` nullable unique identifier;
- `phone_number` nullable unique E.164 identifier;
- Django-managed `password` hash;
- `first_name`, `last_name`, `display_name`;
- `is_active`, `is_staff`, `is_superuser` Django flags;
- `is_verified`;
- `email_verified_at`, `phone_verified_at`;
- `account_status`;
- `preferred_auth_method`;
- `mfa_enabled`, `mfa_required`;
- `last_login`, `last_login_at`;
- `password_changed_at`;
- `failed_login_count`, `locked_until`;
- `token_version`;
- `created_at`, `updated_at`.

Constraints/indexes:

- unique nullable `email`;
- unique nullable `phone_number`;
- `identity_user_email_ci_unique` PostgreSQL `Lower(email)` uniqueness;
- `identity_user_identifier_required` check requiring email or phone;
- indexes on email, phone and account status.

Account statuses are `pending_verification`, `active`, `temporarily_locked`, `suspended`, `deactivated` and `closed`.

## `identity_otpchallenge`

Purpose-bound verification challenge.

Fields include:

- nullable user reference;
- destination type (`email` or `phone`);
- keyed destination hash plus Fernet-encrypted destination ciphertext;
- purpose;
- HMAC-SHA256 code hash;
- expiry, attempts/max attempts, resend count, last-sent/verified/consumed timestamps;
- status (`pending`, `verified`, `consumed`, `expired`, `cancelled`, `failed`).

Plain OTP codes are never stored. Codes are purpose- and destination-bound through the lookup hash and verification workflow.

## `identity_authsession`

Server-authoritative per-device session.

Fields include UUID session identifier, device metadata, IP, minimized user agent, activity/expiry/revocation timestamps, status, authentication method and MFA verification timestamp.

An access token is rejected if its session is missing, expired, revoked or bound to another user.

## `identity_refreshtokenrecord`

Refresh-token rotation state.

Stores user/session references, `family_id`, unique HMAC token hash, expiry, replacement pointer, rotation timestamp, revocation timestamp and reason. Raw refresh tokens are never stored.

## `identity_passwordresetgrant`

Single-use password-reset grant containing a unique keyed grant hash, expiry and use timestamp. Raw grants are not stored.

## `identity_mfadevice`

TOTP device state.

Stores user, device name, method, Fernet-encrypted secret ciphertext, enabled state, confirmation timestamp and last-used timestamp. Plaintext secrets are not stored.

## `identity_recoverycode`

Single-use recovery credential containing user/device references, unique HMAC code hash and use timestamp. Plain recovery codes are only returned once during generation/regeneration.

## `identity_securityevent`

Append-only security event history.

Stores nullable user/session references, event type/status/severity/source, IP address subject to deployment retention policy, correlation ID, sanitized metadata and occurrence timestamp. Sensitive metadata is redacted by the Module 01 sanitizer. Ordinary identity APIs expose only the owner's history; Django admin access is read-only.

## `identity_trusteddevice`

Optional remembered-device metadata with expiry and revocation. It is not currently used as proof of authentication or as an MFA substitute.

## Concurrency design

- OTP consumption, refresh rotation, reset-grant use and recovery-code use use transaction-scoped row locks.
- Failed OTP attempts are committed before the domain error is raised; otherwise the transaction rollback would erase brute-force evidence.
- Refresh replay detection revokes family members in the same committed transaction path before returning the replay failure.
- Database uniqueness remains the final protection against duplicate accounts and token/code hash collisions.
