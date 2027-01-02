"""Give the rides their time on their route from their tracks: the best of the route's whole laps a ride rode, each
from the route's own start line to where a race on it finishes -- wherever the ride itself began, and whatever it was:
a free ride, a workout, a ride together, a race (the maintainer, 2026-12-13: every ride counts for a route's best
time; 2026-12-14: every whole lap of it, not its first pass alone, and a ride begun further on too -- every lap
really ridden, a race's cool-down's as well). Only a lap its track shows ridden without a break, and back where it
began -- a rider may turn round on the road --, counts; a ride that has a time keeps it unless such a lap was faster
by more than two seconds. With the time, the laps of a ride that
names none: how many such laps its track holds, when more than one -- a route's attempts are its passes, not its rides
(the maintainer, 2026-12-14); a ride whose page counted its laps keeps that count, and so does one counted here
before: a count this command wrote wrongly -- the lengths wrong -- is set back to 0 by hand before another run. A ride
saved by a page or an app from before laps were counted names none and counts for one until the command is run again.
A track does not say which of its seconds were demo mode's: a ride kept as a demo one has no track, but a lap the page
refused for a few demo seconds in it is a lap here -- read the dry run's lines before the run that writes.

    manage.py route_times_from_tracks lengths.json [--dry-run]

``lengths.json`` is {route id: [metres from its start line to where a race on it finishes, metres of its whole lap]},
as the trainer page lays the routes out (js/track.js buildCourse; js/race.js world.onceLenM and world.T.L): the site
does not build the routes itself.
"""

import json
from math import cos, hypot, radians
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from trainer import records, tracks
from trainer.models import VirtualRide
from trainer.tracks import PAUSE_FROM_S

# a track's point: seconds from the ride's start, pauses kept (js/ride.js trackPoint) ... metres ridden
T_S, LAT, LON, DISTANCE_M = 0, 1, 2, 4
SAME_LAP_S = 2.0
# a track whose first point is within this of its ride's start begins there: the page writes it a second in, a few
# metres on
BEGINS_WITHIN_M = 10.0
# the most a rider covers between two points of a track, metres a second: more is a ride come back to, its distance
# moved on in one go
JUMP_MS = 45.0
# no route is shorter than this, metres: lengths given in kilometres by mistake are
SHORTEST_ROUTE_M = 100.0
# a ride's distance is kept to ten metres (js/race.js)
DISTANCE_ROUNDED_M = 10.0
# a track has a point a second: its last is no further than this, at its own pace, from the line its race ended at
LINE_WITHIN_S = 2.0
# a track begins where its ride did: one whose first point is further on than this was begun elsewhere -- another
# browser's ride come back to -- and has no start to count from, as on the page (js/ride.js, noRoute)
STARTS_WITHIN_M = 100.0
# a lap comes back to where it began, or as far short of it as its finish line lies: a rider who turned round on the
# road (js/turn-round.js) has covered its metres elsewhere
ROUND_WITHIN_M = 100.0
DEGREE_M = 111_320.0


def _ridden_at(points: list, metres: float) -> float | None:
    """How long the ride took to cover its first ``metres`` from its own start, pauses left out; None for a track
    that never did, or that begins further on. A ride come late to its start counts from its first point, as the
    page counts it (review, 2026-12-13)."""
    if not points or points[0][DISTANCE_M] > STARTS_WITHIN_M:
        return None
    # the wait of a ride come late: its first point's time less the second ridden to it -- the page writes a track's
    # first point a second after the start -- where that is no ordinary first second
    paused, before = (points[0][T_S] - 1.0 if points[0][T_S] > PAUSE_FROM_S else 0.0), None
    for point in points:
        if before is not None:
            gap = point[T_S] - before[T_S]
            # of a pause one second was ridden, as between any two points: the rest of it is left out
            ridden = 1.0 if gap > PAUSE_FROM_S else gap
            if point[DISTANCE_M] >= metres:
                # between the two points, by the share of their metres -- of the seconds ridden between them: a
                # line passed across a pause took the share of the whole pause, less the pause (review, 2026-12-13)
                rode = point[DISTANCE_M] - before[DISTANCE_M]
                share = (metres - before[DISTANCE_M]) / rode if rode > 0 else 1.0
                return before[T_S] - paused + ridden * share
            paused += gap - ridden
        elif point[DISTANCE_M] >= metres:
            return None  # its first point already past the route's end: no track of the route itself
        before = point
    return None


def time_over(points: list, metres: float) -> float | None:
    """``_ridden_at`` to a tenth of a second."""
    took = _ridden_at(points, metres)
    return None if took is None else round(took, 1)


def _broken(points: list, from_m: float, to_m: float) -> bool:
    """Whether the track has a break between ``from_m`` and ``to_m`` metres: a gap of more than PAUSE_FROM_S, or
    more metres between two points than a rider covers in their seconds."""
    before = None
    for point in points:
        if before is not None and point[DISTANCE_M] > from_m and before[DISTANCE_M] < to_m:
            gap, moved = point[T_S] - before[T_S], point[DISTANCE_M] - before[DISTANCE_M]
            if gap > PAUSE_FROM_S or moved > JUMP_MS * max(gap, 1.0):
                return True
        before = point
    return False


def _came_round(points: list, from_m: float, to_m: float, short_m: float) -> bool:
    """Whether the ride was, ``to_m`` metres in, back where it was at ``from_m``, or within ``short_m`` of it."""
    began, ended = (next((p for p in points if p[DISTANCE_M] >= m), points[-1]) for m in (from_m, to_m))
    east = (ended[LON] - began[LON]) * cos(radians(began[LAT]))
    return hypot(ended[LAT] - began[LAT], east) * DEGREE_M <= short_m + ROUND_WITHIN_M


