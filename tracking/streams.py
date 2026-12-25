"""The online judge's timing streams (issue #447, research R6): its counted crossings written as one more device.

A request only marks a timing point as changed (``crossings.mark_changed``); the background thread writes each marked
point's lines anew from the rows, in time order -- ``bib#time#nextLap#`` in the event's zone, never a ``finish``: the
protocol generator counts the laps --, while the event has its upload token, is approved and not deleted and has timing
by tracks on. A rider without a bib has no line yet; their crossings wait as rows.
"""

import datetime

from django.db import transaction
from django.db.models import Q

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


def _model(point: int):
    return (FinishTimesUpload, {}) if point == FINISH_POINT else (RemotePointUpload, {"point_number": point})


def _stage_starts(tracking: EventTracking) -> dict[int | None, datetime.datetime]:
    """Where every day is a stage, the start of the one each group races: the latest day's (starts.py). A later day
    whose riders set off one by one, or by the chronometer, starts with the first of them: a time trial's protocol was
    made of the marks of the day before it (review)."""
    if not tracking.stages_by_day:
        return {}
    begun: dict[int | None, datetime.datetime] = dict(
        GroupStart.objects.filter(gate__tracking=tracking).values_list("category_id", "at")
    )
    zone = tracking.competition.timezone
    for (_gate, category), at in starts.work_out(tracking, one_by_one=True).items():
        if category not in begun or at.astimezone(zone).date() > begun[category].astimezone(zone).date():
            begun[category] = at
    return begun


def _own_starts(tracking: EventTracking, begun: dict[int | None, datetime.datetime]) -> dict[int, datetime.datetime]:
    """The riders off over a start line before their group's start that day, and when first: the generator's start at
    will starts them by that mark. A circle is no line: whoever comes to it has left it often enough by the start."""
    zone, own = tracking.competition.timezone, {}
    marks = Crossing.objects.filter(gate__tracking=tracking, gate__is_start=True, counted=True)
    for entry, category, at in (
        marks.exclude(gate__kind=GateKind.CIRCLE)
        .order_by("-at")
        .values_list("track__registration_id", "track__registration__category_id", "at")
    ):
        start = begun.get(category)
        if start and at < start and at.astimezone(zone).date() == start.astimezone(zone).date():
            own[entry] = at
    return own


def lines(tracking: EventTracking, point: int) -> list[str]:
    """The point's lines from its counted crossings: of the gates timing it, forward, or back where the gate times
    its way back as this point -- of entries not rejected: riders are the entries not rejected (R9). Of stages, what a
    rider passed before their group's latest start, or their own over its line before it, is left out, the stages past
    and the way to this one: the generator told each such crossing as an error (the maintainer, 2026-12-24)."""
    way_back = Q(gate__point_back__isnull=True) & ~Q(gate__kind=GateKind.CIRCLE)  # a circle left is a start
    timing = Q(gate__point=point) & (Q(forward=True) | way_back) | Q(gate__point_back=point, forward=False)
    rows = list(
        Crossing.objects.filter(
            timing,
            gate__tracking=tracking,
            counted=True,
            track__registration__isnull=False,
            track__registration__is_rejected=False,
        )
        .order_by("at", "pk")
        .values_list("track__registration_id", "track__registration__category_id", "at")
    )
    bibs = line_bibs(registration_id__in={r for r, _category, _at in rows})
    zone = tracking.competition.timezone
    begun = _stage_starts(tracking)
    own = _own_starts(tracking, begun) if begun else {}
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


def write_point(tracking: EventTracking, point: int) -> None:
    """One point's stream of the online judge."""
    model, key = _model(point)
    with transaction.atomic():
        replace(_online_judge(model, tracking, **key), lines(tracking, point))


def write_starts(tracking: EventTracking) -> None:
    """The groups' starts the start gates give, worked out anew and written as ``group#time#`` (R7)."""
    zone = tracking.competition.timezone
    with transaction.atomic():
        row = _online_judge(GroupTimesUpload, tracking)
        before = row.items
        replace(row, [f"{group_name(start.category)}#{clock(start.at, zone)}#" for start in starts.keep(tracking)])
        if row.items != before:
            # the riders' starts moved with their group's: their finishes and windows' ends are worked out again (R14)
            analysis.ask_finish(Track.objects.filter(tracking=tracking))
            if tracking.stages_by_day:  # a stage begun: the marks of the one before leave the points (``lines``)
                crossings.mark_changed(tracking, all_points(tracking) - {GROUP_STARTS_POINT})


def write_marked(tracking: EventTracking) -> int:
    """Every marked point written, and its mark taken off only if no request moved it meanwhile; returns how many.
    The marks are kept while the site may not write the event's timing, and written once it may."""
    if not (tracking.enabled and writes(tracking.competition)):
        return 0
    if tracking.stages_by_day and StreamChange.objects.filter(tracking=tracking).exists():
        # a stage's points hang on its riders' marks at the start line too (``lines``): one marked, all are written
        crossings.mark_changed(tracking, all_points(tracking) - {GROUP_STARTS_POINT})
    written = 0
    for change in StreamChange.objects.filter(tracking=tracking):
        if change.point == GROUP_STARTS_POINT:
            write_starts(tracking)
        else:
            write_point(tracking, change.point)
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
