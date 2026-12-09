# Resource Architecture

`Resource` is the stable business identity. `ResourceVersion` is a numbered point-in-time snapshot. Draft editing refreshes only unlocked draft snapshots. Submission locks the version. Publication points `current_published_version` at the approved version.

## Main services

- `OwnershipService`: validates creator/publisher ownership using Module 05 records and actor membership.
- `ResourceMetadataValidationService`: central metadata, pricing, language, currency and taxonomy validation.
- `ResourceService`: creation, draft updates, revisions, rights declarations, media references, contributors and series structure.
- `SubmissionService`: readiness validation, idempotent submission and moderation status projections.
- `PublicationService`: controlled publish, suspend and archive transitions.

## Boundaries

The resource module stores references, not owned copies, for users, creators, publishers, taxonomy and media. Media is identified by UUID only. Moderation owns decisions; Module 09 stores a submission projection. Public catalogue reads are derived from `published + public` state and never include drafts.
