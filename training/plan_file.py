"""A plan file as training_plan_generator writes it (FR-712-016): one workout or a list of them, taken into a member's
list. The file's steps map one to one onto the site's (``training.steps``): its ``type`` is the step's part, its
``name`` the step's name, a duration of seconds, metres or open the step's length, its power, heart-rate and cadence
targets (absolute, low to high) the step's ranges, and its ``repeat`` a block -- one repeated once laid out, as the
site keeps no such block. The whole file is checked before anything is kept, and nothing is kept if any workout is
refused. A workout of the same name on the same day as one in the list replaces its steps and description, as the tool
updates intervals.icu; an undated one is added. The file's FTP, training stress and indoor flag are not kept: the
member's own FTP rides it.
"""

from __future__ import annotations

import datetime
import math
from typing import Any

from django.db import transaction

from . import steps as workout_steps
from . import workouts
from .models import DESCRIPTION_LENGTH, NAME_LENGTH, Workout

#: the file's own word for a bike workout (training_plan_generator's SUPPORTED_SPORTS): the site rides only these
CYCLING = "cycling"
MAX_WORKOUTS = 200


# more seconds or metres than any step of the site's limits has, refused before they are divided
_NO_STEP_IS_LONGER = 10**7


class PlanFileError(ValueError):
    """A plan file the site cannot take, naming the workout and its field."""


def _target(step: dict, key: str, target: Any, where: str) -> None:
    low = target.get("low") if isinstance(target, dict) else None
    if not isinstance(low, int | float) or isinstance(low, bool):
        raise PlanFileError(f"{where}: a target with low and high is needed")
    high = target.get("high", low)
    step[key] = workout_steps.whole(low)
    if high != low:
        step[f"{key}_hi"] = workout_steps.whole(high)  # a top that is no number the step's own check refuses


def _block(raw: dict, where: str) -> list[dict]:
    """A block of the file's: repeated, or -- once -- its steps laid out."""
    inner = raw.get("steps")
    if not isinstance(inner, list) or not inner:
        raise PlanFileError(f"{where}.steps: at least one step is needed")
    laid = [step for k, item in enumerate(inner) for step in _step(item, f"{where}.steps[{k}]")]
    times = raw.get("count")
    if times == 1:
        return laid
    low, high = workout_steps.REPEATS
    if isinstance(times, bool) or not isinstance(times, int) or not low <= times <= high:
        raise PlanFileError(f"{where}.count: 1 to {high} times")
    return [{"kind": "repeat", "times": times, "steps": laid}]


def _step(raw: Any, where: str) -> list[dict]:
    """One of the file's steps as the site's -- a block repeated once as its steps laid out."""
    if not isinstance(raw, dict):
        raise PlanFileError(f"{where}: a step is needed")
    if raw.get("type") == "repeat":
        return _block(raw, where)
    if raw.get("type") not in workout_steps.ROLES:
        raise PlanFileError(f"{where}.type: one of {', '.join(workout_steps.ROLES)} or repeat")
    step: dict[str, Any] = {"kind": "free", "role": raw["type"], **_length(raw, where)}
    name = raw.get("name") or ""
    if not isinstance(name, str):
        raise PlanFileError(f"{where}.name: words are needed")
    if name.strip():
        step["name"] = " ".join(name.split())
    _targets(step, raw.get("targets") or [], where)
    if "w" in step:
        step["kind"] = "power"
    # checked here, where the file's own place of it is known: once a block repeated once is laid out, the site's
    # index of a step is not the file's (review)
    try:
        workout_steps.check_step(step, where)
    except workout_steps.StepsError as exc:
        raise PlanFileError(str(exc)) from None
    return [step]


