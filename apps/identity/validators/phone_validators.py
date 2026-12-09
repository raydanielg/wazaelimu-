import phonenumbers
from django.core.exceptions import ValidationError


def validate_phone_identifier(value):
    try:
        parsed = phonenumbers.parse(str(value), "TZ")
    except phonenumbers.NumberParseException as exc:
        raise ValidationError("Enter a valid phone number.") from exc
    if not phonenumbers.is_valid_number(parsed):
        raise ValidationError("Enter a valid phone number.")
    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
