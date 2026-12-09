from apps.common.exceptions import (
    DomainConflictError,
    DomainNotFoundError,
    DomainPermissionError,
    DomainValidationError,
)


class SettingValidationError(DomainValidationError):
    code = "SETTING_VALIDATION_ERROR"


class SettingVersionConflictError(DomainConflictError):
    code = "SETTING_VERSION_CONFLICT"

    def __init__(
        self, message="This setting has been modified by another administrator.", *, details=None
    ):
        super().__init__(message, details=details)


class SettingNotFoundError(DomainNotFoundError):
    code = "SETTING_NOT_FOUND"


class ProtectedConfigurationError(DomainPermissionError):
    code = "PROTECTED_CONFIGURATION"


class FeatureFlagValidationError(DomainValidationError):
    code = "FEATURE_FLAG_VALIDATION_ERROR"


class ModuleDependencyError(DomainConflictError):
    code = "MODULE_DEPENDENCY_ERROR"


class PolicyValidationError(DomainValidationError):
    code = "POLICY_VALIDATION_ERROR"


class MaintenanceStateError(DomainConflictError):
    code = "MAINTENANCE_STATE_CONFLICT"
