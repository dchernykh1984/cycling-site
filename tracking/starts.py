"""A group's start read from a start gate (issue #447, research R7, FR-020, FR-021).

For each category a gate that gives starts serves: among the counted crossings of that gate by the category's riders
who have a track, in time order, the first stretch of W seconds in which at least P per cent of them passed it; the
start is that stretch's first crossing -- where every day is a stage, of the stage being raced alone: a race of days
starts its groups every morning. A rider warming up through the gate starts no group. Worked out by the
background thread when a start gate's crossings or settings changed, never in a request, where two riders' pieces
would race on one start; written as ``group#time#`` in the online judge's group-times stream.
"""

import datetime
import math
from collections import Counter
from collections.abc import Iterable

from registrations.models import RegistrationCategory

from . import crossings
from .models import Crossing, EventTracking, Gate, GroupStart, Track

#: a stage: its first moment and the next day's
Stage = tuple[datetime.datetime, datetime.datetime]


def burst_start(passes: list[tuple[datetime.datetime, int]], riders: int, window_s: int, percent: int):
    """The first moment from which ``window_s`` seconds hold at least ``percent`` of ``riders`` passing, each rider
    once; None while no such stretch is held. ``passes`` are (moment, rider) in time order."""
    need = max(1, math.ceil(riders * percent / 100))
    window = datetime.timedelta(seconds=window_s)
    inside: Counter = Counter()
    last = 0
    for first, (start, _rider) in enumerate(passes):
        while last < len(passes) and passes[last][0] - start <= window:
            inside[passes[last][1]] += 1
            last += 1
        if len(inside) >= need:
            return start
        inside[passes[first][1]] -= 1
        if not inside[passes[first][1]]:
            del inside[passes[first][1]]
    return None


def _groups(tracking: EventTracking, gate: Gate) -> list[RegistrationCategory | None]:
    """The groups the gate starts: its categories, every category of the event, or the one group of an event
    without categories."""
    served: list[RegistrationCategory | None] = list(gate.categories.filter(is_deleted=False))
    if not served:
        served = list(RegistrationCategory.objects.filter(competition_id=tracking.competition_id, is_deleted=False))
    return served or [None]


def by_day(
    passes: Iterable[tuple[datetime.datetime, int]], zone
) -> dict[datetime.date, list[tuple[datetime.datetime, int]]]:
    """The passes of each day of the event's zone, in the order given."""
    days: dict[datetime.date, list[tuple[datetime.datetime, int]]] = {}
    for moment, rider in passes:
        days.setdefault(moment.astimezone(zone).date(), []).append((moment, rider))
    return days


def work_out(tracking: EventTracking, stage: Stage | None = None) -> dict[tuple[int, int | None], datetime.datetime]:
    """Every group's start the event's start gates give, by (gate, category); of a ``stage``, its day's alone."""
    found = {}
    for gate in Gate.objects.filter(tracking=tracking, is_start=True, starts_groups=True).prefetch_related(
        "categories"
    ):
        for category in _groups(tracking, gate):
            tracks = Track.objects.filter(
                tracking=tracking, registration__isnull=False, registration__is_rejected=False
            )
            if category is not None:
                tracks = tracks.filter(registration__category=category)
            riders = tracks.count()
            if not riders:
                continue
            passed = crossings.starting(Crossing.objects.filter(gate=gate, counted=True, track__in=tracks))
            if stage is not None:
                passed = passed.filter(at__gte=stage[0], at__lt=stage[1])
            passes = list(passed.order_by("at", "pk").values_list("at", "track_id"))
            at = burst_start(passes, riders, gate.burst_s, gate.burst_percent)
            if at is not None:
                found[(gate.pk, category.pk if category is not None else None)] = at
    return one_a_group(found)


def one_a_group(
    found: dict[tuple[int, int | None], datetime.datetime],
) -> dict[tuple[int, int | None], datetime.datetime]:
    """One start a group whatever gates serve it, the earliest: the protocol generator takes a group's first line and
    reads a group named twice as a slip."""
    kept: dict[int | None, tuple[int, datetime.datetime]] = {}
    for (gate, category), at in sorted(found.items(), key=lambda item: item[1]):
        kept.setdefault(category, (gate, at))
    return {(gate, category): at for category, (gate, at) in kept.items()}


def keep(tracking: EventTracking, stage: Stage | None = None) -> list[GroupStart]:
    """The event's GroupStart rows made what ``work_out`` gives; returns them in time order."""
    found = work_out(tracking, stage)
    for start in GroupStart.objects.filter(gate__tracking=tracking):
        if (start.gate_id, start.category_id) not in found:
            start.delete()
    for (gate_id, category_id), at in found.items():
        GroupStart.objects.update_or_create(gate_id=gate_id, category_id=category_id, defaults={"at": at})
    return list(GroupStart.objects.filter(gate__tracking=tracking).select_related("category").order_by("at", "pk"))
