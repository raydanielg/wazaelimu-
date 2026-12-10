import re
import unicodedata
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import (
    Case,
    Count,
    Exists,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)

from apps.common.exceptions import DomainError
from apps.discovery_search.models import ResourceSearchDocument
from apps.education_structure.models import (
    CurriculumVersion,
    EducationLevel,
    GradeLevel,
    ResourceCategory,
    ResourceTag,
    Subject,
)
from apps.moderation.models import TakedownCase
from apps.ratings_reviews.models import RatingSummary
from apps.resources.models import ResourceTypeDefinition

SPACE = re.compile(r"\s+")
MAX_QUERY_LENGTH = 120
MAX_PAGE_SIZE = 50
ALLOWED_SORTS = {"relevance", "newest", "oldest", "title", "title_desc", "highest_rated"}


def normalize_query(value):
    if not isinstance(value, str):
        raise DomainError("Search query must be text.", code="INVALID_QUERY")
    query = SPACE.sub(" ", unicodedata.normalize("NFKC", value).strip())
    if len(query) > MAX_QUERY_LENGTH:
        raise DomainError("Search query is too long.", code="QUERY_TOO_LONG")
    if query and len(query) < 2:
        raise DomainError("Search query is too short.", code="QUERY_TOO_SHORT")
    return query


def _uuid_filter(param, model, field):
    raw = param
    try:
        value = model.objects.filter(pk=raw, status="active").values_list("pk", flat=True).first()
    except (ValueError, TypeError, DjangoValidationError):
        value = None
    if value is None:
        raise DomainError(f"Invalid or inactive {field}.", code="INVALID_FILTER")
    return value


