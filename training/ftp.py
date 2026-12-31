"""A member's FTP and threshold heart rate kept (FR-712-040..043): the estimates ``training.estimates``' rules make from
their rides, the tests' results, the one proposal that waits, its acceptance, and another service's FTP as a starting
value and as points on the chart.
"""

from __future__ import annotations

import datetime

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext

from accounts.models import User
from trainer.models import VirtualRide
from trainer.records import PEAK_SECONDS, counted, peak_field, within

from . import dedup
from . import estimates as rules
from .models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

Kind = FtpValue.Kind
WINDOW = datetime.timedelta(days=rules.WINDOW_DAYS)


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


def ridden_last(ride: VirtualRide | ServiceRide) -> tuple:
    """The order a day's rides feed its estimate in: a site ride after a service's, as only a site ride's save
    estimates its own day."""
    if isinstance(ride, VirtualRide):
        return day_of(ride), True, ride.finished_at
    return day_of(ride), False, ride.started_at


def standing(values):
    """The FTP values, or the threshold heart rate's days, but for those made of a ride whose power does not count
    (issue #813): kept, and back with their ride's power."""
    gone = Q(ride__power_counts=False)
    return values.exclude(gone | Q(service_ride__power_counts=False) if values.model is FtpValue else gone)


#: an FTP a rider types for themselves, in watts (typed)
TYPED_W = (30, 1000)


def typed(user, watts: int) -> FtpValue:
    """An FTP the rider typed for themselves, accepted as they typed it: asked before a workout together set in shares
    of FTP when they have none (the maintainer, 2026-12-23: the one place an FTP is typed; specs/723-group-workouts)."""
    return FtpValue.objects.create(
        user=user, day=timezone.localdate(), watts=watts, kind=Kind.ACCEPTED, source="typed", accepted_by=user
    )


def reference(user, at: datetime.datetime | None = None) -> int | None:
    """The FTP proposals and hard rides are measured against, now or as it was ``at`` a moment: the accepted one, else
    intervals.icu's starting value."""
    values = FtpValue.objects.filter(user=user, **({"at__lte": at} if at else {}))
    for kind in (Kind.ACCEPTED, Kind.SERVICE):
        value = values.filter(kind=kind).order_by("-day", "-at").first()
        if value:
            return value.watts
    return None


def waiting(user) -> FtpValue | None:
    """The one proposal that waits, as things stand: none once the ride it came from counts for no power, nor when the
    estimate made anew without such a ride is back at the FTP in use (issue #813). A test's is measured against the
    accepted FTP alone (test_ridden)."""
    value = standing(FtpValue.objects.filter(user=user, proposed=True)).first()
    if value is None:
        return None
    against = accepted(user) if value.kind == Kind.TEST else reference(user)
    return value if rules.worth_proposing(value.watts, against) else None


def weight_on(user, day: datetime.date) -> float | None:
    """The member's weight logged on that day or before it."""
    entry = WeightEntry.objects.filter(user=user, day__lte=day).order_by("-day").first()
    return float(entry.kg) if entry else None


def _measured_rides(user, since: datetime.date, until: datetime.date, *, counts: bool = True) -> list:
    """The rides with measured power from ``since`` to ``until`` -- a day's estimate sees nothing ridden after it --,
    those whose power counts or those whose power does not."""
    site = counted(user).filter(power_source=VirtualRide.PowerSource.MEASURED, power_counts=counts)
    service = ServiceRide.objects.filter(
        user=user, measured_power=True, power_counts=counts, ridden_on__range=(since, until),
        duplicate_of_ride__isnull=True, duplicate_of__isnull=True,
    )  # fmt: skip
    return [*within(site, since, until), *service]


def _fitted(rides, ref: int, kg: float | None) -> tuple[int, int] | None:
    """The critical power and the W' the hard ones among ``rides`` make, None when they make no plausible curve."""
    best: dict[int, int] = {}
    for peaks in map(peaks_of, rides):
        if not rules.is_hard(peaks, ref):
            continue
        for seconds in rules.CP_SECONDS:
            watts = peaks.get(seconds)
            if watts:
                best[seconds] = max(best.get(seconds, 0), watts)
    fit = rules.fit_critical_power(sorted(best.items()))
    if fit is None or not rules.plausible(fit[1], fit[2], kg):
        return None
    return round(fit[0]), round(fit[1])


def _fed(ride: VirtualRide | ServiceRide | None) -> dict:
    """The ride a value was made of, in its two fields."""
    return {
        "ride": ride if isinstance(ride, VirtualRide) else None,
        "service_ride": ride if isinstance(ride, ServiceRide) else None,
    }


