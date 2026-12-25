"""The online judge's timing streams (issue #447, research R6): its counted crossings written as one more device.

A request only marks a timing point as changed (``crossings.mark_changed``); the background thread writes each marked
point's lines anew from the rows, in time order -- ``bib#time#nextLap#`` in the event's zone, never a ``finish``: the
protocol generator counts the laps --, while the event has its upload token, is approved and not deleted and has timing
by tracks on. A rider without a bib has no line yet; their crossings wait as rows.
"""

import datetime
from collections import Counter

from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate

from event_photos.bindings import line_bibs
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload, GroupTimesUpload, RemotePointUpload
from protocols.streams import clock, group_name, replace, stream, writes

from . import analysis, crossings, starts
from .models import (
    FINISH_POINT,
    GROUP_STARTS_POINT,
    Crossing,
    EventTracking,
    Gate,
    GateKind,
    GroupStart,
    StreamChange,
    Track,
)

#: the riders timed on a later day who make it the stage being raced: this share of the event's with a track -- many
#: may not start it --, or this one of a category, two at least: its race may be the day's only one. A phone left
#: recording past midnight turns the streams to no stage, except among ten riders or fewer, where one is a tenth
STAGE_SHARE, STAGE_CATEGORY_SHARE = 0.1, 0.5


def _model(point: int):
    return (FinishTimesUpload, {}) if point == FINISH_POINT else (RemotePointUpload, {"point_number": point})


def _raced(timed: Counter[int | None], riders: Counter[int | None]) -> bool:
    """Whether a day with so many riders of each category timed is a stage raced; ``riders``, those with a track."""
    return timed.total() >= riders.total() * STAGE_SHARE or any(
        number >= max(2, riders[category] * STAGE_CATEGORY_SHARE) for category, number in timed.items()
    )


def _stage(tracking: EventTracking) -> starts.Stage | None:
    """Where every day is a stage, the one the streams carry, from its midnight to the next in the event's zone: the
    protocol generator knows no stages, so it is given what an event of that one day alone would give it. The latest
    of the event's days on which enough of its riders were timed (``_raced``), the first one until then; None where
    the event is one race."""
    if not tracking.stages_by_day:
        return None
    event, zone = tracking.competition, tracking.competition.timezone
    category = "track__registration__category_id"
    riders = Track.objects.filter(tracking=tracking, registration__is_rejected=False)
    timed: dict[datetime.date, Counter[int | None]] = {}
    marks = Crossing.objects.filter(track__in=riders, counted=True).values_list(TruncDate("at", tzinfo=zone), category)
    for day, of, number in marks.annotate(Count("track", distinct=True)):
        timed.setdefault(day, Counter())[of] = number
    entered: Counter[int | None] = Counter(riders.values_list("registration__category_id", flat=True))
    raced = [day for day, there in timed.items() if _raced(there, entered)]
    last = event.date_end or event.date_start
    day = max((day for day in raced if event.date_start <= day <= last), default=event.date_start)
    begins, ends = (
        datetime.datetime.combine(day, datetime.time(), tzinfo=zone).astimezone(datetime.UTC)
        for day in (day, day + datetime.timedelta(days=1))
    )
    return begins, ends


def _own_starts(marks, begun: dict[int | None, datetime.datetime]) -> dict[int, datetime.datetime]:
    """Of a stage's ``marks``, the riders off over a start line before their group's start, and when first: the
    generator's start at will starts them by that mark. A circle is no line: whoever comes to it has left it often
    enough by the start."""
    over_a_line = marks.filter(gate__is_start=True).exclude(gate__kind=GateKind.CIRCLE).order_by("-at")
    return {
        entry: at
        for entry, category, at in over_a_line.values_list(
            "track__registration_id", "track__registration__category_id", "at"
        )
        if category in begun and at < begun[category]
    }


