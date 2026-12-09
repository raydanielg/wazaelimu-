# Resource APIs

Namespace: `/api/v1/`.

## Public

- `GET resources/` and `GET resources/search/`: published-only listing, search, filters, ordering and pagination.
- `GET resources/types/`: active resource types.
- `GET resources/{id}/`: public detail for published resources only.
- `GET resources/slug/{slug}/`: public detail by current or historical slug.

## Creator

- `POST creator/resources/`
- `GET creator/resources/`
- `GET/PATCH creator/resources/{id}/`
- `POST creator/resources/{id}/save-draft/`
- `POST creator/resources/{id}/rights-declarations/`
- `POST creator/resources/{id}/media-references/`
- `POST creator/resources/{id}/contributors/`
- `POST creator/resources/{id}/validate/`
- `POST creator/resources/{id}/submit/` (`Idempotency-Key` supported)
- `POST creator/resources/{id}/create-version/`
- `GET creator/resources/{id}/versions/`
- `GET creator/resources/{id}/submissions/`
- `POST creator/resources/{id}/archive/`

Object-level creator/publisher ownership is checked in addition to Module 03 permissions.

## Administrative

- `GET admin/resources/`
- `POST admin/resources/{id}/publish|suspend|archive/`

## Internal moderation projection

- `POST resources/internal/moderation-status/`

Requires `X-Service-Token` matching `RESOURCE_INTERNAL_SERVICE_TOKEN` (or the existing notification internal token fallback). Payload uses `submission_reference`, `status` and optional `event_id` for replay deduplication.

Errors use the standard response envelope. Django domain validation errors are returned as structured HTTP 400 responses.
