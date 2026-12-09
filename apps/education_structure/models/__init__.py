import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.text import slugify

USER = settings.AUTH_USER_MODEL
STATUS = (("active", "Active"), ("inactive", "Inactive"), ("archived", "Archived"))
VERSION_STATUS = (
    ("draft", "Draft"),
    ("in_review", "In review"),
    ("approved", "Approved"),
    ("active", "Active"),
    ("superseded", "Superseded"),
    ("archived", "Archived"),
)


class Base(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


def norm_code(v):
    return (v or "").strip().lower().replace(" ", "_")


def norm_text(v):
    return " ".join((v or "").strip().lower().split())


class AuditFields(models.Model):
    created_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    updated_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        abstract = True


class ResourceCategory(Base, AuditFields):
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )
    name = models.CharField(max_length=160)
    normalized_name = models.CharField(max_length=160, db_index=True)
    slug = models.SlugField(max_length=180)
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    icon_reference = models.CharField(max_length=160, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)
    is_featured = models.BooleanField(default=False)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("display_order", "name")
        constraints = (
            models.UniqueConstraint(fields=("parent", "slug"), name="category_slug_parent_unique"),
            models.UniqueConstraint(
                fields=("parent", "normalized_name"), name="category_name_parent_unique"
            ),
        )
        indexes = (models.Index(fields=("status", "display_order")),)

    def clean(self):
        if self.parent_id == self.id:
            raise ValidationError("Category cannot be its own parent.")
        cur = self.parent
        seen = set()
        while cur:
            if cur.id == self.id or cur.id in seen:
                raise ValidationError("Circular category hierarchy is not allowed.")
            seen.add(cur.id)
            cur = cur.parent

    def save(self, *a, **k):
        self.slug = slugify(self.slug or self.name)
        self.normalized_name = norm_text(self.name)
        self.code = norm_code(self.code or self.slug)
        self.full_clean()
        if self.status == "archived" and not self.archived_at:
            self.archived_at = timezone.now()
        return super().save(*a, **k)


class ResourceTag(Base, AuditFields):
    name = models.CharField(max_length=120)
    normalized_name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    code = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    tag_group = models.CharField(max_length=80, blank=True, db_index=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)
    is_system_managed = models.BooleanField(default=False)

    def save(self, *a, **k):
        self.normalized_name = norm_text(self.name)
        self.slug = slugify(self.slug or self.name)
        self.code = norm_code(self.code or self.slug)
        return super().save(*a, **k)

    class Meta:
        ordering = ("name",)


class EducationLevel(Base, AuditFields):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=160)
    normalized_name = models.CharField(max_length=160, unique=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    level_type = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        self.normalized_name = norm_text(self.name)
        return super().save(*a, **k)

    class Meta:
        ordering = ("display_order", "name")


class EducationStage(Base, AuditFields):
    education_level = models.ForeignKey(
        EducationLevel, on_delete=models.PROTECT, related_name="stages"
    )
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("education_level", "code"), name="stage_level_code_unique"
            ),
        )
        ordering = ("display_order", "name")

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        return super().save(*a, **k)


class GradeLevel(Base, AuditFields):
    education_level = models.ForeignKey(
        EducationLevel, on_delete=models.PROTECT, related_name="grades"
    )
    education_stage = models.ForeignKey(
        EducationStage, null=True, blank=True, on_delete=models.PROTECT, related_name="grades"
    )
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=160)
    short_label = models.CharField(max_length=60, blank=True)
    sequence_number = models.PositiveIntegerField(default=0)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("education_level", "code"), name="grade_level_code_unique"
            ),
            models.UniqueConstraint(
                fields=("education_level", "sequence_number"), name="grade_level_sequence_unique"
            ),
        )
        ordering = ("education_level", "sequence_number")

    def clean(self):
        if (
            self.education_stage
            and self.education_stage.education_level_id != self.education_level_id
        ):
            raise ValidationError("Grade stage must belong to the selected education level.")

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        self.full_clean()
        return super().save(*a, **k)


class CurriculumFramework(Base, AuditFields):
    code = models.CharField(max_length=100, unique=True)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    country_code = models.CharField(max_length=8, blank=True)
    region_code = models.CharField(max_length=40, blank=True)
    administering_authority_name = models.CharField(max_length=180, blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        return super().save(*a, **k)


class CurriculumVersion(Base, AuditFields):
    curriculum_framework = models.ForeignKey(
        CurriculumFramework, on_delete=models.PROTECT, related_name="versions"
    )
    version_code = models.CharField(max_length=100)
    name = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    effective_from = models.DateField(null=True, blank=True)
    effective_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=VERSION_STATUS, default="draft", db_index=True)
    source_reference = models.TextField(blank=True)
    approval_reference = models.CharField(max_length=180, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("curriculum_framework", "version_code"), name="curriculum_version_unique"
            ),
            models.UniqueConstraint(
                fields=("curriculum_framework",),
                condition=models.Q(status="active"),
                name="one_active_curriculum_version",
            ),
        )

    def clean(self):
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValidationError("effective_to cannot precede effective_from.")

    def save(self, *a, **k):
        self.version_code = norm_code(self.version_code)
        self.full_clean()
        return super().save(*a, **k)


