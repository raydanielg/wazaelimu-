# Module 02 — Next.js Integration Contract

This document describes the implemented backend contract. It does not claim that the current Next.js application has already implemented every flow.

## Transport and credentials

The implemented API accepts bearer access tokens and accepts refresh credentials in the `/token/refresh/` request body.

Recommended browser production architecture:

1. Store the refresh credential only in a `Secure`, `HttpOnly`, `SameSite=Lax` or `Strict` cookie written by a first-party backend-for-frontend/route-handler layer.
2. Do not expose the refresh credential to browser JavaScript.
3. Keep access tokens in memory where practical.
4. Attach access tokens as `Authorization: Bearer <access>` for API calls.
5. If cookie-based refresh calls are later implemented directly against Django, add CSRF protection and same-site enforcement.
6. Never put refresh tokens in `localStorage` or `sessionStorage`.

A pure client-side SPA cannot securely store a long-lived refresh credential in browser JavaScript. Use server-side route handlers or another first-party token broker.

## Error handling contract

Use `error.code`, not message text, for client behavior:

- `INVALID_CREDENTIALS`: show generic sign-in failure.
- `ACCOUNT_VERIFICATION_REQUIRED`: resume verification.
- `INVALID_TOKEN`: force local logout and sign-in.
- `SESSION_INVALID`: force local logout and sign-in.
- `RECENT_AUTH_REQUIRED`: prompt the user to sign in again before the sensitive action.
- `MFA_VERIFICATION_FAILED`: allow another MFA attempt within throttling limits.
- `RATE_LIMITED`: show retry-later behavior.
- `IDENTITY_CONFLICT`: duplicate identifier/state conflict.
- `OTP_VERIFICATION_FAILED`: invalid/expired verification code.

Always preserve/log `meta.correlation_id` for support diagnostics.

## Registration flow

1. `POST /api/v1/identity/register/`.
2. Collect the challenge destination/purpose based on the preferred channel.
3. Submit the code to `/verify-email/`, `/verify-phone/` or `/verify-contact/`.
4. If the account uses both email and phone and policy requires all contacts, repeat verification for the second channel.
5. Direct the user to login.

Do not treat registration success as authenticated access.

## Login flow

1. `POST /login/`.
2. If `mfa_required` is false, store credentials according to the token storage strategy and continue.
3. If `mfa_required` is true, keep only the short-lived challenge in memory and render the MFA step.
4. Submit `/mfa/complete-login/` with TOTP or recovery code.
5. Replace the challenge with full credentials only after success.

## Refresh flow

1. On access expiry or an authentication `INVALID_TOKEN` response, call `/token/refresh/` through the secure token broker.
2. Replace both access and refresh credentials; refresh tokens rotate.
3. If refresh fails, clear client state and require sign-in.
4. Never retry a reused old refresh token. Replay revokes the token family server-side.

## Logout flow

Call `/logout/` with the current access token, then clear client state. Use `/logout-all/` only for explicit “sign out everywhere”.

## Password reset flow

1. `/password/reset/request/` with identifier.
2. Always display the generic accepted message.
3. `/password/reset/verify/` with destination/type/code.
4. `/password/reset/confirm/` with identifier, grant, new password and confirmation.
5. Require sign-in with the new password.

## Sessions UI

Use `/sessions/` and `/sessions/current/` to label the current device. Offer:

- revoke individual session;
- revoke other sessions;
- revoke all sessions.

After revoking the current session, expect subsequent API calls to fail with `SESSION_INVALID` or `INVALID_TOKEN`.

## MFA UI

1. `/mfa/setup/` returns a provisioning URI. Render it as a QR code client-side.
2. `/mfa/confirm/` activates MFA and returns recovery codes once.
3. Require explicit user confirmation that recovery codes were stored.
4. `/mfa/status/` drives settings state.
5. Disable/regenerate require step-up verification and can fail with `RECENT_AUTH_REQUIRED`.

## Server rendering caution

Next.js server components/route handlers must not blindly trust client-supplied user IDs or cookie state. Authorization and authentication validity are established only by backend validation on each request.
