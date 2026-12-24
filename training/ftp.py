"""A member's FTP and threshold heart rate kept (FR-712-040..043): the estimates ``training.estimates``' rules make from
their rides, the tests' results, the one proposal that waits, its acceptance, and another service's FTP as a starting
value and as points on the chart.
"""

from __future__ import annotations

import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext

from trainer.models import VirtualRide
from trainer.records import PEAK_SECONDS, counted, peak_field

from . import estimates as rules
from .models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

Kind = FtpValue.Kind


def peaks_of(ride: VirtualRide | ServiceRide) -> dict[int, int | None]:
    """A ride's peak powers by their length in seconds."""
    return {seconds: getattr(ride, peak_field(seconds)) for seconds in PEAK_SECONDS}


def day_of(ride: VirtualRide | ServiceRide) -> datetime.date:
    """A ride's day of the member's own: the date its page posted, else its finish's UTC date (an older ride)."""
    return ride.ridden_on or timezone.localdate(ride.finished_at, datetime.UTC)  # type: ignore[union-attr]


def accepted(user) -> int | None:
    """The FTP the member or their mentor accepted last, or None."""
    value = FtpValue.objects.filter(user=user, kind=Kind.ACCEPTED).order_by("-day", "-at").first()
    return value.watts if value else None


#: an FTP a rider types for themselves, in watts (typed)
TYPED_W = (30, 1000)


def typed(user, watts: int) -> FtpValue:
    """An FTP the rider typed for themselves, accepted as they typed it: asked before a workout together set in shares
    of FTP when they have none (the maintainer, 2026-12-23: the one place an FTP is typed; specs/723-group-workouts)."""
    return FtpValue.objects.create(
        user=user, day=timezone.localdate(), watts=watts, kind=Kind.ACCEPTED, source="typed", accepted_by=user
    )


def reference(user) -> int | None:
    """The FTP proposals and hard rides are measured against: the accepted one, else intervals.icu's starting value."""
    for kind in (Kind.ACCEPTED, Kind.SERVICE):
        value = FtpValue.objects.filter(user=user, kind=kind).order_by("-day", "-at").first()
        if value:
            return value.watts
    return None


def weight_on(user, day: datetime.date) -> float | None:
    """The member's weight logged on that day or before it."""
    entry = WeightEntry.objects.filter(user=user, day__lte=day).order_by("-day").first()
    return float(entry.kg) if entry else None


def _measured_rides(user, since: datetime.date, until: datetime.date):
    """The rides with measured power from ``since`` to ``until``: a day's estimate sees nothing ridden after it."""
    site = [
        r for r in counted(user).filter(power_source=VirtualRide.PowerSource.MEASURED) if since <= day_of(r) <= until
    ]
    service = ServiceRide.objects.filter(
        user=user, measured_power=True, ridden_on__range=(since, until), duplicate_of_ride__isnull=True,
        duplicate_of__isnull=True,
    )  # fmt: skip
    return [*site, *service]


def propose(value: FtpValue) -> FtpValue:
    """The one proposal that waits: an earlier one stays in the history but can no longer be accepted."""
    with transaction.atomic():
        FtpValue.objects.filter(user=value.user, proposed=True).exclude(pk=value.pk).update(proposed=False)
        value.proposed = True
        value.save(update_fields=["proposed"])
    return value


