"""Training (issue #712, specs/712-training): what the Training page reads and changes -- a member's workouts, the
ready workouts, FTP, threshold heart rate and weight -- with its rules. A member's training is theirs and their
mentor's alone (``training.access``): ``?member=<id>`` names the member a mentor acts for, and one the caller may not
see answers 404. The site owner edits the ready workouts (``accounts.roles.EDIT_READY_WORKOUTS``).
"""

from __future__ import annotations

import datetime
import functools
from http import HTTPStatus
from typing import Annotated, Any, Literal

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from ninja import Body, Field, Path, Router, Schema, Status
from ninja.errors import HttpError

from accounts.models import ManagedMember
from accounts.roles import EDIT_READY_WORKOUTS, at_least
from api.auth import member_auth
from api.schemas import LocalizedStr, asked_language, localize_field, refuse_nulls
from trainer import intervals
from trainer.records import counted
from training import access, assistant, display, ftp, own_plan, plan_file, progress, sync, weight, workouts
from training import steps as workout_steps
from training.estimates import hr_zones
from training.fit_out import FitRefusedError, fit
from training.models import (
    DESCRIPTION_LENGTH,
    NAME_LENGTH,
    FtpTestRule,
    FtpValue,
    ReadyWorkout,
    ThresholdHr,
    WeightEntry,
    Workout,
)
from training.zwo_out import ZwoRefusedError, zwo

router = Router(tags=["training"])


def _in_the_page_s_words(operation):
    """Every answer in the language of the page that asks: its refusals are shown there (FR-712-095)."""

    @functools.wraps(operation)
    def answer(request, *args, **kwargs):
        with translation.override(asked_language(request)):
            return operation(request, *args, **kwargs)

    return answer


router.add_decorator(_in_the_page_s_words)

LANGUAGES = tuple(code for code, _ in settings.LANGUAGES)


class WorkoutIn(Schema):
    name: str = Field(..., max_length=NAME_LENGTH)
    description: str = Field("", max_length=DESCRIPTION_LENGTH)
    date: datetime.date | None = None
    steps: list[dict[str, Any]] = Field(..., max_length=500)


class WorkoutPatch(Schema):
    name: str | None = Field(None, max_length=NAME_LENGTH)
    description: str | None = Field(None, max_length=DESCRIPTION_LENGTH)
    date: datetime.date | None = None
    steps: list[dict[str, Any]] | None = Field(None, max_length=500)


class TrainingWorkoutOut(Schema):
    id: int
    owner_id: int
    name: str
    description: str
    date: datetime.date | None
    steps: list[dict[str, Any]]
    source: str
    ready_id: int | None
    test_rule: str
    intervals_event_id: int | None
    author_id: int | None
    changed_by_id: int | None
    changed_by_name: str | None  # as the site shows a member's name; None once the account is gone
    changed_at: datetime.datetime
    needs_ftp: bool
    tss: int | None  # the plan's training stress with the owner's FTP (training.steps.tss)
    status: str | None  # planned, done, done_early, done_late, missed; none for an undated workout
    rides: int


class WordsIn(Schema):
    text: str = Field(..., max_length=assistant.MAX_TEXT)
    steps: list[dict[str, Any]] = Field(default_factory=list, max_length=500)  # the workout the words change, if any
    today: datetime.date | None = None  # the member's own day, for their "tomorrow"; the site's when left out


class UnsaidOut(Schema):
    step: list[int]  # which step, from 0; two numbers for one inside a block: the block, then the step in it
    # no power named: the step is free; no length: it lasts until the rider goes on; check: a figure of it does not
    # stand in the words, the assistant having worked it out, or is left out
    what: Literal["power", "length", "check"]


class FilledOut(Schema):
    name: str  # empty when the words give none
    steps: list[dict[str, Any]]
    missing: list[UnsaidOut]  # what the member is to set or look over
    date: datetime.date | None  # the day the words say it will be ridden


class ReadyIn(Schema):
    group: ReadyWorkout.Group
    name: LocalizedStr
    description: LocalizedStr = LocalizedStr()
    steps: list[dict[str, Any]] = Field(..., max_length=500)
    test_rule: FtpTestRule = FtpTestRule.NONE
    order: int = Field(0, ge=0, le=10_000)


