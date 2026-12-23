"""A track thinned for the maps (issue #447, research R10): a point every 250 m or five minutes, whichever is first,
and at each break or hole of missing pieces, marked so no line is drawn across it. A rule that never looks ahead, so
what is shown of it does not depend on what is not yet shown. The positions of the best-ranked phone covering a moment
are the line's there (R5).

A piece held after the line's end is appended in its own request; one held behind it, or a better phone's over a worse
one's, leaves the line to the background thread to build again from the file.
"""

import datetime
from collections.abc import Iterable
from typing import NamedTuple

from django.db import transaction

from . import geometry, store
from .crossings import Point
from .models import LinePoint, Piece, PieceState, Track, TrackSource
from .pieces import positions

EVERY_M = 250.0
EVERY = datetime.timedelta(minutes=5)
#: A better phone's pieces cover the time between them and this far round them: its next piece follows a second on.
COVERED_WITHIN_MS = 10_000


def _moment(ms: int) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(ms / 1000, tz=datetime.UTC)


def thinned(points: list[Point], last: LinePoint | None, gap: bool) -> list[LinePoint]:
    """The points to keep of a run that follows ``last``; the first after a gap is marked so."""
    kept: list[LinePoint] = []
    previous = (last.moment, (last.lat, last.lon)) if last is not None else None
    for index, point in enumerate(points):
        moment = _moment(point.t)
        after_gap = (gap and index == 0) or point.after_break
        if (
            previous is None
            or after_gap
            or moment - previous[0] >= EVERY
            or geometry.metres(previous[1], point.place) >= EVERY_M
        ):
            kept.append(LinePoint(moment=moment, lat=point.lat, lon=point.lon, after_gap=after_gap))
            previous = (moment, point.place)
    return kept


def _ms(moment: datetime.datetime) -> int:
    return int(moment.timestamp() * 1000)


def _covered(spans: list[tuple[int, int]], first: int, last: int) -> bool:
    """The better phones' spans, widened by ``COVERED_WITHIN_MS``, cover every moment from ``first`` to ``last``."""
    reach = first
    for start, end in sorted(spans):
        if start - COVERED_WITHIN_MS > reach:
            return False
        reach = max(reach, end + COVERED_WITHIN_MS)
        if reach >= last:
            return True
    return reach >= last


def _better_spans(track: Track, source: TrackSource, first, last) -> list[tuple[int, int]]:
    rows = Piece.objects.filter(
        track=track, state=PieceState.HELD, source__rank__lt=source.rank, t_first__lte=last, t_last__gte=first
    ).values_list("t_first", "t_last")
    return [(_ms(a), _ms(b)) for a, b in rows if a is not None and b is not None]


def covered_by_better(track: Track, source: TrackSource, row: Piece) -> bool:
    """The better phones' held pieces cover the whole of this one: the line and the analysis read none of it."""
    if row.t_first is None or row.t_last is None:
        return False
    better = _better_spans(track, source, row.t_first, row.t_last)
    return bool(better) and _covered(better, _ms(row.t_first), _ms(row.t_last))


def on_held(track: Track, source: TrackSource, row: Piece, found) -> None:
    """A piece just held, under its track's lock: its line appended, or left to the thread to build again."""
    if row.t_first is None or row.t_last is None:
        return
    better = _better_spans(track, source, row.t_first, row.t_last)
    if better:
        if not _covered(better, _ms(row.t_first), _ms(row.t_last)):  # its positions where no better phone has any
            Track.objects.filter(pk=track.pk).update(line_dirty=True)
        return
    last = LinePoint.objects.filter(track=track).order_by("-moment").first()
    worse = Piece.objects.filter(
        track=track,
        state=PieceState.HELD,
        source__rank__gt=source.rank,
        t_first__lte=row.t_last,
        t_last__gte=row.t_first,
    )
    if (last is not None and row.t_first <= last.moment) or worse.exists():
        Track.objects.filter(pk=track.pk).update(line_dirty=True)
        return
    before = Piece.objects.filter(source=source, seq=row.seq - 1, state=PieceState.HELD).exists()
    gap = last is not None and not before  # the line's last point is not this phone's piece before: a hole
    points = [Point.of(p) for p in found]
    LinePoint.objects.bulk_create([_on(track, p) for p in thinned(points, last, gap)])


