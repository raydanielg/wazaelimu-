# Checklist Guide

Baseline checklist `baseline_resource_review` version 1 contains required items:

1. `educational_relevance`
2. `quality_completeness`
3. `media_safety`
4. `rights_licensing` (evidence required)
5. `policy_compliance`
6. `price_preview_description`
7. `privacy_personal_data` (evidence required)
8. `decision_evidence`

Response values are `pass`, `fail` and `na`. Required items cannot be marked N/A under the baseline. Failed responses require reviewer explanation. Evidence-required responses must have at least one linked `ModerationEvidence` record before a final decision.

The checklist and policy versions are copied onto the case at intake. Decision records include a checklist snapshot. New versions must be created rather than mutating active historical versions.

Administrative draft checklist creation, item addition and activation are permission-controlled. Active checklists are immutable; activation of a new version supersedes the prior active checklist with the same code.
