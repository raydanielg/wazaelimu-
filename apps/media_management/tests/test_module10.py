# ruff: noqa
import base64
import hashlib
import io
import uuid
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.test import APIClient

from apps.access_control.bootstrap import bootstrap_rbac
from apps.access_control.tests.conftest import grant_role
from apps.creators.models import CreatorProfile
from apps.identity.tests.conftest import create_verified_user, unique_email
from apps.media_management.bootstrap import bootstrap_media_management
from apps.media_management.models import (
    MediaAsset,
    MediaProcessingJob,
    MediaQuarantineRecord,
    UploadSession,
)
from apps.media_management.services import (
    MediaDeliveryService,
    ProcessingService,
    ScanningService,
    UploadService,
)
from apps.resources.integrations.media_adapter import MediaIntegrationAdapter


@pytest.fixture(autouse=True)
def boot(db, settings, tmp_path):
    cache.clear()
    settings.MEDIA_STORAGE_ROOT = str(tmp_path / "media")
    settings.MEDIA_SCANNER_PROVIDER = "development_eicar"
    bootstrap_rbac()
    bootstrap_media_management()
    yield
    cache.clear()


def approved_creator(email=None):
    u = create_verified_user(email=email or unique_email("mediacreator"))
    grant_role(u, "creator")
    p = CreatorProfile.objects.create(
        user=u,
        public_creator_name="Media Creator",
        verification_status="verified",
        application_status="approved",
        operational_status="active",
    )
    cache.clear()
    return u, p


def png_bytes(width=32, height=32):
    from PIL import Image

    img = Image.new("RGB", (width, height), color=(255, 100, 0))
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def pdf_bytes(pages=2):
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def b64(data):
    return base64.b64encode(data).decode()


def initiate(u, p, filename="cover.png", data=None, asset_type="image", mime=""):
    data = data if data is not None else png_bytes()
    return UploadService().initiate(
        u,
        {
            "owner_type": "creator",
            "owner_reference": str(p.id),
            "filename": filename,
            "asset_type": asset_type,
            "file_size_bytes": len(data),
            "declared_mime_type": mime,
            "expected_checksum": hashlib.sha256(data).hexdigest(),
            "idempotency_key": "up-1",
        },
    ), data


def complete_upload(u, session, data):
    service = UploadService()
    service.upload_part(u, session, 1, b64(data), hashlib.sha256(data).hexdigest())
    session.refresh_from_db()
    return service.complete(u, session)


@pytest.mark.django_db
def test_bootstrap_permissions_profiles_idempotent():
    count = bootstrap_media_management()
    assert count["permissions"] >= 20
    again = bootstrap_media_management()
    assert again["profiles"] == count["profiles"]


@pytest.mark.django_db
def test_upload_initiation_idempotent_and_owner_validated():
    u, p = approved_creator()
    s1, data = initiate(u, p)
    s2 = UploadService().initiate(
        u,
        {
            "owner_type": "creator",
            "owner_reference": str(p.id),
            "filename": "cover.png",
            "asset_type": "image",
            "file_size_bytes": len(data),
            "expected_checksum": hashlib.sha256(data).hexdigest(),
            "idempotency_key": "up-1",
        },
    )
    assert s1.id == s2.id
    other = create_verified_user(email=unique_email("intruder"))
    with pytest.raises(Exception):
        UploadService().require_owner(other, s1)


@pytest.mark.django_db
def test_png_upload_completes_scans_and_generates_thumbnail():
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    assert asset.security_status == "clean"
    assert asset.lifecycle_status == "ready"
    assert asset.processing_status == "completed"
    assert asset.metadata["width"] == 32
    assert asset.renditions.filter(rendition_type="thumbnail", processing_status="ready").exists()
    assert asset.primary_storage_object_id
    assert MediaIntegrationAdapter().verify_asset_ready(asset.id)["ready"] is True


@pytest.mark.django_db
def test_duplicate_part_and_duplicate_completion_are_idempotent():
    u, p = approved_creator()
    s, data = initiate(u, p)
    service = UploadService()
    part1 = service.upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    part2 = service.upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    assert part1.id == part2.id
    asset1 = service.complete(u, s)
    asset2 = service.complete(u, s)
    assert asset1.id == asset2.id


@pytest.mark.django_db
def test_conflicting_duplicate_part_rejected():
    u, p = approved_creator()
    s, data = initiate(u, p)
    service = UploadService()
    service.upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    with pytest.raises(ValidationError):
        service.upload_part(u, s, 1, b64(png_bytes(16, 16)))


