"""Training and intervals.icu (FR-712-060..065, FR-712-042, FR-712-015): the member's rides read -- the last week when
Training opens, the whole history a year at a time on the button --, their sums kept and their twins marked; the FTP
intervals.icu gives a member's rides kept as a point; a workout sent to the calendar as a .zwo, and one fetched from
it. All through the member's own connection (``trainer.intervals``), whose key a coach never sees.
"""

from __future__ import annotations

import datetime
from http import HTTPStatus

from defusedxml import ElementTree
from django.core.cache import cache
from django.utils import timezone
from django.utils.translation import gettext
from django.views.decorators.debug import sensitive_variables

from trainer import intervals, zwo
from trainer.models import IntervalsConnection
from trainer.records import PEAK_SECONDS, peak_field

from . import dedup, ftp, workouts, zwo_out
from .models import ServiceRide, Workout

WEEK_DAYS = 7
#: the week's rides at most once in 10 minutes, each year of the history at most once an hour (FR-712-065)
WEEK_WINDOW_S, YEAR_WINDOW_S = 10 * 60, 60 * 60
YEAR_READ_S = 60  # a year's read is over by then: three calls of intervals.icu's, 10 s each at most
FIRST_YEAR = 1990  # of the history: what is dated before it was dated by a clock never set
_STRAVA = "STRAVA"  # intervals.icu's source of a ride it got from Strava: not read (FR-712-063)
_SHARES_FTP = 100  # a .zwo in shares read against 100 W: its watts are its shares in per cent


class BeingReadError(intervals.IntervalsError):
    """Another request reads it: asked for again in a moment, it is told."""


class WaitError(intervals.IntervalsError):
    """Asked again within the window: ``wait_s`` is the most the wait can be."""

    def __init__(self, message: str, wait_s: int):
        super().__init__(message)
        self.wait_s = wait_s


def _number(value) -> float | None:
    return value if isinstance(value, int | float) and not isinstance(value, bool) else None


def _sums(activity: dict, peaks: dict[int, int | None]) -> dict | None:
    """What is kept of an activity (FR-712-061), or None for one that is not a ride the site reads."""
    if activity.get("type") not in intervals.CYCLING or activity.get("source") == _STRAVA:
        return None
    try:
        started = datetime.datetime.fromisoformat(str(activity["start_date"]).replace("Z", "+00:00"))
        day = datetime.date.fromisoformat(str(activity["start_date_local"])[:10])
    except (KeyError, ValueError):
        return None
    joules = _number(activity.get("icu_joules"))
    return {
        "started_at": started, "ridden_on": day,
        "elapsed_s": int(_number(activity.get("elapsed_time")) or 0),
        "duration_s": int(_number(activity.get("moving_time")) or 0),
        "distance_m": _number(activity.get("distance")) or 0,
        "climb_m": _number(activity.get("total_elevation_gain")) or 0,
        "work_kj": round(joules / 1000, 1) if joules else None,
        "calories": _number(activity.get("calories")), "avg_hr": _number(activity.get("average_heartrate")),
        "max_hr": _number(activity.get("max_heartrate")), "measured_power": activity.get("device_watts") is True,
        "paired_event_id": _number(activity.get("paired_event_id")),
        **{peak_field(seconds): peaks.get(seconds) for seconds in PEAK_SECONDS},
    }  # fmt: skip


@sensitive_variables("key")
def _peaks(connection, key: str, oldest: datetime.date, newest: datetime.date) -> dict[str, dict[int, int | None]]:
    """Every activity's peak powers in one call: its best watts at each of the site's lengths."""
    params = {"oldest": oldest.isoformat(), "newest": newest.isoformat(), "secs": ",".join(map(str, PEAK_SECONDS))}
    path = f"/athlete/{connection.athlete_id}/activity-power-curves"
    payload = intervals._body(intervals._get(connection, key, path, params=params))
    secs = payload.get("secs") or list(PEAK_SECONDS)
    found = {}
    for curve in payload.get("curves") or []:
        watts = curve.get("watts") if isinstance(curve, dict) else None
        if isinstance(watts, list):
            found[str(curve.get("id"))] = {
                int(s): (round(w) if _number(w) else None) for s, w in zip(secs, watts, strict=False)
            }
    return found


