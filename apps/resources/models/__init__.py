import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

USER = settings.AUTH_USER_MODEL
STATUS = (("active", "Active"), ("inactive", "Inactive"), ("archived", "Archived"))
LIFECYCLE = (
    ("draft", "Draft"),
    ("ready_for_submission", "Ready for submission"),
    ("submitted", "Submitted"),
    ("under_review", "Under review"),
    ("changes_requested", "Changes requested"),
    ("approved", "Approved"),
    ("published", "Published"),
    ("suspended", "Suspended"),
    ("archived", "Archived"),
    ("rejected", "Rejected"),
)
VERSION_STATUS = (
    ("draft", "Draft"),
    ("submitted", "Submitted"),
    ("changes_requested", "Changes requested"),
    ("approved", "Approved"),
    ("published", "Published"),
    ("rejected", "Rejected"),
    ("superseded", "Superseded"),
    ("archived", "Archived"),
)
SUBMISSION_STATUS = (
    ("prepared", "Prepared"),
    ("awaiting_media_validation", "Awaiting media validation"),
    ("submitted", "Submitted"),
    ("under_review", "Under review"),
    ("changes_requested", "Changes requested"),
    ("approved", "Approved"),
    ("rejected", "Rejected"),
    ("withdrawn", "Withdrawn"),
    ("failed", "Failed"),
)


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def resource_public_id():
    return "RES-" + uuid.uuid4().hex[:16].upper()


def norm(v):
    return " ".join((v or "").strip().lower().split())


def code(v):
    return norm(v).replace(" ", "_")


class ResourceTypeDefinition(Base):
    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    icon_reference = models.CharField(max_length=160, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)
    supports_multiple_media = models.BooleanField(default=True)
    supports_preview = models.BooleanField(default=True)
    supports_series_structure = models.BooleanField(default=False)

    def save(self, *a, **k):
        self.code = code(self.code)
        return super().save(*a, **k)

    class Meta:
        ordering = ("display_order", "name")


class Resource(Base):
    public_id = models.CharField(max_length=40, unique=True, default=resource_public_id)
    owner_type = models.CharField(max_length=30, db_index=True)
    owner_id = models.UUIDField(db_index=True)
    primary_creator_profile_id = models.UUIDField(null=True, blank=True)
    submitted_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    resource_type = models.ForeignKey(ResourceTypeDefinition, on_delete=models.PROTECT)
    title = models.CharField(max_length=240)
    normalized_title = models.CharField(max_length=240, db_index=True)
    slug = models.SlugField(max_length=260, unique=True)
    short_description = models.CharField(max_length=500, blank=True)
    description = models.TextField(blank=True)
    primary_category_id = models.UUIDField(null=True, blank=True)
    education_level_id = models.UUIDField(null=True, blank=True)
    primary_subject_id = models.UUIDField(null=True, blank=True)
    curriculum_version_id = models.UUIDField(null=True, blank=True)
    language_code = models.CharField(max_length=12, default="en")
    learning_outcomes = models.JSONField(default=list, blank=True)
    intended_audience = models.TextField(blank=True)
    prerequisites = models.TextField(blank=True)
    learning_scope = models.TextField(blank=True)
    pricing_mode = models.CharField(
        max_length=10, choices=(("free", "Free"), ("paid", "Paid")), default="free"
    )
    proposed_price_amount = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal("0.00")
    )
    currency = models.CharField(max_length=3, default="TZS")
    rights_status = models.CharField(max_length=30, default="not_declared")
    lifecycle_status = models.CharField(
        max_length=30, choices=LIFECYCLE, default="draft", db_index=True
    )
    visibility_status = models.CharField(max_length=30, default="private", db_index=True)
    current_draft_version = models.ForeignKey(
        "ResourceVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    current_published_version = models.ForeignKey(
        "ResourceVersion", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    first_published_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        indexes = (
            models.Index(fields=("owner_type", "owner_id", "lifecycle_status")),
            models.Index(fields=("lifecycle_status", "first_published_at")),
            models.Index(fields=("normalized_title",)),
        )

    def clean(self):
        if self.pricing_mode == "free" and self.proposed_price_amount != 0:
            raise ValidationError("Free resources must have zero price.")
        if self.pricing_mode == "paid" and self.proposed_price_amount <= 0:
            raise ValidationError("Paid resources require a positive price.")
        if self.proposed_price_amount < 0:
            raise ValidationError("Price cannot be negative.")

    def save(self, *a, **k):
        self.normalized_title = norm(self.title)
        self.slug = slugify(self.slug or self.title)[:260]
        self.full_clean()
        return super().save(*a, **k)


class ResourceVersion(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    version_label = models.CharField(max_length=80, blank=True)
    title_snapshot = models.CharField(max_length=240)
    description_snapshot = models.TextField(blank=True)
    metadata_snapshot = models.JSONField(default=dict, blank=True)
    taxonomy_snapshot = models.JSONField(default=dict, blank=True)
    pricing_snapshot = models.JSONField(default=dict, blank=True)
    rights_snapshot = models.JSONField(default=dict, blank=True)
    media_reference_snapshot = models.JSONField(default=list, blank=True)
    change_notes = models.TextField(blank=True)
    version_status = models.CharField(
        max_length=30, choices=VERSION_STATUS, default="draft", db_index=True
    )
    created_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource", "version_number"), name="resource_version_number_unique"
            ),
        )
        indexes = (models.Index(fields=("resource", "version_status")),)

    def clean(self):
        if self.locked_at and self.version_status == "draft":
            raise ValidationError("Locked versions cannot remain editable drafts.")


