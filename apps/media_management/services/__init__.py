import base64
import contextlib
import hashlib
import io
import logging
import uuid
import zipfile
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.creators.models import CreatorProfile, PublisherMembership, PublisherProfile
from apps.media_management.adapters.scanning.development import (
    DevelopmentEicarScanner,
    UnavailableScanner,
)
from apps.media_management.adapters.storage.local import LocalStorageAdapter
from apps.media_management.models import (
    MediaAccessAudit,
    MediaAsset,
    MediaEvent,
    MediaProcessingJob,
    MediaQuarantineRecord,
    MediaRendition,
    MediaScanResult,
    StorageObject,
    UploadPart,
    UploadSession,
)


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def media_event(actor, event_type, asset=None, upload=None, payload=None):
    return MediaEvent.objects.create(
        actor=actor,
        event_type=event_type,
        media_asset=asset,
        upload_session=upload,
        payload=payload or {},
    )


def audit_access(actor, asset, action, outcome, reason=""):
    return MediaAccessAudit.objects.create(
        actor=actor, media_asset=asset, action=action, outcome=outcome, reason=reason
    )


class MediaOwnershipService:
    def validate(self, actor, owner_type, owner_reference):
        if owner_type == "creator":
            profile = CreatorProfile.objects.filter(id=owner_reference).first()
            if not profile or profile.user_id != actor.id:
                raise PermissionDenied("Creator ownership is invalid.")
            if not (
                profile.application_status == "approved"
                and profile.operational_status == "active"
                and profile.verification_status == "verified"
            ):
                raise ValidationError("Creator is not eligible to upload media.")
            return profile
        if owner_type == "publisher":
            publisher = PublisherProfile.objects.filter(id=owner_reference).first()
            if not publisher or not (
                publisher.application_status == "approved"
                and publisher.operational_status == "active"
                and publisher.verification_status == "verified"
            ):
                raise ValidationError("Publisher is not eligible to upload media.")
            if not PublisherMembership.objects.filter(
                publisher=publisher,
                user=actor,
                status="active",
                membership_type__in=("owner", "manager", "editor", "authorized_representative"),
            ).exists():
                raise PermissionDenied("Actor is not authorized for this publisher.")
            return publisher
        raise ValidationError("Unsupported media owner type.")

    def owns(self, actor, asset):
        try:
            self.validate(actor, asset.owner_type, asset.owner_reference)
            return True
        except Exception:
            return False


class StorageService:
    def adapter(self, provider=None):
        provider = provider or getattr(settings, "MEDIA_STORAGE_PROVIDER", "local")
        if provider == "local":
            return LocalStorageAdapter()
        if provider == "s3":
            from apps.media_management.adapters.storage.s3_compatible import (
                S3CompatibleStorageAdapter,
            )

            return S3CompatibleStorageAdapter()
        raise ValidationError("Unsupported media storage provider.")