class LearningArea(Base, AuditFields):
    curriculum_version = models.ForeignKey(
        CurriculumVersion, on_delete=models.PROTECT, related_name="learning_areas"
    )
    code = models.CharField(max_length=100)
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("curriculum_version", "code"), name="learning_area_version_code_unique"
            ),
        )
        ordering = ("display_order", "name")

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        return super().save(*a, **k)


class Subject(Base, AuditFields):
    code = models.CharField(max_length=100, unique=True)
    canonical_name = models.CharField(max_length=180)
    normalized_name = models.CharField(max_length=180, unique=True)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        self.normalized_name = norm_text(self.canonical_name)
        self.slug = slugify(self.slug or self.canonical_name)
        return super().save(*a, **k)

    class Meta:
        ordering = ("canonical_name",)


class CurriculumSubject(Base, AuditFields):
    curriculum_version = models.ForeignKey(
        CurriculumVersion, on_delete=models.PROTECT, related_name="subject_mappings"
    )
    learning_area = models.ForeignKey(
        LearningArea, on_delete=models.PROTECT, related_name="subject_mappings"
    )
    subject = models.ForeignKey(
        Subject, on_delete=models.PROTECT, related_name="curriculum_mappings"
    )
    grade_level = models.ForeignKey(
        GradeLevel, on_delete=models.PROTECT, related_name="subject_mappings"
    )
    curriculum_subject_code = models.CharField(max_length=120)
    display_name_override = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    display_order = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("curriculum_version", "learning_area", "subject", "grade_level"),
                name="curriculum_subject_mapping_unique",
            ),
            models.UniqueConstraint(
                fields=("curriculum_version", "curriculum_subject_code"),
                name="curriculum_subject_code_unique",
            ),
        )
        indexes = (
            models.Index(fields=("grade_level", "status")),
            models.Index(fields=("subject", "status")),
        )

    def clean(self):
        if (
            self.learning_area
            and self.learning_area.curriculum_version_id != self.curriculum_version_id
        ):
            raise ValidationError("Learning area must belong to the selected curriculum version.")
        if (
            self.curriculum_version
            and self.curriculum_version.status in {"archived", "superseded"}
            and self.status == "active"
        ):
            raise ValidationError("Inactive curriculum versions cannot accept active mappings.")

    def save(self, *a, **k):
        self.curriculum_subject_code = norm_code(self.curriculum_subject_code)
        self.full_clean()
        return super().save(*a, **k)


class SubjectTopic(Base, AuditFields):
    curriculum_subject = models.ForeignKey(
        CurriculumSubject, on_delete=models.CASCADE, related_name="topics"
    )
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.CASCADE, related_name="children"
    )
    code = models.CharField(max_length=100)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    sequence_number = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("curriculum_subject", "code"), name="topic_subject_code_unique"
            ),
        )
        ordering = ("sequence_number", "title")

    def clean(self):
        if self.parent_id == self.id:
            raise ValidationError("Topic cannot parent itself.")
        if self.parent and self.parent.curriculum_subject_id != self.curriculum_subject_id:
            raise ValidationError("Topic parent must belong to the same curriculum subject.")

    def save(self, *a, **k):
        self.code = norm_code(self.code)
        self.full_clean()
        return super().save(*a, **k)


class TaxonomyAlias(Base):
    target_type = models.CharField(max_length=40, db_index=True)
    target_id = models.UUIDField(db_index=True)
    alias = models.CharField(max_length=180)
    normalized_alias = models.CharField(max_length=180, db_index=True)
    language_code = models.CharField(max_length=12, default="en")
    status = models.CharField(max_length=20, choices=STATUS, default="active", db_index=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("target_type", "target_id", "normalized_alias", "language_code"),
                name="taxonomy_alias_unique",
            ),
        )

    def save(self, *a, **k):
        self.normalized_alias = norm_text(self.alias)
        return super().save(*a, **k)


class TaxonomyAuditEvent(Base):
    actor = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=100, db_index=True)
    target_type = models.CharField(max_length=80, db_index=True)
    target_id = models.UUIDField(null=True, blank=True, db_index=True)
    previous_state = models.JSONField(default=dict, blank=True)
    new_state = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    correlation_id = models.CharField(max_length=100, blank=True)


class ImportBatch(Base):
    STATUS = (
        ("uploaded", "Uploaded"),
        ("validating", "Validating"),
        ("preview_ready", "Preview ready"),
        ("validation_failed", "Validation failed"),
        ("approved", "Approved"),
        ("applying", "Applying"),
        ("completed", "Completed"),
        ("failed", "Failed"),
    )
    uploaded_by = models.ForeignKey(USER, null=True, blank=True, on_delete=models.SET_NULL)
    original_filename = models.CharField(max_length=240)
    file_hash = models.CharField(max_length=64, db_index=True)
    import_type = models.CharField(max_length=40, default="taxonomy")
    status = models.CharField(max_length=30, choices=STATUS, default="uploaded", db_index=True)
    preview_data = models.JSONField(default=list, blank=True)
    errors = models.JSONField(default=list, blank=True)
    summary = models.JSONField(default=dict, blank=True)
    approved_by = models.ForeignKey(
        USER, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("file_hash", "import_type"),
                condition=models.Q(status__in=("completed", "approved", "applying")),
                name="import_batch_idempotency",
            ),
        )
