import uuid

from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.db import models
from django.utils import timezone

from apps.resources.models import Resource


class ResourceSearchDocument(models.Model):
    resource = models.OneToOneField(
        Resource, primary_key=True, on_delete=models.CASCADE, related_name="search_document"
    )
    resource_version_id = models.UUIDField(db_index=True)
    public_id = models.CharField(max_length=40, db_index=True)
    slug = models.SlugField(max_length=260)
    title = models.CharField(max_length=240)
    normalized_title = models.CharField(max_length=240, db_index=True)
    short_description = models.CharField(max_length=500, blank=True)
    description = models.TextField(blank=True)
    resource_type_code = models.CharField(max_length=80, db_index=True)
    category_id = models.UUIDField(null=True, blank=True, db_index=True)
    category_text = models.CharField(max_length=180, blank=True)
    subject_id = models.UUIDField(null=True, blank=True, db_index=True)
    subject_text = models.CharField(max_length=180, blank=True)
    education_level_id = models.UUIDField(null=True, blank=True, db_index=True)
    education_level_text = models.CharField(max_length=180, blank=True)
    curriculum_version_id = models.UUIDField(null=True, blank=True, db_index=True)
    curriculum_text = models.CharField(max_length=240, blank=True)
    tags_text = models.TextField(blank=True)
    creator_display_name = models.CharField(max_length=180, blank=True)
    language_code = models.CharField(max_length=12, db_index=True)
    pricing_mode = models.CharField(max_length=10, db_index=True)
    price_amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, db_index=True)
    first_published_at = models.DateTimeField(db_index=True)
    thumbnail_reference = models.UUIDField(null=True, blank=True)
    search_vector = SearchVectorField(null=True)
    projection_version = models.PositiveIntegerField(default=1)
    source_updated_at = models.DateTimeField()
    indexed_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        indexes = (
            GinIndex(fields=("search_vector",), name="discovery_doc_search_gin"),
            models.Index(fields=("resource_type_code", "first_published_at")),
            models.Index(fields=("subject_id", "first_published_at")),
            models.Index(fields=("category_id", "first_published_at")),
            models.Index(fields=("education_level_id", "first_published_at")),
            models.Index(fields=("language_code", "first_published_at")),
            models.Index(fields=("pricing_mode", "currency", "price_amount")),
            models.Index(fields=("title",)),
        )


class SearchIndexEventReceipt(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_event_id = models.UUIDField(unique=True)
    resource_id = models.UUIDField(db_index=True)
    event_type = models.CharField(max_length=100)
    payload_digest = models.CharField(max_length=64)
    processed_at = models.DateTimeField(default=timezone.now)
    projection_version = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=16, default="processed")
    failure_code = models.CharField(max_length=80, blank=True)
