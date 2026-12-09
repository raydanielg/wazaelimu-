from django.core.management.base import BaseCommand

from apps.identity.services.session_service import SessionService


class Command(BaseCommand):
    help = "Mark expired active authentication sessions as expired."

    def handle(self, *args, **options):
        count = SessionService().expire_sessions()
        self.stdout.write(self.style.SUCCESS(f"Expired {count} sessions."))
