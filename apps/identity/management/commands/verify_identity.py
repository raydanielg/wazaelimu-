from django.core.management.base import BaseCommand
from django.db import connection

from apps.identity.models import AuthSession, OTPChallenge, RefreshTokenRecord, SecurityEvent, User


class Command(BaseCommand):
    help = "Verify identity database tables and basic integrity prerequisites."

    def handle(self, *args, **options):
        tables = set(connection.introspection.table_names())
        required = {
            "identity_user",
            "identity_otpchallenge",
            "identity_authsession",
            "identity_refreshtokenrecord",
            "identity_passwordresetgrant",
            "identity_mfadevice",
            "identity_recoverycode",
            "identity_securityevent",
            "identity_trusteddevice",
        }
        missing = sorted(required - tables)
        if missing:
            self.stderr.write(self.style.ERROR("Missing identity tables: " + ", ".join(missing)))
            raise SystemExit(1)
        self.stdout.write(
            self.style.SUCCESS(
                "Identity verification passed: "
                f"users={User.objects.count()} otps={OTPChallenge.objects.count()} "
                f"sessions={AuthSession.objects.count()} refresh_records={RefreshTokenRecord.objects.count()} "
                f"security_events={SecurityEvent.objects.count()}"
            )
        )