def _on(track: Track, point: LinePoint) -> LinePoint:
    point.track = track
    return point


def _overlap(a: Piece, b: Piece) -> bool:
    if a.t_first is None or a.t_last is None or b.t_first is None or b.t_last is None:
        return False
    return a.t_first <= b.t_last and a.t_last >= b.t_first


def best_runs(track: Track, since: datetime.datetime | None = None) -> list[tuple[Piece, list[Point]]]:
    """The track's held pieces read from its file, in time order, each phone's positions only where no better phone
    has positions (R5) -- a worse phone's piece split round a better one's -- from ``since`` on when given."""
    held = list(
        Piece.objects.filter(track=track, state=PieceState.HELD).select_related("source").order_by("t_first", "seq")
    )
    runs: list[tuple[Piece, list[Point]]] = []
    for piece in held:
        if since is not None and piece.t_last is not None and piece.t_last < since:
            continue
        if piece.offset is None or piece.t_first is None or piece.t_last is None:
            continue
        better = [
            (_ms(p.t_first), _ms(p.t_last))
            for p in held
            if p.source.rank < piece.source.rank and _overlap(p, piece) and p.t_first and p.t_last
        ]
        if better and _covered(better, _ms(piece.t_first), _ms(piece.t_last)):
            continue  # read nothing a better phone covers whole
        run: list[Point] = []
        for point in (Point.of(p) for p in positions(store.read(track, piece.offset))):
            if any(a - COVERED_WITHIN_MS <= point.t <= b + COVERED_WITHIN_MS for a, b in better):
                if run:
                    runs.append((piece, run))
                run = []
                continue
            run.append(point)
        if run:
            runs.append((piece, run))
    runs.sort(key=lambda r: r[1][0].t)
    return runs


def rebuild(track: Track) -> bool:
    """The whole line built again from the file, outside any request and any lock: the best phone's positions where
    they have them, the others' where it has none. Written under the track's lock only when no piece was held
    meanwhile -- a request appends to the line, or marks it to be built again, under that lock --; else left to be
    built again next round, so neither a request's points nor its word is lost. Whether it was written."""
    read = _held(track)
    kept: list[LinePoint] = []
    previous: tuple[TrackSource, int] | None = None
    for piece, points in best_runs(track):
        follows = previous is not None and previous == (piece.source, piece.seq - 1)
        last = kept[-1] if kept else None
        kept += thinned(points, last, gap=last is not None and not follows)
        previous = (piece.source, piece.seq)
    with transaction.atomic():
        locked = Track.objects.select_for_update(no_key=True).get(pk=track.pk)
        if _held(locked) != read:
            return False
        LinePoint.objects.filter(track=locked).delete()
        LinePoint.objects.bulk_create([_on(locked, p) for p in kept])
        Track.objects.filter(pk=locked.pk).update(line_dirty=False)
    return True


def _held(track: Track) -> set[int]:
    return set(Piece.objects.filter(track=track, state=PieceState.HELD).values_list("pk", flat=True))


class Place(NamedTuple):
    """A point of a line as it is given out."""

    moment: datetime.datetime
    lat: float
    lon: float
    after_gap: bool


def lines(tracks: Iterable[Track]) -> dict[int, list[Place]]:
    """Every one of ``tracks``' lines, by the track, each in time order: one read for them all, of plain values -- an
    event of three hundred riders has some two hundred thousand points, asked for by every reader of its map."""
    found: dict[int, list[Place]] = {track.pk: [] for track in tracks}
    rows = LinePoint.objects.filter(track__in=found).order_by("track_id", "moment")
    for track_id, *place in rows.values_list("track_id", *Place._fields).iterator():
        found[track_id].append(Place(*place))
    return found


def between(line: list[Place], until: datetime.datetime | None, since: datetime.datetime | None) -> list[Place]:
    """The line's points from ``since`` up to ``until``."""
    return [p for p in line if (until is None or p.moment <= until) and (since is None or p.moment >= since)]
