import uuid
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.common.exceptions import DomainError
from apps.discovery_search.services.discovery import (
    RelatedResourceService,
    ResourceRecommendationService,
)
from apps.discovery_search.services.indexing import SearchIndexService
from apps.discovery_search.services.search import PostgreSQLSearchProvider
from apps.education_structure.models import EducationLevel, ResourceCategory, Subject
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.ratings_reviews.models import RatingSummary
from apps.resources.models import Resource, ResourceTypeDefinition, ResourceVersion
from apps.users.models import CustomerProfile


@pytest.fixture
def public_resources(db):
    rtype, _ = ResourceTypeDefinition.objects.get_or_create(
        code="ebook", defaults={"name": "Ebook"}
    )
    category = ResourceCategory.objects.create(name="Science books", code="science-books")
    level = EducationLevel.objects.create(code="primary", name="Primary")
    subject = Subject.objects.create(code="biology", canonical_name="Biology")
    now = timezone.now()
    result = []
    for title, desc in (
        ("Biology for Primary", "Plants and animals"),
        ("Biology Experiments", "A practical science guide"),
    ):
        resource = Resource.objects.create(
            owner_type="creator",
            owner_id=uuid.uuid4(),
            resource_type=rtype,
            title=title,
            slug=f"{uuid.uuid4().hex}-biology",
            short_description=desc[:100],
            description=desc,
            primary_category_id=category.pk,
            education_level_id=level.pk,
            primary_subject_id=subject.pk,
            language_code="en",
            pricing_mode="free",
            proposed_price_amount=Decimal("0"),
            lifecycle_status="published",
            visibility_status="public",
            first_published_at=now,
        )
        version = ResourceVersion.objects.create(
            resource=resource,
            version_number=1,
            title_snapshot=title,
            description_snapshot=desc,
            metadata_snapshot={"short_description": desc, "language_code": "en"},
            taxonomy_snapshot={
                "category": {"id": str(category.pk), "label": category.name},
                "subject": {"id": str(subject.pk), "label": subject.canonical_name},
                "education_level": {"id": str(level.pk), "label": level.name},
                "tags": [],
            },
            pricing_snapshot={
                "pricing_mode": "free",
                "amount": "0.00",
                "currency": "TZS",
            },
            version_status="published",
            published_at=now,
        )
        resource.current_published_version = version
        resource.save(update_fields=("current_published_version", "updated_at"))
        result.append(resource)
    return result


@pytest.mark.django_db
def test_postgres_full_text_indexes_and_returns_only_public_current_version(public_resources):
    indexer = SearchIndexService()
    assert all(indexer.index_resource(resource.pk) for resource in public_resources)
    docs, normalized, sort = PostgreSQLSearchProvider().search(
        query="  PLANTS   animals ", params={}
    )
    assert normalized == "PLANTS animals"
    assert sort == "relevance"
    assert docs.count() == 1
    assert docs.first().resource_id == public_resources[0].pk

    private = public_resources[1]
    private.visibility_status = "restricted"
    private.save(update_fields=("visibility_status", "updated_at"))
    docs, _, _ = PostgreSQLSearchProvider().search(query="biology", params={})
    assert private.pk not in list(docs.values_list("resource_id", flat=True))


@pytest.mark.django_db
def test_filters_rating_sort_and_invalid_sort(public_resources):
    SearchIndexService().rebuild()
    resource = public_resources[0]
    RatingSummary.objects.create(
        resource_id=resource.pk,
        average_rating=Decimal("4.50"),
        total_eligible_ratings=2,
        verified_rating_count=2,
        rating_4_count=1,
        rating_5_count=1,
    )
    docs, _, _ = PostgreSQLSearchProvider().search(
        params={"subject_id": str(resource.primary_subject_id), "minimum_rating": "4"}
    )
    assert list(docs.values_list("resource_id", flat=True)) == [resource.pk]
    docs, _, _ = PostgreSQLSearchProvider().search(params={"sort": "highest_rated"})
    assert docs.first().resource_id == resource.pk
    with pytest.raises(DomainError):
        PostgreSQLSearchProvider().search(params={"sort": "raw_sql"})
    with pytest.raises(DomainError):
        PostgreSQLSearchProvider().search(params={"subject_id": str(uuid.uuid4())})


@pytest.mark.django_db
def test_suggestions_related_and_cold_start_recommendations(public_resources):
    SearchIndexService().rebuild()
    provider = PostgreSQLSearchProvider()
    assert provider.suggestions("bio")[0]["title"] == "Biology Experiments"
    related = RelatedResourceService(provider=provider).related(public_resources[0].pk)
    assert related and related[0].resource_id == public_resources[1].pk
    user = create_verified_user(email=unique_email("discovery"))
    recommendations = ResourceRecommendationService(provider=provider).for_user(user)
    assert all(item[1] == "new_release" for item in recommendations)
    CustomerProfile.objects.create(
        user=user,
        allow_personalized_recommendations=True,
        learning_interest_references=[str(public_resources[0].primary_subject_id)],
        preferred_learning_language="en",
    )
    recommendations = ResourceRecommendationService(provider=provider).for_user(user)
    assert all(item[1] == "selected_preferences" for item in recommendations)


@pytest.mark.django_db
def test_public_search_api_does_not_reveal_unpublished_documents(public_resources):
    SearchIndexService().rebuild()
    private = public_resources[1]
    private.lifecycle_status = "suspended"
    private.save(update_fields=("lifecycle_status", "updated_at"))
    response = APIClient().get("/api/v1/discovery/search/", {"q": "biology"})
    assert response.status_code == 200
    result_ids = [row["resource_id"] for row in response.json()["data"]["results"]]
    assert str(private.pk) not in result_ids