def _length(raw: dict, where: str) -> dict:
    """The step's length: ``duration_seconds`` is seconds for a timed step, metres for a distance (the file's own)."""
    length, seconds = raw.get("duration_type", "time"), raw.get("duration_seconds")
    if length == "open":
        return {"open": True}
    # a number a step's limits can say no to: not NaN, nor one too big to divide (review)
    if length in ("time", "distance") and isinstance(seconds, int | float) and not isinstance(seconds, bool):
        if (isinstance(seconds, float) and not math.isfinite(seconds)) or abs(seconds) > _NO_STEP_IS_LONGER:
            raise PlanFileError(f"{where}.duration_seconds: at most {_NO_STEP_IS_LONGER}")
        return {"min": seconds / 60} if length == "time" else {"dist_m": workout_steps.whole(seconds)}
    raise PlanFileError(f"{where}.duration_seconds: seconds, metres, or an open step")


def _targets(step: dict, targets: Any, where: str) -> None:
    if not isinstance(targets, list):
        raise PlanFileError(f"{where}.targets: a list is needed")
    keys = {"power": "w", "heart_rate": "hr", "cadence": "cad"}
    for k, target in enumerate(targets):
        kind = target.get("type") if isinstance(target, dict) else None
        if not isinstance(kind, str) or kind not in keys:
            raise PlanFileError(f"{where}.targets[{k}].type: one of power, heart_rate, cadence")
        _target(step, keys[kind], target, f"{where}.targets[{k}]")


def _workout(raw: Any, where: str) -> dict:
    if not isinstance(raw, dict):
        raise PlanFileError(f"{where}: a workout is needed")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise PlanFileError(f"{where}.name: words are needed")
    where = f'{where} "{name.strip()}"'
    # the workout's own limits, here where its place in the file is known (review)
    if len(name.strip()) > NAME_LENGTH:
        raise PlanFileError(f"{where}.name: 1 to {NAME_LENGTH} characters")
    if raw.get("sport") != CYCLING:
        raise PlanFileError(f"{where}.sport: only cycling workouts are ridden on the site")
    day = raw.get("date")
    try:
        date = datetime.date.fromisoformat(day) if day is not None else None
    except (TypeError, ValueError):
        raise PlanFileError(f"{where}.date: a day as YYYY-MM-DD") from None
    description = raw.get("description") or ""
    if not isinstance(description, str):
        raise PlanFileError(f"{where}.description: words are needed")
    if len(description.strip()) > DESCRIPTION_LENGTH:
        raise PlanFileError(f"{where}.description: at most {DESCRIPTION_LENGTH} characters")
    raw_steps = raw.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise PlanFileError(f"{where}.steps: at least one step is needed")
    steps = [step for k, item in enumerate(raw_steps) for step in _step(item, f"{where}.steps[{k}]")]
    try:
        workout_steps.check(steps)
    except workout_steps.StepsError as exc:
        raise PlanFileError(f"{where}: {exc}") from None
    return {"name": name.strip(), "date": date, "description": description.strip(), "steps": steps}


def parse(data: Any) -> list[dict]:
    """The file's workouts as the site keeps them (name, date, description, steps); raises PlanFileError."""
    found = [data] if isinstance(data, dict) else data
    if not isinstance(found, list) or not found:
        raise PlanFileError("The file holds no workout: one, or a list of them, is needed")
    if len(found) > MAX_WORKOUTS:
        raise PlanFileError(f"A file holds at most {MAX_WORKOUTS} workouts")
    return [_workout(raw, f"workouts[{i}]") for i, raw in enumerate(found)]


def take_in(owner, by, data: Any) -> list[Workout]:
    """The file's workouts in ``owner``'s list, made or changed by ``by``: all of them, or none."""
    parsed = parse(data)
    kept = []
    with transaction.atomic():
        for found in parsed:
            same = found["date"] and Workout.objects.filter(owner=owner, name=found["name"], date=found["date"]).first()
            if same:
                kept.append(workouts.change(same, by, steps=found["steps"], description=found["description"]))
            else:
                kept.append(workouts.create(owner, by, **found))
    return kept
