from datetime import UTC

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.common.pagination.standard import StandardResultsPagination
from apps.common.responses.standard import success_response
from apps.media_management.models import (
    MediaAsset,
    MediaProcessingJob,
    MediaQuarantineRecord,
    MediaRendition,
    MediaScanResult,
    StorageObject,
    UploadPart,
    UploadSession,
)
from apps.media_management.services import (
    MediaDeliveryService,
    MediaOwnershipService,
    ScanningService,
    StorageService,
    UploadService,
)
from apps.notifications.adapters.authorization.module_03_adapter import Module03AuthorizationAdapter


class EmptySerializer(serializers.Serializer):
    pass


class BaseMediaAPIView(APIView):
    serializer_class = EmptySerializer

    def get_serializer(self, *args, **kwargs):
        return self.serializer_class(*args, **kwargs)


def require(req, permission):
    if (
        not req.user
        or not req.user.is_authenticated
        or not Module03AuthorizationAdapter().has_permission(req.user, permission, req)
    ):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied("Permission denied.")


def paginate(req, qs, ser):
    p = StandardResultsPagination()
    return p.get_paginated_response(ser(p.paginate_queryset(qs, req), many=True).data)


class UploadSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadSession
        fields = (
            "id",
            "public_id",
            "owner_type",
            "owner_reference",
            "purpose",
            "asset_type",
            "original_filename",
            "declared_mime_type",
            "expected_file_size",
            "checksum_algorithm",
            "detected_file_size",
            "detected_mime_type",
            "upload_protocol",
            "chunk_size",
            "expected_part_count",
            "received_part_count",
            "completed_bytes",
            "status",
            "expires_at",
            "last_activity_at",
            "completed_at",
            "failure_code",
            "created_at",
            "updated_at",
        )


class UploadPartSerializer(serializers.ModelSerializer):
    class Meta:
        model = UploadPart
        fields = (
            "id",
            "part_number",
            "actual_size",
            "checksum",
            "upload_status",
            "received_at",
            "verified_at",
        )


class StorageObjectSafeSerializer(serializers.ModelSerializer):
    class Meta:
        model = StorageObject
        fields = (
            "id",
            "object_role",
            "size_bytes",
            "checksum",
            "storage_status",
            "last_verified_at",
        )


class RenditionSerializer(serializers.ModelSerializer):
    storage_object = StorageObjectSafeSerializer(read_only=True)

    class Meta:
        model = MediaRendition
        fields = (
            "id",
            "rendition_type",
            "profile_code",
            "storage_object",
            "mime_type",
            "width",
            "height",
            "duration_seconds",
            "bitrate",
            "codec",
            "file_size_bytes",
            "checksum",
            "processing_status",
            "created_at",
        )


class MediaAssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaAsset
        fields = (
            "id",
            "public_id",
            "owner_type",
            "owner_reference",
            "asset_type",
            "original_filename",
            "display_filename",
            "detected_mime_type",
            "file_extension",
            "file_size_bytes",
            "checksum_algorithm",
            "checksum_value",
            "security_status",
            "processing_status",
            "lifecycle_status",
            "metadata",
            "created_at",
            "updated_at",
            "quarantined_at",
        )


class ScanSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaScanResult
        fields = (
            "id",
            "scanner_name",
            "scanner_version",
            "status",
            "result_code",
            "scanned_at",
            "completed_at",
            "safe_metadata",
        )


class ProcessingJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = MediaProcessingJob
        fields = (
            "id",
            "job_type",
            "profile_code",
            "state",
            "attempts",
            "max_attempts",
            "error_code",
            "safe_error_summary",
            "created_at",
            "completed_at",
            "failed_at",
        )


class UploadsView(BaseMediaAPIView):
    serializer_class = UploadSessionSerializer

    def post(self, req):
        require(req, "media.upload.create")
        session = UploadService().initiate(req.user, req.data)
        return success_response(UploadSessionSerializer(session).data, status_code=201, request=req)

    def get(self, req):
        require(req, "media.upload.read_own")
        qs = UploadSession.objects.filter(uploader_user=req.user).order_by("-created_at")
        return paginate(req, qs, UploadSessionSerializer)


class UploadDetailView(BaseMediaAPIView):
    serializer_class = UploadSessionSerializer

    def obj(self, req, pk):
        s = get_object_or_404(UploadSession, pk=pk)
        UploadService().require_owner(req.user, s)
        require(req, "media.upload.read_own")
        return s

    def get(self, req, pk):
        return success_response(UploadSessionSerializer(self.obj(req, pk)).data, request=req)


