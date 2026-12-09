# Module 02 — Dependencies and Module Boundaries

## Upstream dependencies

### Module 01 — Core System & Platform Management

Used directly:

- custom `identity.User` foundation and `AUTH_USER_MODEL`;
- standard API response envelope and exception handler;
- request correlation middleware;
- Redis cache infrastructure;
- Celery infrastructure;
- `PolicyService` for identity policy configuration;
- `FeatureFlagService` for registration/login operational switches;
- audit metadata sanitizer;
- pagination conventions.

No Module 01 models or services were rewritten.

### Infrastructure

- Python 3.12;
- Django 5.2.20;
- Django REST Framework 3.16.1;
- PostgreSQL;
- Redis;
- Celery;
- drf-spectacular;
- PyJWT 2.10.1;
- argon2-cffi 23.1.0;
- cryptography 43.0.3;
- phonenumbers 8.13.55;
- pyotp 2.9.0.

These versions are pinned in `requirements/base.txt`.

## Downstream integration contracts

### Module 03 — Roles, Permissions & Access Control

Module 02 exposes stable user identity, account state, MFA state, session context and security events. It does not assign business roles or permissions. `mfa_required` is storage/self-service enforcement support; deciding which privileged roles require MFA belongs to Module 03.

### Module 04 — Profiles

Profile attributes, avatars, academic data, addresses and biographies are deliberately absent from the identity user model.

### Module 07 — Notifications

Module 02 has provider-independent email/SMS OTP adapters and a minimal security-notification Celery hook. Module 07 should own full templating, localization, provider failover, user notification preferences and delivery analytics.

### Module 44 — Audit Trail

Security events are immutable to ordinary users and carry correlation IDs/safe metadata. Formal cross-module audit aggregation belongs to Module 44.

### Module 47 — Privacy

Account deletion, export, guardian consent and formal retention workflows are not implemented here. Security-event/IP retention needs privacy approval before production retention cleanup is scheduled.

## Boundary exclusions

Module 02 does not implement:

- role assignment or permission groups;
- creator/publisher/institution onboarding;
- complete profile editing;
- school identity visibility;
- legal guardian consent records;
- formal data deletion;
- fraud scoring or bot detection;
- provider-specific SMS vendor lock-in.
