"""From a track's positions to its gate crossings (issue #447, research R5, R6).

Each source by itself: a crossing is found between two positions that follow each other in one source -- inside a
piece, or across the seam of a piece and the same source's piece of the next or the previous number once both are
held. A position after a break ends a pair, and nothing is found across a hole. Each pair is checked once, when the
second of the pieces holding it is held. A rider's crossings of one gate, from all their sources, in time order, fall
into passings -- a crossing and those within the gate's pause after it --; of a passing one crossing counts: the
highest-ranked source's, the earliest among equals. A change of what counts marks its timing points changed.
"""

import datetime
import itertools
from dataclasses import dataclass

from django.utils import timezone

from . import geometry, pieces
from .models import (
    GROUP_STARTS_POINT,
    Crossing,
    EventTracking,
    Gate,
    GateKind,
    Piece,
    PieceState,
    StreamChange,
    Track,
    TrackSource,
)


@dataclass(frozen=True)
class Point:
    t: int  # milliseconds since 1970
    lat: float  # degrees
    lon: float
    flags: int

    @classmethod
    def of(cls, position: pieces.Position) -> "Point":
        return cls(position.t, position.lat / 1e6, position.lon / 1e6, position.flags)

    @classmethod
    def brief(cls, kept: dict) -> "Point":
        return cls(kept["t"], kept["lat"] / 1e6, kept["lon"] / 1e6, kept.get("flags", 0))

    @property
    def place(self) -> geometry.Place:
        return self.lat, self.lon

    @property
    def mocked(self) -> bool:
        return bool(self.flags & pieces.FLAG_MOCKED)

    @property
    def after_break(self) -> bool:
        return bool(self.flags & pieces.FLAG_AFTER_BREAK)


def steps(points: list[Point], before: Point | None, after: Point | None) -> list[tuple[Point, Point]]:
    """The pairs to check of a piece just held: inside it and across the seams with its held neighbours, a position
    after a break ending its pair."""
    chain = ([before] if before is not None else []) + points + ([after] if after is not None else [])
    return [(p1, p2) for p1, p2 in itertools.pairwise(chain) if not p2.after_break]


def _moment(ms: float) -> datetime.datetime:
    return datetime.datetime.fromtimestamp(round(ms) / 1000, tz=datetime.UTC)


def found(gate: Gate, first: Point, second: Point) -> list[geometry.Crossed]:
    """A line passed; a circle entered, and where its groups start left too: the riders wait for the start inside it
    (the maintainer, 2026-12-24)."""
    if gate.kind == GateKind.CIRCLE:
        if gate.lat is None or gate.lon is None or not gate.radius_m:
            return []
        step = (gate.lat, gate.lon), gate.radius_m, first.place, second.place
        ways = [geometry.circle(*step), geometry.circle_left(*step) if gate.is_start else None]
        return [crossed for crossed in ways if crossed is not None]
    a_lat, a_lon, b_lat, b_lon = gate.a_lat, gate.a_lon, gate.b_lat, gate.b_lon
    if a_lat is None or a_lon is None or b_lat is None or b_lon is None:
        return []
    crossed = geometry.line((a_lat, a_lon), (b_lat, b_lon), first.place, second.place)
    if crossed is None or (gate.kind == GateKind.LINE_ONE_WAY and not crossed.forward):
        return []
    return [crossed]


def crossings_of(
    track: Track, source: TrackSource, gates: list[Gate], pairs, window: tuple[datetime.datetime, datetime.datetime]
) -> list[Crossing]:
    """The crossings the pairs make, at moments inside the event's days and margin."""
    start, end = window
    out = []
    for first, second in pairs:
        for gate, crossed in ((g, c) for g in gates for c in found(g, first, second)):
            at = _moment(first.t + crossed.fraction * (second.t - first.t))
            if start <= at <= end:
                out.append(
                    Crossing(
                        track=track,
                        source=source,
                        gate=gate,
                        forward=crossed.forward,
                        at=at,
                        mocked=first.mocked or second.mocked,
                    )
                )
    return out