class UploadPartsView(UploadDetailView):
    serializer_class = UploadPartSerializer

    def get(self, req, pk):
        return paginate(req, self.obj(req, pk).parts.order_by("part_number"), UploadPartSerializer)

    def post(self, req, pk):
        require(req, "media.upload.resume_own")
        session = self.obj(req, pk)
        part = UploadService().upload_part(
            req.user,
            session,
            req.data.get("part_number"),
            req.data.get("data", ""),
            req.data.get("checksum"),
        )
        return success_response(UploadPartSerializer(part).data, status_code=201, request=req)


class UploadCompleteView(UploadDetailView):
    serializer_class = MediaAssetSerializer

    def post(self, req, pk):
        require(req, "media.upload.resume_own")
        asset = UploadService().complete(req.user, self.obj(req, pk))
        return success_response(MediaAssetSerializer(asset).data, status_code=201, request=req)


class UploadResumeView(UploadDetailView):
    def post(self, req, pk):
        require(req, "media.upload.resume_own")
        session = self.obj(req, pk)
        if session.status in {"completed", "cancelled", "expired", "failed"}:
            raise serializers.ValidationError("Upload session cannot be resumed.")
        return success_response(UploadSessionSerializer(session).data, request=req)


class UploadCancelView(UploadDetailView):
    def post(self, req, pk):
        require(req, "media.upload.cancel_own")
        return success_response(
            UploadSessionSerializer(UploadService().cancel(req.user, self.obj(req, pk))).data,
            request=req,
        )


class AssetDetailView(BaseMediaAPIView):
    serializer_class = MediaAssetSerializer

    def obj(self, req, pk, permission="media.assets.read_own"):
        asset = get_object_or_404(MediaAsset, pk=pk)
        if not MediaOwnershipService().owns(req.user, asset):
            require(req, "media.assets.read_admin")
        else:
            require(req, permission)
        return asset

    def get(self, req, pk):
        return success_response(MediaAssetSerializer(self.obj(req, pk)).data, request=req)


class AssetStatusView(AssetDetailView):
    def get(self, req, pk):
        asset = self.obj(req, pk)
        return success_response(
            {
                "id": str(asset.id),
                "security_status": asset.security_status,
                "processing_status": asset.processing_status,
                "lifecycle_status": asset.lifecycle_status,
                "ready": asset.lifecycle_status == "ready" and asset.security_status == "clean",
            },
            request=req,
        )


class AssetRenditionsView(AssetDetailView):
    serializer_class = RenditionSerializer

    def get(self, req, pk):
        return paginate(
            req, self.obj(req, pk).renditions.order_by("-created_at"), RenditionSerializer
        )


class AssetAccessView(AssetDetailView):
    def post(self, req, pk):
        asset = self.obj(req, pk, permission="media.assets.preview")
        role = req.data.get("role", "original")
        if role == "original":
            require(req, "media.assets.protected_delivery")
        result = MediaDeliveryService().issue_access(
            req.user,
            asset,
            role=role,
            rendition_id=req.data.get("rendition_id"),
            context=req,
            resource_id=req.data.get("resource_id"),
            resource_version_id=req.data.get("resource_version_id"),
        )
        return success_response(result, status_code=201, request=req)


class AssetPreviewView(AssetDetailView):
    def get(self, req, pk):
        asset = self.obj(req, pk, permission="media.assets.preview")
        rendition = asset.renditions.filter(
            rendition_type="thumbnail", processing_status="ready"
        ).first()
        if not rendition:
            raise serializers.ValidationError("No approved preview rendition is available.")
        result = MediaDeliveryService().issue_access(
            req.user, asset, role="thumbnail", rendition_id=rendition.id
        )
        return success_response(result, request=req)


class AssetArchiveView(AssetDetailView):
    def post(self, req, pk):
        require(req, "media.assets.archive_own")
        asset = self.obj(req, pk)
        asset.lifecycle_status = "archived"
        asset.save(update_fields=("lifecycle_status", "updated_at"))
        return success_response(MediaAssetSerializer(asset).data, request=req)


class DeliveryView(BaseMediaAPIView):
    permission_classes = (AllowAny,)

    def get(self, req, token):
        # The token itself is user-bound; an authenticated request is preferred but
        # the cryptographic token is the delivery credential for media clients.
        asset, obj, payload = MediaDeliveryService().resolve_token(
            token,
            user=req.user if req.user.is_authenticated else None,
            context=req,
            include_payload=True,
        )
        adapter = StorageService().adapter(obj.storage_provider)
        fh = adapter.open_object(obj.private_object_key)
        response = FileResponse(
            fh,
            content_type=asset.detected_mime_type
            if obj.object_role == "original"
            else "application/octet-stream",
        )
        response["Content-Length"] = obj.size_bytes
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Disposition"] = content_disposition_header(
            as_attachment=payload.get("role") != "read",
            filename=asset.display_filename,
        )
        return response


