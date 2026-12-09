from typing import Any

from jsonschema import ValidationError as JSONSchemaValidationError
from jsonschema import validate as jsonschema_validate

from apps.core.exceptions import PolicyValidationError

_POLICY_SCHEMAS = {
    "registration": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "allow_public_registration": {"type": "boolean"},
            "require_verification": {"type": "boolean"},
            "allowed_email_domains": {"type": "array", "items": {"type": "string"}},
        },
    },
    "creator_onboarding": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "enabled": {"type": "boolean"},
            "requires_approval": {"type": "boolean"},
            "minimum_age": {"type": "integer", "minimum": 0},
            "require_active_account": {"type": "boolean"},
            "require_verified_contact": {"type": "boolean"},
            "allowed_creator_types": {"type": "array", "items": {"type": "string"}},
            "required_evidence_types": {"type": "array", "items": {"type": "string"}},
            "verification_required": {"type": "boolean"},
            "allow_multiple_publishers_per_user": {"type": "boolean"},
            "minimum_active_owners": {"type": "integer", "minimum": 1},
            "invitation_expiry_hours": {"type": "integer", "minimum": 1},
        },
    },
    "business_onboarding": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "enabled": {"type": "boolean"},
            "requires_approval": {"type": "boolean"},
            "require_active_account": {"type": "boolean"},
            "require_verified_contact": {"type": "boolean"},
            "allowed_creator_types": {"type": "array", "items": {"type": "string"}},
            "required_evidence_types": {"type": "array", "items": {"type": "string"}},
            "verification_required": {"type": "boolean"},
            "allow_multiple_publishers_per_user": {"type": "boolean"},
            "minimum_active_owners": {"type": "integer", "minimum": 1},
            "invitation_expiry_hours": {"type": "integer", "minimum": 1},
        },
    },
    "maintenance_access": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "allow_staff_bypass": {"type": "boolean"},
            "bypass_permission": {"type": "string"},
        },
    },
}

_GENERIC_POLICY_SCHEMA = {"type": "object"}
_DENIED_KEYS = {
    "eval",
    "exec",
    "compile",
    "__import__",
    "password",
    "secret",
    "token",
    "private_key",
}


def _reject_unsafe_keys(value: Any, path="configuration"):
    if isinstance(value, dict):
        for key, child in value.items():
            if str(key).lower() in _DENIED_KEYS or str(key).startswith("__"):
                raise PolicyValidationError(
                    "Policy configuration contains a prohibited key.",
                    details={"path": f"{path}.{key}"},
                )
            _reject_unsafe_keys(child, f"{path}.{key}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _reject_unsafe_keys(child, f"{path}[{index}]")


def validate_policy_configuration(policy_type: str, configuration: dict) -> dict:
    if not isinstance(configuration, dict):
        raise PolicyValidationError("Policy configuration must be a JSON object.")
    _reject_unsafe_keys(configuration)
    schema = _POLICY_SCHEMAS.get(policy_type, _GENERIC_POLICY_SCHEMA)
    try:
        jsonschema_validate(instance=configuration, schema=schema)
    except JSONSchemaValidationError as exc:
        raise PolicyValidationError(
            "Policy configuration does not satisfy its schema.", details={"reason": exc.message}
        ) from exc
    return configuration
