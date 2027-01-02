"""Progress and records (FR-712-070, FR-712-071, FR-712-080, FR-712-081): the volume by weeks and by months, the FTP,
weight and threshold heart rate over time, the route records and the best peaks, each over the days asked for, and a
power curve per calendar year -- over the site's counted rides (``trainer.records.counted``: no demo ride) and the rides
read from services, a duplicate left out (FR-712-062); power, over those of them whose power counts (FR-712-083). Every
day is the member's own (``ftp.day_of``); weeks run Monday to Sunday.
"""

from __future__ import annotations

import bisect
import datetime
from dataclasses import asdict

from accounts.models import User
from trainer.models import VirtualRide
from trainer.records import counted, route_bests, within

from .calories import calories
from .dedup import service_span
from .ftp import day_of, peaks_of, standing
from .models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

Day = datetime.date | None  # a period's first or last day; None: open to that side

_MALE = {User.Gender.MALE: True, User.Gender.FEMALE: False}
SERVICE_NEAR = 0.10
# where a ride is from: the site itself, beside the services' own names (ServiceRide.Service)
SITE = "site"
SERVICES = ("strava", "intervals")


def service_rides(user, since: Day = None, until: Day = None):
    """The rides read from services that are not another ride's twin."""
    rides = ServiceRide.objects.filter(user=user, duplicate_of_ride__isnull=True, duplicate_of__isnull=True)
    if since:
        rides = rides.filter(ridden_on__gte=since)
    return rides.filter(ridden_on__lte=until) if until else rides


def _rides(user, since: Day = None, until: Day = None) -> list[VirtualRide | ServiceRide]:
    site = within(counted(user), since, until).select_related("group", "strava", "intervals")
    return [*site, *service_rides(user, since, until)]


def _in(day: datetime.date, since: Day, until: Day) -> bool:
    return (since is None or day >= since) and (until is None or day <= until)


class _Weights:
    """The member's weight log, read once: the weight on a day is the latest entry on it or before."""

    def __init__(self, user) -> None:
        entries = list(WeightEntry.objects.filter(user=user).order_by("day").values_list("day", "kg"))
        self.days, self.kgs = [day for day, _ in entries], [float(kg) for _, kg in entries]

    def on(self, day: datetime.date) -> float | None:
        at = bisect.bisect_right(self.days, day)
        return self.kgs[at - 1] if at else None


def _age(user, day: datetime.date) -> int | None:
    born = user.birth_date
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day)) if born else None


def _volume(ride: VirtualRide | ServiceRide) -> tuple[float, float, float]:
    """A ride's seconds, metres and climb, a race's cool-down in them (the maintainer, 2026-12-31)."""
    if isinstance(ride, VirtualRide):
        climb = ride.elevation_gain_m + ride.cooldown_climb_m
        return ride.duration_s + ride.cooldown_s, ride.distance_m + ride.cooldown_m, climb
    return ride.duration_s, ride.distance_m, ride.climb_m


def kcal(ride: VirtualRide | ServiceRide, user, weights: _Weights) -> tuple[int | None, bool]:
    """A ride's kilocalories and whether they are an estimate (FR-712-071)."""
    day = day_of(ride)
    if isinstance(ride, VirtualRide):
        work = ride.work_kj
        if work is None and ride.avg_power_w:  # an older ride: its average power over its time
            work = ride.avg_power_w * ride.duration_s / 1000
        measured, source, hr = ride.power_source == VirtualRide.PowerSource.MEASURED, None, ride.avg_hr_bpm
    else:
        # a service's own count comes before its work on estimated power (FR-712-071, review)
        work = ride.work_kj if ride.measured_power else None
        measured, source, hr = ride.measured_power, ride.calories, ride.avg_hr
    return calories(
        work_kj=work, measured=measured, source_kcal=source, avg_hr=hr, minutes=_volume(ride)[0] / 60,
        age=_age(user, day), male=_MALE.get(user.gender), weight_kg=weights.on(day),
    )  # fmt: skip


def volume(user, since: Day = None, until: Day = None) -> dict[str, list[dict]]:
    """The rides, hours, kilometres, climb and kilocalories (any of them an estimate, the sum's too) of each week and of
    each month the member rode in, of the period's rides alone: a week it begins or ends in has its days in it."""
    weights = _Weights(user)
    sums: dict[str, dict[datetime.date, dict]] = {"weeks": {}, "months": {}}
    for ride in _rides(user, since, until):
        day = day_of(ride)
        found, estimate = kcal(ride, user, weights)
        seconds, metres, climb = _volume(ride)
        monday, first_day = day - datetime.timedelta(days=day.weekday()), day.replace(day=1)
        for span, first in (("week", monday), ("month", first_day)):
            of = sums[f"{span}s"].setdefault(
                first, {span: first, "rides": 0, "hours": 0.0, "km": 0.0, "climb_m": 0.0, "kcal": 0, "estimate": False}
            )
            of["rides"] += 1
            of["hours"] += seconds / 3600
            of["km"] += metres / 1000
            of["climb_m"] += climb
            of["kcal"] += found or 0
            of["estimate"] = of["estimate"] or estimate
    return {
        spans: [
            {**of, "hours": round(of["hours"], 2), "km": round(of["km"], 1), "climb_m": round(of["climb_m"])}
            for _, of in sorted(found.items())
        ]
        for spans, found in sums.items()
    }


