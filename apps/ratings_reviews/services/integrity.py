import hashlib
import re
from datetime import timedelta

from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.creators.models import CreatorProfile, PublisherMembership
from apps.ratings_reviews.models import ResourceReview
from apps.ratings_reviews.services.policy import RatingPolicy
from apps.resources.models import Resource, ResourceContributor

EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
URL = re.compile(r"\b(?:https?://|www\.)\S+", re.IGNORECASE)
PHONE_LIKE = re.compile(r"(?<!\w)(?:\+\d[\d ().-]{7,}\d)(?!\w)")


def clean_review_text(value, *, field, maximum):
    text = str(value or "").strip()
    if len(text) > maximum or CONTROL.search(text) or HTML_TAG.search(text):
        raise DomainError(f"{field} is invalid.", code="REVIEW_CONTENT_INVALID")
    if EMAIL.search(text) or URL.search(text):
        raise DomainError(
            f"{field} cannot contain contact details or external links.",
            code="REVIEW_CONTENT_INVALID",
        )
    return text


class RatingIntegrityService:
    def __init__(self, *, policy=None):
        self.policy = policy or RatingPolicy()

    def assert_not_self_review(self, *, user, resource_id):
        resource = Resource.objects.filter(pk=resource_id).first()
        if resource is None:
            raise ValueError("Resource is unavailable.")
        creator = CreatorProfile.objects.filter(user=user).first()
        if creator:
            if (
                resource.owner_type == "creator" and resource.owner_id == creator.pk
            ) or resource.primary_creator_profile_id == creator.pk:
                raise PermissionDenied("Resource owners cannot review their own resource.")
            if ResourceContributor.objects.filter(
                resource_id=resource_id,
                contributor_type="creator",
                contributor_id=creator.pk,
            ).exists():
                raise PermissionDenied("Resource contributors cannot review their own resource.")
        if resource.owner_type == "publisher" and PublisherMembership.objects.filter(
            publisher_id=resource.owner_id,
            user=user,
            status="active",
        ).exists():
            raise PermissionDenied("Publisher members cannot review their own resource.")

    def assess(self, *, user, resource_id, body):
        reasons = []
        now = timezone.now()
        recent = ResourceReview.objects.filter(
            author=user, created_at__gte=now - timedelta(minutes=10)
        ).count()
        if recent >= self.policy.submission_burst_threshold():
            reasons.append("submission_burst")
        digest = hashlib.sha256(" ".join(body.casefold().split()).encode()).hexdigest()
        if body and ResourceReview.objects.filter(body_digest=digest).exclude(author=user).exists():
            reasons.append("duplicate_text")
        if body and PHONE_LIKE.search(body):
            reasons.append("possible_contact_information")
        risk = (
            "high_risk"
            if "possible_contact_information" in reasons
            else "medium_risk"
            if reasons
            else "normal"
        )
        return {"risk_level": risk, "reason_codes": reasons, "body_digest": digest}