class ReadyOut(Schema):
    id: int
    group: str
    name: LocalizedStr
    description: LocalizedStr
    steps: list[dict[str, Any]]
    test_rule: str
    order: int
    active: bool
    needs_ftp: bool


class FtpValueOut(Schema):
    id: int
    day: datetime.date
    watts: int
    kind: str
    source: str
    proposed: bool
    ride_id: int | None
    service_ride_id: int | None


class FtpOut(Schema):
    reference: int | None  # what the ride uses: the accepted FTP, else intervals.icu's starting value
    accepted: int | None
    waiting: FtpValueOut | None  # the one proposal waiting for a press
    history: list[FtpValueOut]


class ThresholdOut(Schema):
    day: datetime.date
    bpm: int
    zones: list[list[int | None]]


class WeightIn(Schema):
    kg: float = Field(..., ge=10, le=160)
    day: datetime.date | None = None  # the member's own day; the site's when left out


class WeightOut(Schema):
    id: int
    day: datetime.date
    kg: float
    where: str


def _today(today: datetime.date | None) -> datetime.date:
    return today or timezone.localdate()


def _workout_out(workout: Workout, status: dict, owner_ftp: int | None) -> TrainingWorkoutOut:
    return TrainingWorkoutOut(
        id=workout.pk, owner_id=workout.owner_id, name=workout.name, description=workout.description,
        date=workout.date, steps=workout.steps, tss=workout_steps.tss(workout.steps, owner_ftp),
        source=workout.source, ready_id=workout.ready_id, test_rule=workout.test_rule,
        intervals_event_id=workout.intervals_event_id, author_id=workout.author_id,
        changed_by_id=workout.changed_by_id, changed_at=workout.changed_at,
        changed_by_name=workout.changed_by.public_display_name if workout.changed_by else None,
        needs_ftp=workout_steps.needs_ftp(workout.steps), status=status["status"], rides=status["rides"],
    )  # fmt: skip


def _one(workout: Workout, today: datetime.date | None = None) -> TrainingWorkoutOut:
    found = workouts.statuses([workout], _today(today))[workout.pk]
    return _workout_out(workout, found, ftp.reference(workout.owner))


def _owned(request, workout_id: int, member: int | None) -> Workout:
    owner = access.member_for(request.auth, member)
    return get_object_or_404(Workout, pk=workout_id, owner=owner)


def _refused(exc: Exception) -> HttpError:
    return HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, str(exc))


# -- Workouts ---------------------------------------------------------------


@router.get(
    "/workouts", response=list[TrainingWorkoutOut], auth=member_auth, summary="A member's workouts with their status"
)
def list_workouts(request, member: int | None = None, today: datetime.date | None = None):
    owner = access.member_for(request.auth, member)
    own_plan.convert(owner)  # the ride's own plan, the first time the member's Training is met (FR-712-033)
    rows = list(Workout.objects.filter(owner=owner).select_related("changed_by"))
    found, owner_ftp = workouts.statuses(rows, _today(today)), ftp.reference(owner)
    return [_workout_out(w, found[w.pk], owner_ftp) for w in rows]


@router.post("/workouts", response={HTTPStatus.CREATED: TrainingWorkoutOut}, auth=member_auth, summary="Make a workout")
def create_workout(request, payload: WorkoutIn, member: int | None = None):
    owner = access.member_for(request.auth, member)
    try:
        made = workouts.create(
            owner, request.auth, name=payload.name, steps=payload.steps, date=payload.date,
            description=payload.description,
        )  # fmt: skip
    except workouts.WorkoutError as exc:
        raise _refused(exc) from None
    return Status(HTTPStatus.CREATED, _one(made))