@pytest.mark.django_db
def test_checksum_mismatch_rejected_and_no_asset_created():
    u, p = approved_creator()
    s, data = initiate(u, p)
    UploadService().upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    # Corrupt the declared expectation after initiation to simulate final mismatch detection.
    s.expected_checksum = "0" * 64
    s.save(update_fields=("expected_checksum",))
    with pytest.raises(ValidationError):
        UploadService().complete(u, s)
    assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_spoofed_extension_signature_rejected():
    u, p = approved_creator()
    data = b"not actually a png"
    s, _ = initiate(u, p, filename="fake.png", data=data)
    UploadService().upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    with pytest.raises(ValidationError):
        UploadService().complete(u, s)
    assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_eicar_fixture_is_quarantined_and_not_ready():
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    u, p = approved_creator()
    s, _ = initiate(u, p, filename="scan.png", data=eicar)
    UploadService().upload_part(u, s, 1, b64(eicar), hashlib.sha256(eicar).hexdigest())
    # This fixture intentionally fails signature validation before scanning; use txt supplementary for scan path.
    with pytest.raises(ValidationError):
        UploadService().complete(u, s)

    s2 = UploadService().initiate(
        u,
        {
            "owner_type": "creator",
            "owner_reference": str(p.id),
            "filename": "scan.txt",
            "asset_type": "supplementary_file",
            "file_size_bytes": len(eicar),
            "expected_checksum": hashlib.sha256(eicar).hexdigest(),
        },
    )
    UploadService().upload_part(u, s2, 1, b64(eicar), hashlib.sha256(eicar).hexdigest())
    asset = UploadService().complete(u, s2)
    assert asset.security_status == "infected"
    assert asset.lifecycle_status == "quarantined"
    assert MediaQuarantineRecord.objects.filter(
        media_asset=asset, quarantine_status="active"
    ).exists()
    assert MediaIntegrationAdapter().verify_asset_ready(asset.id)["ready"] is False


@pytest.mark.django_db
def test_scanner_unavailable_fails_closed(settings):
    settings.MEDIA_SCANNER_PROVIDER = "unavailable"
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    assert asset.security_status in {"unavailable", "failed"}
    assert asset.lifecycle_status != "ready"
    assert MediaIntegrationAdapter().verify_asset_ready(asset.id)["ready"] is False


@pytest.mark.django_db
def test_pdf_upload_extracts_page_metadata():
    data = pdf_bytes(3)
    u, p = approved_creator()
    s, _ = initiate(u, p, filename="lesson.pdf", data=data, asset_type="document")
    asset = complete_upload(u, s, data)
    assert asset.lifecycle_status == "ready"
    assert asset.metadata["page_count"] == 3


@pytest.mark.django_db
def test_corrupt_pdf_processing_fails_and_not_ready():
    data = b"%PDF-1.4\ntruncated-corrupt"
    u, p = approved_creator()
    s, _ = initiate(u, p, filename="broken.pdf", data=data, asset_type="document")
    asset = complete_upload(u, s, data)
    assert asset.processing_status == "failed"
    assert asset.lifecycle_status != "ready"


@pytest.mark.django_db
def test_video_upload_fails_closed_without_configured_processor():
    data = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    u, p = approved_creator()
    s, _ = initiate(u, p, filename="lesson.mp4", data=data, asset_type="video")
    asset = complete_upload(u, s, data)
    assert asset.asset_type == "video"
    assert asset.processing_status == "unsupported"
    assert asset.lifecycle_status != "ready"


@pytest.mark.django_db
def test_preview_token_and_delivery_do_not_expose_storage_key():
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    rendition = asset.renditions.get(rendition_type="thumbnail")
    result = MediaDeliveryService().issue_access(
        u, asset, role="thumbnail", rendition_id=rendition.id
    )
    assert "private_object_key" not in result
    response = APIClient().get(result["delivery_url"])
    assert response.status_code == 200
    assert b"assets/" not in b"".join(response.streaming_content)


@pytest.mark.django_db
def test_protected_original_delivery_denied_to_creator_owner():
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    with pytest.raises(Exception):
        MediaDeliveryService().issue_access(u, asset, role="original")


@pytest.mark.django_db
def test_expired_upload_cannot_accept_parts():
    u, p = approved_creator()
    s, data = initiate(u, p)
    s.expires_at = timezone.now() - timedelta(seconds=1)
    s.save(update_fields=("expires_at",))
    with pytest.raises(ValidationError):
        UploadService().upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())
    s.refresh_from_db()
    assert s.status == "expired"


@pytest.mark.django_db
def test_cancelled_upload_rejects_writes():
    u, p = approved_creator()
    s, data = initiate(u, p)
    UploadService().cancel(u, s)
    with pytest.raises(ValidationError):
        UploadService().upload_part(u, s, 1, b64(data), hashlib.sha256(data).hexdigest())


