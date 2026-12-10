from celery import shared_task
from django.utils import timezone

from apps.reader_player.models import PlayerSession, ReaderSession


@shared_task(name="reader_player.expire_idle_sessions")
def expire_idle_sessions_task():
    now = timezone.now()
    readers = ReaderSession.objects.filter(
        session_status__in=("active", "paused"), expires_at__lte=now
    )
    players = PlayerSession.objects.filter(
        session_status__in=("created", "active", "paused", "interrupted"),
        expires_at__lte=now,
    )
    reader_count = readers.update(session_status="expired", closed_at=now)
    player_count = players.update(
        session_status="expired",
        ended_at=now,
        termination_reason="idle_timeout",
    )
    return {"reader_sessions_expired": reader_count, "player_sessions_expired": player_count}
