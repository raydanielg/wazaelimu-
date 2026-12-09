from apps.common.exceptions import (
    DomainConflictError,
    DomainError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class OrganizationError(DomainError):
    code = "ORGANIZATION_ERROR"


class OrganizationValidationError(DomainValidationError):
    code = "ORGANIZATION_VALIDATION_ERROR"


class OrganizationPermissionDenied(DomainPermissionError):
    code = "ORGANIZATION_PERMISSION_DENIED"


class OrganizationConflictError(DomainConflictError):
    code = "ORGANIZATION_STATE_CONFLICT"


class OrganizationNotFound(DomainNotFoundError):
    code = "ORGANIZATION_NOT_FOUND"


class OrganizationIntegrationUnavailable(DomainError):
    code = "ORGANIZATION_INTEGRATION_UNAVAILABLE"
    status_code = 503