def _kept(user, activity: dict, sums: dict) -> tuple[ServiceRide, bool]:
    ride, made = ServiceRide.objects.update_or_create(
        user=user, service=ServiceRide.Service.INTERVALS, external_id=str(activity["id"])[:64], defaults=sums
    )
    if made:
        dedup.service_ride_read(ride)
        if ride.measured_power and ride.duplicate_of_ride_id is None and ride.duplicate_of_id is None:
            tested = Workout.objects.filter(owner=user, intervals_event_id=ride.paired_event_id).exclude(test_rule="")
            test = tested.first() if ride.paired_event_id else None
            if test is not None:
                ftp.test_ridden(user, ride, test.test_rule)  # a head unit's ride of the test (FR-712-031)
    return ride, made


def _estimate_after(user, rides: list[ServiceRide]) -> None:
    """At the end of a read that brought rides with measured power, today's estimate (FR-712-040), fed by the newest of
    them -- when it is in the 90 days today's estimate counts: a year of the history read changes no FTP of today."""
    measured = [
        r for r in rides
        if r.measured_power and r.power_counts and r.duplicate_of_ride_id is None and r.duplicate_of_id is None
    ]  # fmt: skip
    if not measured:
        return
    newest, today = max(measured, key=lambda r: r.ridden_on), timezone.localdate()
    if newest.ridden_on >= today - datetime.timedelta(days=ftp.rules.WINDOW_DAYS):
        ftp.estimate(user, today, fed_by=newest)


@sensitive_variables("key")
def _read(user, oldest: datetime.date, newest: datetime.date) -> dict:
    connection, key = intervals._member(user)
    params = {"oldest": oldest.isoformat(), "newest": newest.isoformat()}
    activities = intervals._body(
        intervals._get(connection, key, f"/athlete/{connection.athlete_id}/activities", params=params), list
    )
    peaks = _peaks(connection, key, oldest, newest) if activities else {}
    came = already = 0
    failed: list[str] = []
    new: list[ServiceRide] = []
    for activity in activities:
        if not isinstance(activity, dict) or "id" not in activity:
            failed.append("an activity without its id")
            continue
        sums = _sums(activity, peaks.get(str(activity["id"]), {}))
        if sums is None:
            continue
        ride, made = _kept(user, activity, sums)
        came, already = came + made, already + (not made)
        if made:
            new.append(ride)
    # the rides it kept, for the caller to estimate from once it has what the estimate measures against (review)
    return {"came": came, "already": already, "failed": failed, "connection": connection, "key": key, "new": new}


@sensitive_variables("key")
def week(user) -> dict:
    """The last week's rides read, and the FTP intervals.icu gives the member's rides kept as a point (FR-712-042)."""
    if not intervals._allowed(user, "training-week", 1, WEEK_WINDOW_S):
        raise WaitError("intervals.icu was asked for these rides a moment ago", wait_s=WEEK_WINDOW_S)
    today = timezone.localdate()
    found = _read(user, today - datetime.timedelta(days=WEEK_DAYS), today)
    connection, key, new = found.pop("connection"), found.pop("key"), found.pop("new")
    try:
        watts = intervals._ride_ftp(connection, key)
        if watts:
            ftp.service_ftp(user, watts, today)
    finally:
        # after intervals.icu's FTP is kept: a member's first read has it to measure the week's hard rides against
        _estimate_after(user, new)
    return found


