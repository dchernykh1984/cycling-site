"""What the virtual ride reads of Training (FR-712-030, FR-712-034, FR-712-035, FR-712-091), under
/api/v1/virtual-ride/training/ -- the desktop app's token reaches only there: the member's workouts from yesterday to
eight days ahead by the site's date (every rider's eight days fall inside) and the 100 undated ones changed last, the
ready workouts (guests too), and the FTP the ride rides with. Each workout comes with its steps expanded, in watts with
that FTP, so a copy of the list rides offline; with no FTP, a workout with a share of it says so and rides nothing (the
page greys it). The addresses take no date: the page picks its days by the rider's own calendar.
"""

from __future__ import annotations

import datetime
from http import HTTPStatus
from typing import Any

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone, translation
from ninja import Field, Router, Schema
from ninja.errors import HttpError

from accounts.access import needs_email_confirmation
from api.auth import AppTokenAuth, OptionalApiTokenAuth, virtual_ride_auth
from api.schemas import LocalizedStr, localize_field
from training import ftp, own_plan
from training import steps as workout_steps
from training.models import ReadyWorkout, Workout

router = Router(tags=["virtual ride"])

BEHIND, AHEAD = datetime.timedelta(days=1), datetime.timedelta(days=8)
UNDATED = 100
LANGUAGES = tuple(code for code, _ in settings.LANGUAGES)
# the ready workouts are the site's, no one's data: a guest reads them, a member's page or app with their FTP
_READER = [AppTokenAuth(), OptionalApiTokenAuth()]


class RideWorkoutOut(Schema):
    id: int
    name: str
    description: str
    date: datetime.date | None
    source: str
    test_rule: str
    intervals_event_id: int | None
    steps: list[dict[str, Any]]  # expanded: training.steps.expand
    needs_ftp: bool
    ftp_w: int | None
    tss: int | None
    # its length, listed beside it -- known with no FTP too, when no steps come: the timed steps' seconds, and whether
    # a step lasts as long as the rider takes (review)
    duration_s: int
    untimed: bool
    # a step's power in watts: set for a workout together, everyone rides the same watts (specs/723-group-workouts)
    in_watts: bool


class RideReadyOut(Schema):
    id: int
    group: str
    order: int
    name: LocalizedStr
    description: LocalizedStr
    test_rule: str
    steps: list[dict[str, Any]]
    needs_ftp: bool
    ftp_w: int | None
    duration_s: int
    untimed: bool
    in_watts: bool


class RideFtpOut(Schema):
    ftp_w: int | None  # the accepted FTP, else intervals.icu's starting value (FR-712-034)


def _language(request) -> str:
    """The page's language, which it names on every call (X-Page-Language), else the request's."""
    code = request.headers.get("X-Page-Language", "")
    return code if code in LANGUAGES else translation.get_language()


def _reader(request):
    """The signed-in member reading, or None for a guest (an address not yet confirmed reads as a guest)."""
    user = request.auth if request.auth and request.auth.is_authenticated else request.user
    return user if user.is_authenticated and not needs_email_confirmation(user) else None


def _workout_out(workout: Workout, reference: int | None, language: str) -> RideWorkoutOut:
    ridden = workout_steps.expand(workout.steps, reference, language)
    return RideWorkoutOut(
        id=workout.pk, name=workout.name, description=workout.description, date=workout.date, source=workout.source,
        test_rule=workout.test_rule, intervals_event_id=workout.intervals_event_id, steps=ridden["steps"],
        needs_ftp=ridden["needs_ftp"], ftp_w=ridden["ftp_w"], tss=workout_steps.tss(workout.steps, reference),
        duration_s=round(workout_steps.total_seconds(workout.steps)), untimed=workout_steps.untimed(workout.steps),
        in_watts=workout_steps.in_watts(workout.steps),
    )  # fmt: skip


def _ready_out(ready: ReadyWorkout, reference: int | None, language: str) -> RideReadyOut:
    ridden = workout_steps.expand(ready.steps, reference, language)
    return RideReadyOut(
        id=ready.pk, group=ready.group, order=ready.order, name=localize_field(ready, "name"),
        description=localize_field(ready, "description"), test_rule=ready.test_rule, steps=ridden["steps"],
        needs_ftp=ridden["needs_ftp"], ftp_w=ridden["ftp_w"],
        duration_s=round(workout_steps.total_seconds(ready.steps)), untimed=workout_steps.untimed(ready.steps),
        in_watts=workout_steps.in_watts(ready.steps),
    )  # fmt: skip


@router.get("/workouts", response=list[RideWorkoutOut], auth=virtual_ride_auth, summary="The workouts the ride lists")
def ride_workouts(request):
    member = request.auth
    own_plan.convert(member)
    today = timezone.localdate()
    dated = Workout.objects.filter(owner=member, date__range=(today - BEHIND, today + AHEAD))
    undated = Workout.objects.filter(owner=member, date__isnull=True).order_by("-changed_at")[:UNDATED]
    reference, language = ftp.reference(member), _language(request)
    return [_workout_out(w, reference, language) for w in [*dated, *undated]]


@router.get("/workouts/{workout_id}", response=RideWorkoutOut, auth=virtual_ride_auth, summary="One of them")
def ride_workout(request, workout_id: int):
    workout = get_object_or_404(Workout, pk=workout_id, owner=request.auth)
    return _workout_out(workout, ftp.reference(request.auth), _language(request))


@router.get("/ready", response=list[RideReadyOut], auth=_READER, summary="The ready workouts, guests' too")
def ride_ready(request):
    reader = _reader(request)
    reference, language = (ftp.reference(reader) if reader else None), _language(request)
    return [_ready_out(r, reference, language) for r in ReadyWorkout.objects.filter(active=True)]


@router.get("/ready/{ready_id}", response=RideReadyOut, auth=_READER, summary="One ready workout")
def ride_ready_one(request, ready_id: int):
    reader = _reader(request)
    ready = get_object_or_404(ReadyWorkout, pk=ready_id, active=True)
    return _ready_out(ready, ftp.reference(reader) if reader else None, _language(request))


@router.get("/ftp", response=RideFtpOut, auth=virtual_ride_auth, summary="The FTP the ride rides with")
def ride_ftp(request):
    return RideFtpOut(ftp_w=ftp.reference(request.auth))


class TypedFtpIn(Schema):
    ftp_w: int = Field(..., ge=ftp.TYPED_W[0], le=ftp.TYPED_W[1])


@router.post("/ftp", response=RideFtpOut, auth=virtual_ride_auth, summary="An FTP its rider types")
def type_ftp(request, payload: TypedFtpIn):
    """An FTP the rider types for themselves, asked before a workout together set in shares of FTP when they have none
    (the maintainer, 2026-12-23; specs/723-group-workouts): accepted as typed, the ride riding with it. Only by one with
    none: an FTP kept -- accepted, a mentor's, intervals.icu's -- is never replaced by a typed one (409)."""
    if ftp.reference(request.auth) is not None:
        raise HttpError(
            HTTPStatus.CONFLICT, translation.gettext("An FTP is kept already: only a rider with none types one")
        )
    ftp.typed(request.auth, payload.ftp_w)
    return RideFtpOut(ftp_w=payload.ftp_w)
