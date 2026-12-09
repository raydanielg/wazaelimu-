import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.creators.constants import (
    ACTIVE_APPLICATION_STATUSES,
    APPLICATION_STATUSES,
    CREATOR_TYPES,
    EVIDENCE_TYPES,
    LANGUAGES,
    MEMBERSHIP_STATUSES,
    MEMBERSHIP_TYPES,
    OPERATIONAL_STATUSES,
    PUBLIC_STATUSES,
    PUBLISHER_TYPES,
    VERIFICATION_STATUSES,
)
from apps.creators.validators import (
    clean_text,
    validate_application_data,
    validate_https_url,
    validate_slug,
)

USER = settings.AUTH_USER_MODEL


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def creator_code():
    return "CR" + uuid.uuid4().hex[:14].upper()


def publisher_code():
    return "PB" + uuid.uuid4().hex[:14].upper()


def application_reference(prefix):
    return prefix + timezone.now().strftime("%Y%m%d") + uuid.uuid4().hex[:10].upper()


class CreatorProfile(Base):
    user = models.OneToOneField(USER, on_delete=models.CASCADE, related_name="creator_profile")
    creator_code = models.CharField(max_length=32, unique=True, default=creator_code)
    public_slug = models.SlugField(max_length=120, unique=True, null=True, blank=True, validators=(validate_slug,))
    public_creator_name = models.CharField(max_length=160)
    professional_title = models.CharField(max_length=160, blank=True)
    professional_biography = models.TextField(max_length=2000, blank=True)
    expertise_summary = models.TextField(max_length=1000, blank=True)
    public_avatar_asset_reference = models.UUIDField(null=True, blank=True)
    professional_website_url = models.URLField(max_length=500, blank=True, validators=(validate_https_url,))
    public_contact_email_reference = models.UUIDField(null=True, blank=True)
    creator_type = models.CharField(max_length=60, choices=CREATOR_TYPES, default="independent_creator")
    verification_status = models.CharField(max_length=30, choices=VERIFICATION_STATUSES, default="not_started", db_index=True)
    application_status = models.CharField(max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True)
    operational_status = models.CharField(max_length=30, choices=OPERATIONAL_STATUSES, default="onboarding", db_index=True)
    public_profile_status = models.CharField(max_length=20, choices=PUBLIC_STATUSES, default="hidden")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_creator_profiles")
    suspended_at = models.DateTimeField(null=True, blank=True)
    suspended_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="suspended_creator_profiles")
    suspension_reason_code = models.CharField(max_length=80, blank=True)
    payout_profile_reference = models.UUIDField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("user", "operational_status")), models.Index(fields=("public_slug",)),)

    def clean(self):
        self.public_creator_name = clean_text(self.public_creator_name, "public_creator_name", 160, 1)
        self.professional_title = clean_text(self.professional_title, "professional_title", 160)
        self.professional_biography = clean_text(self.professional_biography, "professional_biography", 2000)
        self.expertise_summary = clean_text(self.expertise_summary, "expertise_summary", 1000)

    def __str__(self):
        return self.public_creator_name


class PublisherProfile(Base):
    publisher_code = models.CharField(max_length=32, unique=True, default=publisher_code)
    public_slug = models.SlugField(max_length=120, unique=True, null=True, blank=True, validators=(validate_slug,))
    legal_business_name = models.CharField(max_length=220)
    public_publisher_name = models.CharField(max_length=180)
    publisher_type = models.CharField(max_length=80, choices=PUBLISHER_TYPES, default="educational_publisher")
    description = models.TextField(max_length=2000, blank=True)
    country_code = models.CharField(max_length=2, default="TZ")
    business_registration_reference = models.CharField(max_length=180, blank=True)
    tax_reference = models.CharField(max_length=180, blank=True)
    official_website_url = models.URLField(max_length=500, blank=True, validators=(validate_https_url,))
    public_contact_email = models.EmailField(blank=True)
    public_contact_phone = models.CharField(max_length=40, blank=True)
    logo_asset_reference = models.UUIDField(null=True, blank=True)
    organization_reference = models.UUIDField(null=True, blank=True)
    operational_status = models.CharField(max_length=30, choices=OPERATIONAL_STATUSES, default="onboarding", db_index=True)
    verification_status = models.CharField(max_length=30, choices=VERIFICATION_STATUSES, default="not_started", db_index=True)
    application_status = models.CharField(max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True)
    public_profile_status = models.CharField(max_length=20, choices=PUBLIC_STATUSES, default="hidden")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="approved_publisher_profiles")
    suspended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("operational_status", "verification_status")), models.Index(fields=("public_slug",)),)

    def clean(self):
        self.legal_business_name = clean_text(self.legal_business_name, "legal_business_name", 220, 1)
        self.public_publisher_name = clean_text(self.public_publisher_name, "public_publisher_name", 180, 1)
        self.description = clean_text(self.description, "description", 2000)
        self.country_code = self.country_code.upper()
        if len(self.country_code) != 2 or not self.country_code.isalpha():
            raise ValidationError({"country_code": ["Use an ISO alpha-2 country code."]})

    def __str__(self):
        return self.public_publisher_name


