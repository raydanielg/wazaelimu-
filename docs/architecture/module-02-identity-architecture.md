# Module 02 — Identity & Authentication Architecture

## Purpose

Module 02 implements Waza Elimu's central identity and authentication boundary. One identity is shared by the Next.js web application, Flutter Android/iOS applications, creator/administration portals and future institutional experiences.

The module is deliberately limited to identity, authentication, sessions, contact verification, password security, MFA and account security state. It does **not** implement business roles, permission groups, creator/institution onboarding, profile management, privacy deletion workflows or notification orchestration. Those remain owned by later modules.

## Implemented architecture

```text
Next.js / Flutter / portals
        |
        v
DRF identity APIs under /api/v1/identity/
        |
        v
Identity application services
  RegistrationService
  VerificationService
  AuthenticationService
  TokenService
  SessionService
  PasswordService
  MFAService
  AccountService
  SecurityEventService
        |
        +--> PostgreSQL durable identity/session/token/MFA/security state
        +--> Redis rate limits, MFA challenge consumption and cache
        +--> Celery OTP delivery, security notification and cleanup tasks
        +--> provider-independent email/SMS adapters
```

API views are thin. Serializers validate request shape. Services own workflows and sensitive writes. Database constraints and row locks enforce uniqueness and single-use behavior where concurrent reuse would otherwise be possible.

## Module 01 integration

Module 02 reuses rather than rewrites Module 01 infrastructure:

- `RequestContextMiddleware` supplies correlation IDs stored on security events.
- The standard `{success,message/error,data,meta}` envelope is used by all identity APIs.
- `PolicyService` supplies optional identity policies:
  - `identity.registration`: `require_all_contacts`, `allowed_email_domains`, `blocked_email_domains`.
  - `identity.otp`: `ttl_seconds`, `resend_cooldown_seconds`, `max_resends`.
  - `identity.authentication`: `max_failed_logins`, `lock_minutes`.
  - `identity.tokens`: `access_minutes`, `refresh_days`.
  - `identity.sessions`: `session_days`.
- `FeatureFlagService` supports operational kill switches `identity.registration_enabled` and `identity.login_enabled`; missing flags default to enabled.
- Module 01 Redis and Celery configuration are used for throttling and background work.

The temporary Module 01 permission boundary is unchanged. Full RBAC is deferred to Module 03.

## User model decision

Module 01 had already established `identity.User` as the project `AUTH_USER_MODEL`. Module 02 preserved that model and extended it through additive migrations. No second user model was introduced.

The model continues to inherit Django `AbstractUser` for compatibility with Django admin and the existing migration history. This is a deliberate deviation from the greenfield recommendation to use `AbstractBaseUser`; replacing the existing user model would have been destructive and unnecessary. Identity-specific profile data remains outside this model.

## JWT implementation decision

The module uses PyJWT directly rather than SimpleJWT. SimpleJWT provides solid primitive token support, but the required design includes server-side session binding, database-tracked token families, replay detection, per-session revocation and family invalidation semantics that are central to this module. A small explicit token service was therefore implemented using PyJWT with:

- HS256 algorithm restriction;
- short-lived access tokens;
- opaque high-entropy refresh credentials;
- HMAC-hashed refresh token records;
- token family tracking;
- server-side session validation on every authenticated request;
- optional issuer/audience validation;
- key IDs and multiple verification keys for rotation readiness.

This choice is justified by the need for exact lifecycle semantics. It does not mean tokens are stateless authorization proof: access tokens are always checked against the server-side session table.

## TOTP implementation decision

The module uses `pyotp` directly rather than `django-otp`. The required model is narrow: encrypted TOTP enrollment, one active device model, step-up verification and hashed recovery codes. `pyotp` supplies the RFC 6238 implementation while Waza Elimu owns storage, encryption, throttling and workflow state. MFA secrets are Fernet-encrypted before persistence and plaintext secrets are never returned after enrollment.

## Security boundaries

- Public registration never accepts staff/superuser/MFA-required/account-status/token-version privileges.
- Public authentication errors are generic for unknown identifiers and wrong passwords.
- Refresh tokens, OTP codes, reset grants and recovery codes are stored only as keyed digests.
- MFA secrets are encrypted at rest.
- Raw tokens, passwords, OTPs, MFA secrets and recovery codes must not be logged.
- JWT authentication validates the database-backed active session on every request.
- Refresh replay revokes the affected token family.
- Repeat failed logins produce capped progressively longer temporary lockouts.
- New-IP/recent-failure login risk signals are recorded as security events.
- MFA login challenges are single-use through Redis-backed consumption.
- Contact-change OTPs are bound to the authenticated user.
- Sensitive MFA and contact-change operations require a session created within the last 30 minutes in addition to step-up verification where applicable.

## Delivery architecture

OTP delivery is provider-independent:

- development/testing console adapter;
- Django email backend adapter;
- generic HTTPS SMS webhook adapter for a deployment-owned provider bridge.

In production, verification and password-reset OTP delivery is delegated to Celery tasks. The plaintext OTP is not placed in the broker payload; it is Fernet-encrypted for task transport. Celery tasks use bounded retries and mark a challenge failed after repeated provider failure. The console adapter is hard-disabled when `ENVIRONMENT=production`, even if development configuration is accidentally enabled.

Security notifications are dispatched through a separate Celery integration point. This is intentionally minimal and is expected to be replaced or composed with Module 07 — Notifications.

## Data integrity and concurrency

- User email has both a native unique constraint and a PostgreSQL case-insensitive unique constraint.
- Phone numbers are normalized to E.164 and have a unique constraint.
- A database check constraint requires at least one identifier.
- OTP verification uses `select_for_update` and commits failed-attempt state before raising domain errors.
- Refresh rotation uses `select_for_update` and transactionally links replacement records.
- Refresh replay handling commits family revocation before returning the replay error.
- Recovery-code redemption uses row locking and a unique hash.
- Password-reset grants are HMAC-hashed, expiring and single-use.
- Registration uniqueness races are protected by database constraints.

## Important limits

The implementation does not claim legal child-privacy compliance. It avoids collecting dates of birth during registration and provides configurable registration eligibility hooks, but guardian consent, education privacy records and deletion compliance are future module responsibilities.
