# Data Dictionary

- `ResourceTypeDefinition`: controlled format/type registry (`code`, status, preview/series capabilities).
- `Resource`: stable resource identity, owner reference, metadata, pricing declaration, lifecycle and visibility state.
- `ResourceVersion`: per-resource monotonically numbered immutable snapshot with metadata, taxonomy, pricing, rights and media-reference snapshots.
- `ResourceGradeTarget`: resource-to-Module-08 grade mapping; unique per resource/grade/curriculum.
- `ResourceTagAssignment`: resource-to-Module-08 tag mapping; no duplicate tag model.
- `ResourceContributor`: attribution-only contributor snapshot; grants no ownership or editing rights.
- `ResourceMediaReference`: version-to-media-asset UUID and role mapping; no file data or storage credential.
- `ResourceRightsDeclaration`: owner declaration per draft/version; not a legal determination.
- `ResourceSubmission`: resource-side submission projection keyed by unique `submission_reference`.
- `ResourceSeries` / `ResourceSeriesItem`: optional series structure for series-capable resource types.
- `ResourceSlugHistory`: old public slugs for safe link resolution.
- `ResourceEvent`: durable resource domain event record.
- `ResourceAuditEvent`: sensitive action audit record.

Prices use `Decimal(12,2)`, never binary floating point. Currency is explicit and defaults to configured launch currency validation (`TZS` unless `RESOURCE_SUPPORTED_CURRENCIES` changes).