class FileValidationService:
    allowed_extensions = {
        "document": {"pdf"},
        "ebook": {"pdf", "epub"},
        "image": {"jpg", "jpeg", "png", "webp"},
        "cover": {"jpg", "jpeg", "png", "webp"},
        "preview": {"jpg", "jpeg", "png", "webp", "pdf", "mp4"},
        "video": {"mp4"},
        "audio": set(),  # audio launch formats are intentionally undecided
        "caption": {"vtt", "srt"},
        "transcript": {"txt", "pdf"},
        "supplementary_file": {
            "pdf",
            "txt",
        },  # archives remain disabled pending safe extraction controls
        "generated_document": {"pdf"},
        "other_configured_type": set(),
    }
    max_sizes = {
        "document": 100 * 1024 * 1024,
        "ebook": 150 * 1024 * 1024,
        "image": 25 * 1024 * 1024,
        "cover": 25 * 1024 * 1024,
        "preview": 50 * 1024 * 1024,
        "video": 2 * 1024 * 1024 * 1024,
        "audio": 250 * 1024 * 1024,
        "caption": 5 * 1024 * 1024,
        "transcript": 20 * 1024 * 1024,
        "supplementary_file": 100 * 1024 * 1024,
        "generated_document": 100 * 1024 * 1024,
        "other_configured_type": 10 * 1024 * 1024,
    }

    def extension(self, filename):
        return Path(filename or "").suffix.lower().lstrip(".")

    def validate_initiation(self, filename, asset_type, size):
        ext = self.extension(filename)
        if ext not in self.allowed_extensions.get(asset_type, set()):
            raise ValidationError("File extension is not approved for this asset type.")
        maximum = int(
            getattr(
                settings, "MEDIA_MAX_UPLOAD_SIZE", self.max_sizes.get(asset_type, 10 * 1024 * 1024)
            )
        )
        maximum = min(maximum, self.max_sizes.get(asset_type, maximum))
        if not size or int(size) <= 0 or int(size) > maximum:
            raise ValidationError("File size is missing or exceeds the configured limit.")
        return ext

    def detect_mime(self, head, ext):
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png"
        if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
            return "image/webp"
        if head.startswith(b"%PDF"):
            return "application/pdf"
        if len(head) >= 12 and head[4:8] == b"ftyp":
            return "video/mp4"
        if head.startswith(b"PK\x03\x04"):
            return "application/epub+zip" if ext == "epub" else "application/zip"
        if head.startswith(b"WEBVTT"):
            return "text/vtt"
        if ext in {"txt", "srt"}:
            return "text/plain"
        if ext == "mp3" and (head.startswith(b"ID3") or head[:2] == b"\xff\xfb"):
            return "audio/mpeg"
        return "application/octet-stream"

    def validate_completed_file(self, stream, asset_type, ext, declared_mime=""):
        head = stream.read(64)
        stream.seek(0)
        detected = self.detect_mime(head, ext)
        expected = {
            "jpg": {"image/jpeg"},
            "jpeg": {"image/jpeg"},
            "png": {"image/png"},
            "webp": {"image/webp"},
            "pdf": {"application/pdf"},
            "epub": {"application/epub+zip"},
            "mp4": {"video/mp4"},
            "vtt": {"text/vtt"},
            "srt": {"text/plain"},
            "txt": {"text/plain"},
            "zip": {"application/zip"},
        }.get(ext, set())
        if expected and detected not in expected:
            raise ValidationError("File signature does not match the approved extension.")
        if declared_mime:
            aliases = {
                "image/jpg": "image/jpeg",
                "application/x-vtt": "text/vtt",
                "text/plain": "text/plain",
            }
            declared = aliases.get(declared_mime.lower(), declared_mime.lower())
            comparable_detected = "text/plain" if detected == "text/vtt" else detected
            if declared != detected and declared != comparable_detected:
                raise ValidationError("Declared MIME type does not match detected file content.")
        if ext == "epub":
            try:
                stream.seek(0)
                with zipfile.ZipFile(stream) as archive:
                    if archive.open("mimetype").read(64) != b"application/epub+zip":
                        raise ValidationError("EPUB mimetype entry is invalid.")
                    if "META-INF/container.xml" not in archive.namelist():
                        raise ValidationError("EPUB container metadata is missing.")
            except ValidationError:
                raise
            except Exception as exc:
                raise ValidationError("EPUB structure is invalid or corrupt.") from exc
            finally:
                stream.seek(0)
        if asset_type in {"image", "cover"} and not detected.startswith("image/"):
            raise ValidationError("Image asset content is invalid.")
        if (
            asset_type in {"document", "ebook", "generated_document"}
            and ext == "pdf"
            and detected != "application/pdf"
        ):
            raise ValidationError("PDF asset content is invalid.")
        if asset_type == "video" and detected != "video/mp4":
            raise ValidationError("Only verifiable MP4 video uploads are currently accepted.")
        if ext in {"txt", "srt"}:
            try:
                stream.seek(0)
                text = stream.read().decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("Text media must be valid UTF-8.") from exc
            finally:
                stream.seek(0)
            forbidden_controls = [char for char in text if ord(char) < 32 and char not in "\r\n\t"]
            if forbidden_controls:
                raise ValidationError("Text media contains unsafe control characters.")
        return detected


