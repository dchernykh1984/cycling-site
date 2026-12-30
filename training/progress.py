"""Progress and records (FR-712-070, FR-712-071, FR-712-080, FR-712-081): the weekly volume, the FTP, weight and
threshold heart rate over time, the route records and a power curve per calendar year -- over the site's counted rides
(``trainer.records.counted``: no demo ride) and the rides read from services, a duplicate left out (FR-712-062). Every
day is the member's own (``ftp.day_of``); weeks run Monday to Sunday.
"""

from __future__ import annotations

import bisect
import datetime
from dataclasses import asdict

from accounts.models import User
from trainer.models import VirtualRide
from trainer.records import counted, route_bests

from .calories import calories
from .dedup import service_span
from .ftp import day_of, peaks_of
from .models import FtpValue, ServiceRide, ThresholdHr, WeightEntry

_MALE = {User.Gender.MALE: True, User.Gender.FEMALE: False}
SERVICE_NEAR = 0.10


def service_rides(user):
    """The rides read from services that are not another ride's twin."""
    return ServiceRide.objects.filter(user=user, duplicate_of_ride__isnull=True, duplicate_of__isnull=True)


def _rides(user) -> list[VirtualRide | ServiceRide]:
    return [*counted(user), *service_rides(user)]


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


def weekly(user) -> list[dict]:
    """Each week's rides, hours, kilometres, climb and kilocalories (any of them an estimate, the week's too)."""
    weights = _Weights(user)
    weeks: dict[datetime.date, dict] = {}
    for ride in _rides(user):
        day = day_of(ride)
        monday = day - datetime.timedelta(days=day.weekday())
        week = weeks.setdefault(
            monday, {"week": monday, "rides": 0, "hours": 0.0, "km": 0.0, "climb_m": 0.0, "kcal": 0, "estimate": False}
        )
        found, estimate = kcal(ride, user, weights)
        seconds, metres, climb = _volume(ride)
        week["rides"] += 1
        week["hours"] += seconds / 3600
        week["km"] += metres / 1000
        week["climb_m"] += climb
        week["kcal"] += found or 0
        week["estimate"] = week["estimate"] or estimate
    for week in weeks.values():
        week.update(hours=round(week["hours"], 2), km=round(week["km"], 1), climb_m=round(week["climb_m"]))
    return [weeks[monday] for monday in sorted(weeks)]


def series(user) -> dict:
    """FTP over time -- each value in watts and per kilogram by the weight logged by its day --, the threshold heart
    rate and the weight."""
    weights = _Weights(user)
    ftp = []
    estimate = None  # the latest estimate so far: another service's FTP is shown only within 10% of it (FR-712-042)
    for value in FtpValue.objects.filter(user=user):
        if value.kind == FtpValue.Kind.ESTIMATE:
            estimate = value.watts
        elif value.kind == FtpValue.Kind.SERVICE and not (
            estimate and abs(value.watts - estimate) <= estimate * SERVICE_NEAR
        ):
            continue
        kg = weights.on(value.day)
        ftp.append({
            "day": value.day, "watts": value.watts, "kind": value.kind, "source": value.source,
            "w_per_kg": round(value.watts / kg, 2) if kg else None,
        })  # fmt: skip
    return {
        "ftp": ftp,
        "threshold_hr": [{"day": v.day, "bpm": v.bpm} for v in ThresholdHr.objects.filter(user=user)],
        "weight": [{"day": day, "kg": kg} for day, kg in zip(weights.days, weights.kgs, strict=True)],
    }


def _ended(ride: VirtualRide | ServiceRide) -> datetime.datetime:
    if isinstance(ride, VirtualRide):
        return ride.finished_at
    start, seconds = service_span(ride)
    return start + datetime.timedelta(seconds=seconds)


def _peaks(rides) -> dict[int, tuple[int, datetime.datetime]]:
    """The best of each peak length over ``rides`` and the end of the ride that set it: the first of equal ones."""
    best: dict[int, tuple[int, datetime.datetime]] = {}
    for ride in sorted(rides, key=_ended):
        for seconds, watts in peaks_of(ride).items():
            if watts and (seconds not in best or watts > best[seconds][0]):
                best[seconds] = watts, _ended(ride)
    return dict(sorted(best.items()))


def records(user) -> dict:
    """The best time on each route, the best of each peak length -- both with when they were set -- and the curve of
    each calendar year."""
    rides = _rides(user)
    years: dict[int, list] = {}
    for ride in rides:
        years.setdefault(day_of(ride).year, []).append(ride)
    return {
        "routes": [asdict(best) for best in route_bests(user)],
        "peaks": _peaks(rides),
        "years": {
            year: {seconds: watts for seconds, (watts, _) in _peaks(years[year]).items()} for year in sorted(years)
        },
    }
