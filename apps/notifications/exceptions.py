from apps.common.exceptions import (
    DomainConflictError,
    DomainError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class NotificationError(DomainError):
    code = "NOTIFICATION_ERROR"


class NotificationValidationError(DomainValidationError):
    code = "NOTIFICATION_VALIDATION_ERROR"


class NotificationPermissionDenied(DomainPermissionError):
    code = "NOTIFICATION_PERMISSION_DENIED"


class NotificationConflictError(DomainConflictError):
    code = "NOTIFICATION_STATE_CONFLICT"


class NotificationNotFound(DomainNotFoundError):
    code = "NOTIFICATION_NOT_FOUND"


class NotificationProviderUnavailable(DomainError):
    code = "NOTIFICATION_PROVIDER_UNAVAILABLE"
    status_code = 503