def _to_the_line(points: list, metres: float) -> float | None:
    """When a race whose track ends just before its line at ``metres`` passed it: the track's last second ridden on
    at its pace. None for a track that ends further back than LINE_WITHIN_S of that pace, or on a pause."""
    if len(points) < 2:
        return None
    before, last = points[-2], points[-1]
    left, rode, gap = metres - last[DISTANCE_M], last[DISTANCE_M] - before[DISTANCE_M], last[T_S] - before[T_S]
    at = _ridden_at(points, last[DISTANCE_M])
    if at is None or not (left > 0 and rode > 0 and 0 < gap <= PAUSE_FROM_S) or left * gap / rode > LINE_WITHIN_S:
        return None
    return at + left * gap / rode


def lap_times(
    points: list, once_m: float, lap_m: float, from_m: float = 0.0, ends_m: float | None = None
) -> list[float]:
    """The times of the route's whole laps in a track, in their order: lap k from ``from_m + k * lap_m`` metres into
    the ride -- where it passes the route's own start line -- for ``once_m`` metres; none for a track with no whole lap.

    Only a lap ridden without a break: a gap in the track is a pause the page leaves out of the ride's time, or a
    browser frozen, or a ride together left and come back to, which the page counts -- the track cannot tell them
    apart, and a lap timed across one came out minutes too short (review, 2026-12-14). A race's track goes on through
    its cool-down, whose laps count as any ridden (the maintainer, 2026-12-14); one saved at its line ends a point
    before it, and its last lap, ended where the race did (``ends_m``, kept to ten metres), is timed to the line at
    the pace of the track's last second -- a race of four laps lost its fourth, the fastest. A first
    lap from the ride's own start is one only when the track begins there (BEGINS_WITHIN_M): a track begun 90 m on
    -- a race come back to in another browser -- timed it over the rest of the route alone."""
    times: list[float] = []
    k = 0
    while True:
        start = from_m + k * lap_m
        end = _ridden_at(points, start + once_m)
        if end is None and ends_m is not None and abs(start + once_m - ends_m) <= DISTANCE_ROUNDED_M / 2:
            end = _to_the_line(points, start + once_m)
        if end is None:
            return times
        if start > 0:
            begun = _ridden_at(points, start)
        else:
            begun = 0.0 if points[0][DISTANCE_M] <= BEGINS_WITHIN_M else None
        lap = (start, start + once_m)
        if begun is not None and not _broken(points, *lap) and _came_round(points, *lap, lap_m - once_m):
            times.append(round(end - begun, 1))
        k += 1


def best_lap(
    points: list, once_m: float, lap_m: float, from_m: float = 0.0, ends_m: float | None = None
) -> float | None:
    """The fastest of those laps; None for a track with no whole lap."""
    return min(lap_times(points, once_m, lap_m, from_m, ends_m), default=None)


class Command(BaseCommand):
    help = "Set each ride's time on its route to the best whole lap of its track, and its laps to their number."

    def add_arguments(self, parser):
        parser.add_argument("lengths", type=Path, help="JSON: {route id: [metres of the route once, of its lap]}")
        parser.add_argument("--dry-run", action="store_true", help="say what would be set, change nothing")

    def handle(self, *args, **options):
        lengths = json.loads(options["lengths"].read_text(encoding="utf-8"))
        for route, pair in lengths.items():
            if not (isinstance(pair, list) and len(pair) == 2 and SHORTEST_ROUTE_M <= pair[0] <= pair[1]):
                raise CommandError(f"{route}: [metres of the route once, metres of its lap] wanted, got {pair!r}")
        found = 0
        for ride in VirtualRide.objects.filter(route__in=lengths).order_by("pk"):
            read = tracks.of(ride)
            if read is None:
                continue
            once_m, lap_m = lengths[ride.route]
            # a ride begun further on reaches the route's own line that far into it; a race ridden to its laps' line
            # (no finish of its own, none where it was left; no ride together, ended anywhere) ended there
            raced = records.cools_down(ride) and ride.finish_m is None
            ends_m = ride.distance_m if raced else None
            times = lap_times(read[0], once_m, lap_m, (lap_m - ride.start_m) % lap_m, ends_m)
            took = min(times, default=None)
            # and as the site takes a time its page says: within the ride, a race's cool-down past it
            if took is None or took <= 0 or records.route_time(ride, took) is None:
                continue
            # the time it has stands unless another lap was faster: the same lap read from a track's points, a second
            # apart, differs from the page's own count by less than SAME_LAP_S
            better = ride.route_time_s is None or took < ride.route_time_s - SAME_LAP_S
            # its laps, the route's attempts: the page's own count where it gave one -- it knows a lap with demo
            # seconds in it, and counts one across a pause, as a track cannot (review, 2026-12-14) --, else the
            # track's whole laps; a ride that names none counts for one already
            # -- kept as not told (0), not as one: a count written here stands as a page's from then on
            laps = ride.route_laps or (len(times) if len(times) > 1 else 0)
            if not better and laps <= max(ride.route_laps, 1):
                continue
            found += 1
            had = "none" if ride.route_time_s is None else f"{ride.route_time_s} s"
            took = took if better else ride.route_time_s
            # what is written, said as it is: a ride of one lap is left as not told
            counted = f"{laps} laps (had {ride.route_laps})" if laps else "one lap, its laps left as not told"
            self.stdout.write(
                f"ride {ride.pk} {ride.route} {ride.kind}: {took} s of {ride.duration_s:.0f} (had {had}), {counted}"
            )
            if not options["dry_run"]:
                VirtualRide.objects.filter(pk=ride.pk).update(route_time_s=took, route_laps=laps)
        would = " would be" if options["dry_run"] else ""
        self.stdout.write(f"{found} rides{would} given their time on their route or their laps")
