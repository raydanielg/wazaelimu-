from django.core.management.base import BaseCommand

from apps.identity.services.verification_service import VerificationService


class Command(BaseCommand):
    help = "Mark expired pending OTP challenges as expired."

    def handle(self, *args, **options):
        count = VerificationService().expire_challenges()
        self.stdout.write(self.style.SUCCESS(f"Expired {count} OTP challenges."))