@sensitive_variables("key")
def _year(user, which: int) -> dict:
    found = _read(user, datetime.date(which, 1, 1), datetime.date(which, 12, 31))
    connection, key = found.pop("connection"), found.pop("key")
    _estimate_after(user, found.pop("new"))
    params = {"oldest": "1970-01-01", "newest": f"{which - 1}-12-31", "limit": 1}
    before = f"/athlete/{connection.athlete_id}/activities"
    older = which > FIRST_YEAR and intervals._body(intervals._get(connection, key, before, params=params), list)
    return {**found, "older": bool(older)}


def year(user, which: int) -> dict:
    """One calendar year's rides read, and whether intervals.icu has any activity before it (the button goes on).
    Within the hour after, intervals.icu is not asked for it again: it is told as it was left, nothing new in it."""
    mine = IntervalsConnection.objects.filter(user=user)
    athlete = mine.values_list("athlete_id", flat=True).first()
    slot = f"training-year-{which}:{user.pk}:{athlete}"
    found = cache.get(slot)
    if found is None:
        # one read of it at a time: each part opened as it went on held one more of the site's few threads (review)
        if not cache.add(f"{slot}:read", True, YEAR_READ_S):
            raise BeingReadError("intervals.icu is being asked for this year")
        try:
            found = _year(user, which)
            # kept once it is read, not as its read begins: one for a part since left, then failing, was lost (review)
            left = {**found, "came": 0, "already": found["came"] + found["already"], "kept": True}
            cache.set(slot, left, YEAR_WINDOW_S)
        finally:
            cache.delete(f"{slot}:read")
    if not found["older"]:
        # unless intervals.icu is taken off by now, or another athlete's (review)
        mine.filter(athlete_id=athlete).update(history_read_at=timezone.now())
    return found


@sensitive_variables("key")
def send(workout: Workout, by, date: datetime.date | None) -> Workout:
    """The workout put on the member's intervals.icu calendar as a .zwo, on its day -- an undated one on ``date``,
    which becomes its day. One with an event already -- sent before, or brought from there -- changes that event in
    place; one whose event is gone there, or that has none, is put by its uid, so sent again it replaces itself."""
    day = workout.date or date
    if day is None:
        raise workouts.WorkoutError("date: an undated workout goes to the calendar on a day")
    connection, key = intervals._member(workout.owner)
    data = zwo_out.zwo(workout.name, workout.steps, ftp.reference(workout.owner), description=workout.description)
    body = {
        "category": "WORKOUT", "type": "Ride", "indoor": True, "name": workout.name, "uid": str(workout.uid),
        "start_date_local": f"{day.isoformat()}T00:00:00", "filename": f"workout-{workout.pk}.zwo",
        "file_contents": data.decode("utf-8"),
    }  # fmt: skip
    events = f"/athlete/{connection.athlete_id}/events"
    try:
        response = None
        if workout.intervals_event_id:
            response = intervals._call(key, "PUT", f"{events}/{workout.intervals_event_id}", json=body)
        if response is None or response.status_code == HTTPStatus.NOT_FOUND:
            response = intervals._call(key, "POST", events, params={"upsertOnUid": "true"}, json=body)
    except intervals.IntervalsError as exc:
        if exc.revoked:
            connection.delete()
            raise intervals.NotConnectedError("intervals.icu no longer accepts your key: connect it again") from None
        raise
    if response.status_code != HTTPStatus.OK:
        raise intervals.IntervalsError(f"intervals.icu answered {response.status_code}")
    event = intervals._body(response)
    if workout.date == day:  # sent as it is, not changed: its last change stays its mentor's (review)
        workout.intervals_event_id = int(event["id"])
        workout.save(update_fields=["intervals_event_id"])
        return workout
    return workouts.change(workout, by, date=day, intervals_event_id=int(event["id"]))