@router.post(
    "/workouts/import",
    response={HTTPStatus.CREATED: list[TrainingWorkoutOut]},
    auth=member_auth,
    summary="Take in a plan file as training_plan_generator writes it: one workout or a list",
)
def import_plan(request, payload: Body[list[dict[str, Any]] | dict[str, Any]], member: int | None = None):
    owner = access.member_for(request.auth, member)
    try:
        kept = plan_file.take_in(owner, request.auth, payload)
    except (plan_file.PlanFileError, workouts.WorkoutError) as exc:
        raise _refused(exc) from None
    found, owner_ftp = workouts.statuses(kept, timezone.localdate()), ftp.reference(owner)
    return Status(HTTPStatus.CREATED, [_workout_out(w, found[w.pk], owner_ftp) for w in kept])


@router.post(
    "/workouts/from-words",
    response=FilledOut,
    auth=member_auth,
    summary="A workout's steps from a member's own words, by a language model; nothing is saved",
)
def workout_from_words(request, payload: WordsIn):
    """The steps the words describe, or -- with ``steps`` -- that workout changed as they say, and the day they name for
    it, counted from ``today``, the member's own day: the site's when it is left out or more than a day off. No power,
    cadence, heart rate or gear is made up: what the words leave unsaid, or the assistant worked out, is under
    ``missing``. 422 with why when they are no workout's, or it is too long for the assistant or past the site's limits;
    403 without a confirmed address; 429 when the day's requests are used up; 503 while another request is answered or
    the model gives none."""
    if not assistant.offered(request.auth):
        if not settings.ASSISTANT_LLM_API_KEY:
            raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, _("The assistant is not set up on this site."))
        raise HttpError(HTTPStatus.FORBIDDEN, "A confirmed address is required")
    try:
        return assistant.fill(request.auth, payload.text, payload.steps, payload.today)
    except assistant.RefusedError as exc:
        raise _refused(exc) from None
    except assistant.LimitError as exc:
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, str(exc)) from None
    except assistant.BusyError as exc:
        raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, str(exc)) from None


@router.get("/workouts/{workout_id}", response=TrainingWorkoutOut, auth=member_auth, summary="One workout")
def get_workout(request, workout_id: int, member: int | None = None, today: datetime.date | None = None):
    return _one(_owned(request, workout_id, member), today)


@router.put("/workouts/{workout_id}", response=TrainingWorkoutOut, auth=member_auth, summary="Change a workout")
def change_workout(request, workout_id: int, payload: WorkoutPatch, member: int | None = None):
    workout = _owned(request, workout_id, member)
    given = payload.dict(exclude_unset=True)
    try:
        workouts.change(
            workout, request.auth, name=given.get("name"), steps=given.get("steps"),
            date=given["date"] if "date" in given else ..., description=given.get("description"),
        )  # fmt: skip
    except workouts.WorkoutError as exc:
        raise _refused(exc) from None
    return _one(workout)


@router.delete("/workouts/{workout_id}", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Delete")
def delete_workout(request, workout_id: int, member: int | None = None):
    _owned(request, workout_id, member).delete()  # erased; its rides keep their sums (FR-712-010)
    return Status(HTTPStatus.NO_CONTENT, None)


@router.post(
    "/workouts/{workout_id}/copy-to/{member_id}",
    response={HTTPStatus.CREATED: TrainingWorkoutOut},
    auth=member_auth,
    summary="Give one of my workouts to a member I mentor, dated",
)
def copy_workout(request, workout_id: int, member_id: int, date: datetime.date | None = None):
    own = get_object_or_404(Workout, pk=workout_id, owner=request.auth)
    member = access.member_for(request.auth, member_id)
    if member == request.auth:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "A copy goes to a member you mentor")
    try:
        return Status(HTTPStatus.CREATED, _one(workouts.copy_to(own, member, request.auth, date)))
    except workouts.WorkoutError as exc:
        raise _refused(exc) from None


