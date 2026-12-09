from django.core.exceptions import ValidationError
from django.core.validators import validate_email


def validate_email_identifier(value):
    validate_email(value)
    if len(value) > 254:
        raise ValidationError("Email address is too long.")
    return value
