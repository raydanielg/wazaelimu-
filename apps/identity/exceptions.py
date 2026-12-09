from apps.common.exceptions import (
    DomainConflictError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class IdentityValidationError(DomainValidationError):
    code = "IDENTITY_VALIDATION_ERROR"


class InvalidCredentialsError(DomainValidationError):
    code = "INVALID_CREDENTIALS"
    status_code = 401

    def __init__(
        self,
        message="Unable to authenticate with the supplied credentials.",
        *,
        code=None,
        status_code=None,
        details=None,
    ):
        super().__init__(message, code=code, status_code=status_code, details=details)


class AccountStateError(DomainPermissionError):
    code = "ACCOUNT_NOT_ELIGIBLE"


class OTPError(DomainValidationError):
    code = "OTP_VERIFICATION_FAILED"


class TokenError(DomainValidationError):
    code = "INVALID_TOKEN"
    status_code = 401


class SessionError(DomainPermissionError):
    code = "SESSION_INVALID"
    status_code = 401


class MFAError(DomainValidationError):
    code = "MFA_VERIFICATION_FAILED"


class IdentityNotFoundError(DomainNotFoundError):
    code = "IDENTITY_NOT_FOUND"


class IdentityConflictError(DomainConflictError):
    code = "IDENTITY_CONFLICT"