def _file(workout: Workout, kind: str) -> HttpResponse:
    owner_ftp = ftp.reference(workout.owner)
    try:
        if kind == "zwo":
            data = zwo(workout.name, workout.steps, owner_ftp, description=workout.description)
        else:
            data = fit(workout.name, workout.steps, owner_ftp)
    except (ZwoRefusedError, FitRefusedError) as exc:
        raise _refused(exc) from None
    content_type = "application/xml" if kind == "zwo" else "application/octet-stream"
    response = HttpResponse(data, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="workout-{workout.pk}.{kind}"'
    return response


@router.get("/workouts/{workout_id}/file.zwo", auth=member_auth, summary="A workout as a .zwo file")
def workout_zwo(request, workout_id: int, member: int | None = None):
    return _file(_owned(request, workout_id, member), "zwo")


@router.get("/workouts/{workout_id}/file.fit", auth=member_auth, summary="A workout as a FIT workout file")
def workout_fit(request, workout_id: int, member: int | None = None):
    return _file(_owned(request, workout_id, member), "fit")


# -- Ready workouts -----------------------------------------------------------


def _ready_out(ready: ReadyWorkout) -> ReadyOut:
    return ReadyOut(
        id=ready.pk, group=ready.group, name=localize_field(ready, "name"),
        description=localize_field(ready, "description"), steps=ready.steps, test_rule=ready.test_rule,
        order=ready.order, active=ready.active, needs_ftp=workout_steps.needs_ftp(ready.steps),
    )  # fmt: skip


def _owner(request) -> None:
    if not at_least(request.auth, EDIT_READY_WORKOUTS):
        raise HttpError(HTTPStatus.FORBIDDEN, "Only the site owner changes the ready workouts")


def _ready_fields(payload: ReadyIn) -> dict:
    try:
        workout_steps.check(payload.steps)
    except workout_steps.StepsError as exc:
        raise _refused(exc) from None
    names, descriptions = payload.name.dict(), payload.description.dict()
    if not all(names[lang].strip() for lang in LANGUAGES):
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "name: in ru, kk and en")
    return {
        "group": payload.group, "steps": workout_steps.whole(payload.steps), "test_rule": payload.test_rule,
        "order": payload.order,
        "name": names["ru"], "description": descriptions["ru"],
        **{f"name_{lang}": names[lang].strip()[:120] for lang in LANGUAGES},
        **{f"description_{lang}": descriptions[lang][:2000] for lang in LANGUAGES},
    }  # fmt: skip


@router.get("/ready", response=list[ReadyOut], auth=member_auth, summary="The site's ready workouts")
def list_ready(request, hidden: bool = False):
    rows = ReadyWorkout.objects.all()
    if not (hidden and at_least(request.auth, EDIT_READY_WORKOUTS)):
        rows = rows.filter(active=True)
    return [_ready_out(r) for r in rows]


@router.get("/ready/{ready_id}", response=ReadyOut, auth=member_auth, summary="One ready workout")
def get_ready(request, ready_id: int):
    return _ready_out(get_object_or_404(ReadyWorkout, pk=ready_id, active=True))


@router.post("/ready", response={HTTPStatus.CREATED: ReadyOut}, auth=member_auth, summary="Add a ready workout")
def create_ready(request, payload: ReadyIn):
    _owner(request)
    if ReadyWorkout.objects.count() >= 200:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, "The site keeps at most 200 ready workouts")
    return Status(HTTPStatus.CREATED, _ready_out(ReadyWorkout.objects.create(**_ready_fields(payload))))


@router.put("/ready/{ready_id}", response=ReadyOut, auth=member_auth, summary="Change a ready workout")
def change_ready(request, ready_id: int, payload: ReadyIn):
    _owner(request)
    ready = get_object_or_404(ReadyWorkout, pk=ready_id)
    for key, value in _ready_fields(payload).items():
        setattr(ready, key, value)
    ready.save()
    return _ready_out(ready)


