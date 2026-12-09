# Module 11 — Content Moderation & Review Workflow

## Purpose

`apps.moderation` is the centralized review and moderation domain for Waza Elimu educational resources. It receives trusted submission references from Module 09, validates canonical taxonomy and Module 10 media readiness, places cases in reviewer queues, records versioned checklist assessments, stores immutable decisions, synchronizes decisions back to Module 09, and provides the foundation for appeals, rights complaints and takedown investigations.

## Scope implemented

- Moderation policy versions and required baseline checklist version 1.
- Moderation cases linked to resource, resource version and submission reference.
- Manual reviewer assignment, acceptance/release and review start.
- Structured checklist responses with evidence requirements.
- Immutable approve / request-changes / reject decisions.
- Creator-facing feedback separated from internal evidence.
- Idempotent Module 09 status synchronization with retryable Celery task.
- Creator case, feedback and appeal APIs.
- Appeal submission and independent appeal resolution control.
- Rights complaint intake and administrative oversight foundation.
- Authorized takedown restriction/restoration through Module 09 publication services.
- Moderation history and module-specific event records.
- Operational overview report and reconciliation/bootstrap/verification commands.

## Explicit non-goals

Module 11 does not own users, RBAC, resources, media files, malware scanning, taxonomy, notification delivery, payments, refunds or entitlements. It does not make legal infringement determinations. It does not publish resources directly; Module 09 remains the lifecycle authority.

## Setup

```bash
python manage.py migrate
python manage.py bootstrap_moderation
python manage.py verify_moderation
```

The bootstrap registers moderation permissions in Module 03, assigns reviewer/creator/admin baseline role permissions, creates baseline policy version 1 and creates the required baseline review checklist. It is intentionally idempotent and does not mutate active policy versions.

## Important dependencies

- Module 02 authenticated users and session/MFA context.
- Module 03 permissions, roles and scoped authorization.
- Module 05 creator ownership records.
- Module 08 active canonical category, education level and subject records.
- Module 09 `Resource`, `ResourceVersion`, `ResourceSubmission` and lifecycle services.
- Module 10 `MediaAsset` security, processing and lifecycle status.

Module 07 remains **NOT READY**. Moderation only records domain events; it does not claim notification delivery.
