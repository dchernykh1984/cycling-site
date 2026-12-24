"""Where a step of a track crosses a gate (issue #447, FR-017): a line, with its direction, or a circle entered or left.

A step is two positions that follow each other in one source; the crossing's moment is between theirs, in
proportion to the way. Distances are worked out on a plane laid at the gate -- a gate is metres to a few hundred
metres across, where the earth's curve is far below a phone's error.
"""

import math
from dataclasses import dataclass

EARTH_RADIUS_M = 6_371_000.0

Place = tuple[float, float]  # latitude, longitude in degrees


@dataclass(frozen=True)
class Crossed:
    fraction: float  # of the step's way, 0 at its first position
    forward: bool  # a line's from the left of a->b to its right; a circle's way in


def east_of(lon: float, lon0: float) -> float:
    """Degrees from ``lon0`` east to ``lon``, the short way round: a gate or a step across the antimeridian is metres
    across, not the whole earth."""
    return (lon - lon0 + 180.0) % 360.0 - 180.0


def metres(a: Place, b: Place) -> float:
    """The distance between two places near each other, on a plane laid between them."""
    (lat1, lon1), (lat2, lon2) = a, b
    x = math.radians(east_of(lon2, lon1)) * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(x, math.radians(lat2 - lat1)) * EARTH_RADIUS_M


def _plane(origin: Place):
    """Metres east and north of ``origin``."""
    lat0, lon0 = origin
    east = math.cos(math.radians(lat0)) * math.pi / 180 * EARTH_RADIUS_M
    north = math.pi / 180 * EARTH_RADIUS_M

    def at(place: Place) -> tuple[float, float]:
        return east_of(place[1], lon0) * east, (place[0] - lat0) * north

    return at


def _side(a, b, p) -> float:
    """Positive on the left of a->b, negative on its right."""
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def line(a: Place, b: Place, first: Place, second: Place) -> Crossed | None:
    """The step's crossing of the segment a-b. A position exactly on the line counts as on its right: a passing
    through it is one crossing either way; one that only touches the line from the left and goes back is a crossing
    and its way back at the same moment, one passing where the line is one timing point (``crossings``)."""
    at = _plane(a)
    pa, pb, p1, p2 = at(a), at(b), at(first), at(second)
    s1, s2 = _side(pa, pb, p1), _side(pa, pb, p2)
    if (s1 > 0) == (s2 > 0):
        return None
    fraction = s1 / (s1 - s2)
    x = p1[0] + fraction * (p2[0] - p1[0])
    y = p1[1] + fraction * (p2[1] - p1[1])
    length2 = (pb[0] - pa[0]) ** 2 + (pb[1] - pa[1]) ** 2
    if length2 == 0:
        return None
    along = ((x - pa[0]) * (pb[0] - pa[0]) + (y - pa[1]) * (pb[1] - pa[1])) / length2
    if not 0 <= along <= 1:
        return None
    return Crossed(min(max(fraction, 0.0), 1.0), forward=s1 > 0)


def circle(centre: Place, radius_m: float, first: Place, second: Place) -> Crossed | None:
    """The step's entry into the circle: from outside to its edge or inside."""
    at = _plane(centre)
    (x1, y1), (x2, y2) = at(first), at(second)
    if math.hypot(x1, y1) <= radius_m:
        return None  # already inside: entered before this step, or not at all
    dx, dy = x2 - x1, y2 - y1
    a = dx * dx + dy * dy
    if a == 0:
        return None
    b = 2 * (x1 * dx + y1 * dy)
    c = x1 * x1 + y1 * y1 - radius_m * radius_m
    disc = b * b - 4 * a * c
    if disc < 0:
        return None
    fraction = (-b - math.sqrt(disc)) / (2 * a)
    if not 0 <= fraction <= 1:
        return None
    return Crossed(fraction, forward=True)


def circle_left(centre: Place, radius_m: float, first: Place, second: Place) -> Crossed | None:
    """The step's way out of the circle, from inside or its edge: where the same step ridden back would come in."""
    back = circle(centre, radius_m, second, first)
    return None if back is None else Crossed(1.0 - back.fraction, forward=False)