class ApplicationBase(Base):
    application_reference = models.CharField(max_length=50, unique=True)
    application_version = models.PositiveIntegerField(default=1)
    biography = models.TextField(max_length=2000, blank=True)
    expertise_summary = models.TextField(max_length=1000, blank=True)
    website_url = models.URLField(max_length=500, blank=True, validators=(validate_https_url,))
    application_data = models.JSONField(default=dict, blank=True, validators=(validate_application_data,))
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=APPLICATION_STATUSES, default="draft", db_index=True)
    assigned_reviewer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decision_at = models.DateTimeField(null=True, blank=True)
    decision_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decision_reason_code = models.CharField(max_length=80, blank=True)
    decision_notes = models.TextField(max_length=2000, blank=True)
    submitted_snapshot = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True

    def clean(self):
        self.biography = clean_text(self.biography, "biography", 2000)
        self.expertise_summary = clean_text(self.expertise_summary, "expertise_summary", 1000)
        self.decision_notes = clean_text(self.decision_notes, "decision_notes", 2000)


class CreatorApplication(ApplicationBase):
    applicant_user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="creator_applications")
    creator_profile = models.ForeignKey(CreatorProfile, null=True, blank=True, on_delete=models.PROTECT, related_name="applications")
    creator_type = models.CharField(max_length=60, choices=CREATOR_TYPES, default="independent_creator")
    proposed_public_name = models.CharField(max_length=160)
    professional_title = models.CharField(max_length=160, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("applicant_user",), condition=models.Q(status__in=ACTIVE_APPLICATION_STATUSES),
                name="creator_one_active_application",
            ),
        )
        indexes = (models.Index(fields=("status", "submitted_at")), models.Index(fields=("application_reference",)),)

    def save(self, *args, **kwargs):
        if not self.application_reference:
            self.application_reference = application_reference("CRA")
        super().save(*args, **kwargs)


class PublisherApplication(ApplicationBase):
    applicant_user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="publisher_applications")
    publisher_profile = models.ForeignKey(PublisherProfile, null=True, blank=True, on_delete=models.PROTECT, related_name="applications")
    proposed_publisher_name = models.CharField(max_length=180)
    proposed_legal_business_name = models.CharField(max_length=220)
    publisher_type = models.CharField(max_length=80, choices=PUBLISHER_TYPES, default="educational_publisher")
    business_description = models.TextField(max_length=2000, blank=True)
    country_code = models.CharField(max_length=2, default="TZ")

    class Meta:
        indexes = (models.Index(fields=("status", "submitted_at")), models.Index(fields=("application_reference",)),)

    def save(self, *args, **kwargs):
        if not self.application_reference:
            self.application_reference = application_reference("PBA")
        super().save(*args, **kwargs)


class VerificationCaseBase(Base):
    case_reference = models.CharField(max_length=50, unique=True)
    verification_type = models.CharField(max_length=80, choices=EVIDENCE_TYPES, default="identity")
    status = models.CharField(max_length=30, choices=VERIFICATION_STATUSES, default="pending", db_index=True)
    verification_method = models.CharField(max_length=30, default="manual", choices=(("manual", "Manual"), ("provider_assisted", "Provider assisted")))
    assigned_reviewer = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decision_reason_code = models.CharField(max_length=80, blank=True)
    internal_notes = models.TextField(max_length=2000, blank=True)
    policy_version = models.CharField(max_length=40, default="unconfigured")

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self.case_reference:
            self.case_reference = application_reference("VC")
        super().save(*args, **kwargs)


class CreatorVerificationCase(VerificationCaseBase):
    creator_profile = models.ForeignKey(CreatorProfile, on_delete=models.CASCADE, related_name="verification_cases")
    application = models.ForeignKey(CreatorApplication, null=True, blank=True, on_delete=models.PROTECT, related_name="verification_cases")


class PublisherVerificationCase(VerificationCaseBase):
    publisher_profile = models.ForeignKey(PublisherProfile, on_delete=models.CASCADE, related_name="verification_cases")
    application = models.ForeignKey(PublisherApplication, null=True, blank=True, on_delete=models.PROTECT, related_name="verification_cases")


