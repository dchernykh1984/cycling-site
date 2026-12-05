"""The site's own sending of the rides that wait for a service (the maintainer, 2026-12-05): those saved before the
member connected it, those it refused, those its limits held back.

One thread in the site's process -- started by gunicorn as its worker begins (gunicorn.conf.py), so a migration, a
shell or a test starts none -- wakes every SERVICES_SEND_EVERY_S, and at once when a member connects a service or
sends again. Each round moves the tracks the database still holds to the disk (``trainer.tracks``), sends each
service's waiting rides, newest first, one at a time while its limits allow (``trainer.limits``), and asks Strava how
the uploads it is processing went. The queue is the database itself -- a ride with no upload, or a refused one with
tries left (``trainer.services.waiting``) -- so a restart, the nightly deploy's too, loses nothing: the next round
sends on.
"""

import logging
import threading
from collections.abc import Callable
from datetime import timedelta

from django.conf import settings
from django.db import close_old_connections, connection
from django.db.models import F, Q
from django.utils import timezone, translation

from . import alarms, intervals, limits, services, strava, tracks
from .models import IntervalsUpload, StravaUpload

logger = logging.getLogger(__name__)

# An upload Strava is still processing is asked about by the page that saved it at first (js/strava.js): the rounds
# ask about those older than this
_SETTLED_BY = timedelta(minutes=1)
# An upload Strava has said nothing final about for this long is asked about no more: a refusal, sent again -- Strava
# names a copy it has -- rather than a question spending the read limit every round (review, 2026-12-06)
_GIVEN_UP_AFTER = timedelta(days=1)
# A ride saved this recently is its saving request's to send (services.send_saved): a round taking it too would send
# it twice -- a second activity where a service keeps both (review, 2026-12-06)
_FRESH = timedelta(minutes=2)

# the rounds' lock in Postgres, one number the site uses for nothing else
_LOCK = 0x52494445  # "RIDE"

_wake = threading.Event()
_start = threading.Lock()
_running = False


def wake() -> None:
    """A round now rather than at the next wake-up; nothing where no thread runs (a shell, the tests)."""
    _wake.set()


def start() -> bool:
    """The background thread, once a process; False when it already runs."""
    global _running
    with _start:
        if _running:
            return False
        _running = True
    threading.Thread(target=_rounds, name="rides-to-services", daemon=True).start()
    return True


def _alone() -> bool:
    """This process holds the rounds' lock: a second gunicorn worker -- WEB_CONCURRENCY set past one -- would otherwise
    send the same rides at the same time (review, 2026-12-06). Postgres keeps it with the connection: one closed or
    lost lets it go."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [_LOCK])
        return bool(cursor.fetchone()[0])


def _let_go() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_unlock(%s)", [_LOCK])


def _rounds() -> None:
    while True:
        _wake.clear()
        try:
            if _alone():
                try:
                    run_once()
                finally:
                    _let_go()
        except Exception:
            alarms.report(logger, "round", "a round of sending rides to their services failed")
        finally:
            close_old_connections()
        _wake.wait(settings.SERVICES_SEND_EVERY_S)


def run_once() -> None:
    """One round, each step on its own: one that fails -- the disk gone for the tracks' move -- stops none of the
    others. A service the site does not offer now, its key gone from the settings say, is left alone: a grant it
    could not read would be dropped as revoked, and its members would have to connect again once the key is back."""
    steps: list[Callable[[], object]] = [tracks.move]
    if strava.available():
        steps += [lambda: _send(services.STRAVA, StravaUpload, strava.upload), _settle_strava]
    if intervals.available():
        steps += [lambda: _send(services.INTERVALS, IntervalsUpload, intervals.upload), _settle_intervals]
    for step in steps:
        try:
            step()
        except Exception:
            alarms.report(logger, "round", "a step of sending rides to their services failed")


def _send(service: str, upload_model, upload) -> None:
    """The service's waiting rides, newest first, while its limits let them go; a refused one counts a try more."""
    waiting = services.due(service)
    for ride in (
        waiting.filter(finished_at__lt=timezone.now() - _FRESH).select_related("user").order_by("-finished_at", "-pk")
    ):
        if limits.paused_until(service):
            return
        if not waiting.filter(pk=ride.pk).exists():
            continue  # sent meanwhile -- by its member's "Send again", say
        again = upload_model.objects.filter(ride=ride, status=upload_model.Status.FAILED).exists()
        try:
            with translation.override(ride.language or settings.LANGUAGE_CODE):  # the words of the page it was saved on
                sent = upload(ride)
            if sent is None:
                return  # its limits hold the rides back from here: no try spent
        except Exception:
            # a ride the site cannot send at all -- its file cannot be built -- is a refusal, tried as one is
            alarms.report(logger, f"send-{service}", "ride %s could not be sent to %s", ride.pk, service)
            upload_model.objects.update_or_create(
                ride=ride, defaults={"status": upload_model.Status.FAILED, "error": "The site could not send the ride"}
            )
        if again:
            # a try is spent by sending a refused ride again, whatever comes of it -- Strava mostly refuses later, in
            # its answer to how the upload went (review, 2026-12-06) -- and never by a service asking to wait
            upload_model.objects.filter(ride=ride).update(retries=F("retries") + 1)


def _settle_intervals() -> None:
    """A ride left "sending" -- the process restarted mid-way -- is a refusal, sent again a round later."""
    IntervalsUpload.objects.filter(
        status=IntervalsUpload.Status.SENDING, updated_at__lt=timezone.now() - _SETTLED_BY
    ).update(status=IntervalsUpload.Status.FAILED, error="The upload was cut off before intervals.icu answered")


def _settle_strava() -> None:
    """How the uploads Strava is processing went, for the rides whose pages no longer ask. One cut off before Strava
    answered -- the process restarted mid-way -- is a refusal, sent again: Strava names a copy it has (``_apply``)."""
    processing = StravaUpload.objects.filter(
        status=StravaUpload.Status.PROCESSING, updated_at__lt=timezone.now() - _SETTLED_BY
    )
    processing.filter(upload_id="").update(
        status=StravaUpload.Status.FAILED, error="The upload was cut off before Strava answered"
    )
    # given up only with the athlete it went to still the member's: one of another athlete is theirs (strava.refresh)
    silent = processing.filter(updated_at__lt=timezone.now() - _GIVEN_UP_AFTER).filter(
        Q(athlete_id=F("ride__user__strava_connection__athlete_id")) | Q(athlete_id__isnull=True)
    )
    StravaUpload.objects.filter(pk__in=silent.values("pk")).update(
        status=StravaUpload.Status.FAILED, error="Strava said nothing of the upload for a day"
    )
    for record in processing.exclude(upload_id="").select_related("ride"):
        if limits.paused_until(services.STRAVA):
            return
        strava.refresh(record)
