# Module 02 — Authentication API Reference

Base path: `/api/v1/identity/`

All API responses use the standard Waza Elimu envelope. Error responses include a stable machine-readable `error.code` and request correlation ID.

Interactive documentation:

- OpenAPI schema: `/api/schema/`
- Swagger UI: `/api/docs/`
- ReDoc: `/api/redoc/`

The generated schema currently exposes 32 identity paths and a single `BearerAuth` authentication scheme.

## Registration and contact verification

### `POST /register/`

Creates a pending account and sends a verification challenge.

Request example:

```json
{
  "email": "student@example.com",
  "phone_number": "+255712345678",
  "password": "StrongPassword@2026",
  "password_confirm": "StrongPassword@2026",
  "first_name": "Example",
  "last_name": "Student",
  "preferred_channel": "email"
}
```

At least one identifier is required. Public privilege fields are ignored by the input serializer/service boundary.

### `POST /verify-contact/`

Verifies destination, type, purpose and code. The implemented field names are `destination`, `destination_type`, `purpose` and `code`; `challenge_id` is accepted but ownership is still derived from the bound destination/purpose. `/verify-email/` and `/verify-phone/` inject the corresponding type/purpose and therefore require `destination` and `code`.

### `POST /resend-otp/`

Creates a replacement challenge subject to cooldown/resend policy. Responses are intentionally generic where the account cannot be confirmed.

### `POST /verify-email/` and `POST /verify-phone/`

Convenience wrappers around contact verification.

Default registration activation policy: one verified contact is sufficient. If the Module 01 policy `identity.registration.require_all_contacts` is true, every submitted contact must be verified before activation.

## Authentication

### `POST /login/`

Request:

```json
{
  "identifier": "student@example.com",
  "password": "StrongPassword@2026",
  "device": {"name": "Android Phone", "platform": "android", "app_version": "1.0.0"}
}
```

Returns full credentials or `mfa_required` plus a five-minute `challenge_token`. Device metadata is descriptive only and is not proof of identity.

Successful non-MFA authentication and successful MFA completion return tokens in this shape:

```json
{
  "mfa_required": false,
  "tokens": {
    "access": "short-lived-jwt",
    "refresh": "opaque-refresh-credential",
    "access_expires_in": 600,
    "refresh_expires_in": 604800,
    "token_type": "Bearer",
    "session_id": "uuid"
  }
}
```

### `POST /mfa/complete-login/`

Completes a challenge with TOTP or recovery code. Challenges are single-use.

### `POST /token/refresh/`

Rotates a refresh credential supplied in the `refresh` field. The replacement pair is returned as `data.tokens` with the same token shape as login. Reuse revokes the token family.

### `POST /logout/`

Revokes the current session. Returns HTTP 204.

### `POST /logout-all/`

Revokes all sessions and increments the user's token version.

## Password security

### `POST /password/change/`

Authenticated. Requires current password, new password and confirmation.

### `POST /password/reset/request/`

Accepts an email or phone identifier. Always returns a generic accepted response. A reset OTP is generated only for eligible existing accounts.

### `POST /password/reset/verify/`

Verifies the password-reset OTP and returns a 10-minute single-use reset grant.

### `POST /password/reset/confirm/`

Consumes the grant, changes the password and revokes sessions.

## Session management

- `GET /sessions/`
- `GET /sessions/current/`
- `DELETE /sessions/{session_id}/`
- `POST /sessions/revoke-others/`
- `POST /sessions/revoke-all/`

Users can list/revoke only their own sessions. Attempts to reference another user's session return 404 rather than object details.

## MFA

- `GET /mfa/status/`
- `POST /mfa/setup/`
- `POST /mfa/confirm/`
- `POST /mfa/verify/`
- `POST /mfa/disable/`
- `POST /mfa/recovery-codes/regenerate/`

Setup, confirm, disable and regeneration require a recent session. Disable/regeneration additionally require valid TOTP or recovery-code step-up verification.

## Identity summary and account security

- `GET /me/`
- `GET /me/security/`
- `GET /me/security-events/`
- `POST /me/email/change/`
- `POST /me/phone/change/`
- `POST /me/deactivate/`
- `POST /me/reactivate/`

Contact change is two-phase through the same endpoint: omit `code` to send a challenge to the new contact; submit the same new value plus `code` to apply it.

Self-service reactivation is credential- and OTP-based because deactivation revokes sessions. Submit identifier/password to receive a `login_verification` OTP, then resubmit with the code. No credentials are issued by the reactivation endpoint; the user signs in normally afterwards.

## Status codes

- 200 success;
- 201 account/challenge created;
- 204 logout;
- 400 validation/domain error;
- 401 invalid/expired/reused authentication;
- 403 authenticated but not eligible, including recent-authentication failure;
- 404 owner-scoped object not found;
- 409 duplicate identity/state conflict;
- 429 rate limited;
- 500 unexpected internal error.

## Initial rate limits

These are implementation defaults and should be reviewed before production:

- registration: 8/hour per identifier+IP;
- login: 10/10 minutes per identifier+IP;
- OTP verification: 10/10 minutes per destination;
- OTP resend: 5/hour per destination+IP;
- password reset: 5/hour per identifier+IP;
- token refresh: 60/10 minutes per IP;
- MFA login/verification: 8/10 minutes per challenge or user;
- MFA disable: 5/10 minutes per user;
- contact change: 5/hour per user.
