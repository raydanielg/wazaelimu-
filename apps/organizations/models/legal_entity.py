from django.conf import settings
from django.db import models

from apps.core.models.base import UUIDTimeStampedModel
from apps.identity.services.utils import decrypt_value, encrypt_value, secret_digest
from apps.organizations.constants import (
    LEGAL_ENTITY_OPERATIONAL_STATUSES,
    LEGAL_FORMS,
    VERIFICATION_STATUSES,
)
from apps.organizations.models.address import Address
from apps.organizations.models.base import ActorTrackingModel, business_code
from apps.organizations.validators.legal_entity_validators import validate_legal_form

USER = settings.AUTH_USER_MODEL


def legal_entity_code():
    return business_code("LE")


class LegalEntity(UUIDTimeStampedModel, ActorTrackingModel):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.PROTECT, related_name="legal_entities"
    )
    legal_entity_code = models.CharField(max_length=32, unique=True, default=legal_entity_code)
    legal_name = models.CharField(max_length=240, db_index=True)
    legal_form = models.CharField(
        max_length=80, choices=LEGAL_FORMS, validators=(validate_legal_form,)
    )
    registration_country_code = models.CharField(max_length=2, db_index=True)
    registration_number = models.TextField(
        blank=True, help_text="Encrypted registration reference ciphertext."
    )
    registration_number_digest = models.CharField(max_length=64, blank=True, db_index=True)
    tax_reference = models.TextField(blank=True, help_text="Encrypted tax reference ciphertext.")
    tax_reference_digest = models.CharField(max_length=64, blank=True, db_index=True)
    registered_address = models.OneToOneField(
        Address, null=True, blank=True, on_delete=models.PROTECT, related_name="legal_entity"
    )
    incorporation_date = models.DateField(null=True, blank=True)
    registration_authority_reference = models.CharField(max_length=180, blank=True)
    verification_status = models.CharField(
        max_length=30, choices=VERIFICATION_STATUSES, default="not_started", db_index=True
    )
    operational_status = models.CharField(
        max_length=30, choices=LEGAL_ENTITY_OPERATIONAL_STATUSES, default="draft", db_index=True
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        USER,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="verified_legal_entities",
    )

    class Meta:
        ordering = ("legal_name",)
        constraints = (
            models.UniqueConstraint(
                fields=("registration_country_code", "registration_number_digest"),
                condition=~models.Q(registration_number_digest=""),
                name="legal_entity_registration_unique_per_country",
            ),
            models.UniqueConstraint(
                fields=("registration_country_code", "tax_reference_digest"),
                condition=~models.Q(tax_reference_digest=""),
                name="legal_entity_tax_unique_per_country",
            ),
        )
        indexes = (
            models.Index(fields=("organization", "operational_status")),
            models.Index(fields=("verification_status", "operational_status")),
        )

    @property
    def tenant_scope_type(self):
        return "legal_entity"

    @property
    def tenant_scope_id(self):
        return self.id

    def set_registration_number(self, plaintext):
        plaintext = (plaintext or "").strip()
        self.registration_number = encrypt_value(plaintext) if plaintext else ""
        self.registration_number_digest = secret_digest(plaintext.upper()) if plaintext else ""

    def get_registration_number(self):
        return decrypt_value(self.registration_number) if self.registration_number else ""

    def set_tax_reference(self, plaintext):
        plaintext = (plaintext or "").strip()
        self.tax_reference = encrypt_value(plaintext) if plaintext else ""
        self.tax_reference_digest = secret_digest(plaintext.upper()) if plaintext else ""

    def get_tax_reference(self):
        return decrypt_value(self.tax_reference) if self.tax_reference else ""

    def __str__(self):
        return self.legal_name
