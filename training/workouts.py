"""A member's workouts (FR-712-010..016, FR-712-022): made, changed, copied and taken by one rule, which the API and
the Training page both call; and their status, worked out on every read (specs/712-training/plan.md, A workout's
status).
"""

from __future__ import annotations

import copy
import datetime

from django.utils import timezone
from django.utils.translation import gettext as _

from trainer.models import VirtualRide

from . import steps as workout_steps
from .models import DESCRIPTION_LENGTH, ReadyWorkout, ServiceRide, Workout

#: The most workouts a member keeps (FR-712-012)
LIMIT = 1000


class WorkoutError(ValueError):
    """A workout the site cannot keep, saying why."""


def _checked(steps) -> list:
    try:
        workout_steps.check(steps)
    except workout_steps.StepsError as exc:
        raise WorkoutError(str(exc)) from None
    return workout_steps.whole(steps)


def _room(owner) -> None:
    if Workout.objects.filter(owner=owner).count() >= LIMIT:
        raise WorkoutError(_("A member keeps at most %(most)s workouts: delete some first") % {"most": LIMIT})


def _name(name: str) -> str:
    name = (name or "").strip()
    if not name or len(name) > Workout._meta.get_field("name").max_length:  # type: ignore[operator]
        raise WorkoutError("name: 1 to 120 characters")
    return name


def _description(text: str) -> str:
    text = (text or "").strip()
    if len(text) > DESCRIPTION_LENGTH:
        raise WorkoutError(f"description: at most {DESCRIPTION_LENGTH} characters")
    return text


def create(
    owner, by, *, name: str, steps: list, date: datetime.date | None = None, description: str = "", **extra
) -> Workout:
    """A new workout of ``owner``'s, made by ``by`` (the member or their mentor)."""
    _room(owner)
    return Workout.objects.create(
        owner=owner, author=by, changed_by=by, name=_name(name), date=date, steps=_checked(steps),
        description=_description(description), **extra,
    )  # fmt: skip


def change(
    workout: Workout, by, *, name: str | None = None, steps: list | None = None, date=..., description=None, **extra
) -> Workout:
    """The workout changed by the member or their mentor: the last save wins, and it says who and when. An FTP test's
    copy whose steps change is no longer the protocol, and its rule goes (FR-712-022)."""
    if name is not None:
        workout.name = _name(name)
    if steps is not None:
        if steps != workout.steps:
            workout.test_rule = ""
        workout.steps = _checked(steps)
    if date is not ...:
        workout.date = date
    if description is not None:
        workout.description = _description(description)
    for key, value in extra.items():
        setattr(workout, key, value)
    workout.changed_by, workout.changed_at = by, timezone.now()
    workout.save()
    return workout


def copy_to(workout: Workout, member, by, date: datetime.date | None) -> Workout:
    """A mentor's own workout given to a member they mentor, dated: a new workout of the member's, with a fresh uid and
    no intervals.icu event, its test rule kept (FR-712-014)."""
    return create(
        member, by, name=workout.name, steps=copy.deepcopy(workout.steps), date=date, sport=workout.sport,
        description=workout.description,
        test_rule=workout.test_rule, ready=workout.ready,
        source=Workout.Source.READY if workout.source == Workout.Source.READY else Workout.Source.COMPOSED,
    )  # fmt: skip


def take(ready: ReadyWorkout, member, by, *, language: str, date: datetime.date | None = None) -> Workout:
    """A ready workout copied into the member's list, editable, in the page's language (FR-712-022)."""
    name = getattr(ready, f"name_{language}", None) or ready.name
    description = getattr(ready, f"description_{language}", None) or ready.description
    return create(
        member, by, name=name, steps=workout_steps.one_language(ready.steps, language), date=date, sport=None,
        description=description,
        source=Workout.Source.READY, ready=ready, test_rule=ready.test_rule,
    )  # fmt: skip


def statuses(workouts: list[Workout], today: datetime.date) -> dict[int, dict]:
    """Each workout's status: done (early or late by the ride's own day), missed, planned; an undated one its rides'
    count -- from the site's rides with it and the rides intervals.icu paired with its event."""
    ids = [w.pk for w in workouts]
    days: dict[int, list[datetime.date]] = {}
    for workout_id, ridden_on, finished_at in VirtualRide.objects.filter(workout_id__in=ids).values_list(
        "workout_id", "ridden_on", "finished_at"
    ):
        days.setdefault(workout_id, []).append(ridden_on or finished_at.date())
    by_event = {w.intervals_event_id: w.pk for w in workouts if w.intervals_event_id}
    if by_event:
        # a ride's twin -- the site's own ride come back from intervals.icu, or another device's copy -- counts once
        for event_id, ridden_on in ServiceRide.objects.filter(
            user__in={w.owner_id for w in workouts}, paired_event_id__in=list(by_event),
            duplicate_of_ride__isnull=True, duplicate_of__isnull=True,
        ).values_list("paired_event_id", "ridden_on"):  # fmt: skip
            if event_id is not None:
                days.setdefault(by_event[event_id], []).append(ridden_on)
    out: dict[int, dict] = {}
    for workout in workouts:
        ridden, day = sorted(days.get(workout.pk, [])), workout.date
        if day is None:
            out[workout.pk] = {"status": None, "rides": len(ridden)}
        elif ridden:
            first = min(ridden, key=lambda d: abs((d - day).days))
            state = "done" if first == day else "done_early" if first < day else "done_late"
            out[workout.pk] = {"status": state, "rides": len(ridden)}
        else:
            out[workout.pk] = {"status": "missed" if today > day else "planned", "rides": 0}
    return out
