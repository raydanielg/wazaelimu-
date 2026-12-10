import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.common.exceptions import DomainError
from apps.core.models import FeatureFlag
from apps.entitlements.models import Entitlement, EntitlementPermission
from apps.identity.models import User
from apps.media_management.models import MediaAsset, StorageObject
from apps.media_management.services import MediaDeliveryService
from apps.reader_player.models import (
    LearningProgress,
    PlayerSession,
    ProgressEvent,
)
from apps.reader_player.services.download import DownloadAuthorizationService
from apps.reader_player.services.player import PlayerSessionService
from apps.reader_player.services.reader import ReaderSessionService
from apps.resources.models import (
    Resource,
    ResourceMediaReference,
    ResourceTypeDefinition,
    ResourceVersion,
)


@pytest.fixture
def reader_case(db):
    user = User.objects.create_user(
        email=f"reader-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    other = User.objects.create_user(
        email=f"reader-other-{uuid.uuid4().hex}@example.com",
        password="Test-password-123",
        account_status="active",
        is_verified=True,
    )
    resource_type, _ = ResourceTypeDefinition.objects.get_or_create(
        code="reader-player-ebook", defaults={"name": "Ebook"}
    )
    resource = Resource.objects.create(
        owner_type="creator",
        owner_id=uuid.uuid4(),
        resource_type=resource_type,
        title="Reader Test Book",
        slug=f"reader-{uuid.uuid4().hex}",
        lifecycle_status="published",
        visibility_status="public",
    )
    version = ResourceVersion.objects.create(
        resource=resource,
        version_number=1,
        title_snapshot=resource.title,
        version_status="published",
        published_at=timezone.now(),
    )
    resource.current_published_version = version
    resource.save(update_fields=("current_published_version", "updated_at"))
    asset = MediaAsset.objects.create(
        owner_type="resource",
        owner_reference=resource.pk,
        asset_type="ebook",
        original_filename="book.pdf",
        display_filename="book.pdf",
        detected_mime_type="application/pdf",
        file_extension="pdf",
        file_size_bytes=100,
        checksum_value="reader-test-checksum",
        security_status="clean",
        processing_status="completed",
        lifecycle_status="ready",
        metadata={"page_count": 40},
    )
    storage_object = StorageObject.objects.create(
        media_asset=asset,
        private_object_key=f"private/{uuid.uuid4().hex}.pdf",
        object_role="original",
        size_bytes=100,
    )
    asset.primary_storage_object_id = storage_object.pk
    asset.save(update_fields=("primary_storage_object_id", "updated_at"))
    ResourceMediaReference.objects.create(
        resource_version=version,
        media_asset_id=asset.pk,
        media_role="original_content",
    )
    entitlement = Entitlement.objects.create(
        owner=user,
        resource_id=resource.pk,
        resource_version_id=version.pk,
        source_order_id=uuid.uuid4(),
        source_order_item_id=uuid.uuid4(),
        source_order_reference=f"ORD-{uuid.uuid4().hex[:16]}",
        source_order_item_reference=f"ITEM-{uuid.uuid4().hex[:12]}",
        source_payment_attempt_reference=f"PAY-{uuid.uuid4().hex[:24]}",
        grant_source="purchase",
        scope_type="account",
        scope_reference_id=user.pk,
        status="active",
        valid_from=timezone.now() - timedelta(minutes=1),
        granted_at=timezone.now(),
        activated_at=timezone.now(),
    )
    EntitlementPermission.objects.create(
        entitlement=entitlement, access_type="read", enabled=True
    )
    FeatureFlag.objects.create(
        name="Entitlements",
        key="entitlements.enabled",
        is_enabled=True,
        rollout_percentage=100,
        default_value=False,
    )
    cache.clear()
    return {
        "user": user,
        "other": other,
        "resource": resource,
        "version": version,
        "asset": asset,
        "storage_object": storage_object,
        "entitlement": entitlement,
    }


@pytest.mark.django_db
def test_pdf_reader_session_issues_module10_token_and_persists_progress(reader_case):
    service = ReaderSessionService()
    session, progress, page_count, delivery = service.start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    assert session.session_status == "active"
    assert page_count == 40
    assert progress.last_position == Decimal("1")
    assert reader_case["storage_object"].private_object_key not in str(delivery)
    asset, storage_object, token_data = MediaDeliveryService().resolve_token(
        delivery["token"], user=reader_case["user"], include_payload=True
    )
    assert asset.pk == reader_case["asset"].pk
    assert storage_object.pk == reader_case["storage_object"].pk
    assert token_data["role"] == "read"

    updated = service.record_progress(
        user=reader_case["user"],
        session_id=session.pk,
        event_id=uuid.uuid4(),
        sequence_number=1,
        page=12,
        expected_progress_version=0,
    )
    assert updated.last_position == Decimal("12")
    assert updated.progress_version == 1
    assert ProgressEvent.objects.count() == 1