class PostgreSQLSearchProvider:
    """PostgreSQL full-text provider; simple config avoids unverified language stemming."""

    def base_queryset(self):
        active_takedown = TakedownCase.objects.filter(
            resource_id=OuterRef("resource_id"),
            restriction_status="restricted",
        )
        return (
            ResourceSearchDocument.objects.filter(
                resource__lifecycle_status="published",
                resource__visibility_status="public",
                resource__current_published_version_id=F("resource_version_id"),
                resource__current_published_version__version_status="published",
            )
            .annotate(_restricted=Exists(active_takedown))
            .filter(_restricted=False)
            .select_related("resource", "resource__resource_type")
        )

    def search(self, *, query="", params=None):
        params = params or {}
        normalized = normalize_query(query)
        queryset = self.base_queryset()
        vector_query = None
        if normalized:
            vector_query = SearchQuery(normalized, search_type="websearch", config="simple")
            queryset = queryset.filter(search_vector=vector_query).annotate(
                relevance=SearchRank(F("search_vector"), vector_query),
                exact_title=Case(
                    When(title__iexact=normalized, then=Value(1)),
                    default=Value(0),
                    output_field=IntegerField(),
                ),
            )
        queryset = self._apply_filters(queryset, params)
        queryset = self._annotate_ratings(queryset)
        sort = params.get("sort", "relevance" if normalized else "newest")
        if sort not in ALLOWED_SORTS:
            raise DomainError("Unsupported sort option.", code="INVALID_SORT")
        if sort == "relevance" and normalized:
            queryset = queryset.order_by(
                "-exact_title", "-relevance", "-first_published_at", "resource_id"
            )
        elif sort == "newest":
            queryset = queryset.order_by("-first_published_at", "resource_id")
        elif sort == "oldest":
            queryset = queryset.order_by("first_published_at", "resource_id")
        elif sort == "title":
            queryset = queryset.order_by("title", "resource_id")
        elif sort == "title_desc":
            queryset = queryset.order_by("-title", "resource_id")
        else:
            queryset = queryset.order_by(
                F("rating_average").desc(nulls_last=True),
                F("rating_count").desc(nulls_last=True),
                "-first_published_at",
                "resource_id",
            )
        return queryset, normalized, sort

    @staticmethod
    def _annotate_ratings(queryset):
        summary = RatingSummary.objects.filter(resource_id=OuterRef("resource_id"))
        return queryset.annotate(
            rating_average=Subquery(summary.values("average_rating")[:1]),
            rating_count=Subquery(summary.values("total_eligible_ratings")[:1]),
        )

    def _apply_filters(self, queryset, params):
        if resource_type := params.get("resource_type"):
            try:
                resource_uuid = uuid.UUID(str(resource_type))
            except (ValueError, TypeError):
                resource_uuid = None
            definition = (
                ResourceTypeDefinition.objects.filter(status="active")
                .filter(Q(pk=resource_uuid) | Q(code=resource_type))
                .first()
            )
            if not definition:
                raise DomainError("Invalid or inactive resource type.", code="INVALID_FILTER")
            queryset = queryset.filter(resource_type_code=definition.code)
        mapping = (
            ("category_id", ResourceCategory, "category_id"),
            ("subject_id", Subject, "subject_id"),
            ("education_level_id", EducationLevel, "education_level_id"),
            ("curriculum_id", CurriculumVersion, "curriculum_version_id"),
        )
        for parameter, model, field in mapping:
            if params.get(parameter):
                queryset = queryset.filter(
                    **{field: _uuid_filter(params[parameter], model, parameter)}
                )
        if params.get("grade_id"):
            grade_id = _uuid_filter(params["grade_id"], GradeLevel, "grade")
            queryset = queryset.filter(resource__grade_targets__grade_level_id=grade_id)
        if params.get("tag_id"):
            tag_id = _uuid_filter(params["tag_id"], ResourceTag, "tag")
            queryset = queryset.filter(resource__tag_assignments__tag_id=tag_id)
        if language := params.get("language"):
            if not re.fullmatch(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?", language):
                raise DomainError("Invalid language filter.", code="INVALID_FILTER")
            queryset = queryset.filter(language_code__iexact=language)
        if creator_id := params.get("creator_id"):
            try:
                creator_id = uuid.UUID(str(creator_id))
                queryset = queryset.filter(
                    resource__owner_id=creator_id, resource__owner_type="creator"
                )
            except (ValueError, TypeError, DjangoValidationError) as exc:
                raise DomainError("Invalid creator filter.", code="INVALID_FILTER") from exc
        if is_free := params.get("is_free"):
            if is_free.lower() not in {"true", "false"}:
                raise DomainError("is_free must be true or false.", code="INVALID_FILTER")
            queryset = queryset.filter(pricing_mode="free" if is_free.lower() == "true" else "paid")
        if params.get("min_price") or params.get("max_price"):
            currency = params.get("currency", "")
            supported = tuple(getattr(settings, "RESOURCE_SUPPORTED_CURRENCIES", ("TZS",)))
            if currency not in supported:
                raise DomainError(
                    "A supported currency is required for price ranges.", code="INVALID_CURRENCY"
                )
            queryset = queryset.filter(currency=currency, pricing_mode="paid")
            for key, op in (("min_price", "gte"), ("max_price", "lte")):
                if params.get(key) is not None:
                    try:
                        amount = Decimal(params[key])
                    except (InvalidOperation, TypeError, ValueError) as exc:
                        raise DomainError("Invalid price range.", code="INVALID_FILTER") from exc
                    if amount < 0:
                        raise DomainError("Price cannot be negative.", code="INVALID_FILTER")
                    queryset = queryset.filter(**{f"price_amount__{op}": amount})
        elif params.get("currency"):
            supported = tuple(getattr(settings, "RESOURCE_SUPPORTED_CURRENCIES", ("TZS",)))
            if params["currency"] not in supported:
                raise DomainError("Unsupported currency.", code="INVALID_CURRENCY")
            queryset = queryset.filter(currency=params["currency"])
        if minimum := params.get("minimum_rating"):
            try:
                minimum = Decimal(minimum)
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise DomainError("Invalid rating filter.", code="INVALID_FILTER") from exc
            if minimum < 1 or minimum > 5:
                raise DomainError("Rating must be from 1 to 5.", code="INVALID_FILTER")
            summary = RatingSummary.objects.filter(resource_id=OuterRef("resource_id"))
            queryset = queryset.annotate(
                _minimum_rating=Subquery(summary.values("average_rating")[:1])
            ).filter(_minimum_rating__gte=minimum)
        return queryset.distinct()

    def suggestions(self, query, *, limit=8):
        normalized = normalize_query(query).casefold()
        if not normalized:
            return []
        rows = (
            self.base_queryset()
            .filter(normalized_title__startswith=normalized)
            .order_by("normalized_title", "resource_id")
            .values("resource_id", "title", "slug")[: min(max(limit, 1), 10)]
        )
        seen = set()
        result = []
        for row in rows:
            key = row["title"].casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(
                {
                    "resource_id": str(row["resource_id"]),
                    "title": row["title"],
                    "slug": row["slug"],
                    "source": "published_resource_title",
                }
            )
        return result

    def facets(self):
        queryset = self.base_queryset()
        return {
            "resource_types": list(
                queryset.values("resource_type_code")
                .annotate(count=Count("resource_id"))
                .order_by("resource_type_code")
            ),
            "categories": list(
                queryset.filter(category_id__isnull=False)
                .filter(
                    category_id__in=ResourceCategory.objects.filter(status="active").values_list(
                        "pk", flat=True
                    )
                )
                .values("category_id", "category_text")
                .annotate(count=Count("resource_id"))
                .order_by("category_text")[:100]
            ),
            "subjects": list(
                queryset.filter(subject_id__isnull=False)
                .filter(
                    subject_id__in=Subject.objects.filter(status="active").values_list(
                        "pk", flat=True
                    )
                )
                .values("subject_id", "subject_text")
                .annotate(count=Count("resource_id"))
                .order_by("subject_text")[:100]
            ),
            "education_levels": list(
                queryset.filter(education_level_id__isnull=False)
                .filter(
                    education_level_id__in=EducationLevel.objects.filter(
                        status="active"
                    ).values_list("pk", flat=True)
                )
                .values("education_level_id", "education_level_text")
                .annotate(count=Count("resource_id"))
                .order_by("education_level_text")[:100]
            ),
            "languages": list(
                queryset.values("language_code")
                .annotate(count=Count("resource_id"))
                .order_by("language_code")
            ),
            "pricing_modes": list(
                queryset.values("pricing_mode", "currency")
                .annotate(count=Count("resource_id"))
                .order_by("pricing_mode", "currency")
            ),
        }
