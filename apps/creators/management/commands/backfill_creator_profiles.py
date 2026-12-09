from django.core.management.base import BaseCommand

from apps.access_control.models import Role, UserRoleAssignment
from apps.creators.models import CreatorProfile


class Command(BaseCommand):
    help = "Backfill missing CreatorProfile records for users already holding the creator role."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        role = Role.objects.filter(code="creator").first()
        if not role:
            self.stdout.write("creator role not found; nothing to backfill")
            return
        user_ids = UserRoleAssignment.objects.filter(role=role, status="active").values_list("user_id", flat=True).distinct()
        missing = [user_id for user_id in user_ids if not CreatorProfile.objects.filter(user_id=user_id).exists()]
        if not options["dry_run"]:
            for user_id in missing:
                assignment = UserRoleAssignment.objects.filter(role=role, user_id=user_id, status="active").select_related("user").first()
                CreatorProfile.objects.get_or_create(
                    user_id=user_id,
                    defaults={"public_creator_name": assignment.user.display_name or assignment.user.username, "application_status": "approved", "operational_status": "active"},
                )
        verb = "would create" if options["dry_run"] else "created"
        self.stdout.write(self.style.SUCCESS(f"Creator profile backfill complete: {verb} {len(missing)} profiles"))
