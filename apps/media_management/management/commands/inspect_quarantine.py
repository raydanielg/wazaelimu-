from django.core.management.base import BaseCommand

from apps.media_management.models import MediaQuarantineRecord


class Command(BaseCommand):
    def handle(self, *args, **options):
        rows = [
            {
                "id": str(q.id),
                "asset": str(q.media_asset_id),
                "reason": q.reason_code,
                "classification": q.security_classification,
                "status": q.quarantine_status,
            }
            for q in MediaQuarantineRecord.objects.order_by("-created_at")[:100]
        ]
        self.stdout.write(str({"count": len(rows), "records": rows}))