def point_of(gate: Gate, forward: bool) -> int | None:
    """The timing point a crossing of the gate in that direction times: a line passed either way as two points times
    its way back as the second; a circle left is a start and times none."""
    if not forward and gate.kind == GateKind.CIRCLE:
        return None
    if not forward and gate.point_back is not None:
        return gate.point_back
    return gate.point


def starting(rows):
    """Of crossings of start gates, those that start: a line's passings, a circle's ways out."""
    return rows.exclude(gate__kind=GateKind.CIRCLE, forward=True)


def _way(gate: Gate, forward: bool) -> tuple[int | None, bool]:
    """What makes crossings one passing: their timing point, and of a circle the way -- in or out."""
    return point_of(gate, forward), gate.kind == GateKind.CIRCLE and forward


def count_passings(track: Track, gate: Gate) -> set[int]:
    """Which of the track's crossings of the gate count -- of each passing, crossings within the least pause of its
    first, the best phone's; each timing point's passings apart, so a line passed either way as two points loses no
    way back made within the pause, and a circle's ways in and out --; returns the timing points whose counted
    crossings changed."""
    rows = list(
        Crossing.objects.filter(track=track, gate=gate).select_related("source").order_by("at", "source__rank", "pk")
    )
    pause = datetime.timedelta(seconds=gate.pause_s)
    counts: set[int] = set()
    for way in {_way(gate, row.forward) for row in rows}:
        passing: list[Crossing] = []
        for row in [*(r for r in rows if _way(gate, r.forward) == way), None]:
            if row is not None and passing and row.at - passing[0].at <= pause:
                passing.append(row)
                continue
            if passing:
                best = min(passing, key=lambda c: (c.source.rank, c.at, c.pk))
                counts.add(best.pk)
            passing = [row] if row is not None else []
    changed = [row for row in rows if row.counted != (row.pk in counts)]
    for row in changed:
        row.counted = row.pk in counts
    Crossing.objects.bulk_update(changed, ["counted"])
    points = {p for row in changed if (p := point_of(gate, row.forward)) is not None}
    if changed and gate.starts_groups:
        points.add(GROUP_STARTS_POINT)
    return points


def mark_changed(tracking: EventTracking, points) -> None:
    """The timing points whose lines are to be written anew: a row a point, its moment moved on (R6)."""
    now = timezone.now()
    for point in points:
        StreamChange.objects.update_or_create(tracking=tracking, point=point, defaults={"asked_at": now})


def serving(track: Track, gates=None) -> list[Gate]:
    """The event's gates that time the track's rider: those of their category, or of every category -- out of
    ``gates`` when the event's were read already (their categories with them)."""
    category = track.registration.category_id if track.registration is not None else None
    if gates is None:
        gates = Gate.objects.filter(tracking_id=track.tracking_id).prefetch_related("categories")
    return [g for g in gates if not g.categories.all() or category in {c.pk for c in g.categories.all()}]


def _neighbour(source: TrackSource, seq: int) -> Piece | None:
    return Piece.objects.filter(source=source, seq=seq, state=PieceState.HELD).first()


def on_held(track: Track, source: TrackSource, row: Piece, positions: list[pieces.Position]) -> bool:
    """A piece just held, in its own transaction under the track's lock: its crossings found and counted. Whether it
    crossed a gate -- which may move the rider's start or finish."""
    gates = serving(track)
    if not gates:
        return False
    before = _neighbour(source, row.seq - 1)
    after = _neighbour(source, row.seq + 1)
    points = [Point.of(p) for p in positions]
    pairs = steps(
        points,
        Point.brief(before.last) if before is not None and before.last else None,
        Point.brief(after.first) if after is not None and after.first else None,
    )
    found_rows = crossings_of(track, source, gates, pairs, track.tracking.window())
    Crossing.objects.bulk_create(found_rows, ignore_conflicts=True)
    changed: set[int] = set()
    for gate in {c.gate for c in found_rows}:
        changed |= count_passings(track, gate)
    mark_changed(track.tracking, changed)
    return bool(found_rows)
