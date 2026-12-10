from django.db.models import Case, IntegerField, Value, When

from apps.access_control.services.authorization_service import AuthorizationService
from apps.discovery_search.services.search import PostgreSQLSearchProvider
from apps.education_structure.models import EducationLevel, Subject
from apps.reader_player.services.progress import ContinueLearningService
from apps.users.models import CustomerProfile


def document_summary(document, *, source=None, reason_code="", reason_label=""):
    resource = document.resource
    return {
        "resource_id": str(document.resource_id),
        "public_id": document.public_id,
        "slug": document.slug,
        "title": document.title,
        "short_description": document.short_description,
        "resource_type": document.resource_type_code,
        "category": {
            "id": str(document.category_id) if document.category_id else None,
            "name": document.category_text,
        },
        "subject": {
            "id": str(document.subject_id) if document.subject_id else None,
            "name": document.subject_text,
        },
        "education_level": {
            "id": str(document.education_level_id) if document.education_level_id else None,
            "name": document.education_level_text,
        },
        "curriculum": {
            "id": str(document.curriculum_version_id) if document.curriculum_version_id else None,
            "name": document.curriculum_text,
        },
        "creator_display_name": document.creator_display_name,
        "language": document.language_code,
        "price": {
            "is_free": document.pricing_mode == "free",
            "amount": str(document.price_amount),
            "currency": document.currency,
        },
        "thumbnail_reference": (
            str(document.thumbnail_reference) if document.thumbnail_reference else None
        ),
        "average_rating": (
            str(document.rating_average)
            if getattr(document, "rating_average", None) is not None
            else None
        ),
        "rating_count": getattr(document, "rating_count", None) or 0,
        "published_at": document.first_published_at,
        "recommendation_source": source,
        "reason_code": reason_code,
        "reason_label": reason_label,
        "detail_path": f"/resources/{resource.slug}",
    }