class UploadService:
    def __init__(self):
        self.ownership = MediaOwnershipService()
        self.validation = FileValidationService()
        self.storage = StorageService()

    def initiate(self, actor, data):
        owner_type = data.get("owner_type", "creator")
        owner_reference = data.get("owner_reference") or data.get("owner_id")
        self.ownership.validate(actor, owner_type, owner_reference)
        idem = data.get("idempotency_key", "")
        filename = Path(data.get("filename") or "").name
        asset_type = data.get("asset_type", "document")
        size = int(data.get("file_size_bytes") or data.get("expected_file_size") or 0)
        purpose = data.get("purpose", "resource_content")
        checksum_algorithm = (data.get("checksum_algorithm") or "sha256").lower()
        expected_checksum = (data.get("expected_checksum") or "").lower()
        if checksum_algorithm != "sha256":
            raise ValidationError("Only sha256 upload checksums are currently supported.")
        if idem:
            existing = UploadSession.objects.filter(
                uploader_user=actor, idempotency_key=idem
            ).first()
            if existing:
                same_request = (
                    existing.original_filename == filename
                    and existing.asset_type == asset_type
                    and existing.expected_file_size == size
                    and existing.purpose == purpose
                    and existing.owner_type == owner_type
                    and str(existing.owner_reference) == str(owner_reference)
                    and existing.expected_checksum == expected_checksum
                )
                if not same_request:
                    raise ValidationError(
                        "Idempotency key conflicts with a different upload request."
                    )
                return existing
        active_uploads = UploadSession.objects.filter(
            uploader_user=actor,
            status__in=("initialized", "authorized", "uploading", "paused", "completing"),
            expires_at__gt=timezone.now(),
        ).count()
        if active_uploads >= int(getattr(settings, "MEDIA_MAX_ACTIVE_UPLOADS_PER_USER", 20)):
            raise ValidationError("Active upload quota exceeded.")
        if not filename:
            raise ValidationError("filename is required.")
        ext = self.validation.validate_initiation(filename, asset_type, size)
        if purpose not in {
            "resource_content",
            "cover",
            "preview",
            "evidence",
            "supplementary",
            "profile",
        }:
            raise ValidationError("Upload purpose is not configured.")
        provider = getattr(settings, "MEDIA_STORAGE_PROVIDER", "local")
        key = f"staging/uploads/{uuid.uuid4()}"
        adapter = self.storage.adapter(provider)
        ref = adapter.initialize_upload(key)
        chunk_size = int(getattr(settings, "MEDIA_UPLOAD_CHUNK_SIZE", 4 * 1024 * 1024))
        parts = max(1, (size + chunk_size - 1) // chunk_size)
        try:
            session = UploadSession.objects.create(
                uploader_user=actor,
                owner_type=owner_type,
                owner_reference=owner_reference,
                purpose=purpose,
                asset_type=asset_type,
                original_filename=filename,
                normalized_filename=slugify(Path(filename).stem)[:180] + "." + ext,
                declared_mime_type=data.get("declared_mime_type", ""),
                expected_file_size=size,
                expected_checksum=expected_checksum,
                checksum_algorithm=checksum_algorithm,
                storage_provider=provider,
                storage_upload_reference=ref.get("upload_reference", ""),
                private_staging_key=key,
                chunk_size=chunk_size,
                expected_part_count=parts,
                status="authorized",
                idempotency_key=idem,
                expires_at=timezone.now()
                + timedelta(hours=int(getattr(settings, "MEDIA_UPLOAD_SESSION_HOURS", 24))),
            )
        except IntegrityError:
            if not idem:
                raise
            session = UploadSession.objects.filter(
                uploader_user=actor, idempotency_key=idem
            ).first()
            if session:
                adapter.abort_upload(key, upload_id=ref.get("upload_reference", ""))
                return session
            raise
        media_event(
            actor, "media.upload.initialized", upload=session, payload={"asset_type": asset_type}
        )
        return session

    def require_owner(self, actor, session):
        if session.uploader_user_id != actor.id:
            self.ownership.validate(actor, session.owner_type, session.owner_reference)
        return session

    def _active(self, session):
        if session.status in {"completed", "cancelled", "expired", "failed"}:
            raise ValidationError("Upload session is not writable.")
        if session.expires_at <= timezone.now():
            session.status = "expired"
            session.save(update_fields=("status", "updated_at"))
            raise ValidationError("Upload session has expired.")

    def upload_part(self, actor, session, part_number, encoded_data, checksum=None):
        self.require_owner(actor, session)
        # Perform the expiry transition outside the write transaction so the
        # terminal state persists even when the write itself is rejected.
        session.refresh_from_db()
        self._active(session)
        part_number = int(part_number)
        if part_number < 1 or part_number > session.expected_part_count:
            raise ValidationError("Invalid upload part number.")
        try:
            data = base64.b64decode(encoded_data, validate=True)
        except Exception as exc:
            raise ValidationError("Chunk data must be valid base64.") from exc
        if not data or len(data) > session.chunk_size:
            raise ValidationError("Chunk is empty or exceeds the configured chunk size.")
        if part_number < session.expected_part_count and len(data) != session.chunk_size:
            raise ValidationError("Non-final chunks must use the negotiated chunk size.")
        digest = sha256_bytes(data)
        if checksum and checksum.lower() != digest:
            raise ValidationError("Chunk checksum mismatch.")

        # Serialize part writes for one session. Conflicting concurrent writes must not
        # overwrite provider/local chunk bytes after a different checksum was accepted.
        with transaction.atomic():
            session = UploadSession.objects.select_for_update().get(pk=session.pk)
            if session.status in {"completed", "cancelled", "expired", "failed"}:
                raise ValidationError("Upload session is not writable.")
            if session.expires_at <= timezone.now():
                raise ValidationError("Upload session has expired.")
            existing = UploadPart.objects.filter(
                upload_session=session, part_number=part_number
            ).first()
            if existing:
                if existing.checksum == digest and existing.actual_size == len(data):
                    return existing
                raise ValidationError("Conflicting duplicate upload part.")
            adapter = self.storage.adapter(session.storage_provider)
            write_kwargs = (
                {"upload_id": session.storage_upload_reference}
                if session.storage_provider == "s3"
                else {}
            )
            ref = adapter.write_part(session.private_staging_key, part_number, data, **write_kwargs)
            part = UploadPart.objects.create(
                upload_session=session,
                part_number=part_number,
                expected_size=session.chunk_size,
                actual_size=len(data),
                checksum=digest,
                provider_part_reference=ref.get("etag", ""),
                upload_status="verified",
                verified_at=timezone.now(),
            )
            session.received_part_count = session.parts.count()
            session.completed_bytes = sum(session.parts.values_list("actual_size", flat=True))
            session.status = "uploading"
            session.last_activity_at = timezone.now()
            session.save(
                update_fields=(
                    "received_part_count",
                    "completed_bytes",
                    "status",
                    "last_activity_at",
                    "updated_at",
                )
            )
        media_event(
            actor, "media.upload.progressed", upload=session, payload={"part_number": part_number}
        )
        return part

    def complete(self, actor, session):
        self.require_owner(actor, session)
        session.refresh_from_db()
        if session.status == "completed" and session.media_asset_id:
            return session.media_asset
        if session.expires_at <= timezone.now():
            session.status = "expired"
            session.save(update_fields=("status", "updated_at"))
            raise ValidationError("Upload session has expired.")
        parts = list(session.parts.order_by("part_number"))
        if len(parts) != session.expected_part_count or [p.part_number for p in parts] != list(
            range(1, session.expected_part_count + 1)
        ):
            raise ValidationError("Upload is incomplete.")

        # Claim completion with a short state transition. Large file assembly,
        # hashing and validation intentionally happen outside a database transaction.
        claim_statuses = ("initialized", "authorized", "uploading", "paused")
        claimed = UploadSession.objects.filter(
            pk=session.pk, status__in=claim_statuses, expires_at__gt=timezone.now()
        ).update(status="completing", last_activity_at=timezone.now(), updated_at=timezone.now())
        if not claimed:
            session.refresh_from_db()
            if session.status == "completed" and session.media_asset_id:
                return session.media_asset
            raise ValidationError("Upload completion is already in progress or not writable.")
        session.status = "completing"

        adapter = self.storage.adapter(session.storage_provider)
        asset_id = uuid.uuid4()
        final_key = f"assets/{asset_id}/original"
        try:
            if session.storage_provider == "s3":
                part_list = [
                    {"PartNumber": p.part_number, "ETag": p.provider_part_reference} for p in parts
                ]
                adapter.complete_upload(
                    session.private_staging_key, (session.storage_upload_reference, part_list)
                )
                adapter.copy_object(session.private_staging_key, final_key)
                meta = adapter.get_object_metadata(final_key)
                result = {"key": final_key, "size": meta["size"]}
            else:
                result = adapter.complete_upload(
                    session.private_staging_key, session.expected_part_count, final_key
                )
            if result["size"] != session.expected_file_size:
                raise ValidationError("Assembled file size does not match the declared size.")
            digest_builder = hashlib.sha256()
            with adapter.open_object(final_key) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest_builder.update(chunk)
            digest = digest_builder.hexdigest()
            if session.expected_checksum and session.expected_checksum != digest:
                raise ValidationError("Final file checksum mismatch.")
            ext = FileValidationService().extension(session.original_filename)
            with adapter.open_object(final_key) as stream:
                detected = FileValidationService().validate_completed_file(
                    stream, session.asset_type, ext, session.declared_mime_type
                )
        except Exception as exc:
            with contextlib.suppress(Exception):
                adapter.delete_object(final_key)
            session.status = "failed"
            session.failed_at = timezone.now()
            session.failure_code = exc.__class__.__name__[:80]
            session.save(update_fields=("status", "failed_at", "failure_code", "updated_at"))
            raise

        # Only metadata finalization is transactional; no large file processing or
        # provider calls occur while this short transaction is open.
        with transaction.atomic():
            asset = MediaAsset.objects.create(
                id=asset_id,
                owner_type=session.owner_type,
                owner_reference=session.owner_reference,
                uploaded_by_user=actor,
                asset_type=session.asset_type,
                original_filename=session.original_filename,
                display_filename=session.normalized_filename,
                detected_mime_type=detected,
                file_extension=ext,
                file_size_bytes=result["size"],
                checksum_value=digest,
                storage_provider=session.storage_provider,
                security_status="pending",
                processing_status="pending",
                lifecycle_status="validating",
            )
            obj = StorageObject.objects.create(
                media_asset=asset,
                storage_provider=session.storage_provider,
                private_object_key=final_key,
                object_role="original",
                size_bytes=result["size"],
                checksum=digest,
                storage_status="active",
                last_verified_at=timezone.now(),
            )
            asset.primary_storage_object_id = obj.id
            asset.save(update_fields=("primary_storage_object_id", "updated_at"))
            session.status = "completed"
            session.completed_at = timezone.now()
            session.detected_file_size = result["size"]
            session.detected_mime_type = detected
            session.media_asset = asset
            session.save()
        with contextlib.suppress(Exception):
            if session.storage_provider == "s3":
                adapter.delete_object(session.private_staging_key)
            else:
                adapter.abort_upload(session.private_staging_key)
        media_event(actor, "media.upload.completed", asset, session)
        media_event(actor, "media.asset.created", asset, session)
        if getattr(settings, "MEDIA_PROCESS_ASYNC", True):
            try:
                from apps.media_management.tasks import scan_media_asset_task

                scan_media_asset_task.delay(str(asset.id))
            except Exception:
                logging.getLogger(__name__).warning(
                    "Media scan task dispatch failed", extra={"media_asset_id": str(asset.id)}
                )
        else:
            ScanningService().scan_asset(asset)
            ProcessingService().process_asset(asset)
        asset.refresh_from_db()
        return asset

    @transaction.atomic
    def cancel(self, actor, session):
        self.require_owner(actor, session)
        if session.status in {"completed", "completing"}:
            raise ValidationError("Completed or completing uploads cannot be cancelled.")
        self.storage.adapter(session.storage_provider).abort_upload(
            session.private_staging_key, upload_id=session.storage_upload_reference
        )
        session.status = "cancelled"
        session.save(update_fields=("status", "updated_at"))
        media_event(actor, "media.upload.failed", upload=session, payload={"reason": "cancelled"})
        return session


class ScanningService:
    def scanner(self):
        provider = getattr(settings, "MEDIA_SCANNER_PROVIDER", "unavailable")
        if provider == "development_eicar":
            return DevelopmentEicarScanner()
        return UnavailableScanner()

    def scan_asset(self, asset):
        obj = StorageObject.objects.filter(id=asset.primary_storage_object_id).first()
        if not obj:
            raise ValidationError("Primary storage object is missing.")
        scanner = self.scanner()
        asset.security_status = "scanning"
        asset.save(update_fields=("security_status", "updated_at"))
        try:
            with (
                StorageService()
                .adapter(obj.storage_provider)
                .open_object(obj.private_object_key) as stream
            ):
                result = scanner.scan_stream(stream)
        except Exception:
            result = {"status": "failed", "result_code": "scanner_error", "bytes_scanned": 0}
        status = result.get("status", "failed")
        MediaScanResult.objects.create(
            media_asset=asset,
            scanner_name=scanner.scanner_name,
            scanner_version=scanner.scanner_version(),
            status=status,
            result_code=result.get("result_code", ""),
            completed_at=timezone.now(),
            safe_metadata={"bytes_scanned": result.get("bytes_scanned", 0)},
        )
        asset.security_status = status
        if status in {"infected", "suspicious"}:
            asset.lifecycle_status = "quarantined"
            asset.quarantined_at = timezone.now()
            MediaQuarantineRecord.objects.create(
                media_asset=asset,
                reason_code=result.get("result_code", "malware_detected"),
                security_classification=status,
            )
            media_event(None, "media.asset.quarantined", asset)
        elif status == "clean":
            media_event(None, "media.asset.scan.completed", asset)
        asset.save(
            update_fields=("security_status", "lifecycle_status", "quarantined_at", "updated_at")
        )
        return asset


class ProcessingService:
    def process_asset(self, asset):
        if asset.lifecycle_status == "quarantined" or asset.security_status != "clean":
            asset.processing_status = "pending"
            asset.save(update_fields=("processing_status", "updated_at"))
            return asset
        profile_code = self.profile_for(asset)
        job, created = MediaProcessingJob.objects.get_or_create(
            media_asset=asset,
            job_type="standard_processing",
            profile_code=profile_code,
            idempotency_key=f"standard-processing:{asset.id}",
            defaults={
                "state": "queued",
                "attempts": 0,
                "max_attempts": int(getattr(settings, "MEDIA_PROCESSING_MAX_ATTEMPTS", 3)),
            },
        )
        if not created and job.state == "completed" and asset.lifecycle_status == "ready":
            return asset
        if job.attempts >= job.max_attempts:
            job.state = "failed"
            job.error_code = "max_attempts_exceeded"
            job.safe_error_summary = "Processing retry limit was reached."
            job.save(update_fields=("state", "error_code", "safe_error_summary", "updated_at"))
            asset.processing_status = "failed"
            asset.save(update_fields=("processing_status", "updated_at"))
            return asset
        job.state = "running"
        job.attempts += 1
        job.started_at = timezone.now()
        job.completed_at = None
        job.failed_at = None
        job.error_code = ""
        job.safe_error_summary = ""
        job.save()
        asset.processing_status = "running"
        asset.lifecycle_status = "processing"
        asset.save(update_fields=("processing_status", "lifecycle_status", "updated_at"))
        try:
            if asset.asset_type in {
                "image",
                "cover",
                "preview",
            } and asset.detected_mime_type.startswith("image/"):
                self.process_image(asset)
            elif asset.file_extension == "pdf":
                self.process_pdf(asset)
            elif asset.asset_type == "video":
                raise ValidationError("video_processing_provider_unavailable")
            else:
                asset.processing_status = "not_required"
            if asset.processing_status not in {"failed", "unsupported"}:
                asset.processing_status = (
                    "completed" if asset.processing_status != "not_required" else "not_required"
                )
                asset.lifecycle_status = "ready"
            job.state = "completed"
            job.completed_at = timezone.now()
            media_event(None, "media.asset.ready", asset)
        except Exception as exc:
            asset.processing_status = "unsupported" if asset.asset_type == "video" else "failed"
            asset.lifecycle_status = "validating"
            job.state = "failed"
            job.failed_at = timezone.now()
            job.error_code = str(exc)[:100]
            job.safe_error_summary = "Media processing failed or processor unavailable."
            media_event(None, "media.asset.processing.failed", asset)
        job.save()
        asset.save()
        return asset

    def profile_for(self, asset):
        if asset.asset_type in {"image", "cover", "preview"}:
            return "image_thumbnail_standard"
        if asset.file_extension == "pdf":
            return "pdf_metadata_standard"
        if asset.asset_type == "video":
            return "video_hls_standard"
        return "none"

    def process_image(self, asset):
        from PIL import Image

        obj = StorageObject.objects.get(id=asset.primary_storage_object_id)
        adapter = StorageService().adapter(obj.storage_provider)
        with adapter.open_object(obj.private_object_key) as stream:
            image = Image.open(stream)
            image.verify()
        with adapter.open_object(obj.private_object_key) as stream:
            image = Image.open(stream)
            image.load()
            max_pixels = int(getattr(settings, "MEDIA_IMAGE_MAX_PIXELS", 80_000_000))
            if image.width * image.height > max_pixels:
                raise ValidationError("Image exceeds maximum pixel count.")
            asset.metadata.update(
                {"width": image.width, "height": image.height, "format": image.format}
            )
            thumb = image.copy()
            thumb.thumbnail((512, 512))
            output = io.BytesIO()
            fmt = "JPEG" if asset.detected_mime_type == "image/jpeg" else "PNG"
            if fmt == "JPEG" and thumb.mode not in {"RGB", "L"}:
                thumb = thumb.convert("RGB")
            thumb.save(output, fmt, quality=85)
            data = output.getvalue()
        key = f"assets/{asset.id}/renditions/thumbnail-{uuid.uuid4().hex}.{'jpg' if fmt == 'JPEG' else 'png'}"
        adapter.write_object(key, data)
        sobj = StorageObject.objects.create(
            media_asset=asset,
            storage_provider=obj.storage_provider,
            private_object_key=key,
            object_role="thumbnail",
            size_bytes=len(data),
            checksum=sha256_bytes(data),
            storage_status="active",
            last_verified_at=timezone.now(),
        )
        MediaRendition.objects.create(
            media_asset=asset,
            rendition_type="thumbnail",
            profile_code="image_thumbnail_standard",
            storage_object=sobj,
            mime_type="image/jpeg" if fmt == "JPEG" else "image/png",
            width=thumb.width,
            height=thumb.height,
            file_size_bytes=len(data),
            checksum=sha256_bytes(data),
            processing_status="ready",
        )
        asset.processing_status = "completed"

    def process_pdf(self, asset):
        from pypdf import PdfReader

        obj = StorageObject.objects.get(id=asset.primary_storage_object_id)
        adapter = StorageService().adapter(obj.storage_provider)
        with adapter.open_object(obj.private_object_key) as stream:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise ValidationError("Encrypted PDFs are not accepted by the current policy.")
            pages = len(reader.pages)
            if pages > int(getattr(settings, "MEDIA_PDF_MAX_PAGES", 2000)):
                raise ValidationError("PDF exceeds maximum page count.")
            asset.metadata.update({"page_count": pages})
        asset.processing_status = "completed"


class MediaAccessPolicy:
    def can_read_asset(self, actor, asset):
        return MediaOwnershipService().owns(actor, asset)

    def can_access_original(self, actor, asset, trusted_authorization=False):
        # Upload ownership is intentionally insufficient for protected delivery.
        # Future Entitlements/Reader services must authorize paid content access.
        # A trusted internal authorization or explicit protected-delivery permission
        # may authorize controlled operational delivery.
        return bool(trusted_authorization)


class MediaDeliveryService:
    token_salt = "media-management-delivery"  # noqa: S105 - signing salt, not a credential

    def issue_access(
        self,
        actor,
        asset,
        role="original",
        rendition_id=None,
        context=None,
        resource_id=None,
        resource_version_id=None,
    ):
        if asset.lifecycle_status != "ready" or asset.security_status != "clean":
            audit_access(actor, asset, "delivery.denied", "denied", "asset_not_ready")
            raise PermissionDenied("Media asset is not ready for delivery.")
        if MediaQuarantineRecord.objects.filter(
            media_asset=asset, quarantine_status="active"
        ).exists():
            audit_access(actor, asset, "delivery.denied", "denied", "quarantined")
            raise PermissionDenied("Quarantined media cannot be delivered.")
        from apps.media_management.adapters.entitlements import EntitlementsDeliveryAdapter

        entitlement_decision = EntitlementsDeliveryAdapter().authorize(
            user=actor,
            asset=asset,
            role=role,
            resource_id=resource_id,
            resource_version_id=resource_version_id,
        ) if role in {"original", "download", "stream", "video", "audio", "embed", "read"} else {
            "mapped": False
        }
        if entitlement_decision.get("mapped") and not entitlement_decision.get("allowed"):
            audit_access(actor, asset, "delivery.denied", "denied", entitlement_decision["reason_code"])
            raise PermissionDenied("Resource entitlement does not authorize this delivery.")
        if role == "read" and not entitlement_decision.get("mapped"):
            audit_access(actor, asset, "delivery.denied", "denied", "resource_entitlement_required")
            raise PermissionDenied("Inline reading requires resource entitlement authorization.")
        obj = None
        if role in {"original", "download", "read"}:
            trusted = False
            if not entitlement_decision.get("mapped"):
                from apps.notifications.adapters.authorization.module_03_adapter import (
                    Module03AuthorizationAdapter,
                )

                trusted = Module03AuthorizationAdapter().has_permission(
                    actor, "media.assets.protected_delivery", context
                )
            if not entitlement_decision.get("allowed") and not MediaAccessPolicy().can_access_original(
                actor, asset, trusted
            ):
                audit_access(actor, asset, "delivery.denied", "denied", "protected_original")
                raise PermissionDenied(
                    "Protected original delivery requires trusted entitlement authorization."
                )
            obj = StorageObject.objects.get(id=asset.primary_storage_object_id)
        else:
            rendition = (
                asset.renditions.filter(id=rendition_id, processing_status="ready").first()
                if rendition_id
                else asset.renditions.filter(rendition_type=role, processing_status="ready").first()
            )
            if not rendition or not rendition.storage_object:
                raise ValidationError("Requested rendition is not ready.")
            if not entitlement_decision.get("mapped") and not MediaAccessPolicy().can_read_asset(actor, asset):
                audit_access(actor, asset, "delivery.denied", "denied", "not_owner")
                raise PermissionDenied("You are not authorized for this media asset.")
            obj = rendition.storage_object
        payload = {
            "asset_id": str(asset.id),
            "object_id": str(obj.id),
            "user_id": str(actor.id),
            "role": role,
            "resource_id": str(entitlement_decision.get("resource_id") or ""),
            "resource_version_id": str(entitlement_decision.get("resource_version_id") or ""),
            "protected_entitlement": bool(entitlement_decision.get("mapped")),
        }
        token = signing.dumps(payload, salt=self.token_salt)
        audit_access(actor, asset, "delivery.issued", "allowed", role)
        media_event(actor, "media.delivery.issued", asset, payload={"role": role})
        return {
            "token": token,
            "expires_seconds": int(getattr(settings, "MEDIA_DELIVERY_TOKEN_SECONDS", 300)),
            "delivery_url": f"/api/v1/media/delivery/{token}/",
        }

    def resolve_token(self, token, user=None, context=None, include_payload=False):
        try:
            payload = signing.loads(
                token,
                salt=self.token_salt,
                max_age=int(getattr(settings, "MEDIA_DELIVERY_TOKEN_SECONDS", 300)),
            )
        except signing.BadSignature as exc:
            raise PermissionDenied("Media delivery token is invalid or expired.") from exc
        if user is not None and payload.get("user_id") != str(user.id):
            raise PermissionDenied("Media delivery token belongs to a different user.")
        obj = StorageObject.objects.filter(id=payload["object_id"], storage_status="active").first()
        asset = MediaAsset.objects.filter(id=payload["asset_id"]).first()
        if (
            not obj
            or not asset
            or asset.lifecycle_status != "ready"
            or asset.security_status != "clean"
        ):
            raise PermissionDenied("Media object is no longer deliverable.")
        if payload.get("protected_entitlement"):
            if user is None:
                from django.contrib.auth import get_user_model

                user = get_user_model().objects.filter(
                    pk=payload.get("user_id"),
                    is_active=True,
                    account_status="active",
                ).first()
            from apps.media_management.adapters.entitlements import EntitlementsDeliveryAdapter

            result = EntitlementsDeliveryAdapter().authorize(
                user=user,
                asset=asset,
                role=payload.get("role", "original"),
                resource_id=payload.get("resource_id"),
                resource_version_id=payload.get("resource_version_id"),
            )
            if not result.get("mapped") or not result.get("allowed"):
                raise PermissionDenied("Resource access is no longer authorized.")
        if include_payload:
            return asset, obj, payload
        return asset, obj
