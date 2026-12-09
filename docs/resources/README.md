# Module 09 — Resource Catalogue and Content Management

Module 09 owns the canonical educational resource aggregate: resource identity, metadata, taxonomy references, ownership references, immutable versions, rights declarations, submission projections, publication state and public catalogue reads.

It does **not** implement users, authentication, RBAC, creator applications, publisher applications, institutions, taxonomy, media storage/scanning, moderation decisions, commerce, entitlements, readers/players, analytics or notification delivery.

## Dependencies

- Module 01: platform configuration conventions.
- Module 02: `User` identity and authentication.
- Module 03: permission registry and authorization.
- Module 05: `CreatorProfile`, `PublisherProfile` and publisher membership eligibility.
- Module 08: canonical category, level, grade, subject, curriculum and tag validation.
- Future Media Management: media asset validation through a provider-neutral adapter.
- Future Moderation: authoritative review decisions through trusted internal events.

## Current launch constraints

- Supported resource owner types implemented: `creator` and `publisher`.
- Institutional publishing is intentionally unsupported until Module 06 institution-eligibility rules are product-approved.
- Media validation fails closed while Media Management is unavailable.
- Moderation is represented by a service-authenticated projection endpoint; the reviewer queue and decision engine are out of scope.
- PostgreSQL runtime querying is the initial search implementation.

## Useful commands

```bash
python manage.py bootstrap_resource_types
python manage.py verify_resources
python manage.py reconcile_resources
python manage.py rebuild_resource_search --dry-run
pytest apps/resources/tests/test_module09.py -q
```