def _steps_of(data: bytes) -> list[dict]:
    """A .zwo's steps in the site's form: in shares of FTP when it is written in shares, else in its own watts."""
    parsed = zwo.parse(data, _SHARES_FTP)  # a file the reader refuses raises here, before anything else reads it
    in_watts = zwo._ftp_override(ElementTree.fromstring(data, forbid_dtd=True)) is not None
    if in_watts:
        parsed = zwo.parse(data, None)  # its own ftpOverride: the watts are the file's
    key = "w" if in_watts else "pct"

    def target(watts: float) -> dict:
        return {key: round(watts) if in_watts else round(watts, 1)}

    steps, at = [], 0.0
    for raw in parsed["steps"]:
        step: dict = {"kind": "free", "min": raw["duration_s"] / 60}
        start, end = raw["power_w"], raw.get("power_end_w")
        if start is not None and end is not None and end != start:
            step.update(kind="ramp", **{"from": target(start), "to": target(end)})
        elif start is not None:
            step.update(kind="power", **target(start))
        if raw.get("cadence_rpm"):
            step["cad"] = int(raw["cadence_rpm"])
        cues = [c for c in parsed["cues"] if at <= c["at_s"] < at + raw["duration_s"]]
        if cues:
            step["cues"] = [{"at_s": round(c["at_s"] - at, 1), "text": c["text"][:200]} for c in cues]
        steps.append(step)
        at += raw["duration_s"]
    return steps


@sensitive_variables("key")
def planned_one(member, event_id: int) -> dict:
    """One of the member's planned cycling workouts as the site would keep it -- its description and steps besides what
    ``planned`` lists --, read from intervals.icu each time; nothing is saved."""
    connection, key = intervals._member(member)
    path = f"/athlete/{connection.athlete_id}/events/{event_id}"
    event = intervals._body(intervals._get(connection, key, path))
    listed = intervals._listed(event)
    if listed is None or event.get("category") != "WORKOUT":
        raise intervals.NotRideableError(gettext("This is not a cycling workout"))
    try:
        file = intervals._get(connection, key, f"{path}/download.zwo", accept="*/*")
    except intervals.NotFoundError:  # the workout is there: a 404 is told on Training as one gone (review)
        raise intervals.NotRideableError(gettext("intervals.icu hands out no steps of this workout")) from None
    try:
        steps = _steps_of(file.content)
    except zwo.ZwoError as exc:
        raise intervals.NotRideableError(str(exc)) from None
    description = str(event.get("description") or "")[:5000]
    return {**listed, "workout_id": _ours(member, [event_id]).get(event_id), "description": description, "steps": steps}


def fetch(member, by, event_id: int) -> Workout:
    """A planned workout of the member's intervals.icu calendar brought into their list, dated by its day; brought
    again, it replaces the one it made."""
    found = planned_one(member, event_id)
    day = datetime.date.fromisoformat(found["date"]) if found["date"] else None
    name, steps, description = found["name"] or str(event_id), found["steps"], found["description"]
    same = Workout.objects.filter(owner=member, intervals_event_id=event_id).first()
    if same is not None:
        return workouts.change(same, by, name=name, steps=steps, date=day, description=description)
    return workouts.create(
        member, by, name=name, steps=steps, date=day, description=description,
        source=Workout.Source.INTERVALS, intervals_event_id=event_id,
    )  # fmt: skip


def _ours(member, event_ids: list[int]) -> dict[int | None, int]:
    """The site's workouts among these events of intervals.icu, sent from here or brought here."""
    rows = Workout.objects.filter(owner=member, intervals_event_id__in=event_ids)
    return dict(rows.values_list("intervals_event_id", "pk"))


def planned(member) -> list[dict]:
    """The member's planned cycling workouts in intervals.icu from today for eight days, each with the site's workout
    it is, if any (sent from the site or brought here)."""
    listed = intervals.planned_workouts(member, timezone.localdate())
    ours = _ours(member, [row["id"] for row in listed])
    return [{**row, "workout_id": ours.get(row["id"])} for row in listed]