@router.delete("/ready/{ready_id}", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Hide one")
def hide_ready(request, ready_id: int):
    _owner(request)
    ReadyWorkout.objects.filter(pk=ready_id).update(active=False)  # hidden, not erased (constitution IX)
    return Status(HTTPStatus.NO_CONTENT, None)


@router.post(
    "/ready/{ready_id}/show", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Show it again"
)
def show_ready(request, ready_id: int):
    _owner(request)
    ReadyWorkout.objects.filter(pk=ready_id).update(active=True)
    return Status(HTTPStatus.NO_CONTENT, None)


@router.post(
    "/ready/{ready_id}/take",
    response={HTTPStatus.CREATED: TrainingWorkoutOut},
    auth=member_auth,
    summary="Copy a ready workout into a member's list",
)
def take_ready(
    request, ready_id: int, member: int | None = None, date: datetime.date | None = None, lang: str | None = None
):
    owner = access.member_for(request.auth, member)
    ready = get_object_or_404(ReadyWorkout, pk=ready_id, active=True)
    # the copy's words: the language asked for, else the reader's own, else the request's
    asked = (lang, request.auth.preferred_language, translation.get_language(), settings.LANGUAGE_CODE)
    language = next(code for code in asked if code in LANGUAGES)
    try:
        made = workouts.take(ready, owner, request.auth, language=language, date=date)
    except workouts.WorkoutError as exc:
        raise _refused(exc) from None
    return Status(HTTPStatus.CREATED, _one(made))


# -- FTP, threshold heart rate, weight -------------------------------------


def _ftp_value(value: FtpValue, waiting: FtpValue | None = None) -> FtpValueOut:
    return FtpValueOut(
        id=value.pk, day=value.day, watts=value.watts, kind=value.kind, source=value.source,
        proposed=value == waiting, ride_id=value.ride_id, service_ride_id=value.service_ride_id,
    )  # fmt: skip


@router.get("/ftp", response=FtpOut, auth=member_auth, summary="A member's FTP: what rides use, the proposal, history")
def get_ftp(request, member: int | None = None):
    owner = access.member_for(request.auth, member)
    values = list(ftp.standing(FtpValue.objects.filter(user=owner)))
    accepted = [v for v in values if v.kind == FtpValue.Kind.ACCEPTED]
    waiting = ftp.waiting(owner)
    return FtpOut(
        reference=ftp.reference(owner), accepted=accepted[-1].watts if accepted else None,
        waiting=_ftp_value(waiting, waiting) if waiting else None, history=[_ftp_value(v, waiting) for v in values],
    )  # fmt: skip


@router.post("/ftp/{value_id}/accept", response=FtpValueOut, auth=member_auth, summary="Accept the waiting proposal")
def accept_ftp(request, value_id: int, member: int | None = None):
    owner = access.member_for(request.auth, member)
    value = get_object_or_404(FtpValue, pk=value_id, user=owner)
    try:
        return _ftp_value(ftp.accept(value, request.auth))
    except ValueError as exc:
        raise HttpError(HTTPStatus.CONFLICT, str(exc)) from None


@router.get("/threshold-hr", response=list[ThresholdOut], auth=member_auth, summary="The threshold heart rate's days")
def get_threshold(request, member: int | None = None):
    owner = access.member_for(request.auth, member)
    return [
        ThresholdOut(day=v.day, bpm=v.bpm, zones=[list(z) for z in hr_zones(v.bpm)])
        for v in ftp.standing(ThresholdHr.objects.filter(user=owner))
    ]


def _weight_out(entry: WeightEntry) -> WeightOut:
    return WeightOut(id=entry.pk, day=entry.day, kg=float(entry.kg), where=entry.where)


@router.get("/weight", response=list[WeightOut], auth=member_auth, summary="A member's weight log")
def get_weight(request, member: int | None = None):
    owner = access.member_for(request.auth, member)
    return [_weight_out(e) for e in WeightEntry.objects.filter(user=owner)]


@router.post("/weight", response={HTTPStatus.CREATED: WeightOut}, auth=member_auth, summary="Log a member's weight")
def add_weight(request, payload: WeightIn, member: int | None = None):
    owner = access.member_for(request.auth, member)
    try:
        entry = weight.set_on_training(owner, payload.kg, payload.day or timezone.localdate(), WeightEntry.Where.API)
    except weight.WeightError as exc:
        raise _refused(exc) from None
    return Status(HTTPStatus.CREATED, _weight_out(entry))


@router.delete(
    "/weight/{entry_id}", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Delete an entry"
)
def delete_weight(request, entry_id: int, member: int | None = None):
    owner = access.member_for(request.auth, member)
    weight.delete(get_object_or_404(WeightEntry, pk=entry_id, user=owner))
    return Status(HTTPStatus.NO_CONTENT, None)


# -- intervals.icu ------------------------------------------------------------


class SyncOut(Schema):
    came: int  # rides read for the first time
    already: int  # rides read before
    failed: list[str]
    older: bool | None = None  # a year's read: intervals.icu has activities before it (the button goes on)
    kept: bool = False  # a year read within the hour: told as it was left, intervals.icu not asked


class PlannedOut(Schema):
    id: int
    date: str
    name: str
    duration_s: int | None
    workout_id: int | None  # the site's workout it is, sent from here or brought here


class PlannedStepsOut(PlannedOut):
    description: str
    steps: list[dict[str, Any]]  # as the site would keep them: in shares of FTP, or in the workout's own watts


def _intervals(call, *args):
    """A call through the member's own intervals.icu connection, its refusals as the API's answers."""
    try:
        return call(*args)
    except sync.BeingReadError as exc:
        raise HttpError(HTTPStatus.LOCKED, str(exc)) from None
    except sync.WaitError as exc:
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, f"{exc} -- wait at most {exc.wait_s} s") from None
    except intervals.TooManyTriesError as exc:
        raise HttpError(HTTPStatus.TOO_MANY_REQUESTS, str(exc)) from None
    except intervals.NotConnectedError as exc:
        raise HttpError(HTTPStatus.CONFLICT, str(exc)) from None
    except intervals.NotFoundError as exc:
        raise HttpError(HTTPStatus.NOT_FOUND, str(exc)) from None
    except (intervals.NotRideableError, workouts.WorkoutError, ZwoRefusedError) as exc:
        raise _refused(exc) from None  # a workout its .zwo cannot hold says why, as its download does
    except intervals.IntervalsError as exc:
        raise HttpError(HTTPStatus.SERVICE_UNAVAILABLE, str(exc)) from None


