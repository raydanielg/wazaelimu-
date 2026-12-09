from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import ADDRESS_TYPES
from apps.organizations.validators.address_validators import (
    validate_coordinate_range,
    validate_country_code,
)


class Address(UUIDTimeStampedModel):
    country_code = models.CharField(max_length=2, db_index=True)
    region = models.CharField(max_length=120, db_index=True)
    district = models.CharField(max_length=120, blank=True)
    city_or_town = models.CharField(max_length=120, blank=True)
    locality = models.CharField(max_length=160, blank=True)
    street_address = models.CharField(max_length=255, blank=True)
    postal_code = models.CharField(max_length=32, blank=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    address_type = models.CharField(
        max_length=30, choices=ADDRESS_TYPES, default="primary", db_index=True
    )

    class Meta:
        indexes = (
            models.Index(fields=("country_code", "region")),
            models.Index(fields=("address_type", "country_code")),
        )

    def clean(self):
        self.country_code = validate_country_code(self.country_code)
        validate_coordinate_range(self.latitude, self.longitude)
        if (self.latitude is None) != (self.longitude is None):
            raise ValidationError("Latitude and longitude must be provided together.")

    def public_summary(self):
        return {
            "country_code": self.country_code,
            "region": self.region,
            "district": self.district,
            "city_or_town": self.city_or_town,
            "locality": self.locality,
        }

    def __str__(self):
        return ", ".join(
            part
            for part in (self.locality, self.city_or_town, self.region, self.country_code)
            if part
        )
