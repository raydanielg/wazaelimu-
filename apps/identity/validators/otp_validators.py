from django.core.exceptions import ValidationError


def validate_otp_code(value):
    normalized = str(value).strip()
    if not normalized.isdigit() or not 4 <= len(normalized) <= 12:
        raise ValidationError("Enter a valid verification code.")
    return normalized