class ResourceGradeTarget(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="grade_targets")
    grade_level_id = models.UUIDField(db_index=True)
    curriculum_version_id = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource", "grade_level_id", "curriculum_version_id"),
                name="resource_grade_target_unique",
            ),
        )


class ResourceTagAssignment(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="tag_assignments")
    tag_id = models.UUIDField(db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource", "tag_id"), name="resource_tag_assignment_unique"
            ),
        )


class ResourceContributor(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="contributors")
    contributor_type = models.CharField(max_length=30)
    contributor_id = models.UUIDField(db_index=True)
    display_name_snapshot = models.CharField(max_length=180)
    contribution_role = models.CharField(max_length=60, default="author")
    display_order = models.PositiveIntegerField(default=0)
    attribution_notes = models.TextField(blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource", "contributor_type", "contributor_id", "contribution_role"),
                name="resource_contributor_unique",
            ),
        )


class ResourceMediaReference(Base):
    resource_version = models.ForeignKey(
        ResourceVersion, on_delete=models.CASCADE, related_name="media_references"
    )
    media_asset_id = models.UUIDField(db_index=True)
    media_role = models.CharField(max_length=40, db_index=True)
    display_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("resource_version", "media_asset_id", "media_role"),
                name="resource_media_reference_unique",
            ),
        )


class ResourceRightsDeclaration(Base):
    resource = models.ForeignKey(
        Resource, on_delete=models.CASCADE, related_name="rights_declarations"
    )
    resource_version = models.ForeignKey(
        ResourceVersion,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="rights_declarations",
    )
    rights_type = models.CharField(max_length=80)
    ownership_declaration = models.TextField()
    licence_name = models.CharField(max_length=160, blank=True)
    licence_reference = models.CharField(max_length=240, blank=True)
    third_party_material_declared = models.BooleanField(default=False)
    evidence_media_asset_id = models.UUIDField(null=True, blank=True)
    declared_by_user = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    declared_at = models.DateTimeField(default=timezone.now)
    declaration_version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=30, default="declared")


class ResourceSubmission(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="submissions")
    resource_version = models.ForeignKey(
        ResourceVersion, on_delete=models.PROTECT, related_name="submissions"
    )
    submission_reference = models.CharField(max_length=80, unique=True)
    moderation_case_reference = models.CharField(max_length=120, blank=True)
    submission_status = models.CharField(
        max_length=40, choices=SUBMISSION_STATUS, default="prepared", db_index=True
    )
    submitted_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    submitted_at = models.DateTimeField(null=True, blank=True)
    last_status_sync_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = (models.Index(fields=("resource", "submission_status")),)


class ResourceSeries(Base):
    resource = models.OneToOneField(
        Resource, on_delete=models.CASCADE, related_name="series_definition"
    )
    series_description = models.TextField(blank=True)
    sequence_mode = models.CharField(max_length=30, default="ordered")


class ResourceSeriesItem(Base):
    series_resource = models.ForeignKey(
        ResourceSeries, on_delete=models.CASCADE, related_name="items"
    )
    child_resource = models.ForeignKey(
        Resource, on_delete=models.PROTECT, related_name="series_memberships"
    )
    episode_number = models.PositiveIntegerField(null=True, blank=True)
    display_order = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("series_resource", "child_resource"), name="series_child_unique"
            ),
            models.UniqueConstraint(
                fields=("series_resource", "episode_number"), name="series_episode_unique"
            ),
        )

    def clean(self):
        if self.child_resource_id == self.series_resource.resource_id:
            raise ValidationError("A series cannot contain itself.")


class ResourceSlugHistory(Base):
    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="slug_history")
    old_slug = models.SlugField(max_length=260, unique=True)
    changed_at = models.DateTimeField(default=timezone.now)
    changed_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    redirect_policy = models.CharField(max_length=40, default="permanent_redirect")


class ResourceEvent(Base):
    event_id = models.UUIDField(default=uuid.uuid4, unique=True)
    event_type = models.CharField(max_length=100, db_index=True)
    resource = models.ForeignKey(Resource, null=True, blank=True, on_delete=models.CASCADE)
    resource_version = models.ForeignKey(
        ResourceVersion, null=True, blank=True, on_delete=models.SET_NULL
    )
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    payload = models.JSONField(default=dict, blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    dispatched_at = models.DateTimeField(null=True, blank=True)
    dispatch_attempts = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=30, default="pending", db_index=True)


class ResourceAuditEvent(Base):
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100, db_index=True)
    resource = models.ForeignKey(Resource, null=True, blank=True, on_delete=models.CASCADE)
    resource_version = models.ForeignKey(
        ResourceVersion, null=True, blank=True, on_delete=models.SET_NULL
    )
    previous_state = models.JSONField(default=dict, blank=True)
    new_state = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)
