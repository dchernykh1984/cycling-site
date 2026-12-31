"""One ride reaching the site twice is kept once (FR-712-062, decision 8.32): a ride read from a service is the site's
own when the site sent it there (``trainer.IntervalsUpload``); else two rides are one when their starts, in UTC, are
within five minutes and their lengths within a tenth. The one kept: the site's ride, else the one with measured power,
else the longer; the other is marked (``duplicate_of_ride`` / ``duplicate_of``) and left out of every sum and curve.
Run on every save of a site ride and on every service ride read, so the order the two arrive in does not matter. That
its power does not count (issue #813) is said of the ride, so of every copy of it alike: the one left out is on its own
again once the one kept is deleted.
"""

from __future__ import annotations

import datetime

from django.db.models import QuerySet

from trainer.models import IntervalsUpload, VirtualRide
from trainer.records import counted

from .models import ServiceRide

START_WITHIN = datetime.timedelta(minutes=5)
LENGTH_WITHIN = 0.10


def site_span(ride: VirtualRide) -> tuple[datetime.datetime, float]:
    """A site ride's start and length: from its start (its track's span, pauses in it) to its finish."""
    start = ride.started_at or ride.finished_at - datetime.timedelta(seconds=ride.duration_s)
    return start, (ride.finished_at - start).total_seconds()


def service_span(ride: ServiceRide) -> tuple[datetime.datetime, float]:
    return ride.started_at, float(ride.elapsed_s or ride.duration_s)


def one_ride(a: tuple[datetime.datetime, float], b: tuple[datetime.datetime, float]) -> bool:
    """Whether two spans are one ride: starts within five minutes, lengths within a tenth of the longer."""
    return abs(a[0] - b[0]) <= START_WITHIN and abs(a[1] - b[1]) <= LENGTH_WITHIN * max(a[1], b[1])


def _near(queryset, field: str, start: datetime.datetime):
    return queryset.filter(**{f"{field}__range": (start - START_WITHIN, start + START_WITHIN)})


def site_ride_saved(ride: VirtualRide) -> int:
    """The service rides already read that are this site ride's twins, marked; how many. A demo ride counts nowhere,
    so it is no one's twin either -- as a service ride read after it finds it none (review)."""
    if ride.power_source == VirtualRide.PowerSource.DEMO:
        return 0
    span = site_span(ride)
    marked = 0
    for other in _near(
        ServiceRide.objects.filter(user=ride.user, duplicate_of_ride__isnull=True), "started_at", span[0]
    ):
        if one_ride(span, service_span(other)):
            other.duplicate_of_ride, other.duplicate_of = ride, None
            other.save(update_fields=["duplicate_of_ride", "duplicate_of"])
            marked += 1
    if marked:
        _judged_as_one(ride)
    return marked


def twins(ride: VirtualRide | ServiceRide) -> QuerySet[ServiceRide]:
    """The copies of the ride left out as its twins, and the copies of those: of three files of one ride, each better
    than the last, the first is left out as the second's (review)."""
    kept = "duplicate_of_ride" if isinstance(ride, VirtualRide) else "duplicate_of"
    found: set[int] = set()
    more = set(ServiceRide.objects.filter(**{kept: ride}).values_list("pk", flat=True))
    while more:
        found |= more
        more = set(ServiceRide.objects.filter(duplicate_of__in=more).values_list("pk", flat=True)) - found
    return ServiceRide.objects.filter(pk__in=found)


def _judged_as_one(kept: VirtualRide | ServiceRide) -> None:
    """The mark put on one copy of a ride, whichever it was, put on the one kept and on every other."""
    copies = twins(kept)
    if not kept.power_counts or copies.filter(power_counts=False).exists():
        kept.power_counts = False
        kept.save(update_fields=["power_counts"])
        copies.update(power_counts=False)


def _site_twin(ride: ServiceRide) -> VirtualRide | None:
    sent = IntervalsUpload.objects.filter(ride__user=ride.user, activity_id=ride.external_id).first()
    if sent is not None and ride.service == ServiceRide.Service.INTERVALS:
        return sent.ride
    span = service_span(ride)
    # a site ride's start is near its finish less its time; the window is widened by a ride's longest pause
    near = counted(ride.user).filter(
        finished_at__range=(span[0] - START_WITHIN, span[0] + datetime.timedelta(seconds=span[1] * 2) + START_WITHIN)
    )
    return next((site for site in near if one_ride(site_span(site), span)), None)


def service_ride_read(ride: ServiceRide) -> None:
    """A ride just read from a service, marked when it is a site ride's or another service ride's twin -- or that one
    marked, when this one is to be kept (it has measured power, or is longer)."""
    site = _site_twin(ride)
    if site is not None:
        ride.duplicate_of_ride, ride.duplicate_of = site, None
        ride.save(update_fields=["duplicate_of_ride", "duplicate_of"])
        _judged_as_one(site)
        return
    span = service_span(ride)
    others = ServiceRide.objects.filter(user=ride.user, duplicate_of_ride__isnull=True, duplicate_of__isnull=True)
    for other in _near(others.exclude(pk=ride.pk), "started_at", span[0]):
        if not one_ride(span, service_span(other)):
            continue
        keep, drop = (ride, other) if _better(ride, other) else (other, ride)
        drop.duplicate_of = keep
        drop.save(update_fields=["duplicate_of"])
        _judged_as_one(keep)
        if drop == ride:
            return


def _better(a: ServiceRide, b: ServiceRide) -> bool:
    """Whether ``a`` is kept over ``b``: measured power first, then the longer."""
    return (a.measured_power, service_span(a)[1]) > (b.measured_power, service_span(b)[1])
