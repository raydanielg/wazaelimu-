import re

from django.core.exceptions import ValidationError

from apps.organizations.constants import ORGANIZATION_TYPES

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def validate_organization_type(value):
    if value not in dict(ORGANIZATION_TYPES):
        raise ValidationError("Unsupported organization type.")


def validate_public_slug(value):
    if value and not _SLUG_RE.fullmatch(value):
        raise ValidationError("Use a lowercase URL-safe slug.")


def validate_application_data(value, allowed_keys=None):
    if not isinstance(value, dict):
        raise ValidationError("Application data must be a JSON object.")
    if len(str(value)) > 20000:
        raise ValidationError("Application data is too large.")
    forbidden = {"password", "secret", "token", "private_key", "__class__", "__import__"}
    for key in value:
        lowered = str(key).lower()
        if lowered in forbidden or lowered.startswith("__"):
            raise ValidationError("Application data contains a prohibited key.")
    if allowed_keys is not None:
        unknown = set(value) - set(allowed_keys)
        if unknown:
            raise ValidationError({"application_data": f"Unsupported keys: {sorted(unknown)}"})
    return value
