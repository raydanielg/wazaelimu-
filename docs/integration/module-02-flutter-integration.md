# Module 02 — Flutter Integration Contract

This document describes the implemented backend contract. It does not claim that the current Flutter application has already implemented every flow.

## Secure credential storage

- Keep access tokens in memory where practical.
- Store refresh credentials only in platform secure storage:
  - Android Keystore-backed storage;
  - iOS Keychain-backed storage.
- Never store access or refresh credentials in plain `SharedPreferences`/UserDefaults.
- Do not log tokens, OTPs, passwords or recovery codes.

## Registration and verification

1. `POST /api/v1/identity/register/`.
2. Ask for the OTP sent to the preferred channel.
3. Verify with `/verify-email/`, `/verify-phone/` or `/verify-contact/`.
4. If both contact methods were supplied and server policy requires all contacts, guide the user through verification of the second method.
5. Continue to login.

The client must not assume an account is active until the server confirms the activation state.

## Login

1. `POST /login/` with identifier, password and descriptive device metadata.
2. Device metadata is not trusted proof; do not use it as an authorization mechanism.
3. If `mfa_required` is true, collect TOTP/recovery code and call `/mfa/complete-login/`.
4. Store returned credentials securely.

## Access token use

Attach:

```text
Authorization: Bearer <access token>
```

Do not send the refresh credential on ordinary resource requests.

## Refresh handling

Implement a single-flight refresh interceptor:

1. When the access token expires or the server returns token/session invalidation, use the stored refresh credential once.
2. Atomically replace both stored credentials because refresh tokens rotate.
3. If refresh fails, wipe local credentials and require sign-in.
4. Never replay a previous refresh credential after a successful rotation; server-side replay detection revokes the token family.

Concurrent requests should wait for the single refresh operation rather than each refreshing independently.

## Logout and session expiry

Call `/logout/` for normal sign-out and clear secure storage. Handle `SESSION_INVALID`/`INVALID_TOKEN` as a server-forced sign-out even if local expiry time has not elapsed.

## Password recovery

Implement the three-step backend contract:

1. `/password/reset/request/`
2. `/password/reset/verify/`
3. `/password/reset/confirm/`

Do not treat the reset OTP as a login OTP. The reset grant is single-use and expires quickly.

## MFA

- Enrollment uses `/mfa/setup/` then `/mfa/confirm/`.
- Render the provisioning URI as a QR code or allow copy into an authenticator.
- Recovery codes are displayed once. Store only user-confirmed offline copies; do not upload them to analytics/logs.
- MFA login supports `method: "totp"` or `method: "recovery_code"`.

## Offline and retry guidance

- Do not retry OTP requests aggressively; resend is cooldown-limited.
- Use idempotent UI state transitions because network retries can occur after the server has consumed a code/grant.
- A reused OTP, grant or recovery code must be treated as consumed rather than as a transient network failure.
- Preserve `meta.correlation_id` in support diagnostics.