@pytest.mark.django_db
def test_creator_api_upload_workflow_and_private_fields():
    u, p = approved_creator()
    data = png_bytes()
    c = APIClient()
    c.force_authenticate(u)
    payload = {
        "owner_type": "creator",
        "owner_reference": str(p.id),
        "filename": "cover.png",
        "asset_type": "image",
        "file_size_bytes": len(data),
        "expected_checksum": hashlib.sha256(data).hexdigest(),
        "idempotency_key": "api-1",
    }
    r = c.post("/api/v1/media/uploads/", payload, format="json")
    assert r.status_code == 201, r.content
    upload = r.json()["data"]
    assert "private_staging_key" not in upload
    pr = c.post(
        f"/api/v1/media/uploads/{upload['id']}/parts/",
        {"part_number": 1, "data": b64(data), "checksum": hashlib.sha256(data).hexdigest()},
        format="json",
    )
    assert pr.status_code == 201, pr.content
    cr = c.post(f"/api/v1/media/uploads/{upload['id']}/complete/", {}, format="json")
    assert cr.status_code == 201, cr.content
    asset = cr.json()["data"]
    assert asset["lifecycle_status"] == "ready"
    preview = c.get(f"/api/v1/media/assets/{asset['id']}/preview/")
    assert preview.status_code == 200
    assert "token" in preview.json()["data"]


@pytest.mark.django_db
def test_cross_owner_asset_api_denied():
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    other = create_verified_user(email=unique_email("mediaother"))
    c = APIClient()
    c.force_authenticate(other)
    response = c.get(f"/api/v1/media/assets/{asset.id}/")
    assert response.status_code in (403, 404)


@pytest.mark.django_db
def test_module09_submission_accepts_verified_media_asset():
    from apps.education_structure.bootstrap import bootstrap_education_structure
    from apps.education_structure.models import EducationLevel, ResourceCategory, Subject
    from apps.resources.bootstrap import bootstrap_resources
    from apps.resources.services import ResourceService, SubmissionService

    bootstrap_education_structure()
    bootstrap_resources()
    u, p = approved_creator()
    s, data = initiate(u, p, filename="lesson.pdf", data=pdf_bytes(1), asset_type="document")
    asset = complete_upload(u, s, data)
    cat = ResourceCategory.objects.create(name="Books", code="books")
    lv = EducationLevel.objects.create(code="primary", name="Primary")
    sub = Subject.objects.create(code="science", canonical_name="Science")
    resource = ResourceService().create(
        u,
        {
            "owner_type": "creator",
            "owner_id": str(p.id),
            "resource_type_code": "ebook",
            "title": "Media Integrated Lesson",
            "description": "Lesson",
            "primary_category_id": str(cat.id),
            "education_level_id": str(lv.id),
            "primary_subject_id": str(sub.id),
            "pricing_mode": "free",
            "proposed_price_amount": 0,
        },
    )
    ResourceService().declare_rights(u, resource, {"ownership_declaration": "I own this content"})
    ResourceService().attach_media(u, resource, asset.id)
    submission = SubmissionService().submit(u, resource, idempotency_key="media-submit-1")
    assert submission.submission_status == "submitted"


