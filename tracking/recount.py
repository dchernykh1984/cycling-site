"""The background thread of timing by tracks (issue #447, research R14): it writes the timing points marked changed
and counts tracks again where asked.

One thread in the site's process -- started by gunicorn as its worker begins (gunicorn.conf.py), as the rides'
sending is, so a migration, a shell or a test starts none -- wakes every TRACKING_ROUND_EVERY_S. Each round first
writes every event's marked points (R6), then gives the recounts asked a few seconds, a track at a time, going on in
the next round: a whole event's recount never holds the streams back for minutes. The queue is the database -- the
marks and the moments a recount was asked --, so a restart loses nothing.
"""

import logging
import math
import threading
import time

from django.conf import settings
from django.db import close_old_connections, connection, transaction
from django.utils import timezone

from trainer import alarms

from . import analysis, crossings, files, line, shown, store, streams
from . import help as help_calls
from .crossings import Point
from .models import (
    GROUP_STARTS_POINT,
    Crossing,
    EventTracking,
    FileState,
    Gate,
    Piece,
    PieceState,
    SourceKind,
    Track,
    TrackSource,
)
from .pieces import positions

logger = logging.getLogger(__name__)

# the alarm's kind, this thread's own: a kind has one letter an hour (trainer.alarms), "round" is the rides' sending's
ALARM = "tracks-round"
# the rounds' lock in Postgres, one number the site uses for nothing else
_LOCK = 0x54524B53  # "TRKS"
#: How long a round's recounts may go on before the next round's streams.
RECOUNT_BUDGET_S = 3.0
#: How many times a track is counted again at once when a piece came meanwhile; then it waits for the next round.
RECOUNT_TRIES = 3

_wake = threading.Event()
_start = threading.Lock()
_running = False


def wake() -> None:
    _wake.set()


def start() -> bool:
    """The background thread, once a process; False when it already runs."""
    global _running
    with _start:
        if _running:
            return False
        _running = True
    threading.Thread(target=_rounds, name="timing-by-tracks", daemon=True).start()
    return True


def _alone() -> bool:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [_LOCK])
        return bool(cursor.fetchone()[0])


def _let_go() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_unlock(%s)", [_LOCK])


def _rounds() -> None:
    while True:
        _wake.clear()
        try:
            if _alone():
                try:
                    run_once()
                finally:
                    _let_go()
        except Exception:
            alarms.report(logger, ALARM, "a round of timing by tracks failed")
        finally:
            close_old_connections()
        _wake.wait(settings.TRACKING_ROUND_EVERY_S)


def _within(deadline: float, items, work, failure: str) -> bool:
    """Each item worked while the round's time lasts, one that fails stopping none of the others; False once the
    time is up."""
    for item in items:
        if time.monotonic() > deadline:
            return False
        try:
            work(item)
        except Exception:
            alarms.report(logger, ALARM, failure)
    return True


def run_once(budget_s: float = RECOUNT_BUDGET_S) -> None:
    """One round: every event's marked points written first, then the long work -- lines, recounts, the analysis --
    for the time a round gives it, going on in the next round."""
    changed = EventTracking.objects.filter(stream_changes__isnull=False).distinct().select_related("competition")
    _within(math.inf, changed, streams.write_marked, "writing the online judge's streams failed")
    _within(math.inf, shown.events_to_build(), shown.build, "building what readers are shown failed")
    _within(math.inf, [None], lambda _none: help_calls.mail_calls(), "mailing a call for help failed")
    deadline = time.monotonic() + budget_s
    of_track, of_file = (lambda track: track.tracking_id), (lambda source: source.track.tracking_id)
    steps = (
        (
            lambda: Track.objects.filter(line_dirty=True).select_related("tracking"),
            _then_shown(line.rebuild, of_track),
            "a line failed",
        ),
        (_tracks_asked, _then_shown(recount_track, of_track), "counting a track again failed"),
        (_files_to_read, _then_shown(files.read, of_file), "reading a rider's file failed"),
        (analysis.finishes_asked, _then_shown(analysis.refinish, of_track), "working out a rider's finish failed"),
        (analysis.to_analyse, _then_shown(analysis.analyse, of_track), "working out a track's window failed"),
    )
    for items, work, failure in steps:
        if not _within(deadline, items(), work, failure):
            return


def _then_shown(work, tracking_of):
    """``work`` on a track or a file, then its event's readers' marks asked to be built again from what it landed --
    also after the event's days, when no round builds them by itself (R10). Asked once the work is done: a round
    builds the marks before it does the long work, and an ask made when the change came would be spent on the old."""

    def run(item):
        work(item)
        EventTracking.objects.filter(pk=tracking_of(item)).update(shown_asked_at=timezone.now())

    return run


def _files_to_read():
    return TrackSource.objects.filter(kind=SourceKind.FILE, file_state=FileState.READING).select_related(
        "track__tracking", "track__registration"
    )