class AdminAssetsView(BaseMediaAPIView):
    serializer_class = MediaAssetSerializer

    def get(self, req):
        require(req, "media.assets.read_admin")
        return paginate(req, MediaAsset.objects.order_by("-created_at"), MediaAssetSerializer)


class AdminJobsView(BaseMediaAPIView):
    serializer_class = ProcessingJobSerializer

    def get(self, req):
        require(req, "media.admin.read")
        return paginate(
            req, MediaProcessingJob.objects.order_by("-created_at"), ProcessingJobSerializer
        )


class AdminQuarantineView(BaseMediaAPIView):
    def get(self, req):
        require(req, "media.quarantine.read")
        qs = MediaQuarantineRecord.objects.select_related("media_asset").order_by("-created_at")
        data = [
            {
                "id": str(q.id),
                "media_asset_id": str(q.media_asset_id),
                "reason_code": q.reason_code,
                "security_classification": q.security_classification,
                "quarantine_status": q.quarantine_status,
                "quarantined_at": q.quarantined_at,
            }
            for q in qs[:100]
        ]
        return success_response(data, request=req)


class AdminRescanView(BaseMediaAPIView):
    serializer_class = MediaAssetSerializer

    def post(self, req, pk):
        require(req, "media.assets.rescan")
        asset = get_object_or_404(MediaAsset, pk=pk)
        asset = ScanningService().scan_asset(asset)
        if asset.security_status == "clean":
            from apps.media_management.tasks import process_media_asset_task

            process_media_asset_task.delay(str(asset.id))
            asset.refresh_from_db()
        return success_response(MediaAssetSerializer(asset).data, request=req)


class AdminQuarantineReleaseView(BaseMediaAPIView):
    def post(self, req, pk):
        require(req, "media.quarantine.release")
        q = get_object_or_404(MediaQuarantineRecord, pk=pk, quarantine_status="active")
        latest = q.media_asset.scan_results.order_by("-created_at").first()
        if not latest or latest.status != "clean":
            raise DjangoPermissionDenied(
                "Only assets with a verified clean rescan can be released."
            )
        q.quarantine_status = "released"
        q.released_by = req.user
        q.resolution_reason = req.data.get("reason", "")
        from django.utils import timezone

        q.released_at = timezone.now()
        q.save()
        asset = q.media_asset
        asset.lifecycle_status = "validating"
        asset.quarantined_at = None
        asset.save(update_fields=("lifecycle_status", "quarantined_at", "updated_at"))
        if asset.security_status == "clean":
            from apps.media_management.tasks import process_media_asset_task

            process_media_asset_task.delay(str(asset.id))
        return success_response({"released": True}, request=req)


class ProviderWebhookView(BaseMediaAPIView):
    permission_classes = (AllowAny,)

    def post(self, req, provider_code):
        import hashlib
        import hmac
        import json
        from datetime import datetime

        from django.conf import settings

        from apps.media_management.models import MediaProviderEvent

        secrets = getattr(settings, "MEDIA_PROVIDER_WEBHOOK_SECRETS", {}) or {}
        secret = secrets.get(provider_code, "")
        if not secret:
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Unknown media provider webhook.")
        signature = req.headers.get("X-Media-Signature", "")
        timestamp = req.headers.get("X-Media-Timestamp", "")
        signed_payload = timestamp.encode() + b"." + req.body
        expected = "sha256=" + hmac.new(secret.encode(), signed_payload, hashlib.sha256).hexdigest()
        try:
            event_time = datetime.fromtimestamp(int(timestamp), tz=UTC)
            age = abs((datetime.now(UTC) - event_time).total_seconds())
        except Exception:
            age = 999999
        if age > 300 or not hmac.compare_digest(signature, expected):
            from rest_framework.exceptions import PermissionDenied

            raise PermissionDenied("Invalid media provider webhook signature or timestamp.")
        payload = json.loads(req.body.decode() or "{}")
        event, created = MediaProviderEvent.objects.get_or_create(
            provider_code=provider_code,
            provider_event_id=payload.get("event_id", ""),
            defaults={
                "event_type": payload.get("event_type", ""),
                "asset_reference": payload.get("asset_reference", ""),
                "signature_verified": True,
                "event_timestamp": event_time,
                "safe_payload": {
                    k: v
                    for k, v in payload.items()
                    if k not in {"token", "secret", "signature", "url"}
                },
            },
        )
        return success_response(
            {"received": True, "duplicate": not created, "event_id": str(event.id)},
            status_code=200 if created else 200,
            request=req,
        )