class EvidenceBase(Base):
    evidence_type = models.CharField(max_length=80, choices=EVIDENCE_TYPES)
    media_asset_reference = models.UUIDField(null=True, blank=True)
    evidence_reference = models.CharField(max_length=180, blank=True)
    issuing_authority_reference = models.CharField(max_length=180, blank=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    verification_status = models.CharField(max_length=30, choices=VERIFICATION_STATUSES, default="pending", db_index=True)
    rejection_reason_code = models.CharField(max_length=80, blank=True)
    expiry_date = models.DateField(null=True, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True

    def clean(self):
        if not self.media_asset_reference and not self.evidence_reference:
            raise ValidationError("A media asset reference or controlled evidence reference is required.")


class CreatorVerificationEvidence(EvidenceBase):
    verification_case = models.ForeignKey(CreatorVerificationCase, on_delete=models.CASCADE, related_name="evidence")


class PublisherVerificationEvidence(EvidenceBase):
    verification_case = models.ForeignKey(PublisherVerificationCase, on_delete=models.CASCADE, related_name="evidence")


class AgreementVersionBase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    agreement_code = models.CharField(max_length=80)
    title = models.CharField(max_length=180)
    version = models.CharField(max_length=30)
    language = models.CharField(max_length=10, choices=LANGUAGES, default="en")
    document_asset_reference = models.UUIDField(null=True, blank=True)
    content_hash = models.CharField(max_length=128)
    effective_from = models.DateTimeField()
    effective_until = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, default="draft", choices=(("draft", "Draft"), ("published", "Published"), ("retired", "Retired")), db_index=True)
    is_required = models.BooleanField(default=True)
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    approved_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True
        constraints = (
            models.UniqueConstraint(fields=("agreement_code", "version", "language"), name="%(class)s_unique_version"),
        )

    def clean(self):
        if len(self.content_hash) < 32:
            raise ValidationError({"content_hash": ["A strong content hash is required."]})


class CreatorAgreementVersion(AgreementVersionBase):
    pass


class PublisherAgreementVersion(AgreementVersionBase):
    pass


class AgreementAcceptanceBase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    accepted_by = models.ForeignKey(USER, on_delete=models.PROTECT, related_name="+")
    accepted_at = models.DateTimeField(default=timezone.now)
    accepted_ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent_summary = models.CharField(max_length=250, blank=True)
    acceptance_source = models.CharField(max_length=30, default="api")
    content_hash_snapshot = models.CharField(max_length=128)
    correlation_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        abstract = True


class CreatorAgreementAcceptance(AgreementAcceptanceBase):
    creator_profile = models.ForeignKey(CreatorProfile, on_delete=models.PROTECT, related_name="agreement_acceptances")
    agreement_version = models.ForeignKey(CreatorAgreementVersion, on_delete=models.PROTECT, related_name="acceptances")

    class Meta:
        constraints = (models.UniqueConstraint(fields=("creator_profile", "agreement_version"), name="creator_agreement_unique_acceptance"),)


class PublisherAgreementAcceptance(AgreementAcceptanceBase):
    publisher_profile = models.ForeignKey(PublisherProfile, on_delete=models.PROTECT, related_name="agreement_acceptances")
    agreement_version = models.ForeignKey(PublisherAgreementVersion, on_delete=models.PROTECT, related_name="acceptances")

    class Meta:
        constraints = (models.UniqueConstraint(fields=("publisher_profile", "agreement_version"), name="publisher_agreement_unique_acceptance"),)


class StatusHistoryBase(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    previous_status = models.CharField(max_length=40, blank=True)
    new_status = models.CharField(max_length=40)
    reason_code = models.CharField(max_length=80, blank=True)
    reason = models.TextField(max_length=1000, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        abstract = True


class CreatorStatusHistory(StatusHistoryBase):
    creator_profile = models.ForeignKey(CreatorProfile, on_delete=models.CASCADE, related_name="status_history")


class PublisherStatusHistory(StatusHistoryBase):
    publisher_profile = models.ForeignKey(PublisherProfile, on_delete=models.CASCADE, related_name="status_history")


class PublisherMembership(Base):
    publisher = models.ForeignKey(PublisherProfile, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(USER, on_delete=models.CASCADE, related_name="publisher_memberships")
    membership_type = models.CharField(max_length=40, choices=MEMBERSHIP_TYPES)
    status = models.CharField(max_length=20, choices=MEMBERSHIP_STATUSES, default="pending", db_index=True)
    invited_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="publisher_invitations_sent")
    invited_at = models.DateTimeField(default=timezone.now)
    invitation_expires_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.PROTECT, related_name="publisher_memberships_revoked")
    rbac_assignment_reference = models.UUIDField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("publisher", "user"), condition=models.Q(status__in=("pending", "active", "suspended")),
                name="publisher_unique_live_membership",
            ),
        )
        indexes = (models.Index(fields=("publisher", "status")), models.Index(fields=("user", "status")),)


class CreatorOnboardingEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="creator_domain_actions")
    subject_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="creator_domain_events")
    event_type = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=80, blank=True)
    target_id = models.UUIDField(null=True, blank=True)
    previous_status = models.CharField(max_length=50, blank=True)
    new_status = models.CharField(max_length=50, blank=True)
    reason_code = models.CharField(max_length=80, blank=True)
    reason = models.TextField(max_length=1000, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    safe_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = (models.Index(fields=("target_type", "target_id", "created_at")),)