def estimate(
    user, day: datetime.date, fed_by: VirtualRide | ServiceRide | None = None, *, proposes: bool = True
) -> FtpValue | None:
    """The day's estimate from the hard rides of the 90 days up to it, kept (a later one that day replacing it) and
    proposed when a ride fed it and it moves more than 1% -- not over a test that waits, unless the ride that fed it
    came after the test (FR-712-041). A day gone by, worked out again, links its ride and proposes nothing."""
    ref = reference(user)
    if ref is None:
        return None  # a newcomer starts from a test (decision 57)
    best: dict[int, int] = {}
    for ride in _measured_rides(user, day - datetime.timedelta(days=rules.WINDOW_DAYS), day):
        peaks = peaks_of(ride)
        if not rules.is_hard(peaks, ref):
            continue
        for seconds in rules.CP_SECONDS:
            watts = peaks.get(seconds)
            if watts:
                best[seconds] = max(best.get(seconds, 0), watts)
    fit = rules.fit_critical_power(sorted(best.items()))
    if fit is None or not rules.plausible(fit[1], fit[2], weight_on(user, day)):
        return None
    cp, w_prime = round(fit[0]), round(fit[1])
    # the ride that fed it; a recomputation no ride fed (opening Training) keeps the day's link as it is (review)
    links = (
        {
            "ride": fed_by if isinstance(fed_by, VirtualRide) else None,
            "service_ride": fed_by if isinstance(fed_by, ServiceRide) else None,
        }
        if fed_by is not None
        else {}
    )
    value, _ = FtpValue.objects.update_or_create(
        user=user,
        day=day,
        kind=Kind.ESTIMATE,
        defaults={"watts": cp, "w_prime_j": w_prime, "at": timezone.now(), **links},
    )
    if fed_by is not None and proposes and rules.worth_proposing(cp, ref):
        # a test that waits is replaced only by an estimate a ride after it changed (plan, Proposals)
        waiting = FtpValue.objects.filter(user=user, proposed=True).first()
        over_test = waiting is not None and waiting.kind == Kind.TEST and day_of(fed_by) <= waiting.day
        if not over_test:
            propose(value)
    return value


def test_ridden(user, ride: VirtualRide | ServiceRide, rule: str) -> FtpValue | None:
    """A test's result by its rule from the ride's peaks, proposed -- whatever it is with no FTP accepted yet (an
    intervals.icu starting value is no FTP the member chose), else when it moves more than 1% (FR-712-031, -041)."""
    watts = rules.test_result(rule, peaks_of(ride))
    if watts is None:
        return None
    value = FtpValue.objects.create(
        user=user,
        day=day_of(ride),
        watts=watts,
        kind=Kind.TEST,
        ride=ride if isinstance(ride, VirtualRide) else None,
        service_ride=ride if isinstance(ride, ServiceRide) else None,
    )
    if rules.worth_proposing(watts, accepted(user)):
        propose(value)
    return value


def accept(value: FtpValue, by) -> FtpValue:
    """The waiting proposal accepted by the member or their mentor: the FTP the ride uses from now on."""
    if not FtpValue.objects.filter(pk=value.pk, proposed=True).exists():  # as it is now, not as it was read
        raise ValueError(gettext("Only the waiting proposal can be accepted"))
    with transaction.atomic():
        FtpValue.objects.filter(user=value.user, proposed=True).update(proposed=False)
        return FtpValue.objects.create(
            user=value.user, day=timezone.localdate(), watts=value.watts, kind=Kind.ACCEPTED, accepted_by=by
        )


def service_ftp(user, watts: int, day: datetime.date, source: str = "intervals") -> FtpValue | None:
    """Another service's FTP, kept as a point when it changes: the starting value until one is accepted (FR-712-042)."""
    last = FtpValue.objects.filter(user=user, kind=Kind.SERVICE, source=source).order_by("-day", "-at").first()
    if last and last.watts == watts:
        return None
    return FtpValue.objects.create(user=user, day=day, watts=watts, kind=Kind.SERVICE, source=source)


def threshold_from(ride: VirtualRide) -> ThresholdHr | None:
    """A hard ride of the site's own with a pulse: the day's threshold heart rate, a later one that day replacing it."""
    bpm = rules.threshold_hr(ride.peak_20m_w, ride.peak_20m_hr, reference(ride.user))
    if bpm is None:
        return None
    value, _ = ThresholdHr.objects.update_or_create(
        user=ride.user, day=day_of(ride), defaults={"bpm": bpm, "ride": ride, "at": timezone.now()}
    )
    return value
