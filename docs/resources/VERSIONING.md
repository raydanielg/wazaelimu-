# Versioning

Every resource starts with draft version 1. Version numbers are unique per resource and allocated while locking the parent resource row.

Draft versions may be refreshed. Submitted versions are locked and ordinary edits are rejected. Published versions are never overwritten. A new edit cycle creates a new draft revision while the approved/published snapshot remains reconstructable.

Snapshots include title, description, metadata, taxonomy IDs/labels, pricing, rights declaration fields and media references. Current limitation: grade-target snapshots are represented through taxonomy validation inputs but not yet expanded as a per-grade label list.