def lines(tracking: EventTracking, point: int, stage: starts.Stage | None = None) -> list[str]:
    """The point's lines from its counted crossings: of the gates timing it, forward, or back where the gate times
    its way back as this point -- of entries not rejected: riders are the entries not rejected (R9). Of a ``stage``,
    its day's alone, and of those what a rider passed before their group's start, or their own over its line before
    it, is left out, the way to the start: the generator told each such crossing as an error beside right results
    (the maintainer, 2026-12-24)."""
    way_back = Q(gate__point_back__isnull=True) & ~Q(gate__kind=GateKind.CIRCLE)  # a circle left is a start
    timing = Q(gate__point=point) & (Q(forward=True) | way_back) | Q(gate__point_back=point, forward=False)
    marks = Crossing.objects.filter(
        gate__tracking=tracking,
        counted=True,
        track__registration__isnull=False,
        track__registration__is_rejected=False,
    )
    begun: dict[int | None, datetime.datetime] = {}
    own: dict[int, datetime.datetime] = {}
    if stage is not None:
        marks = marks.filter(at__gte=stage[0], at__lt=stage[1])
        begun.update(GroupStart.objects.filter(gate__tracking=tracking).values_list("category_id", "at"))
        own = _own_starts(marks, begun) if begun else {}
    rows = list(
        marks.filter(timing)
        .order_by("at", "pk")
        .values_list("track__registration_id", "track__registration__category_id", "at")
    )
    bibs = line_bibs(registration_id__in={r for r, _category, _at in rows})
    zone = tracking.competition.timezone
    return [
        f"{bibs[entry]}#{clock(at, zone)}#nextLap#"
        for entry, category, at in rows
        if entry in bibs and at >= own.get(entry, begun.get(category, at))
    ]


def _online_judge(model, tracking: EventTracking, **key):
    """The online judge's stream locked for writing, at the event's tracks' priority; a changed priority alone is
    written with a raised revision, so the protocol generator reads it."""
    row = stream(model, tracking.competition, ONLINE_JUDGE_DEVICE, **key)
    if row.priority != tracking.priority:
        row.priority = tracking.priority
        row.client_revision += 1
        row.save(update_fields=["priority", "client_revision", "updated_at"])
    return row


def write_point(tracking: EventTracking, point: int, stage: starts.Stage | None) -> None:
    """One point's stream of the online judge."""
    model, key = _model(point)
    with transaction.atomic():
        replace(_online_judge(model, tracking, **key), lines(tracking, point, stage))


def write_starts(tracking: EventTracking, stage: starts.Stage | None) -> None:
    """The groups' starts the start gates give, worked out anew and written as ``group#time#`` (R7)."""
    zone = tracking.competition.timezone
    with transaction.atomic():
        row = _online_judge(GroupTimesUpload, tracking)
        before = row.items
        found = starts.keep(tracking, stage)
        replace(row, [f"{group_name(start.category)}#{clock(start.at, zone)}#" for start in found])
        if row.items != before:
            # the riders' starts moved with their group's: their finishes and windows' ends are worked out again
            # (R14) -- a stage's alone: a finish of the day before stands, whose groups' starts are told no more
            tracks = Track.objects.filter(tracking=tracking)
            analysis.ask_finish(tracks if stage is None else tracks.filter(shown_from__gte=stage[0]))


def write_marked(tracking: EventTracking) -> int:
    """Every marked point written, and its mark taken off only if no request moved it meanwhile; returns how many.
    The marks are kept while the site may not write the event's timing, and written once it may."""
    if not (tracking.enabled and writes(tracking.competition)):
        return 0
    changes = StreamChange.objects.filter(tracking=tracking)
    if tracking.stages_by_day and changes.exists():
        # any mark may turn the streams to the next stage, or be a rider's start (``lines``): all points are written
        crossings.mark_changed(tracking, all_points(tracking))
    stage = _stage(tracking)
    written = 0
    for change in changes.order_by("point"):  # the groups' starts first: a stage's points are told from them on
        if change.point == GROUP_STARTS_POINT:
            write_starts(tracking, stage)
        else:
            write_point(tracking, change.point, stage)
        StreamChange.objects.filter(pk=change.pk, asked_at=change.asked_at).delete()
        written += 1
    return written


def all_points(tracking: EventTracking) -> set[int]:
    """Every point the online judge times or has written -- its gates' and its streams' --, and the groups' starts
    where a gate gives them."""
    gates = list(Gate.objects.filter(tracking=tracking))
    points = {p for gate in gates for p in gate.points()}
    if (
        any(gate.starts_groups for gate in gates)
        or GroupTimesUpload.objects.filter(
            competition_id=tracking.competition_id, device_id=ONLINE_JUDGE_DEVICE
        ).exists()
    ):
        points.add(GROUP_STARTS_POINT)
    if FinishTimesUpload.objects.filter(competition_id=tracking.competition_id, device_id=ONLINE_JUDGE_DEVICE).exists():
        points.add(0)
    points |= set(
        RemotePointUpload.objects.filter(
            competition_id=tracking.competition_id, device_id=ONLINE_JUDGE_DEVICE
        ).values_list("point_number", flat=True)
    )
    return points
