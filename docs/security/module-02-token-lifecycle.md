# Module 02 — Token Lifecycle

## Token types

### Access token

- JWT signed with HS256.
- Default lifetime: 10 minutes (`IDENTITY_ACCESS_TOKEN_MINUTES` or `identity.tokens.access_minutes`).
- Contains only necessary claims: subject/user ID, session ID, JWT ID, type, issued/expiry timestamps, original session authentication time, MFA flag and token version.
- Does not contain passwords, OTPs, refresh tokens, secrets, permissions or payment data.

### Refresh credential

- Opaque high-entropy random value, not a JWT.
- Default lifetime: 7 days (`IDENTITY_REFRESH_TOKEN_DAYS` or `identity.tokens.refresh_days`).
- Only an HMAC-SHA256 digest is stored in `identity_refreshtokenrecord`.

### MFA challenge

- Short-lived signed challenge valid for five minutes.
- Type is `mfa_challenge` and cannot authorize ordinary API resources.
- Consumed once through a Redis-backed single-use marker.

## Signing and validation

Token validation restricts algorithms to HS256. `IDENTITY_JWT_SIGNING_KEY` configures one key. `IDENTITY_JWT_SIGNING_KEYS` can contain multiple `kid:secret` entries; the first signs new tokens and all configured keys can verify tokens during rotation. Tokens include a `kid` header.

`IDENTITY_JWT_ISSUER` and `IDENTITY_JWT_AUDIENCE` are optional. When configured they are written and validated.

Production settings require either `IDENTITY_JWT_SIGNING_KEY` or `IDENTITY_JWT_SIGNING_KEYS` to be explicitly configured.

## Issue flow

1. Password and account state are verified.
2. If MFA is not required, `SessionService` creates an active server-side session.
3. `TokenService` creates a refresh record and returns the raw refresh credential once.
4. An access JWT is issued bound to the session identifier and current user token version.

If MFA is enabled/required, only a limited MFA challenge is returned. Full credentials are issued only after successful TOTP or recovery-code verification.

## Access validation flow

Every authenticated API request:

1. verifies JWT signature, type and expiry;
2. loads the user;
3. compares the token version;
4. loads the referenced server-side session;
5. requires the session to be active and unexpired;
6. requires session ownership to match the token subject;
7. updates session activity metadata.

A valid signature alone is therefore not sufficient after logout, revocation, password reset/change token-version increments or session expiry.

## Refresh rotation flow

1. The submitted opaque refresh credential is HMAC-hashed.
2. The matching database row is locked.
3. Missing, expired or session-inactive credentials fail.
4. A credential that is already rotated or revoked is treated as replay.
5. On replay, all unrevoked records in the token family are revoked and a high-severity security event is recorded.
6. On valid use, a new access token and refresh credential are issued in the same family.
7. The old record is atomically marked rotated/revoked and points to its replacement.

Unlimited refresh reuse is not permitted.

## Revocation guarantees

- Individual logout revokes the current session and its unrevoked refresh records.
- Revoke-others preserves only the current session.
- Revoke-all revokes all active sessions and increments the user's token version.
- Password reset revokes all sessions and increments token version.
- Password change increments token version and revokes other sessions.
- Account deactivation/suspension revokes active sessions.

The revocation guarantee is database-backed and immediate for API requests using the Module 02 authentication class.

## Client storage contract

Flutter clients must store refresh credentials only in platform secure storage and should keep access tokens in memory. Next.js clients should use Secure HttpOnly SameSite cookies for refresh credentials where browser cookie transport is adopted; refresh tokens must not be placed in localStorage. See the integration documents for exact guidance.
