from apps.common.exceptions import (
    DomainConflictError,
    DomainError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class CreatorError(DomainError):
    code = "CREATOR_ERROR"


class CreatorValidationError(DomainValidationError):
    code = "CREATOR_VALIDATION_ERROR"


class CreatorPermissionDenied(DomainPermissionError):
    code = "CREATOR_PERMISSION_DENIED"


class CreatorConflictError(DomainConflictError):
    code = "CREATOR_STATE_CONFLICT"


class CreatorIntegrationUnavailable(DomainError):
    code = "CREATOR_INTEGRATION_UNAVAILABLE"
    status_code = 503


class CreatorNotFound(DomainNotFoundError):
    code = "CREATOR_NOT_FOUND"
