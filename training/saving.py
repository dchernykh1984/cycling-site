"""A virtual ride saved with Training's sums (FR-712-032, FR-712-031, FR-712-041, FR-712-043, FR-712-062): which
workout it rode -- an id not the member's, or gone, dropped and the ride still saved --, its start and the rider's own
day, its work and its heart rate over its best 20 minutes from its track; then its twins marked, FTP estimated, a test's
result proposed and the threshold heart rate worked out, in the same request.
"""

from __future__ import annotations

import datetime

from trainer.models import VirtualRide

from . import dedup, ftp
from .models import ReadyWorkout, Workout

#: the effort whose heart rate gives the threshold (FR-712-043): the track's points come one a second
PEAK_HR_SECONDS = 1200
_T, _POWER, _HR = 0, 6, 8  # a track point's time, power and heart rate (trainer/tracks.py)


def workout_of(user, workout_id: int | None) -> Workout | None:
    return Workout.objects.filter(pk=workout_id, owner=user).first() if workout_id else None


def ready_of(ready_id: int | None) -> ReadyWorkout | None:
    return ReadyWorkout.objects.filter(pk=ready_id).first() if ready_id else None


def track_sums(track: list | None) -> dict:
    """The work on the pedals (a point a second, as the ride's upload to Strava sums it) and the mean heart rate over
    the best 20 minutes of power, when the heart rate was read through most of them."""
    if not track:
        return {"work_kj": None, "peak_20m_hr": None}
    power = [point[_POWER] for point in track]
    sums: dict = {"work_kj": round(sum(power) / 1000, 1), "peak_20m_hr": None}
    if len(track) >= PEAK_HR_SECONDS:
        window = best = sum(power[:PEAK_HR_SECONDS])
        at = 0
        for k in range(PEAK_HR_SECONDS, len(power)):
            window += power[k] - power[k - PEAK_HR_SECONDS]
            if window > best:
                best, at = window, k - PEAK_HR_SECONDS + 1
        pulses = [point[_HR] for point in track[at : at + PEAK_HR_SECONDS] if point[_HR] > 0]
        if len(pulses) >= PEAK_HR_SECONDS * 0.9:
            sums["peak_20m_hr"] = round(sum(pulses) / len(pulses))
    return sums


def started_at(finished_at: datetime.datetime, track: list | None, duration_s: float) -> datetime.datetime:
    """When the ride started: its finish less its track's span (pauses in it), else less its time."""
    seconds = track[-1][_T] if track else duration_s
    return finished_at - datetime.timedelta(seconds=seconds)


def ridden_on(said: datetime.date | None, start: datetime.datetime) -> datetime.date | None:
    """The day the page said the ride started on, the rider's own -- trusted within a day of its start in UTC (a time
    zone is at most 14 hours off it)."""
    if said is None or abs((said - start.astimezone(datetime.UTC).date()).days) > 1:
        return None
    return said


def after_save(ride: VirtualRide, group_rule: str = "") -> dict:
    """The twins marked, the estimates run; what an FTP test ridden came to: its proposal's watts, or why none.
    ``group_rule``: the test rule of a workout together's one workout for all, as gathered -- a creator's own test
    counts for the riders it is not linked to (specs/723-group-workouts)."""
    dedup.site_ride_saved(ride)
    test: dict | None = None
    rule = (
        (ride.workout.test_rule if ride.workout else "")
        or (ride.ready_workout.test_rule if ride.ready_workout else "")
        or group_rule
    )
    measured = ride.power_source == VirtualRide.PowerSource.MEASURED
    if rule:
        value = ftp.test_ridden(ride.user, ride, rule) if measured else None
        # none: the test was ridden on estimated power or in demo mode (the power source says which), or gave no result
        why = None if value else (ride.power_source if not measured else "no_result")
        test = {"watts": value.watts if value else None, "proposed": bool(value and value.proposed), "why": why}
    if measured:
        ftp.estimate(ride.user, ftp.day_of(ride), fed_by=ride)
        ftp.threshold_from(ride)
    return {"ftp_test": test}