@router.post("/sync/week", response=SyncOut, auth=member_auth, summary="Read the last week's rides from intervals.icu")
def sync_week(request, member: int | None = None):
    return _intervals(sync.week, access.member_for(request.auth, member))


@router.post("/sync/year/{year}", response=SyncOut, auth=member_auth, summary="Read one year of the ride history")
def sync_year(request, year: int = Path(..., ge=sync.FIRST_YEAR, le=2100), member: int | None = None):
    return _intervals(sync.year, access.member_for(request.auth, member), year)


@router.get("/intervals/workouts", response=list[PlannedOut], auth=member_auth, summary="intervals.icu's planned ones")
def intervals_planned(request, member: int | None = None):
    return _intervals(sync.planned, access.member_for(request.auth, member))


@router.get(
    "/intervals/workouts/{event_id}",
    response=PlannedStepsOut,
    auth=member_auth,
    summary="One of them with its steps, read from intervals.icu each time; nothing is saved",
)
def intervals_planned_one(
    request, event_id: int = Path(..., ge=1, le=2**31 - 1), member: int | None = None
):  # intervals.icu's ids are int32
    return _intervals(sync.planned_one, access.member_for(request.auth, member), event_id)


@router.post(
    "/workouts/{workout_id}/intervals", response=TrainingWorkoutOut, auth=member_auth, summary="Send to intervals.icu"
)
def send_to_intervals(request, workout_id: int, member: int | None = None, date: datetime.date | None = None):
    workout = _owned(request, workout_id, member)
    # the member's calendar is theirs to fill: a mentor plans on the site, the member sends (the maintainer, 2026-12-22)
    if workout.owner != request.auth:
        raise HttpError(HTTPStatus.FORBIDDEN, "Only the member sends their workouts to intervals.icu")
    return _one(_intervals(sync.send, workout, request.auth, date))


@router.post(
    "/intervals/fetch/{event_id}",
    response={HTTPStatus.CREATED: TrainingWorkoutOut},
    auth=member_auth,
    summary="Bring a planned workout from intervals.icu",
)
def fetch_from_intervals(
    request, event_id: int = Path(..., ge=1, le=2**31 - 1), member: int | None = None
):  # intervals.icu's ids are int32
    owner = access.member_for(request.auth, member)
    return Status(HTTPStatus.CREATED, _one(_intervals(sync.fetch, owner, request.auth, event_id)))


