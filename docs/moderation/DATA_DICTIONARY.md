# Data Dictionary

- `ModerationPolicyVersion`: versioned policy metadata linked from every case and decision.
- `ReviewChecklist`: versioned checklist linked to a policy version.
- `ReviewChecklistItem`: stable ordered review criterion with required/evidence metadata.
- `ModerationCase`: one case for a specific resource version/submission reference; stores state, priority, owner references, blocking reason and sync state.
- `ReviewAssignment`: reviewer assignment with assignment lifecycle timestamps and uniqueness for non-released primary assignments.
- `ChecklistResponse`: one response per case/checklist item; unique `(moderation_case, checklist_item)`.
- `ModerationEvidence`: metadata/reference notes supporting checklist responses or decisions. It does not duplicate media files.
- `ModerationDecision`: immutable formal decision with reason, feedback, reviewer, policy version and checklist snapshot.
- `ModerationFeedback`: creator-facing feedback and correction instructions.
- `ModerationHistory`: case timeline entries.
- `ModerationAppeal`: appeal against an eligible decision, preserving the original decision.
- `RightsComplaint`: protected complaint intake record.
- `TakedownCase`: investigation/restriction/restoration tracking, including prior lifecycle state.
- `ModerationEvent`: module-local durable event record; not a replacement for Module 07 notification delivery.

Case references use random opaque UUID-derived values. Resource and version references are stored as UUIDs without duplicating resource content.