def _tracks_asked() -> list[Track]:
    """The tracks to count again: each one asked by itself, then those of events asked, those asked earliest first.
    An event's ask is taken back once each of its tracks has been counted since."""
    now = timezone.now()
    events = EventTracking.objects.filter(recount_asked_at__isnull=False)
    for tracking in events:
        Track.objects.filter(tracking=tracking).filter(recount_asked_at__isnull=True).update(
            recount_asked_at=tracking.recount_asked_at
        )
        # refused as of another day, a file is read once more: the event's days may be what was put right (review)
        TrackSource.objects.filter(
            track__tracking=tracking, file_state=FileState.REFUSED, file_reason=files.Reason.OTHER_DAYS
        ).update(file_state=FileState.READING, file_reason="")
        EventTracking.objects.filter(pk=tracking.pk, recount_asked_at=tracking.recount_asked_at).update(
            recount_asked_at=None
        )
    return list(
        Track.objects.filter(recount_asked_at__isnull=False, recount_asked_at__lte=now)
        .select_related("tracking__competition", "registration")
        .order_by("recount_asked_at", "pk")
    )


def _all_crossings(track: Track) -> tuple[list[Crossing], set[int]]:
    """Every crossing of the track counted from its held pieces, read outside its lock, and the pieces read."""
    gates = crossings.serving(track)
    window = track.tracking.window()
    found: list[Crossing] = []
    read: set[int] = set()
    for source in TrackSource.objects.filter(track=track):
        held = list(Piece.objects.filter(source=source, state=PieceState.HELD).order_by("seq"))
        read |= {p.pk for p in held}
        before: Point | None = None
        before_seq = None
        for piece in held:
            if piece.offset is None:
                continue
            points = [Point.of(p) for p in positions(store.read(track, piece.offset))]
            seam: Point | None = before if before_seq == piece.seq - 1 else None
            pairs = crossings.steps(points, seam, None)
            found += crossings.crossings_of(track, source, gates, pairs, window)
            before, before_seq = points[-1], piece.seq
    return _files_rule(track, found), read


def _files_rule(track: Track, found: list[Crossing]) -> list[Crossing]:
    """A rider's files among the sources (R5, R13): a filling file's crossings count only at moments no phone's
    positions cover -- where a phone covered the moment and found none, the phone's word stands --; inside the time a
    replacing file covers, that file's crossings alone count."""
    files = list(TrackSource.objects.filter(track=track, kind=SourceKind.FILE, file_state=FileState.ADDED))
    if not files:
        return found
    phones = list(
        Piece.objects.filter(track=track, state=PieceState.HELD, source__kind=SourceKind.PHONE).values_list(
            "t_first", "t_last"
        )
    )
    replacing = [(f.pk, f.covers_from, f.covers_to) for f in files if f.replaces and f.covers_from and f.covers_to]
    filling = {f.pk for f in files if not f.replaces}
    kept = []
    for crossing in found:
        if crossing.source_id in filling and any(a and b and a <= crossing.at <= b for a, b in phones):
            continue
        if any(pk != crossing.source_id and a <= crossing.at <= b for pk, a, b in replacing):
            continue
        kept.append(crossing)
    return kept


def recount_track(track: Track) -> None:
    """The track's crossings counted again from what it holds: counted outside its lock, written under it, and counted
    again at once if a piece came meanwhile -- a few times, then left asked for the next round, so a phone sending
    while a long track is read holds no round."""
    asked = track.recount_asked_at
    for _try in range(RECOUNT_TRIES):
        found, read = _all_crossings(track)
        with transaction.atomic():
            locked = Track.objects.select_for_update(no_key=True).get(pk=track.pk)
            now_held = set(Piece.objects.filter(track=locked, state=PieceState.HELD).values_list("pk", flat=True))
            if now_held != read:
                continue
            before = {(c.gate_id, c.forward, c.at, c.counted) for c in Crossing.objects.filter(track=locked)}
            Crossing.objects.filter(track=locked).delete()
            Crossing.objects.bulk_create(found, ignore_conflicts=True)
            for gate in crossings.serving(locked):
                crossings.count_passings(locked, gate)
            after = {(c.gate_id, c.forward, c.at, c.counted) for c in Crossing.objects.filter(track=locked)}
            gates = {g.pk: g for g in Gate.objects.filter(tracking_id=locked.tracking_id)}
            moved = {(gate_id, forward) for gate_id, forward, _at, _counted in before ^ after if gate_id in gates}
            changed = {
                p for gate_id, forward in moved if (p := crossings.point_of(gates[gate_id], forward)) is not None
            }
            if any(gates[gate_id].starts_groups for gate_id, _forward in moved):
                changed.add(GROUP_STARTS_POINT)
            crossings.mark_changed(locked.tracking, changed)
            Track.objects.filter(pk=locked.pk, recount_asked_at=asked).update(recount_asked_at=None)
            analysis.set_back(Track.objects.filter(pk=locked.pk))  # what was counted moves its window too (R14)
            return