@pytest.mark.django_db
def test_provider_webhook_signature_replay_and_deduplication(settings):
    import hashlib
    import hmac
    import json
    import time

    settings.MEDIA_PROVIDER_WEBHOOK_SECRETS = {"video-provider": "whsec"}
    payload = {
        "event_id": "evt-1",
        "event_type": "video.processed",
        "asset_reference": "abc",
        "token": "redact",
    }
    body = json.dumps(payload, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    sig = "sha256=" + hmac.new(b"whsec", ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    c = APIClient()
    bad = c.generic(
        "POST",
        "/api/v1/media/webhooks/video-provider/",
        body,
        content_type="application/json",
        HTTP_X_MEDIA_SIGNATURE="bad",
        HTTP_X_MEDIA_TIMESTAMP=ts,
    )
    assert bad.status_code in (401, 403)
    good = c.generic(
        "POST",
        "/api/v1/media/webhooks/video-provider/",
        body,
        content_type="application/json",
        HTTP_X_MEDIA_SIGNATURE=sig,
        HTTP_X_MEDIA_TIMESTAMP=ts,
    )
    assert good.status_code == 200, good.content
    replay = c.generic(
        "POST",
        "/api/v1/media/webhooks/video-provider/",
        body,
        content_type="application/json",
        HTTP_X_MEDIA_SIGNATURE=sig,
        HTTP_X_MEDIA_TIMESTAMP=ts,
    )
    assert replay.status_code == 200
    assert replay.json()["data"]["duplicate"] is True
    tampered = c.generic(
        "POST",
        "/api/v1/media/webhooks/video-provider/",
        body,
        content_type="application/json",
        HTTP_X_MEDIA_SIGNATURE=sig,
        HTTP_X_MEDIA_TIMESTAMP=str(int(time.time()) + 1),
    )
    assert tampered.status_code in (401, 403)
    from apps.media_management.models import MediaProviderEvent

    event = MediaProviderEvent.objects.get(provider_event_id="evt-1")
    assert event.signature_verified is True
    assert "token" not in event.safe_payload


@pytest.mark.django_db
def test_multipart_interrupted_upload_resumes_and_completes(settings):
    settings.MEDIA_UPLOAD_CHUNK_SIZE = 100
    u, p = approved_creator()
    data = png_bytes(80, 80)
    assert len(data) > 100
    s, _ = initiate(u, p, data=data)
    assert s.expected_part_count > 1
    service = UploadService()
    chunks = [data[i : i + 100] for i in range(0, len(data), 100)]
    service.upload_part(u, s, 1, b64(chunks[0]), hashlib.sha256(chunks[0]).hexdigest())
    s.refresh_from_db()
    assert s.status == "uploading" and s.received_part_count == 1
    # Resume is represented by the same durable session and accepts later parts.
    for idx, chunk in enumerate(chunks[1:], start=2):
        service.upload_part(u, s, idx, b64(chunk), hashlib.sha256(chunk).hexdigest())
    asset = service.complete(u, s)
    assert asset.file_size_bytes == len(data)
    assert asset.checksum_value == hashlib.sha256(data).hexdigest()
    assert asset.lifecycle_status == "ready"


@pytest.mark.django_db
def test_active_upload_quota_enforced(settings):
    settings.MEDIA_MAX_ACTIVE_UPLOADS_PER_USER = 1
    u, p = approved_creator()
    initiate(u, p)
    with pytest.raises(ValidationError):
        UploadService().initiate(
            u,
            {
                "owner_type": "creator",
                "owner_reference": str(p.id),
                "filename": "second.png",
                "asset_type": "image",
                "file_size_bytes": 1000,
            },
        )


@pytest.mark.django_db
def test_admin_protected_original_delivery_and_expired_token(settings):
    from django.utils import timezone

    from apps.identity.models import AuthSession
    from apps.identity.tests.conftest import auth_client_for

    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    admin = create_verified_user(email=unique_email("mediaadmin"))
    grant_role(admin, "administrator")
    client, _tokens = auth_client_for(admin)
    session = AuthSession.objects.filter(user=admin).order_by("-created_at").first()
    session.mfa_verified_at = timezone.now()
    session.save(update_fields=("mfa_verified_at",))
    cache.clear()
    response = client.post(
        f"/api/v1/media/assets/{asset.id}/access/", {"role": "original"}, format="json"
    )
    assert response.status_code == 201, response.content
    token = response.json()["data"]["token"]
    download = client.get(f"/api/v1/media/delivery/{token}/")
    assert download.status_code == 200
    settings.MEDIA_DELIVERY_TOKEN_SECONDS = -1
    denied = client.get(f"/api/v1/media/delivery/{token}/")
    assert denied.status_code in (401, 403)


@pytest.mark.django_db
def test_declared_mime_mismatch_is_rejected(settings):
    settings.MEDIA_SCANNER_PROVIDER = "development_eicar"
    u, p = approved_creator()
    payload = png_bytes()
    s, data = initiate(
        u,
        p,
        filename="image.png",
        asset_type="image",
        mime="application/pdf",
    )
    UploadService().upload_part(u, s, 1, base64.b64encode(payload).decode())
    s.refresh_from_db()
    with pytest.raises(Exception, match="MIME|mime"):
        UploadService().complete(u, s)


@pytest.mark.django_db
def test_processing_job_is_idempotent_and_bounded(settings):
    settings.MEDIA_SCANNER_PROVIDER = "development_eicar"
    u, p = approved_creator()
    s, data = initiate(u, p)
    asset = complete_upload(u, s, data)
    initial_jobs = MediaProcessingJob.objects.filter(media_asset=asset).count()
    ProcessingService().process_asset(asset)
    assert MediaProcessingJob.objects.filter(media_asset=asset).count() == initial_jobs


@pytest.mark.django_db
def test_idempotency_key_conflict_is_rejected():
    u, p = approved_creator()
    initiate(u, p)
    with pytest.raises(ValidationError, match="conflicts"):
        UploadService().initiate(
            u,
            {
                "owner_type": "creator",
                "owner_reference": str(p.id),
                "filename": "different.png",
                "asset_type": "image",
                "file_size_bytes": 100,
                "idempotency_key": "up-1",
            },
        )


@pytest.mark.django_db
def test_unsupported_checksum_algorithm_is_rejected():
    u, p = approved_creator()
    with pytest.raises(ValidationError, match="sha256"):
        UploadService().initiate(
            u,
            {
                "owner_type": "creator",
                "owner_reference": str(p.id),
                "filename": "cover.png",
                "asset_type": "image",
                "file_size_bytes": 100,
                "checksum_algorithm": "md5",
            },
        )
