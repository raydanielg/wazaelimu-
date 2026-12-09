from apps.common.exceptions import DomainNotFoundError, DomainPermissionError, DomainValidationError


class ProfileValidationError(DomainValidationError):
    code = "INVALID_PROFILE_DATA"


class ProfileNotFoundError(DomainNotFoundError):
    code = "PROFILE_UNAVAILABLE"


class ProfilePermissionError(DomainPermissionError):
    code = "PERMISSION_DENIED"


class MediaUnavailableError(DomainValidationError):
    code = "MEDIA_MODULE_UNAVAILABLE"
    status_code = 503