def propose(value: FtpValue) -> FtpValue:
    """The one proposal that waits: an earlier one stays in the history but can no longer be accepted."""
    # shortcut: the earlier one, a test's too, is not offered again once this one's ride is said to have wrong power,
    # the estimate made anew without it is; when members miss a test's, keep what each took the place of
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
    found = _fitted(_measured_rides(user, day - WINDOW, day), ref, weight_on(user, day))
    if found is None:
        return None
    cp, w_prime = found
    # the ride that fed it; a recomputation no ride fed (opening Training) keeps the day's link as it is (review), but
    # for one that hid the day's estimate with it: this one is made without that ride's power
    seen = standing(FtpValue.objects.filter(user=user, day=day, kind=Kind.ESTIMATE)).exists()
    links = {} if fed_by is None and seen else _fed(fed_by)
    value, _ = FtpValue.objects.update_or_create(
        user=user,
        day=day,
        kind=Kind.ESTIMATE,
        defaults={"watts": cp, "w_prime_j": w_prime, "at": timezone.now(), **links},
    )
    if fed_by is not None and proposes and rules.worth_proposing(cp, ref):
        # a test that waits is replaced only by an estimate a ride after it changed (plan, Proposals)
        before = waiting(user)
        over_test = before is not None and before.kind == Kind.TEST and day_of(fed_by) <= before.day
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
        **_fed(ride),
    )
    if ride.power_counts and rules.worth_proposing(watts, accepted(user)):
        propose(value)
    return value


def accept(value: FtpValue, by) -> FtpValue:
    """The waiting proposal accepted by the member or their mentor: the FTP the ride uses from now on."""
    if waiting(value.user) != value:  # as it is now, not as it was read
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


# -- a ride whose power does not count (issue #813) ---------------------------


def count_power(ride: VirtualRide | ServiceRide, counts: bool) -> None:
    """The ride's power counted, or not any more: the mark kept and what was made of its power made anew."""
    with transaction.atomic():
        # two rides marked at once, one after the other: each would miss the other's mark in what it makes anew
        User.objects.select_for_update(no_key=True).get(pk=ride.user_id)
        estimates = FtpValue.objects.filter(user=ride.user, kind=Kind.ESTIMATE)
        in_sight = set(standing(estimates).values_list("pk", flat=True))
        if type(ride).objects.filter(pk=ride.pk).exclude(power_counts=counts).update(power_counts=counts):
            ride.power_counts = counts
            dedup.twins(ride).update(power_counts=counts)  # one ride, one mark
            _estimates_anew(ride, in_sight)
            _threshold_anew(ride)


def ride_deleted(ride: VirtualRide) -> None:
    """A ride whose power does not count is about to be deleted: what hangs on it out of sight (standing) goes with it,
    or it would be seen again for want of the ride. Its copy from a service, left out as it was, takes none of it over:
    that one may have another power, or none, and count again (review)."""
    # shortcut: a day's estimate its copy or another ride left out would make by itself goes too, and is not back once
    # that one counts again; to hang it there, know the rides deleted together: each took the other's (review)
    if ride.power_counts:
        return
    User.objects.select_for_update(no_key=True).get(pk=ride.user_id)
    FtpValue.objects.filter(ride=ride).delete()
    ThresholdHr.objects.filter(ride=ride).delete()


def _estimates_anew(ride: VirtualRide | ServiceRide, in_sight: set[int]) -> None:
    """The estimates of the 90 days the ride's efforts count in, each against the FTP in use as it was made. One that
    only rides left out would make hangs on the last of them, out of sight with it (standing). One that no ride there
    makes was made of a ride deleted since: it stays if it was ``in_sight`` before, else it goes, never seen again of
    itself (review). An accepted FTP stays, chosen by its rider or their mentor."""
    user, first = ride.user, day_of(ride)
    values = list(FtpValue.objects.filter(user=user, kind=Kind.ESTIMATE, day__range=(first, first + WINDOW)))
    if not values:
        return
    rides, not_counted = (
        sorted(_measured_rides(user, first - WINDOW, values[-1].day, counts=counts), key=ridden_last)
        for counts in (True, False)
    )
    for value in values:
        read, passed_over = (
            [r for r in among if value.day - WINDOW <= day_of(r) <= value.day] for among in (rides, not_counted)
        )
        ref, kg = reference(user, value.at), weight_on(user, value.day)
        found, with_them = (_fitted(some, ref, kg) if ref else None for some in (read, read + passed_over))
        if with_them and not found:
            hangs_on = passed_over[-1]
        elif found or value.pk in in_sight:
            value.watts, value.w_prime_j = found or (value.watts, value.w_prime_j)
            # the day's last ride that counts, as its save links it
            hangs_on = read[-1] if read and day_of(read[-1]) == value.day else None
        else:
            value.delete()
            continue
        for field, of in _fed(hangs_on).items():
            setattr(value, field, of)
        value.save(update_fields=["watts", "w_prime_j", "ride", "service_ride"])


def _threshold_anew(ride: VirtualRide | ServiceRide) -> None:
    """The threshold heart rate of the ride's day, from the day's last hard ride whose power counts; with none, it
    stays with the ride it is of, out of sight with it."""
    value = ThresholdHr.objects.filter(user=ride.user, day=day_of(ride)).first()
    if value is None:
        return
    ref = reference(ride.user, value.at)
    for of in sorted(_measured_rides(ride.user, value.day, value.day), key=ridden_last):
        bpm = rules.threshold_hr(of.peak_20m_w, of.peak_20m_hr, ref) if isinstance(of, VirtualRide) else None
        if bpm:
            value.bpm, value.ride = bpm, of
    value.save(update_fields=["bpm", "ride"])
