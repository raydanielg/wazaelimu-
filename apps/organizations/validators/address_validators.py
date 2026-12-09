from decimal import Decimal

from django.core.exceptions import ValidationError


def validate_country_code(value):
    value = (value or "").upper()
    if len(value) != 2 or not value.isalpha():
        raise ValidationError("Use an ISO alpha-2 country code.")
    return value


def validate_coordinate_range(latitude, longitude):
    if latitude is not None and not Decimal("-90") <= Decimal(str(latitude)) <= Decimal("90"):
        raise ValidationError({"latitude": "Latitude must be between -90 and 90."})
    if longitude is not None and not Decimal("-180") <= Decimal(str(longitude)) <= Decimal("180"):
        raise ValidationError({"longitude": "Longitude must be between -180 and 180."})
