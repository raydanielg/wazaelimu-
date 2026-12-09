from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.core.models.base import UUIDTimeStampedModel
from apps.organizations.constants import EVIDENCE_TYPES, VERIFICATION_STATUSES, VERIFICATION_TYPES
from apps.organizations.models.base import application_reference

USER = settings.AUTH_USER_MODEL


def verification_reference():
    return application_reference("OVC")


class VerificationCaseBase(UUIDTimeStampedModel):
    case_reference = models.CharField(max_length=50, unique=True, default=verification_reference)
    verification_type = models.CharField(
        max_length=80, choices=VERIFICATION_TYPES, default="other_configured"
    )
    status = models.CharField(
        max_length=30, choices=VERIFICATION_STATUSES, default="pending", db_index=True
    )
    verification_method = models.CharField(
        max_length=30,
        default="manual",
        choices=(("manual", "Manual"), ("provider_assisted", "Provider assisted")),
    )
    assigned_reviewer = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    submitted_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decision_reason_code = models.CharField(max_length=80, blank=True)
    internal_notes = models.TextField(max_length=2000, blank=True)
    policy_version = models.CharField(max_length=40, default="unconfigured")
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True
        ordering = ("-created_at",)


class VerificationEvidenceBase(UUIDTimeStampedModel):
    evidence_type = models.CharField(max_length=80, choices=EVIDENCE_TYPES)
    media_asset_reference = models.UUIDField(null=True, blank=True)
    evidence_reference = models.CharField(max_length=180, blank=True)
    issuing_authority_reference = models.CharField(max_length=180, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    verification_status = models.CharField(
        max_length=30, choices=VERIFICATION_STATUSES, default="pending", db_index=True
    )
    rejection_reason_code = models.CharField(max_length=80, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True
        ordering = ("-created_at",)

    def clean(self):
        if not self.media_asset_reference and not self.evidence_reference:
            raise ValidationError(
                "A media asset reference or controlled evidence reference is required."
            )
        if self.evidence_reference and len(self.evidence_reference.strip()) < 3:
            raise ValidationError({"evidence_reference": "Evidence reference is too short."})


class OrganizationVerificationCase(VerificationCaseBase):
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="verification_cases"
    )
    application = models.ForeignKey(
        "organizations.OrganizationApplication",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="verification_cases",
    )

    class Meta(VerificationCaseBase.Meta):
        indexes = (models.Index(fields=("organization", "status", "verification_type")),)


class OrganizationVerificationEvidence(VerificationEvidenceBase):
    verification_case = models.ForeignKey(
        OrganizationVerificationCase, on_delete=models.CASCADE, related_name="evidence"
    )


class LegalEntityVerificationCase(VerificationCaseBase):
    legal_entity = models.ForeignKey(
        "organizations.LegalEntity", on_delete=models.CASCADE, related_name="verification_cases"
    )

    class Meta(VerificationCaseBase.Meta):
        indexes = (models.Index(fields=("legal_entity", "status", "verification_type")),)


class LegalEntityVerificationEvidence(VerificationEvidenceBase):
    verification_case = models.ForeignKey(
        LegalEntityVerificationCase, on_delete=models.CASCADE, related_name="evidence"
    )


class InstitutionVerificationCase(VerificationCaseBase):
    institution = models.ForeignKey(
        "organizations.Institution", on_delete=models.CASCADE, related_name="verification_cases"
    )
    application = models.ForeignKey(
        "organizations.InstitutionApplication",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="verification_cases",
    )

    class Meta(VerificationCaseBase.Meta):
        indexes = (models.Index(fields=("institution", "status", "verification_type")),)


class InstitutionVerificationEvidence(VerificationEvidenceBase):
    verification_case = models.ForeignKey(
        InstitutionVerificationCase, on_delete=models.CASCADE, related_name="evidence"
    )
