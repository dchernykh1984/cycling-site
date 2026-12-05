"""How long rides wait for a service: Strava's request limits as its answers report them, intervals.icu asking to wait.

Strava counts the site's requests against an overall limit and a read limit, each a quarter of an hour's and a day's,
and says in every answer how far each has gone (``X-RateLimit-Usage`` against ``X-RateLimit-Limit``,
``X-ReadRateLimit-Usage`` against ``X-ReadRateLimit-Limit``: "15 minutes, day"). Past STRAVA_LIMIT_SHARE of any of the
four, the rides' sending -- uploads and the questions how they went -- waits until that window starts anew: a quarter
of an hour's at :00, :15, :30 and :45, a day's at midnight UTC (developers.strava.com/docs/rate-limits). The rest
stays for signing in with Strava and the live segments (the maintainer, 2026-12-05: a sports school sending a hundred
rides each must not lock everyone else out of Strava). intervals.icu reports nothing of the kind: its "too many
requests" holds its rides back until the background sender's next round.
"""

from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import Service, ServicePause

_QUARTER_MIN = 15
_STRAVA_LIMITS = (("X-RateLimit-Usage", "X-RateLimit-Limit"), ("X-ReadRateLimit-Usage", "X-ReadRateLimit-Limit"))


def paused_until(service: str) -> datetime | None:
    """When the service's rides may go again; None when they may now."""
    pause = ServicePause.objects.filter(service=service, until__gt=timezone.now()).first()
    return pause.until if pause else None


def pause(service: str, until: datetime) -> None:
    """Hold the service's rides back until ``until``, or longer if they are held already: a pause is only ever made
    longer, in one statement, so two threads noting two windows at once keep the longer (review, 2026-12-06)."""
    _pause, made = ServicePause.objects.get_or_create(service=service, defaults={"until": until})
    if not made:
        ServicePause.objects.filter(service=service, until__lt=until).update(until=until)


def _pair(value) -> tuple[int, int] | None:
    """A header's "quarter, day" as two numbers; None for anything else."""
    parts = value.split(",") if isinstance(value, str) else []
    if len(parts) != 2 or not all(part.strip().isdecimal() for part in parts):
        return None
    return int(parts[0]), int(parts[1])


def _windows(now: datetime) -> tuple[datetime, datetime]:
    """When the quarter of an hour and the day under way end, by Strava's clock (UTC)."""
    now = now.astimezone(UTC)
    quarter = now.replace(minute=now.minute - now.minute % _QUARTER_MIN, second=0, microsecond=0)
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return quarter + timedelta(minutes=_QUARTER_MIN), day + timedelta(days=1)


def note_strava(headers) -> None:
    """Strava's word on its limits from an answer's headers: past the share of any, its rides wait for the window."""
    ends = _windows(timezone.now())
    until = None
    for usage_name, limit_name in _STRAVA_LIMITS:
        usage, limit = _pair(headers.get(usage_name)), _pair(headers.get(limit_name))
        if usage is None or limit is None:
            continue
        for used, allowed, end in zip(usage, limit, ends, strict=True):
            if allowed and used > allowed * settings.STRAVA_LIMIT_SHARE:
                until = max(until or end, end)
    if until is not None:
        pause(Service.STRAVA, until)


def hold_intervals() -> None:
    """intervals.icu asked to wait: its rides wait for the background sender's next round."""
    pause(Service.INTERVALS, timezone.now() + timedelta(seconds=settings.SERVICES_SEND_EVERY_S))