@pytest.mark.django_db
def test_progress_replay_is_idempotent_and_conflicts_do_not_overwrite(reader_case):
    service = ReaderSessionService()
    session, _, _, _ = service.start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    event_id = uuid.uuid4()
    first = service.record_progress(
        user=reader_case["user"],
        session_id=session.pk,
        event_id=event_id,
        sequence_number=1,
        page=8,
        expected_progress_version=0,
    )
    duplicate = service.record_progress(
        user=reader_case["user"],
        session_id=session.pk,
        event_id=event_id,
        sequence_number=1,
        page=8,
        expected_progress_version=0,
    )
    assert duplicate.progress_version == first.progress_version == 1
    with pytest.raises(DomainError) as conflict:
        service.record_progress(
            user=reader_case["user"],
            session_id=session.pk,
            event_id=event_id,
            sequence_number=1,
            page=9,
            expected_progress_version=0,
        )
    assert conflict.value.code == "PROGRESS_EVENT_CONFLICT"
    assert LearningProgress.objects.get().last_position == Decimal("8")


@pytest.mark.django_db
def test_reader_rejects_out_of_range_and_cross_device_stale_progress(reader_case):
    service = ReaderSessionService()
    session, _, _, _ = service.start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    with pytest.raises(DomainError) as invalid:
        service.record_progress(
            user=reader_case["user"],
            session_id=session.pk,
            event_id=uuid.uuid4(),
            sequence_number=1,
            page=41,
            expected_progress_version=0,
        )
    assert invalid.value.code == "PROGRESS_POSITION_INVALID"
    service.record_progress(
        user=reader_case["user"],
        session_id=session.pk,
        event_id=uuid.uuid4(),
        sequence_number=1,
        page=20,
        expected_progress_version=0,
    )
    second_session, _, _, _ = service.start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
        device_reference="second-device",
    )
    with pytest.raises(DomainError) as stale:
        service.record_progress(
            user=reader_case["user"],
            session_id=second_session.pk,
            event_id=uuid.uuid4(),
            sequence_number=1,
            page=2,
            expected_progress_version=0,
        )
    assert stale.value.code == "PROGRESS_VERSION_CONFLICT"
    assert LearningProgress.objects.get().last_position == Decimal("20")


@pytest.mark.django_db
def test_delivery_token_and_reader_session_fail_after_entitlement_revocation(reader_case):
    service = ReaderSessionService()
    session, _, _, delivery = service.start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    reader_case["entitlement"].status = "revoked"
    reader_case["entitlement"].save(update_fields=("status", "updated_at"))
    with pytest.raises(DomainError):
        service.get_for_user(user=reader_case["user"], session_id=session.pk)
    with pytest.raises(PermissionDenied):
        MediaDeliveryService().resolve_token(delivery["token"], user=reader_case["user"])


@pytest.mark.django_db
def test_download_requires_download_permission_not_read_permission(reader_case):
    with pytest.raises(DomainError) as denied:
        DownloadAuthorizationService().authorize(
            user=reader_case["user"],
            resource_id=reader_case["resource"].pk,
            resource_version_id=reader_case["version"].pk,
        )
    assert denied.value.status_code == 403


@pytest.mark.django_db
def test_video_player_fails_closed_without_real_media_provider(reader_case):
    asset = reader_case["asset"]
    asset.asset_type = "video"
    asset.file_extension = "mp4"
    asset.detected_mime_type = "video/mp4"
    asset.save(
        update_fields=(
            "asset_type",
            "file_extension",
            "detected_mime_type",
            "updated_at",
        )
    )
    EntitlementPermission.objects.create(
        entitlement=reader_case["entitlement"], access_type="stream", enabled=True
    )
    result = PlayerSessionService().configuration(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    assert result["playback_available"] is False
    with pytest.raises(DomainError) as unavailable:
        PlayerSessionService().start(
            user=reader_case["user"],
            resource_id=reader_case["resource"].pk,
            resource_version_id=reader_case["version"].pk,
        )
    assert unavailable.value.code == "VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE"
    assert PlayerSession.objects.get().session_status == "failed"


@pytest.mark.django_db
def test_reader_session_api_is_owner_scoped(reader_case):
    bootstrap_rbac()
    grant_role(reader_case["user"], "student_customer")
    grant_role(reader_case["other"], "student_customer")
    cache.clear()
    session, _, _, _ = ReaderSessionService().start(
        user=reader_case["user"],
        resource_id=reader_case["resource"].pk,
        resource_version_id=reader_case["version"].pk,
    )
    client = APIClient()
    client.force_authenticate(user=reader_case["user"])
    owner = client.get(f"/api/v1/reader/sessions/{session.pk}/")
    assert owner.status_code == 200
    client.force_authenticate(user=reader_case["other"])
    other = client.get(f"/api/v1/reader/sessions/{session.pk}/")
    assert other.status_code == 404
