"""A group's start read from a start gate (issue #447, research R7, FR-020, FR-021).

For each category a gate that gives starts serves: among the counted crossings of that gate by the category's riders
who have a track, in time order, the first stretch of W seconds in which at least P per cent of them passed it; the
start is that stretch's first crossing, each day of the event's zone apart -- a race of days starts its groups every
morning --, the latest day's kept. A rider warming up through the gate starts no group. Worked out by the
background thread when a start gate's crossings or settings changed, never in a request, where two riders' pieces
would race on one start; written as ``group#time#`` in the online judge's group-times stream.
"""

import datetime
import math
from collections import Counter

from registrations.models import RegistrationCategory

from . import crossings
from .models import Crossing, EventTracking, Gate, GroupStart, Track

#: riders off one by one -- a time trial's, a free start's -- go all the day long
ONE_BY_ONE_S = 24 * 60 * 60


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
    passes: list[tuple[datetime.datetime, int]], zone
) -> dict[datetime.date, list[tuple[datetime.datetime, int]]]:
    """The passes of each day of the event's zone, in time order: a race of days starts its groups every day."""
    days: dict[datetime.date, list[tuple[datetime.datetime, int]]] = {}
    for moment, rider in passes:
        days.setdefault(moment.astimezone(zone).date(), []).append((moment, rider))
    return days


def latest_start(
    passes: list[tuple[datetime.datetime, int]],
    riders: int,
    window_s: int,
    percent: int,
    zone,
    days: tuple[datetime.date, datetime.date] | None = None,
):
    """The group's start of the latest day of the event's zone that holds a burst; None while none does. One start a
    group: the protocol generator takes a group's first line and reads a group named twice as a slip, so the stream
    carries the day being raced -- each morning's burst replaces the day before's. ``days``, the event's first and
    last: a margin's day starts nothing -- a phone left recording past the start town gave the group a start after
    its last stage (review)."""
    for day, day_passes in sorted(by_day(passes, zone).items(), reverse=True):
        if days is not None and not days[0] <= day <= days[1]:
            continue
        start = burst_start(day_passes, riders, window_s, percent)
        if start is not None:
            return start
    return None


def work_out(tracking: EventTracking, one_by_one: bool = False) -> dict[tuple[int, int | None], datetime.datetime]:
    """Every group's start the event's start gates give, by (gate, category): its latest day's. ``one_by_one``, of a
    race of days: when the first of a group went, its riders off one after another over any start gate, once as many
    are off that day as start a group."""
    found = {}
    event = tracking.competition
    zone, days = event.timezone, (event.date_start, event.date_end or event.date_start)
    gates = Gate.objects.filter(tracking=tracking, is_start=True)
    for gate in (gates if one_by_one else gates.filter(starts_groups=True)).prefetch_related("categories"):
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
            passes = list(passed.order_by("at", "pk").values_list("at", "track_id"))
            # a race of days starts its groups every morning; one race, once
            at = (
                latest_start(
                    passes, riders, ONE_BY_ONE_S if one_by_one else gate.burst_s, gate.burst_percent, zone, days
                )
                if tracking.stages_by_day
                else burst_start(passes, riders, gate.burst_s, gate.burst_percent)
            )
            if at is not None:
                found[(gate.pk, category.pk if category is not None else None)] = at
    return one_a_group(found, zone, tracking.stages_by_day)


def one_a_group(
    found: dict[tuple[int, int | None], datetime.datetime], zone, by_day: bool = True
) -> dict[tuple[int, int | None], datetime.datetime]:
    """One start a group whatever gates serve it: the latest day's -- a stage started at another gate -- and of one
    day's the earliest, the line the generator would have taken first; one race (not ``by_day``), its earliest."""
    kept: dict[int | None, tuple[int, datetime.datetime]] = {}
    for (gate, category), at in sorted(found.items(), key=lambda item: item[1]):
        held = kept.get(category)
        if held is None or (by_day and at.astimezone(zone).date() > held[1].astimezone(zone).date()):
            kept[category] = (gate, at)
    return {(gate, category): at for category, (gate, at) in kept.items()}


def keep(tracking: EventTracking) -> list[GroupStart]:
    """The event's GroupStart rows made what ``work_out`` gives; returns them in time order."""
    found = work_out(tracking)
    for start in GroupStart.objects.filter(gate__tracking=tracking):
        if (start.gate_id, start.category_id) not in found:
            start.delete()
    for (gate_id, category_id), at in found.items():
        GroupStart.objects.update_or_create(gate_id=gate_id, category_id=category_id, defaults={"at": at})
    return list(GroupStart.objects.filter(gate__tracking=tracking).select_related("category").order_by("at", "pk"))
