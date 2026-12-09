class DomainError(Exception):
    code = "DOMAIN_ERROR"
    status_code = 400

    def __init__(self, message=None, *, code=None, status_code=None, details=None):
        self.message = message or "A domain operation failed."
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)


class DomainValidationError(DomainError):
    code = "VALIDATION_ERROR"
    status_code = 400


class DomainConflictError(DomainError):
    code = "STATE_CONFLICT"
    status_code = 409


class DomainPermissionError(DomainError):
    code = "PERMISSION_DENIED"
    status_code = 403


class DomainNotFoundError(DomainError):
    code = "NOT_FOUND"
    status_code = 404
