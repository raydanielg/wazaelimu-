import uuid

import pytest
from django.core.exceptions import ValidationError
from django.test import Client
from django.utils import timezone

from apps.common.exceptions import DomainError
from apps.moderation.models import TakedownCase
from apps.resources.models import (
    Resource,
    ResourceContributor,
    ResourceSlugHistory,
    ResourceTypeDefinition,
    ResourceVersion,
)
from apps.sharing_embedding.models import (
    EmbedConfigurationEvent,
    EmbedRuntimeSession,
)
from apps.sharing_embedding.services.domains import normalize_domain, normalize_origin
from apps.sharing_embedding.services.embed_code import EmbedCodeService
from apps.sharing_embedding.services.embedding import (
    EmbedConfigurationService,
    EmbedPolicyService,
)
from apps.sharing_embedding.services.sharing import ShareConfigurationService


@pytest.fixture
def public_resource(db):
    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="sharing-test-book", defaults={"name": "Book"}
    )
    resource = Resource.objects.create(
        owner_type="creator",
        owner_id=uuid.uuid4(),
        resource_type=resource_type,
        title="Public Learning Resource",
        slug=f"sharing-{uuid.uuid4().hex}",
        short_description="A public resource description",
        lifecycle_status="published",
        visibility_status="public",
    )
    version = ResourceVersion.objects.create(
        resource=resource,
        version_number=1,
        title_snapshot=resource.title,
        description_snapshot=resource.description,
        metadata_snapshot={"short_description": resource.short_description},
        version_status="published",
        published_at=timezone.now(),
    )
    resource.current_published_version = version
    resource.save(update_fields=("current_published_version", "updated_at"))
    ResourceContributor.objects.create(
        resource=resource,
        contributor_type="creator",
        contributor_id=uuid.uuid4(),
        display_name_snapshot="Public Creator",
    )
    return resource, version


@pytest.mark.django_db
def test_public_share_and_social_metadata_are_safe_and_canonical(public_resource, settings):
    resource, version = public_resource
    settings.SHARING_PUBLIC_BASE_URL = "https://learn.example"
    config = ShareConfigurationService().get_or_create(resource.pk)[1]
    config.default_share_title = "<script>Not code</script> Safe title"
    config.default_share_description = "  Public   description "
    config.save()
    social = ShareConfigurationService().social_metadata(resource.pk)
    assert social["og:title"] == "Not code Safe title"
    assert social["og:url"] == f"https://learn.example/resources/{resource.slug}"
    assert social["og:type"] == "website"
    assert "og:image" not in social
    assert version.pk == resource.current_published_version_id


@pytest.mark.django_db
def test_old_slug_resolves_to_current_canonical_url(public_resource, settings):
    resource, _ = public_resource
    settings.SHARING_PUBLIC_BASE_URL = "https://learn.example"
    old_slug = f"old-{uuid.uuid4().hex}"
    ResourceSlugHistory.objects.create(resource=resource, old_slug=old_slug)
    from apps.sharing_embedding.integrations.resources import ShareResourceIntegration

    resolved, metadata, legacy = ShareResourceIntegration().resolve_slug(old_slug)
    assert resolved.pk == resource.pk
    assert metadata["slug"] == resource.slug
    assert legacy is True


@pytest.mark.django_db
def test_share_disable_does_not_disable_public_embed_or_change_resource(public_resource):
    resource, _ = public_resource
    share = ShareConfigurationService().get_or_create(resource.pk)[1]
    ShareConfigurationService().update(
        resource_id=resource.pk, actor=None, data={"share_enabled": False}
    )
    share.refresh_from_db()
    with pytest.raises(DomainError) as denied:
        ShareConfigurationService().public_data(resource.pk)
    assert denied.value.code == "RESOURCE_NOT_PUBLIC"

    config = EmbedConfigurationService().update(
        resource_id=resource.pk,
        actor=None,
        data={"enabled": True, "embed_mode": "metadata_card"},
    )
    decision = EmbedPolicyService().evaluate(resource_id=resource.pk)
    assert decision["allowed"] is True
    assert config.embed_mode == "metadata_card"
    assert Resource.objects.get(pk=resource.pk).lifecycle_status == "published"
    assert share.share_enabled is False


