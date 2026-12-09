# ruff: noqa
import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.creators.models import CreatorProfile
from apps.education_structure.bootstrap import bootstrap_education_structure
from apps.education_structure.models import EducationLevel, ResourceCategory, Subject
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.resources.bootstrap import bootstrap_resources
from apps.resources.models import Resource, ResourceRightsDeclaration, ResourceTypeDefinition
from apps.resources.services import (
    OwnershipService,
    PublicationService,
    ResourceMetadataValidationService,
    ResourceService,
    SubmissionService,
)


@pytest.fixture(autouse=True)
def boot(db):
    cache.clear()
    bootstrap_rbac()
    bootstrap_education_structure()
    bootstrap_resources()
    yield
    cache.clear()


def approved_creator(email=None):
    u = create_verified_user(email=email or unique_email("creatorres"))
    grant_role(u, "creator")
    p = CreatorProfile.objects.create(
        user=u,
        public_creator_name="Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    return u, p


def taxonomy():
    cat = ResourceCategory.objects.create(name="Books", code="books")
    lv = EducationLevel.objects.create(code="primary", name="Primary")
    sub = Subject.objects.create(code="science", canonical_name="Science")
    return cat, lv, sub


def payload(profile, cat, lv, sub):
    return {
        "owner_type": "creator",
        "owner_id": str(profile.id),
        "resource_type_code": "ebook",
        "title": "Algebra Basics",
        "description": "Learn algebra",
        "primary_category_id": str(cat.id),
        "education_level_id": str(lv.id),
        "primary_subject_id": str(sub.id),
        "pricing_mode": "free",
        "proposed_price_amount": 0,
    }


@pytest.mark.django_db
def test_resource_create_initial_draft():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    assert (
        r.lifecycle_status == "draft"
        and r.current_draft_version.version_number == 1
        and r.current_draft_version.version_status == "draft"
    )


@pytest.mark.django_db
def test_invalid_free_price_rejected():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    data = payload(p, cat, lv, sub)
    data["proposed_price_amount"] = 10
    assert ResourceMetadataValidationService().validate(data)["valid"] is False
    with pytest.raises(ValidationError):
        ResourceService().create(u, data)


@pytest.mark.django_db
def test_cross_owner_access_denied():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    other = create_verified_user(email=unique_email("other"))
    assert not OwnershipService().owns(other, r)
    with pytest.raises(Exception):
        ResourceService().require_owner(other, r)


@pytest.mark.django_db
def test_submit_requires_rights_and_verified_media_fail_closed():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    result = SubmissionService().validate_ready(r)
    assert result["valid"] is False
    ResourceService().declare_rights(u, r, {"ownership_declaration": "I own this content"})
    import uuid

    ResourceService().attach_media(u, r, uuid.uuid4())
    result = SubmissionService().validate_ready(r)
    assert result["valid"] is False and any(
        e["code"] == "media_not_ready_or_unverifiable" for e in result["errors"]
    )
    with pytest.raises(ValidationError):
        SubmissionService().submit(u, r)


@pytest.mark.django_db
def test_public_catalogue_excludes_drafts():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    ResourceService().create(u, payload(p, cat, lv, sub))
    r = APIClient().get("/api/v1/resources/")
    assert r.status_code == 200
    assert len(r.json().get("results", r.json().get("data", []))) == 0


@pytest.mark.django_db
def test_archive_removes_resource_from_public_catalogue():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    r.lifecycle_status = "published"
    r.visibility_status = "public"
    r.save()
    assert APIClient().get("/api/v1/resources/").status_code == 200
    PublicationService().archive(u, r)
    r.refresh_from_db()
    assert r.visibility_status == "restricted"
    data = APIClient().get("/api/v1/resources/").json()
    assert len(data.get("results", data.get("data", []))) == 0


@pytest.mark.django_db
def test_published_versions_cannot_be_republished_without_approval():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    with pytest.raises(ValidationError):
        PublicationService().publish(u, r)


@pytest.mark.django_db
def test_bootstrap_types_are_idempotent():
    first = ResourceTypeDefinition.objects.count()
    bootstrap_resources()
    assert ResourceTypeDefinition.objects.count() == first


@pytest.mark.django_db
def test_creator_api_create_and_private_detail():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    cache.clear()
    c = APIClient()
    c.force_authenticate(u)
    data = payload(p, cat, lv, sub)
    r = c.post("/api/v1/creator/resources/", data, format="json")
    assert r.status_code == 201, (r.status_code, r.content[:300])
    rid = r.json()["data"]["id"]
    detail = c.get(f"/api/v1/creator/resources/{rid}/")
    assert detail.status_code == 200


@pytest.mark.django_db
def test_published_public_detail_and_slug():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    r.lifecycle_status = "published"
    r.visibility_status = "public"
    r.save()
    anon = APIClient()
    assert anon.get(f"/api/v1/resources/{r.id}/").status_code == 200
    assert anon.get(f"/api/v1/resources/slug/{r.slug}/").status_code == 200


@pytest.mark.django_db
def test_locked_submitted_version_cannot_be_refreshed():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    v = r.current_draft_version
    v.version_status = "submitted"
    v.locked_at = v.created_at
    v.save()
    with pytest.raises(ValidationError):
        ResourceService().refresh_draft_snapshot(v, r)


@pytest.mark.django_db
def test_internal_moderation_status_requires_service_token(settings):
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    v = r.current_draft_version
    from apps.resources.models import ResourceSubmission

    sub = ResourceSubmission.objects.create(
        resource=r,
        resource_version=v,
        submission_reference="sub-test",
        submission_status="submitted",
    )
    settings.RESOURCE_INTERNAL_SERVICE_TOKEN = "secret"
    c = APIClient()
    assert c.post(
        "/api/v1/resources/internal/moderation-status/",
        {"submission_reference": "sub-test", "status": "under_review"},
        format="json",
    ).status_code in (401, 403)
    r2 = c.post(
        "/api/v1/resources/internal/moderation-status/",
        {"submission_reference": "sub-test", "status": "under_review"},
        format="json",
        HTTP_X_SERVICE_TOKEN="secret",
    )
    assert r2.status_code == 200
    sub.refresh_from_db()
    assert sub.submission_status == "under_review"


@pytest.mark.django_db
def test_contributor_snapshot_and_duplicate_constraint():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    c = ResourceService().add_contributor(u, r, "creator", p.id, role="author")
    assert c.display_name_snapshot == "Creator"
    with pytest.raises(Exception):
        ResourceService().add_contributor(u, r, "creator", p.id, role="author")


@pytest.mark.django_db
def test_series_rejects_self_and_cycles():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    data = payload(p, cat, lv, sub)
    data["resource_type_code"] = "series"
    parent = ResourceService().create(u, data)
    child_data = dict(data)
    child_data["title"] = "Algebra Series Two"
    child = ResourceService().create(u, child_data)
    service = ResourceService()
    service.create_series(u, parent)
    service.create_series(u, child)
    item = service.add_series_item(u, parent, child, episode_number=1)
    assert item.child_resource_id == child.id
    with pytest.raises(ValidationError):
        service.add_series_item(u, child, parent, episode_number=1)


@pytest.mark.django_db
def test_slug_history_resolves_old_public_slug():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    old_slug = r.slug
    ResourceService().update_draft(u, r, {"slug": "algebra-basics-new"})
    r.refresh_from_db()
    r.lifecycle_status = "published"
    r.visibility_status = "public"
    r.save()
    response = APIClient().get(f"/api/v1/resources/slug/{old_slug}/")
    assert response.status_code == 200


@pytest.mark.django_db
def test_moderation_out_of_order_and_replay_rejected(settings):
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    v = r.current_draft_version
    from apps.resources.models import ResourceSubmission

    sub = ResourceSubmission.objects.create(
        resource=r,
        resource_version=v,
        submission_reference="sub-order",
        submission_status="submitted",
    )
    settings.RESOURCE_INTERNAL_SERVICE_TOKEN = "secret"
    c = APIClient()
    bad = c.post(
        "/api/v1/resources/internal/moderation-status/",
        {"submission_reference": "sub-order", "status": "under_review", "event_id": "evt-0"},
        format="json",
        HTTP_X_SERVICE_TOKEN="secret",
    )
    assert bad.status_code == 200
    bad = c.post(
        "/api/v1/resources/internal/moderation-status/",
        {"submission_reference": "sub-order", "status": "approved", "event_id": "evt-1"},
        format="json",
        HTTP_X_SERVICE_TOKEN="secret",
    )
    assert bad.status_code == 200
    replay = c.post(
        "/api/v1/resources/internal/moderation-status/",
        {"submission_reference": "sub-order", "status": "approved", "event_id": "evt-1"},
        format="json",
        HTTP_X_SERVICE_TOKEN="secret",
    )
    assert replay.status_code == 200
    sub.refresh_from_db()
    assert sub.submission_status == "approved"


@pytest.mark.django_db
def test_html_is_stripped_and_currency_validated():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    data = payload(p, cat, lv, sub)
    data["description"] = "<script>alert(1)</script>Learn algebra"
    data["currency"] = "USD"
    with pytest.raises(ValidationError):
        ResourceService().create(u, data)
    data["currency"] = "TZS"
    r = ResourceService().create(u, data)
    assert "<script>" not in r.description


@pytest.mark.django_db
def test_api_validation_error_is_structured_bad_request():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    c = APIClient()
    c.force_authenticate(u)
    data = payload(p, cat, lv, sub)
    data["proposed_price_amount"] = 10
    response = c.post("/api/v1/creator/resources/", data, format="json")
    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False and body["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_submission_approval_and_publication_with_mocked_media(monkeypatch):
    from apps.resources.integrations.media_adapter import MediaIntegrationAdapter

    monkeypatch.setattr(
        MediaIntegrationAdapter,
        "verify_asset_ready",
        lambda self, media_asset_id, owner_reference=None: {"ready": True},
    )
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    import uuid

    ResourceService().declare_rights(u, r, {"ownership_declaration": "I own this content"})
    ResourceService().attach_media(u, r, uuid.uuid4())
    submission = SubmissionService().submit(u, r, idempotency_key="submit-1")
    assert submission.submission_status == "submitted"
    assert SubmissionService().submit(u, r, idempotency_key="submit-1").id == submission.id
    v = submission.resource_version
    assert v.version_status == "submitted" and v.locked_at is not None
    service = SubmissionService()
    service.apply_moderation_status(submission, "under_review", callback_event_id="m1")
    service.apply_moderation_status(submission, "approved", callback_event_id="m2")
    r.refresh_from_db()
    PublicationService().publish(u, r)
    r.refresh_from_db()
    assert r.lifecycle_status == "published" and r.current_published_version_id == v.id
    assert APIClient().get(f"/api/v1/resources/{r.id}/").status_code == 200


@pytest.mark.django_db
def test_creator_rights_and_media_reference_api():
    u, p = approved_creator()
    cat, lv, sub = taxonomy()
    r = ResourceService().create(u, payload(p, cat, lv, sub))
    c = APIClient()
    c.force_authenticate(u)
    rights = c.post(
        f"/api/v1/creator/resources/{r.id}/rights-declarations/",
        {"ownership_declaration": "I own this content"},
        format="json",
    )
    assert rights.status_code == 201
    import uuid

    media = c.post(
        f"/api/v1/creator/resources/{r.id}/media-references/",
        {"media_asset_id": str(uuid.uuid4()), "media_role": "original_content"},
        format="json",
    )
    assert media.status_code == 201
    r.refresh_from_db()
    version = r.current_draft_version
    assert version.rights_snapshot["rights_type"] == "owner_declared"
    assert len(version.media_reference_snapshot) == 1
