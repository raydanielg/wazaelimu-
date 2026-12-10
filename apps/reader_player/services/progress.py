from apps.common.exceptions import DomainError
from apps.entitlements.integrations.resources import ResourceIntegration
from apps.reader_player.integrations.entitlements import EntitlementAuthorization
from apps.reader_player.integrations.resources import ResourceConsumptionIntegration
from apps.reader_player.models import LearningProgress
from apps.resources.models import ResourceContributor


class ContinueLearningService:
    def __init__(self, *, authorization=None, resources=None, catalogue=None):
        self.authorization = authorization or EntitlementAuthorization()
        self.resources = resources or ResourceConsumptionIntegration()
        self.catalogue = catalogue or ResourceIntegration()

    def list_for_user(self, *, user, filters=None):
        filters = filters or {}
        query = LearningProgress.objects.filter(user=user).order_by(
            "-last_activity_at", "id"
        )
        content_type = filters.get("content_type")
        if content_type in {"ebook", "video"}:
            query = query.filter(content_type=content_type)
        if filters.get("completed") is True:
            query = query.filter(completed_at__isnull=False)
        elif filters.get("completed") is False:
            query = query.filter(completed_at__isnull=True)
        return query

    def summarize(self, *, user, progress):
        access_type = "read" if progress.content_type == "ebook" else "stream"
        decision = self.authorization.check(
            user=user,
            resource_id=progress.resource_id,
            resource_version_id=progress.resource_version_id,
            access_type=access_type,
        )
        availability = self.catalogue.availability(
            progress.resource_id, progress.resource_version_id
        )
        can_resume = bool(decision["allowed"] and availability["available"])
        blocked_reason = "" if can_resume else decision["reason_code"]
        if decision["allowed"] and not availability["available"]:
            blocked_reason = "RESOURCE_NOT_AVAILABLE"
        if can_resume and progress.content_type == "ebook":
            _, format_error = self.resources.reader_asset(
                resource_id=progress.resource_id,
                version_id=progress.resource_version_id,
            )
            if format_error:
                can_resume = False
                blocked_reason = format_error
        elif can_resume and progress.content_type == "video":
            can_resume = False
            blocked_reason = "VIDEO_PLAYBACK_PROVIDER_UNAVAILABLE"

        contributor = (
            ResourceContributor.objects.filter(resource_id=progress.resource_id)
            .order_by("display_order")
            .first()
        )
        return {
            "resource_id": str(progress.resource_id),
            "resource_version_id": str(progress.resource_version_id),
            "resource_title": availability["title"],
            "resource_type": availability["format"],
            "creator_display_name": contributor.display_name_snapshot if contributor else "",
            "thumbnail_reference": (
                str(availability["thumbnail_reference"])
                if availability["thumbnail_reference"]
                else None
            ),
            "content_type": progress.content_type,
            "last_position": str(progress.last_position),
            "position_unit": progress.position_unit,
            "completion_percentage": str(progress.completion_percentage),
            "last_opened_at": progress.last_opened_at,
            "last_activity_at": progress.last_activity_at,
            "completed_at": progress.completed_at,
            "progress_version": progress.progress_version,
            "session_status": self._session_status(progress),
            "resource_availability": availability["visibility_status"],
            "can_resume": can_resume,
            "resume_block_reason": blocked_reason,
        }

    def get_for_user(self, *, user, resource_id):
        progress = (
            LearningProgress.objects.filter(user=user, resource_id=resource_id)
            .order_by("-last_activity_at")
            .first()
        )
        if progress is None:
            raise DomainError("Learning progress was not found.", code="NOT_FOUND", status_code=404)
        return progress

    @staticmethod
    def _session_status(progress):
        from apps.reader_player.models import PlayerSession, ReaderSession

        model = ReaderSession if progress.last_session_type == "reader" else PlayerSession
        return (
            model.objects.filter(pk=progress.last_session_id, user=progress.user)
            .values_list("session_status", flat=True)
            .first()
            or "unknown"
        )
