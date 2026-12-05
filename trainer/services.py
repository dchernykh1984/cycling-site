"""Where a member's rides go: Strava and intervals.icu, each connected or not (#471).

One home for what the profile card, the trainer page and the API all ask: which services the site
offers, which the member connected, the sending of a freshly saved ride -- to every service the
member connected, with no box to turn it off (the maintainer, 2026-12-05) -- and the rides that still wait
for a service: saved before it was connected, refused by it, held back by its limits. The site sends those
itself (``trainer.sending``). The services' own round trips live in ``trainer.strava`` and ``trainer.intervals``.
"""

from dataclasses import dataclass
from datetime import datetime

from django.conf import settings
from django.db.models import Q, QuerySet

from . import intervals, limits, strava
from .models import (
    IntervalsConnection,
    IntervalsUpload,
    RideTrack,
    Service,
    StravaConnection,
    StravaUpload,
    VirtualRide,
)

STRAVA = Service.STRAVA
INTERVALS = Service.INTERVALS
SERVICES = (STRAVA, INTERVALS)
QUEUED = "queued"


@dataclass(frozen=True)
class Queued:
    """A ride that waits for its service, shown as an upload is: the service takes it at ``until``, the end of its
    limits' pause, or -- none known -- at the background sender's next round."""

    until: datetime | None
    status: str = QUEUED
    activity_url: str = ""
    error: str = ""


def _connection(user, service: str) -> StravaConnection | IntervalsConnection | None:
    model = StravaConnection if service == STRAVA else IntervalsConnection
    return model.objects.filter(user=user).first()


def state(user) -> dict:
    """Each service as the member sees it: offered, connected, the athlete there."""
    out = {}
    for service, offered in ((STRAVA, strava.available()), (INTERVALS, intervals.available())):
        connection = _connection(user, service) if offered else None
        out[service] = {
            "available": offered,
            "connected": connection is not None,
            "athlete": connection.athlete_name if connection else "",
        }
    return out


def sendable(ride: VirtualRide) -> bool:
    """A ride a service can take: one with its track, not ridden on demo power."""
    return ride.power_source != VirtualRide.PowerSource.DEMO and RideTrack.objects.filter(ride=ride).exists()


def _sendable() -> QuerySet[VirtualRide]:
    return VirtualRide.objects.filter(track__isnull=False).exclude(power_source=VirtualRide.PowerSource.DEMO)


def _connected(service: str) -> Q:
    if service == STRAVA:
        return Q(user__strava_connection__isnull=False)
    return Q(user__intervals_connection__isnull=False)


def _not_there(service: str) -> Q:
    """Rides the service does not have: never sent there, or refused."""
    if service == STRAVA:
        return Q(strava__isnull=True) | Q(strava__status=StravaUpload.Status.FAILED)
    return Q(intervals__isnull=True) | Q(intervals__status=IntervalsUpload.Status.FAILED)


def _given_up(service: str) -> Q:
    """Refused rides the site tried again as often as it does: only the member's "Send again" sends them now."""
    tries = settings.SERVICES_SEND_RETRIES
    if service == STRAVA:
        return Q(strava__status=StravaUpload.Status.FAILED, strava__retries__gte=tries)
    return Q(intervals__status=IntervalsUpload.Status.FAILED, intervals__retries__gte=tries)


def waiting(service: str) -> QuerySet[VirtualRide]:
    """The rides the site sends the service itself: of members who connected it, with a track, not there yet --
    never sent, or refused with tries left."""
    return _sendable().filter(_connected(service)).filter(_not_there(service)).exclude(_given_up(service))


def sending(user) -> dict:
    """What waits for each service, as the profile's card and the API say it: the rides that go there once it is
    connected; once it is, those waiting, those it gave up on and how long its limits hold them back."""
    out = {}
    rides = _sendable().filter(user=user)
    for service, offered in ((STRAVA, strava.available()), (INTERVALS, intervals.available())):
        connected = offered and _connection(user, service) is not None
        not_there = rides.filter(_not_there(service))
        out[service] = {
            "on_connect": not_there.count() if offered and not connected else 0,
            "waiting": not_there.exclude(_given_up(service)).count() if connected else 0,
            "failed": rides.filter(_given_up(service)).count() if connected else 0,
            "paused_until": limits.paused_until(service) if connected else None,
        }
    return out


def connected(user, service: str) -> None:
    """The service just connected, or the member sends again: whatever it refused gets the site's tries anew, and the
    background sender goes at once."""
    from . import sending  # it sends with this module

    upload = StravaUpload if service == STRAVA else IntervalsUpload
    upload.objects.filter(ride__user=user, status=upload.Status.FAILED).update(retries=0)
    sending.wake()


def again(user, service: str) -> bool:
    """The member's "Send again" for a service: False, nothing done, when they have not connected it."""
    if _connection(user, service) is None:
        return False
    connected(user, service)
    return True


def _sent_or_queued(service: str, record: StravaUpload | IntervalsUpload | None):
    return record if record is not None else Queued(limits.paused_until(service))


def send_saved(ride: VirtualRide) -> tuple[StravaUpload | Queued | None, IntervalsUpload | Queued | None]:
    """A ride just saved goes to every service the member connected; one a service's limits hold back waits."""
    if not sendable(ride):
        return None, None
    sent = state(ride.user)
    return (
        _sent_or_queued(STRAVA, strava.upload(ride)) if sent[STRAVA]["connected"] else None,
        _sent_or_queued(INTERVALS, intervals.upload(ride)) if sent[INTERVALS]["connected"] else None,
    )


def queued(ride: VirtualRide, service: str) -> Queued | None:
    """A ride of the member's that waits for a service they connected and the site offers: not sent there yet,
    though it can be."""
    offered = strava.available() if service == STRAVA else intervals.available()
    if not offered or _connection(ride.user, service) is None or not sendable(ride):
        return None
    return Queued(limits.paused_until(service))
