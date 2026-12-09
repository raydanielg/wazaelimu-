# Moderation API

Namespace: `/api/v1/`.

## Reviewer operations

- `GET moderation/queue/` — active queue; requires `moderation.queue.read`.
- `GET moderation/queue/my-cases/` — assignments for current reviewer.
- `GET moderation/cases/{id}/` — assigned case or scoped authorization.
- `POST moderation/cases/{id}/assign/` — manual assignment; requires `moderation.assign` and privileged security context.
- `POST moderation/cases/{id}/accept-assignment/`
- `POST moderation/cases/{id}/release-assignment/`
- `POST moderation/cases/{id}/start-review/`
- `GET moderation/cases/{id}/checklist/`
- `GET moderation/cases/{id}/responses/`
- `PUT moderation/cases/{id}/responses/{item_id}/`
- `GET/POST moderation/cases/{id}/evidence/`
- `POST moderation/cases/{id}/approve/`
- `POST moderation/cases/{id}/request-changes/`
- `POST moderation/cases/{id}/reject/`
- `GET moderation/cases/{id}/decisions/`
- `GET moderation/cases/{id}/history/`

## Creator operations

- `GET creator/moderation/`
- `GET creator/moderation/{case_reference}/`
- `GET creator/moderation/{case_reference}/feedback/`
- `GET/POST creator/moderation/{case_reference}/appeals/`

Only creator-visible feedback is returned. Internal evidence and reviewer notes are not exposed.

## Rights and takedown

- `POST rights-complaints/` — authenticated complaint intake.
- `GET admin/rights-complaints/`
- `POST admin/rights-complaints/{id}/{action}/` where action is `open-takedown`, `request-information` or `resolve`.
- `GET admin/takedowns/`
- `POST admin/takedowns/{id}/{action}/` where action is `restrict`, `resolve` or `restore`.

## Administration and internal integration

- `GET admin/moderation/reports/overview/`
- `GET/POST admin/moderation/policies/`
- `POST admin/moderation/policies/{id}/activate/`
- `GET/POST admin/moderation/checklists/`
- `POST admin/moderation/checklists/{id}/items/`
- `POST admin/moderation/checklists/{id}/activate/`
- `POST admin/moderation/appeals/{id}/resolve/`
- `POST moderation/internal/intake/` — requires `X-Service-Token` matching `MODERATION_INTERNAL_SERVICE_TOKEN` or the Module 09 fallback internal token.

All non-internal moderation endpoints inherit authenticated access. Authorization is still enforced by Module 03 permission checks inside services.
