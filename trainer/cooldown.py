"""A race's cool-down: what its rider rode on after its line, read off the ride's track. It counts everywhere a ride
does but in the race's result, which the ride's own time and distance are (the maintainer, 2026-12-31).

The page reads its own ride's the same (``js/ride.js`` coolDownOf): a change here goes there.
"""

from itertools import pairwise

from .models import VirtualRide
from .tracks import PAUSE_FROM_S

# a track's point: seconds from the ride's start, its pauses in, ..., height, metres ridden (js/ride.js trackPoint)
T_S, HEIGHT_M, DISTANCE_M = 0, 3, 4
# a race's distance is kept to ten metres (js/race.js): the track is past the line ten metres on from it, and one that
# never gets there -- a race saved at its line or left midway -- has no cool-down in it
LINE_SLACK_M = 10.0


def after_line(distance_m: float, points: list | None) -> list:
    """The track's points past the line of a race so long: its last ones."""
    return [p for p in points or [] if p[DISTANCE_M] > distance_m + LINE_SLACK_M]


def ridden(kind: str, distance_m: float, points: list | None) -> dict[str, float]:
    """The cool-down as the ride's fields keep it; none in a ride that is no race, or that has no track.

    shortcut: a race gone back into on another device past its line has a track from there on: the metres before it are
    counted, from the line, their seconds and climb are not; keep the first device's track if this turns out to matter.
    """
    after = after_line(distance_m, points)
    if kind != VirtualRide.Kind.RACE or not after:
        return {"cooldown_s": 0.0, "cooldown_m": 0.0, "cooldown_climb_m": 0.0}
    steps = list(pairwise(after))
    gaps = [b[T_S] - a[T_S] for a, b in steps]
    return {
        # of a pause one second was ridden, as between any two points
        "cooldown_s": round(sum(1.0 if gap > PAUSE_FROM_S else gap for gap in gaps), 1),
        "cooldown_m": round(after[-1][DISTANCE_M] - distance_m, 1),
        "cooldown_climb_m": round(sum(max(0.0, b[HEIGHT_M] - a[HEIGHT_M]) for a, b in steps), 1),
    }
