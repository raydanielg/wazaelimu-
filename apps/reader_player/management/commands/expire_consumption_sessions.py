from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.reader_player.models import PlayerSession, ReaderSession


class Command(BaseCommand):
    help = "Expire idle reader/player sessions; defaults to a dry run."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        now = timezone.now()
        readers = ReaderSession.objects.filter(
            session_status__in=("active", "paused"), expires_at__lte=now
        )
        players = PlayerSession.objects.filter(
            session_status__in=("created", "active", "paused", "interrupted"),
            expires_at__lte=now,
        )
        counts = {
            "readers": readers.count(),
            "players": players.count(),
        }
        if options["apply"]:
            readers.update(session_status="expired", closed_at=now)
            players.update(
                session_status="expired",
                ended_at=now,
                termination_reason="idle_timeout",
            )
            self.stdout.write(
                self.style.SUCCESS(
                    f"expired {counts['readers']} reader and {counts['players']} player sessions"
                )
            )
        else:
            self.stdout.write(
                f"dry-run: {counts['readers']} reader and {counts['players']} player sessions would expire"
            )
