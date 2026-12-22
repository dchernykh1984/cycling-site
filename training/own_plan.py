"""The virtual ride's own plan moved into Training (FR-712-033, decisions 55 and 59): a signed-in member's kept plan
(``TrainerSettings.data["plan"]["steps"]``, ``{f, r, cad, min}`` each) becomes their workout "My plan" the first time
the site meets it -- unless it is the built-in example the page offered (``EXAMPLE``, the page's old
``defaultPlan()``) --, once per member (``OwnPlanMoved``), so a "My plan" deleted later does not come back. Each value
is held to the old editor's bounds, a step that cannot be read is left out, the whole cut at the workout's limits, and
"My plan" says what was changed; with nothing readable left, Training says the plan could not be read. The settings
are never written: the page keeps its plan's steps, the conversion's source.
"""

from __future__ import annotations

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import translation
from django.utils.translation import gettext as _

from trainer.models import TrainerSettings

from . import steps as workout_steps
from . import workouts
from .models import OwnPlanMoved, Workout

#: the steps the page offered before any were edited (js/gears.js defaultPlan(), before the editor left the ride)
EXAMPLE = [
    {"f": 1, "r": 1, "cad": 80, "min": 5},
    {"f": 1, "r": 2, "cad": 80, "min": 5},
    {"f": 1, "r": 3, "cad": 85, "min": 5},
    {"f": 1, "r": 4, "cad": 85, "min": 5},
    {"f": 2, "r": 3, "cad": 90, "min": 3},
    {"f": 1, "r": 1, "cad": 75, "min": 5},
]
#: the old editor's bounds (js/gears.js renderPlanEditor)
CADENCE = (40, 140)
MINUTES = (0.5, 60)
# shortcut: the gears are held to the step format's own bounds, not to this bike's -- the page's cassettes are named in
# js/gears.js alone; read them here once the page sends its bike's counts with its settings
CHAINRINGS, SPROCKETS = workout_steps.CHAINRINGS, workout_steps.SPROCKETS


def _held(value, bounds: tuple[float, float]) -> tuple[float, bool]:
    """A value held to its bounds, and whether it had to be."""
    low, high = bounds
    held = min(high, max(low, value))
    return held, held != value


def _step(raw) -> tuple[dict | None, int]:
    """One kept step as a gear step, and how many of its values were changed; None for one that cannot be read."""
    if not isinstance(raw, dict):
        return None, 0
    bounds = {"f": CHAINRINGS, "r": SPROCKETS, "cad": CADENCE, "min": MINUTES}
    values: dict[str, float] = {}
    for key in bounds:
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None, 0
        values[key] = value
    changed = 0
    step: dict = {"kind": "gear"}
    for key, value in values.items():
        whole = key != "min"
        held, moved = _held(round(value) if whole else value, bounds[key])
        step[key] = int(held) if whole else held
        changed += moved or (whole and value != round(value))
    return step, changed


def _steps(kept: list) -> tuple[list[dict], int, int]:
    """The kept steps as gear steps within the workout's limits; how many values were changed, how many left out."""
    steps: list[dict] = []
    changed, dropped, seconds = 0, 0, 0.0
    for raw in kept:
        step, moved = _step(raw)
        if (
            step is None
            or len(steps) == workout_steps.MAX_STEPS
            or seconds + step["min"] * 60 > workout_steps.MAX_SECONDS
        ):
            dropped += 1
            continue
        steps.append(step)
        changed += moved
        seconds += step["min"] * 60
    return steps, changed, dropped


def _kept_steps(member) -> list | None:
    data = TrainerSettings.objects.filter(user=member).values_list("data", flat=True).first() or {}
    plan = data.get("plan") if isinstance(data, dict) else None
    steps = plan.get("steps") if isinstance(plan, dict) else None
    return steps if isinstance(steps, list) else None


def convert(member) -> Workout | None:
    """The member's kept plan as "My plan", the first time the site meets it; None when there is none to make."""
    if OwnPlanMoved.objects.filter(user=member).exists():
        return None
    kept = _kept_steps(member)
    if not kept or kept == EXAMPLE:
        _moved(member)
        return None
    steps, changed, dropped = _steps(kept)
    if not steps:
        _moved(member, unreadable=True)
        return None
    with translation.override(member.preferred_language or settings.LANGUAGE_CODE):
        name = _("My plan")
        said = [_("Moved from the virtual ride's own plan.")]
        if changed:
            said.append(_("Values held to the editor's bounds: %(n)s.") % {"n": changed})
        if dropped:
            said.append(_("Steps left out (unreadable, or past the limits): %(n)s.") % {"n": dropped})
    try:
        with transaction.atomic():
            OwnPlanMoved.objects.create(user=member)
            return workouts.create(
                member, member, name=name, steps=steps, description=" ".join(said), source=Workout.Source.OWN_PLAN
            )
    except IntegrityError:
        return None  # another request moved it a moment before
    except workouts.WorkoutError:
        return None  # the member's list is full: nothing recorded, so it is made once they have room


def _moved(member, unreadable: bool = False) -> None:
    try:
        with transaction.atomic():
            OwnPlanMoved.objects.create(user=member, unreadable=unreadable)
    except IntegrityError:
        pass  # another request moved it a moment before
