from apps.common.exceptions import (
    DomainConflictError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class AccessControlValidationError(DomainValidationError):
    code = "ACCESS_CONTROL_VALIDATION_ERROR"


class PermissionDeniedError(DomainPermissionError):
    code = "PERMISSION_DENIED"


class AccessControlConflictError(DomainConflictError):
    code = "ACCESS_CONTROL_CONFLICT"


class AccessControlNotFoundError(DomainNotFoundError):
    code = "ACCESS_CONTROL_NOT_FOUND"


class PrivilegedRoleError(DomainPermissionError):
    code = "PRIVILEGED_ROLE_DENIED"


class ApprovalError(DomainValidationError):
    code = "ROLE_APPROVAL_ERROR"
