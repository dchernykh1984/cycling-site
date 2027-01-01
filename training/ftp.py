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


def standing(values):
    """The FTP values, or the threshold heart rate's days, but for those made of a ride whose power does not count
    (issue #813): kept, and back with their ride's power."""
    return values.filter(hidden_by=[])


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
    """The one proposal that waits, as things stand: none once a ride it is made of counts for no power, nor when the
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


def _measured_rides(user, since: datetime.date, until: datetime.date) -> list:
    """The rides with measured power that counts from ``since`` to ``until``: a day's estimate sees nothing ridden after
    it."""
    site = counted(user).filter(power_source=VirtualRide.PowerSource.MEASURED, power_counts=True)
    service = ServiceRide.objects.filter(
        user=user, measured_power=True, power_counts=True, ridden_on__range=(since, until),
        duplicate_of_ride__isnull=True, duplicate_of__isnull=True,
    )  # fmt: skip
    return [*within(site, since, until), *service]


def _best_efforts(rides, ref: int) -> dict[int, tuple[int, VirtualRide | ServiceRide]]:
    """The best effort of each length the fit reads among the hard ones of ``rides``, with the ride it was made on."""
    best: dict[int, tuple[int, VirtualRide | ServiceRide]] = {}
    for ride in rides:
        peaks = peaks_of(ride)
        if not rules.is_hard(peaks, ref):
            continue
        for seconds in rules.CP_SECONDS:
            watts = peaks.get(seconds)
            if watts and (seconds not in best or watts > best[seconds][0]):
                best[seconds] = watts, ride
    return best


def _fit(best: dict[int, tuple[int, VirtualRide | ServiceRide]]) -> tuple[float, float, float] | None:
    return rules.fit_critical_power(sorted((seconds, watts) for seconds, (watts, _) in best.items()))


def _name(ride: VirtualRide | ServiceRide) -> str:
    """The ride's name on the numbers made of it: it outlives the ride, once that is deleted."""
    return f"{type(ride).__name__} {ride.pk}"


def _names(rides) -> list[str]:
    return sorted(set(map(_name, rides)))


def _fed(ride: VirtualRide | ServiceRide | None) -> dict:
    """The ride a value was made of, in its two fields."""
    return {
        "ride": ride if isinstance(ride, VirtualRide) else None,
        "service_ride": ride if isinstance(ride, ServiceRide) else None,
    }


def propose(value: FtpValue) -> FtpValue:
    """The one proposal that waits: an earlier one stays in the history but can no longer be accepted."""
    # shortcut: the earlier one, a test's too, is not offered again once this one's ride is said to have wrong power,
    # the next ride's estimate is; when members miss a test's, keep what each took the place of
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
    best = _best_efforts(_measured_rides(user, day - WINDOW, day), ref)
    fit = _fit(best)
    if fit is None or not rules.plausible(fit[1], fit[2], weight_on(user, day)):
        return None
    cp, w_prime = round(fit[0]), round(fit[1])
    # the ride that fed it; a recomputation no ride fed (opening Training) keeps the day's link as it is (review), but
    # for one that hid the day's estimate with it: this one is made without that ride's power
    seen = standing(FtpValue.objects.filter(user=user, day=day, kind=Kind.ESTIMATE)).exists()
    links = {} if fed_by is None and seen else _fed(fed_by)
    value, _ = FtpValue.objects.update_or_create(
        user=user,
        day=day,
        kind=Kind.ESTIMATE,
        defaults={
            "watts": cp, "w_prime_j": w_prime, "at": timezone.now(), "hidden_by": [],
            "made_of": _names(ride for _, ride in best.values()), **links,
        },
    )  # fmt: skip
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
        hidden_by=[] if ride.power_counts else [_name(ride)],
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
        user=ride.user,
        day=day_of(ride),
        defaults={"bpm": bpm, "ride": ride, "at": timezone.now(), "made_of": [], "hidden_by": []},
    )
    return value


# -- a ride whose power does not count (issue #813) ---------------------------


def count_power(ride: VirtualRide | ServiceRide, counts: bool) -> None:
    """The ride's power counted, or not any more: the mark kept, and every number made of its efforts out of sight
    (standing), or back in it as it was. None is made anew for it: that would take in what was ridden, read or weighed
    since, with no way back (review). A number of a ride deleted while left out is never back; an FTP accepted never
    goes, chosen by its rider or their mentor."""
    with transaction.atomic():
        # two rides marked at once, one after the other: each would write its name over the other's
        User.objects.select_for_update(no_key=True).get(pk=ride.user_id)
        _name_the_rides(ride.user)
        if not type(ride).objects.filter(pk=ride.pk).exclude(power_counts=counts).update(power_counts=counts):
            return
        ride.power_counts = counts
        copies = dedup.twins(ride)
        copies.update(power_counts=counts)  # one ride, one mark
        for copy in (ride, *copies):
            name = _name(copy)
            for number in _numbers_of(copy):
                number.hidden_by = [*(n for n in number.hidden_by if n != name), *([] if counts else [name])]
                number.save(update_fields=["hidden_by"])


def ride_deleted(ride: VirtualRide) -> None:
    """A ride about to be deleted: its copies from a service, on their own from then on, stand for it in the numbers
    made of it. One of them left out later hides these too; one counted again leaves the ride's own name on them."""
    copies = _names(dedup.twins(ride))
    if not copies:
        return
    for number in _numbers_of(ride):
        number.made_of = [*number.made_of, *copies]
        number.save(update_fields=["made_of"])


def _numbers_of(ride: VirtualRide | ServiceRide) -> list[FtpValue | ThresholdHr]:
    """The numbers made of the ride's efforts: estimates, its test's result, its threshold heart rate."""
    named = Q(made_of__contains=[_name(ride)])
    own = Q(ride=ride) if isinstance(ride, VirtualRide) else Q()  # a service's ride gives no threshold heart rate
    return [
        *FtpValue.objects.filter(named | Q(kind=Kind.TEST, **_fed(ride)), user=ride.user),
        *ThresholdHr.objects.filter(named | own, user=ride.user),
    ]


def _name_the_rides(user) -> None:
    """The estimates made before each kept its rides (issue #813) given theirs: those whose efforts come to that very
    number -- of the site's own alone, a service's history being mostly read later, or of all --, else every hard ride
    of its 90 days. All read at once: a thousand days read from a service took five thousand queries (review)."""
    values = list(FtpValue.objects.filter(user=user, kind=Kind.ESTIMATE, made_of=[]))
    if not values:
        return
    ridden = _measured_rides(user, min(value.day for value in values) - WINDOW, max(value.day for value in values))
    # what an estimate was measured against changes only as an FTP is accepted or read from a service
    based = FtpValue.objects.filter(user=user, kind__in=(Kind.ACCEPTED, Kind.SERVICE)).values_list("at", flat=True)
    refs = {at: reference(user, at) or 0 for at in based}
    for value in values:
        before = [at for at in refs if at <= value.at]
        ref = refs[max(before)] if before else 0
        rides = [ride for ride in ridden if value.day - WINDOW <= day_of(ride) <= value.day]
        made_of = [ride for ride in rides if rules.is_hard(peaks_of(ride), ref)]
        for some in ([ride for ride in rides if isinstance(ride, VirtualRide)], rides):
            best = _best_efforts(some, ref)
            fit = _fit(best)
            if fit and (round(fit[0]), round(fit[1])) == (value.watts, value.w_prime_j):
                made_of = [ride for _, ride in best.values()]
                break
        value.made_of = _names(made_of)
    FtpValue.objects.bulk_update(values, ["made_of"], batch_size=500)