# -- Progress and records -----------------------------------------------------


def _period(since: datetime.date | None, until: datetime.date | None) -> tuple:
    if since and until and until < since:
        raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("The period ends before it begins"))
    return since, until


class VolumeOut(Schema):
    rides: int
    hours: float
    km: float
    climb_m: float
    kcal: int
    estimate: bool  # some of its kilocalories estimated (FR-712-071)


class WeekOut(VolumeOut):
    week: datetime.date  # its Monday


class MonthOut(VolumeOut):
    month: datetime.date  # its first day


class FtpPointOut(Schema):
    day: datetime.date
    watts: int
    kind: str
    source: str
    w_per_kg: float | None


class DayValueOut(Schema):
    day: datetime.date
    value: float


class ProgressOut(Schema):
    weeks: list[WeekOut]
    months: list[MonthOut]
    ftp: list[FtpPointOut]
    threshold_hr: list[DayValueOut]
    weight: list[DayValueOut]
    # the weight the virtual ride keeps, offered for one press while the log is empty (FR-712-051)
    ride_kg: float | None = None


class PeakOut(Schema):
    seconds: int
    watts: int


RideSource = Literal["site", "intervals"]  # where a ride is from: the site's own, or read from intervals.icu


class RideKey(Schema):
    source: RideSource
    id: int


class PeakRecordOut(PeakOut):
    finished_at: datetime.datetime  # the end of the ride it was set on
    ride: RideKey


class CurvePeakOut(PeakOut):
    ride: RideKey


class CurveOut(Schema):
    year: int
    peaks: list[CurvePeakOut]


class PoweredRideOut(RideKey):
    """A ride as its power is judged by (FR-712-083)."""

    day: datetime.date  # its rider's own
    finished_at: datetime.datetime
    name: str  # its route's; none for a ride read from a service
    kind: str = Field(..., description="A word in the language asked for; none for a ride read from a service")
    duration_s: int  # this, the next three and the peaks: the whole ride's, a race's cool-down in them
    distance_m: int
    climb_m: int
    avg_power_w: int | None
    measured: bool  # by a power meter or a trainer
    peaks: list[PeakOut]
    power_counts: bool
    strava_url: str
    intervals_url: str


class RouteRecordOut(Schema):
    route: str
    route_name: str
    duration_s: float
    finished_at: datetime.datetime
    attempts: int
    best_avg_power_w: int | None


class TrainingRecordsOut(Schema):
    routes: list[RouteRecordOut]
    peaks: list[PeakRecordOut]
    years: list[CurveOut]  # every year's, whatever the period
    rides: list[PoweredRideOut]  # those the peaks and the curves name, and those whose power does not count


def _set_on(ride) -> dict:
    """The ride a peak was set on, and when it ended."""
    return {"finished_at": progress.ended(ride), "ride": {"source": progress.where(ride), "id": ride.pk}}


def _ride_out(ride: dict) -> PoweredRideOut:
    peaks = [PeakOut(seconds=seconds, watts=watts) for seconds, watts in ride["peaks"].items()]
    return PoweredRideOut(**{**ride, "peaks": peaks})


@router.get("/progress", response=ProgressOut, auth=member_auth, summary="Volume, FTP, threshold HR and weight")
def get_progress(
    request, member: int | None = None, since: datetime.date | None = None, until: datetime.date | None = None
):
    """The volume by weeks and by months, the FTP, the threshold heart rate and the weight, from ``since`` to ``until``,
    either end left open."""
    owner = access.member_for(request.auth, member)
    period = _period(since, until)
    volume, found = progress.volume(owner, *period), progress.series(owner, *period)
    return ProgressOut(
        weeks=[WeekOut(**week) for week in volume["weeks"]],
        months=[MonthOut(**month) for month in volume["months"]],
        ftp=[FtpPointOut(**point) for point in found["ftp"]],
        threshold_hr=[DayValueOut(day=v["day"], value=v["bpm"]) for v in found["threshold_hr"]],
        weight=[DayValueOut(day=v["day"], value=v["kg"]) for v in found["weight"]],
        ride_kg=weight.kept_on_ride(owner),
    )