def series(user, since: Day = None, until: Day = None) -> dict:
    """FTP over time -- each value in watts and per kilogram by the weight logged by its day --, the threshold heart
    rate and the weight, each of the period's days."""
    weights = _Weights(user)
    ftp = []
    estimate = None  # the latest estimate so far: another service's FTP is shown only within 10% of it (FR-712-042)
    for value in standing(FtpValue.objects.filter(user=user)):
        if value.kind == FtpValue.Kind.ESTIMATE:
            estimate = value.watts
        elif value.kind == FtpValue.Kind.SERVICE and not (
            estimate and abs(value.watts - estimate) <= estimate * SERVICE_NEAR
        ):
            continue
        if not _in(value.day, since, until):
            continue
        kg = weights.on(value.day)
        ftp.append({
            "day": value.day, "watts": value.watts, "kind": value.kind, "source": value.source,
            "w_per_kg": round(value.watts / kg, 2) if kg else None,
        })  # fmt: skip
    return {
        "ftp": ftp,
        "threshold_hr": [
            {"day": v.day, "bpm": v.bpm}
            for v in standing(ThresholdHr.objects.filter(user=user))
            if _in(v.day, since, until)
        ],
        "weight": [
            {"day": day, "kg": kg} for day, kg in zip(weights.days, weights.kgs, strict=True) if _in(day, since, until)
        ],
    }


def ended(ride: VirtualRide | ServiceRide) -> datetime.datetime:
    if isinstance(ride, VirtualRide):
        return ride.finished_at
    start, seconds = service_span(ride)
    return start + datetime.timedelta(seconds=seconds)


def _peaks(rides) -> dict[int, tuple[int, VirtualRide | ServiceRide]]:
    """The best of each peak length over ``rides`` and the ride that set it: the first of equal ones."""
    best: dict[int, tuple[int, VirtualRide | ServiceRide]] = {}
    for ride in sorted(rides, key=ended):
        for seconds, watts in peaks_of(ride).items():
            if watts and (seconds not in best or watts > best[seconds][0]):
                best[seconds] = watts, ride
    return dict(sorted(best.items()))


def where(ride: VirtualRide | ServiceRide) -> str:
    """The service a ride was read from, or the site's own."""
    return SITE if isinstance(ride, VirtualRide) else ride.service


def told(ride: VirtualRide | ServiceRide) -> dict:
    """What tells a ride from the member's others where its power is judged (FR-712-083): when, where and how long it
    was, its climb, its power, and its pages at the services it is at."""
    seconds, metres, climb = _volume(ride)
    facts = {
        "source": where(ride), "id": ride.pk, "day": day_of(ride), "finished_at": ended(ride),
        "duration_s": round(seconds), "distance_m": round(metres), "climb_m": round(climb),
        "peaks": {length: watts for length, watts in peaks_of(ride).items() if watts},
        "power_counts": ride.power_counts,
    }  # fmt: skip
    if isinstance(ride, ServiceRide):
        return {
            **facts, "name": "", "kind": "", "avg_power_w": None, "measured": ride.measured_power,
            "strava_url": "", "intervals_url": ride.activity_url,
        }  # fmt: skip
    # its own average is its race's alone: of a ride with a cool-down, as of its time and kilometres here, the whole's
    power = round(ride.work_kj * 1000 / seconds) if ride.cooldown_s and ride.work_kj else ride.avg_power_w
    return {
        **facts, "name": ride.route_name or ride.route, "kind": ride.kind_label, "avg_power_w": power,
        "measured": ride.power_source == VirtualRide.PowerSource.MEASURED,
        **{f"{service}_url": getattr(getattr(ride, service, None), "activity_url", "") for service in SERVICES},
    }  # fmt: skip


def records(user, since: Day = None, until: Day = None) -> dict:
    """The period's best time on each route and best of each peak length, and the curve of each calendar year, all of
    them whatever the period (the maintainer, 2026-12-31): each peak with its ride, and those rides, with the ones whose
    power does not count, told."""
    rides = _rides(user)
    powered = [ride for ride in rides if ride.power_counts]
    years: dict[int, list] = {}
    for ride in powered:
        years.setdefault(day_of(ride).year, []).append(ride)
    peaks = _peaks(ride for ride in powered if _in(day_of(ride), since, until))
    curves = {year: _peaks(years[year]) for year in sorted(years)}
    named = {(where(ride), ride.pk): ride for found in (peaks, *curves.values()) for _, ride in found.values()}
    named |= {(where(ride), ride.pk): ride for ride in rides if not ride.power_counts}
    return {
        "routes": [asdict(best) for best in route_bests(user, since, until)],
        "peaks": peaks,
        "years": curves,
        "rides": [told(ride) for ride in sorted(named.values(), key=ended, reverse=True)],
    }
