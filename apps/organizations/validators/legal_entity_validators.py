from django.core.exceptions import ValidationError

from apps.organizations.constants import LEGAL_FORMS


def validate_legal_form(value):
    if value not in dict(LEGAL_FORMS):
        raise ValidationError("Unsupported legal form.")


def validate_sensitive_reference(value, field_name):
    if value and len(value) > 180:
        raise ValidationError({field_name: "Reference is too long."})
    return value.strip() if value else ""