class RelatedResourceService:
    def __init__(self, *, provider=None):
        self.provider = provider or PostgreSQLSearchProvider()

    def related(self, resource_id, *, limit=12):
        source = self.provider.base_queryset().filter(resource_id=resource_id).first()
        if not source:
            return []
        query = self.provider.base_queryset().exclude(resource_id=resource_id)
        score = Value(0, output_field=IntegerField())
        if source.subject_id:
            score += Case(
                When(subject_id=source.subject_id, then=Value(5)),
                default=Value(0),
                output_field=IntegerField(),
            )
        if source.category_id:
            score += Case(
                When(category_id=source.category_id, then=Value(3)),
                default=Value(0),
                output_field=IntegerField(),
            )
        if source.education_level_id:
            score += Case(
                When(education_level_id=source.education_level_id, then=Value(2)),
                default=Value(0),
                output_field=IntegerField(),
            )
        if source.resource_type_code:
            score += Case(
                When(resource_type_code=source.resource_type_code, then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        return list(
            self.provider._annotate_ratings(query.annotate(relation_score=score)).order_by(
                "-relation_score", "-first_published_at", "resource_id"
            )[:limit]
        )


class ResourceRecommendationService:
    def __init__(self, *, provider=None):
        self.provider = provider or PostgreSQLSearchProvider()

    def for_user(self, user=None, *, limit=12):
        queryset = self.provider._annotate_ratings(self.provider.base_queryset())
        profile = (
            CustomerProfile.objects.filter(user=user, customer_status="active").first()
            if user and getattr(user, "is_authenticated", False)
            else None
        )
        if not profile or not profile.allow_personalized_recommendations:
            return [
                (document, "new_release", "Recently published")
                for document in queryset.order_by("-first_published_at", "resource_id")[:limit]
            ]

        if profile.learning_interest_references:
            from uuid import UUID

            valid_interest_ids = []
            for value in profile.learning_interest_references:
                try:
                    valid_interest_ids.append(UUID(str(value)))
                except (ValueError, TypeError, AttributeError):
                    continue
            subject_ids = Subject.objects.filter(
                pk__in=valid_interest_ids, status="active"
            ).values_list("pk", flat=True)
            queryset = queryset.filter(subject_id__in=subject_ids)
        if (
            profile.education_level_reference
            and EducationLevel.objects.filter(
                pk=profile.education_level_reference, status="active"
            ).exists()
        ):
            queryset = queryset.filter(education_level_id=profile.education_level_reference)
        if profile.preferred_resource_formats:
            queryset = queryset.filter(resource_type_code__in=profile.preferred_resource_formats)
        if profile.preferred_learning_language:
            queryset = queryset.filter(language_code__iexact=profile.preferred_learning_language)
        has_preferences = bool(
            profile.learning_interest_references
            or profile.education_level_reference
            or profile.preferred_resource_formats
            or profile.preferred_learning_language
        )
        if not has_preferences:
            return [
                (document, "new_release", "Recently published")
                for document in queryset.order_by("-first_published_at", "resource_id")[:limit]
            ]
        if not queryset.exists():
            return [
                (document, "new_release", "Recently published")
                for document in self.provider._annotate_ratings(
                    self.provider.base_queryset()
                ).order_by("-first_published_at", "resource_id")[:limit]
            ]
        return [
            (document, "selected_preferences", "Based on your selected discovery preferences")
            for document in queryset.order_by("-first_published_at", "resource_id")[:limit]
        ]


class DiscoveryFeedService:
    def __init__(self, *, provider=None, recommendations=None):
        self.provider = provider or PostgreSQLSearchProvider()
        self.recommendations = recommendations or ResourceRecommendationService(
            provider=self.provider
        )

    def home(self, *, user=None, request=None):
        new_releases = self.provider._annotate_ratings(self.provider.base_queryset()).order_by(
            "-first_published_at", "resource_id"
        )[:12]
        sections = [
            {
                "section_key": "new_releases",
                "title": "New releases",
                "section_type": "new_releases",
                "resources": [
                    document_summary(
                        item,
                        source="new_release",
                        reason_code="RECENTLY_PUBLISHED",
                        reason_label="Recently published",
                    )
                    for item in new_releases
                ],
            }
        ]
        personalized = bool(
            user
            and getattr(user, "is_authenticated", False)
            and CustomerProfile.objects.filter(
                user=user, customer_status="active", allow_personalized_recommendations=True
            ).exists()
        )
        if personalized:
            items = self.recommendations.for_user(user, limit=12)
            sections.append(
                {
                    "section_key": "recommended_for_you",
                    "title": "Recommended for you",
                    "section_type": "personalized",
                    "resources": [
                        document_summary(
                            doc,
                            source=source,
                            reason_code="SELECTED_PREFERENCES",
                            reason_label=label,
                        )
                        for doc, source, label in items
                    ],
                }
            )
        if (
            user
            and getattr(user, "is_authenticated", False)
            and AuthorizationService().has_permission(
                user, "learning.progress.own.read", context=request
            )
        ):
            continue_service = ContinueLearningService()
            progress = continue_service.list_for_user(user=user, filters={"completed": False})[:12]
            resume = [continue_service.summarize(user=user, progress=row) for row in progress]
            sections.append(
                {
                    "section_key": "continue_learning",
                    "title": "Continue learning",
                    "section_type": "continue_learning",
                    "resources": [
                        {
                            "resource_id": item["resource_id"],
                            "resource_version_id": item["resource_version_id"],
                            "title": item["resource_title"],
                            "resource_type": item["resource_type"],
                            "thumbnail_reference": item["thumbnail_reference"],
                            "completion_percentage": item["completion_percentage"],
                            "can_resume": item["can_resume"],
                            "reason_code": "LEARNING_PROGRESS",
                        }
                        for item in resume
                    ],
                }
            )
        return {
            "sections": sections,
            "unavailable_sections": [
                {"section_key": "trending", "reason": "TRENDING_PROVIDER_NOT_IMPLEMENTED"},
                {"section_key": "popular", "reason": "POPULARITY_PROVIDER_NOT_IMPLEMENTED"},
                {"section_key": "featured", "reason": "EDITORIAL_PLACEMENT_NOT_CONFIGURED"},
            ],
            "personalization_enabled": personalized,
        }
