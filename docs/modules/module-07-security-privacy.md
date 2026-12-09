# Security and privacy controls

## Secrets and tokens

- Device tokens are encrypted at rest and represented outside the service by SHA-256 fingerprints.
- Device registration/update APIs never return plaintext tokens.
- OTP/password reset payloads are encrypted at rest in delivery attempts and excluded from safe context and audit metadata.
- SMTP/API/provider tokens are read only from settings/environment.
- Internal service tokens and webhook secrets are compared using `hmac.compare_digest`.

## Webhooks

Provider callbacks require `NOTIFICATION_WEBHOOK_SECRETS[provider]` and `X-Notification-Signature: sha256=<hex>` over the exact raw request body. `X-Notification-Timestamp`, when supplied, must be within five minutes. Provider event IDs are unique to prevent replay processing.

## Template safety

Template rendering uses constrained format variables rather than arbitrary template execution. HTML variable values are escaped. HTML templates are validated against an allowlist of tags/attributes and URL schemes before version creation. Template publish requires a sensitive MFA-protected permission.

## Data minimization

Provider payloads contain only title/body required for delivery. Push data contains only the notification reference. Provider response metadata must be redacted before persistence. Logs must not include raw codes, device tokens or provider credentials.

## Residual limitations

There is no provider-certified production push integration in the current tree. Console providers are development/test adapters and must not be represented as production delivery.
