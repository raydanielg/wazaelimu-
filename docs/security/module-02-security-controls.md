# Module 02 — Security Controls

## Password controls

- Argon2 is the first configured password hasher in base/production settings.
- Django password validators enforce minimum length 10, user-attribute similarity, common-password rejection and numeric-only rejection.
- Passwords are never logged, returned in API responses or sent through email/SMS.
- Password change requires the current password, increments `token_version` and revokes other sessions.
- Password reset uses a purpose-bound OTP followed by a short-lived single-use HMAC-hashed reset grant.
- Password reset completion revokes sessions and increments `token_version`.

No password-history policy is currently enforced. No approved product policy existed in Module 01/02; adding an arbitrary retention rule would have been unjustified. This is a documented residual decision rather than a hidden defect.

## Authentication controls

- Email and phone identifiers are normalized before lookup.
- Unknown accounts and wrong passwords receive the same public error.
- Unverified accounts cannot receive full credentials.
- Suspended, deactivated, closed and inactive accounts cannot authenticate.
- Failed-login counters lock accounts temporarily after the configured threshold. Repeat failures after a lock expires progressively double the next lock duration, capped at eight times the base lock window rather than creating a permanent unauthenticated lockout.
- Successful logins are risk-checked for previously unseen IP addresses after prior successful login history and for recent failed-login signals. Matches create high-severity `suspicious_login` security events without disclosing internals to the client.
- Redis-backed rate limits cover registration, login, OTP verification/resend, password reset, refresh, MFA and contact-change endpoints.
- Rate-limit keys combine the operation with identifier/user/IP as appropriate and use atomic Redis increments.

## API authentication controls

DRF uses only `JWTSessionAuthentication`. Basic authentication and Django session authentication were removed from the API authentication chain because they would bypass Module 02's server-side session authority.

Every bearer token is checked against the active session table. A valid JWT signature is insufficient after revocation.

## Account enumeration controls

Authentication failures use generic messages for unknown and existing accounts. Password-reset request responses are generic and do not include a development OTP for unknown identifiers.

Registration duplicate handling currently returns HTTP 409 for a duplicate normalized identifier. This is explicit and tested, but it can confirm identifier ownership. The residual enumeration tradeoff is documented in the final report and should be reviewed before public launch.

## OTP controls

See `module-02-otp-and-mfa.md`. Key points are HMAC storage, purpose/destination binding, expiry, resend and attempt limits, row locking and single use.

## Token controls

See `module-02-token-lifecycle.md`. Key points are short-lived access credentials, opaque rotating refresh credentials, token-family replay detection, session binding and database-backed revocation.

## MFA controls

- encrypted TOTP secrets;
- hashed single-use recovery codes;
- single-use login challenges;
- recent-authentication requirement for sensitive MFA management;
- step-up verification for disable/regeneration;
- privileged mandatory MFA enforcement prepared through `mfa_required` but role integration deferred to Module 03.

## Contact-change controls

- authenticated recent session;
- uniqueness validation;
- OTP sent to the new contact;
- challenge bound to the authenticated user;
- transactional application;
- security event and notification hook.

## Security event controls

Security events record safe metadata only. Module 01's sanitizer redacts keys containing password/secret/token/private_key/credential markers. Events never intentionally store raw OTPs, passwords, refresh tokens, MFA secrets or recovery codes. Ordinary users can read only their own event history. Admin models are read-only.

## Production secret requirements

Production settings fail closed if the following are missing:

- `DJANGO_SECRET_KEY`;
- `IDENTITY_MFA_ENCRYPTION_KEY`;
- `IDENTITY_JWT_SIGNING_KEY` or `IDENTITY_JWT_SIGNING_KEYS`.

`IDENTITY_MFA_ENCRYPTION_KEY` must be a valid Fernet key. Generate one with:

```bash
python - <<'PY'
from cryptography.fernet import Fernet
print(Fernet.generate_key().decode())
PY
```

## CORS/CSRF/cookies

The API uses bearer-token authentication. Cookie-based refresh transport is a client integration choice and must use Secure, HttpOnly, SameSite cookies plus CSRF defenses when implemented by the Next.js client. The current API accepts refresh credentials in the request body and does not itself issue cookies.

## Abuse protection limitations

Rate limiting is meaningful but not a complete anti-bot or fraud system. IP addresses can be rotated by determined attackers. Device intelligence, provider reputation, CAPTCHA/proof-of-work and fraud scoring are future platform-security concerns.