@router.get(
    "/records", response=TrainingRecordsOut, auth=member_auth, summary="Route records, best peaks, curves by year"
)
def get_records(
    request, member: int | None = None, since: datetime.date | None = None, until: datetime.date | None = None
):
    """The best time on each route and the best of each peak length from ``since`` to ``until``, either end left open;
    the curve of every year."""
    owner = access.member_for(request.auth, member)
    found = progress.records(owner, *_period(since, until))
    return TrainingRecordsOut(
        routes=[RouteRecordOut(**route) for route in found["routes"]],
        peaks=[PeakRecordOut(seconds=s, watts=w, **_set_on(ride)) for s, (w, ride) in found["peaks"].items()],
        years=[
            CurveOut(year=year, peaks=[CurvePeakOut(seconds=s, watts=w, **_set_on(r)) for s, (w, r) in curve.items()])
            for year, curve in found["years"].items()
        ],
        rides=[_ride_out(ride) for ride in found["rides"]],
    )


class PowerIn(Schema):
    counts: bool  # false: its power leaves the peaks, the curves and the FTP (FR-712-083)


@router.put(
    "/rides/{source}/{ride_id}/power",
    response=PoweredRideOut,
    auth=member_auth,
    summary="Count a ride's power, or not",
)
def count_ride_power(request, source: RideSource, ride_id: int, payload: PowerIn, member: int | None = None):
    owner = access.member_for(request.auth, member)
    rides = counted(owner) if source == progress.SITE else progress.service_rides(owner)
    ride = get_object_or_404(rides, pk=ride_id)
    ftp.count_power(ride, payload.counts)
    return _ride_out(progress.told(ride))


# -- How the reader likes it shown (training.display) -------------------------


class DisplayOut(Schema):
    period: display.Period
    since: datetime.date | None  # of a custom period
    until: datetime.date | None
    curves: display.Curves
    turn: int  # the surface's, in degrees
    tilt: int
    hidden_years: list[int]
    folds: dict[display.Fold, bool]  # every one's key: open (true) or folded (false)


Year = Annotated[int, Field(ge=1990, le=2100)]


class DisplayPatch(Schema):
    period: display.Period | None = None
    since: datetime.date | None = None
    until: datetime.date | None = None
    curves: display.Curves | None = None
    turn: int | None = Field(None, ge=0, lt=360)
    tilt: int | None = Field(None, ge=display.TILT[0], le=display.TILT[1])
    hidden_years: list[Year] | None = Field(None, max_length=100)
    folds: dict[display.Fold, bool] | None = None  # those changed alone; the others stay as they are


@router.get("/display", response=DisplayOut, auth=member_auth, summary="How I like Training shown")
def my_display(request):
    return display.kept(request.auth)


@router.patch("/display", response=DisplayOut, auth=member_auth, summary="Keep how I like Training shown")
def keep_display(request, payload: DisplayPatch):
    chosen = payload.model_dump(mode="json", exclude_unset=True)
    refuse_nulls(chosen, *(field for field in display.DEFAULTS if field not in ("since", "until")))
    with transaction.atomic():  # looked at as kept: another tab may have changed the other day meanwhile
        kept = display.keep(request.auth, chosen)
        _period(kept["since"], kept["until"])
        if kept["period"] == display.Period.CUSTOM and not (kept["since"] and kept["until"]):
            raise HttpError(HTTPStatus.UNPROCESSABLE_ENTITY, _("A period of your own needs its first and its last day"))
    return kept


# -- The mentor notice --------------------------------------------------------


@router.post(
    "/notice/seen", response={HTTPStatus.NO_CONTENT: None}, auth=member_auth, summary="Close the mentor notice"
)
def notice_seen(request):
    # only the accepted links: a request still waiting names no mentor yet, and shows once accepted (plan, FR-712-004)
    ManagedMember.objects.filter(member=request.auth, accepted_at__isnull=False).update(training_told=True)
    return Status(HTTPStatus.NO_CONTENT, None)
