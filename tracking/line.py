"""A track thinned for the maps (issue #447, research R10): a point every 250 m or five minutes, whichever is first,
and at each break or hole of missing pieces, marked so no line is drawn across it. A rule that never looks ahead, so
what is shown of it does not depend on what is not yet shown. The positions of the best-ranked phone covering a moment
are the line's there (R5).

A piece held after the line's end is appended in its own request; one held behind it, or a better phone's over a worse
one's, leaves the line to the background thread to build again from the file.
"""

import datetime
import math

from django.db.models import Q

from . import store
from .crossings import Point
from .models import LinePoint, Piece, PieceState, Track, TrackSource
from .pieces import positions

EVERY_M = 250.0
EVERY = datetime.timedelta(minutes=5)
_EARTH_M = 6_371_000.0


def _metres(a: tuple[float, float], b: tuple[float, float]) -> float:
    (lat1, lon1), (lat2, lon2) = a, b
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return math.hypot(x, y) * _EARTH_M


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
            or _metres(previous[1], point.place) >= EVERY_M
        ):
            kept.append(LinePoint(moment=moment, lat=point.lat, lon=point.lon, after_gap=after_gap))
            previous = (moment, point.place)
    return kept


def _better_covers(track: Track, source: TrackSource, first, last) -> bool:
    return Piece.objects.filter(
        track=track,
        state=PieceState.HELD,
        source__rank__lt=source.rank,
        t_first__lte=last,
        t_last__gte=first,
    ).exists()


def on_held(track: Track, source: TrackSource, row: Piece, found) -> None:
    """A piece just held, under its track's lock: its line appended, or left to the thread to build again."""
    if row.t_first is None or row.t_last is None or _better_covers(track, source, row.t_first, row.t_last):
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
    """The track's held pieces read from its file, in time order, each phone's only where no better phone has
    positions (R5) -- from ``since`` on when given."""
    held = list(
        Piece.objects.filter(track=track, state=PieceState.HELD).select_related("source").order_by("t_first", "seq")
    )
    runs = []
    for piece in held:
        if since is not None and piece.t_last is not None and piece.t_last < since:
            continue
        better = [p for p in held if p.source.rank < piece.source.rank and _overlap(p, piece)]
        if better or piece.offset is None:
            continue
        runs.append((piece, [Point.of(p) for p in positions(store.read(track, piece.offset))]))
    return runs


def rebuild(track: Track) -> None:
    """The whole line built again from the file, outside any request: the best phone's positions where it has
    them, the others' where it has none."""
    kept: list[LinePoint] = []
    previous: tuple[TrackSource, int] | None = None
    for piece, points in best_runs(track):
        follows = previous is not None and previous == (piece.source, piece.seq - 1)
        last = kept[-1] if kept else None
        kept += thinned(points, last, gap=last is not None and not follows)
        previous = (piece.source, piece.seq)
    LinePoint.objects.filter(track=track).delete()
    LinePoint.objects.bulk_create([_on(track, p) for p in kept])
    Track.objects.filter(pk=track.pk).update(line_dirty=False)


def visible(track: Track, until: datetime.datetime | None = None, since: datetime.datetime | None = None):
    """The line's points from ``since`` up to ``until``, in time order."""
    found = LinePoint.objects.filter(track=track)
    if until is not None:
        found = found.filter(moment__lte=until)
    if since is not None:
        found = found.filter(Q(moment__gte=since))
    return found.order_by("moment")