@pytest.mark.django_db
def test_domain_allowlist_normalizes_and_enforces_exact_origin(public_resource):
    resource, _ = public_resource
    service = EmbedConfigurationService()
    config = service.get_or_create(resource.pk)
    service.add_domain(config=config, actor=None, domain="  Learn.Example. ")
    service.update(
        resource_id=resource.pk,
        actor=None,
        data={
            "enabled": True,
            "embed_mode": "domain_restricted",
            "domain_content_mode": "metadata_card",
        },
    )
    assert EmbedPolicyService().evaluate(
        resource_id=resource.pk, origin="https://learn.example"
    )["allowed"]
    denied = EmbedPolicyService().evaluate(
        resource_id=resource.pk, origin="https://evil.example"
    )
    assert denied["allowed"] is False
    assert denied["reason_code"] == "DOMAIN_NOT_ALLOWED"
    with pytest.raises(ValidationError):
        normalize_domain("*.example.com")
    with pytest.raises(ValidationError):
        normalize_domain("https://example.com/path")
    with pytest.raises(ValidationError):
        normalize_domain("127.0.0.1")
    with pytest.raises(ValidationError):
        normalize_origin("https://user:secret@learn.example/path")


@pytest.mark.django_db
def test_disabled_embed_denies_frame_and_admin_history_is_append_only(public_resource):
    resource, _ = public_resource
    config = EmbedConfigurationService().update(
        resource_id=resource.pk,
        actor=None,
        data={"enabled": True, "embed_mode": "metadata_card"},
    )
    client = Client()
    response = client.get(f"/api/v1/embed/resources/{resource.pk}/frame/")
    assert response.status_code == 200
    assert "frame-ancestors 'self' https:" in response["Content-Security-Policy"]
    assert "X-Frame-Options" not in response

    config.enabled = False
    config.embed_mode = "disabled"
    config.save()
    response = client.get(f"/api/v1/embed/resources/{resource.pk}/frame/")
    assert response.status_code == 404
    history = EmbedConfigurationEvent.objects.get()
    with pytest.raises(ValueError):
        history.delete()


@pytest.mark.django_db
def test_embed_code_has_no_credentials_or_private_media_url(public_resource, settings):
    resource, _ = public_resource
    settings.SHARING_EMBED_BASE_URL = "https://api.example"
    EmbedConfigurationService().update(
        resource_id=resource.pk,
        actor=None,
        data={"enabled": True, "embed_mode": "metadata_card"},
    )
    result = EmbedCodeService().generate(
        resource_id=resource.pk, title='Book "One" <script>alert(1)</script>'
    )
    assert result["embed_url"].startswith("https://api.example/api/v1/embed/resources/")
    assert "javascript:" not in result["iframe_code"]
    assert "storage" not in result["iframe_code"]
    assert "<script>" not in result["iframe_code"]
    assert "sandbox=" in result["iframe_code"]
    assert not EmbedRuntimeSession.objects.exists()


@pytest.mark.django_db
def test_public_api_hides_takedown_restricted_resource(public_resource):
    resource, _ = public_resource
    TakedownCase.objects.create(resource_id=resource.pk, restriction_status="restricted")
    response = Client().get(f"/api/v1/public/resources/{resource.pk}/share/")
    assert response.status_code == 404


def test_public_base_url_rejects_credentials_and_non_https_production(public_resource, settings):
    resource, _ = public_resource
    settings.ENVIRONMENT = "production"
    settings.SHARING_PUBLIC_BASE_URL = "http://user:pw@learn.example"
    with pytest.raises(DomainError) as invalid:
        ShareConfigurationService().public_data(resource.pk)
    assert invalid.value.code == "SHARING_BASE_URL_INVALID"
