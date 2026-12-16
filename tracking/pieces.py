"""A piece of a track on the wire (issue #447, research R4, contracts/tracker-api.md).

Columns of scaled whole numbers, each value but the first its difference from the one before: time and the phone's
clock in milliseconds since 1970 (UTC), latitude and longitude in millionths of a degree, accuracy in metres, speed in
tenths of a metre a second, battery in per cent (-1 where the phone has none), flags (bit 0 mocked, bit 1 after a
break). At most 600 positions.
"""

import datetime
import hashlib
import itertools
import json
from dataclasses import astuple, dataclass
from typing import TypeIs

MAX_POSITIONS = 600
#: A piece's number, and a recording's count of them, as far as the database's column holds.
MAX_SEQ = 2_147_483_647
COLUMNS = ("t", "clock", "lat", "lon", "acc", "speed", "battery", "flags")
FLAG_MOCKED = 1
FLAG_AFTER_BREAK = 2
LAT_MAX = 90_000_000
LON_MAX = 180_000_000
#: The last millisecond a moment can be read as (9999-12-31 23:59:59.999 UTC); a later one is not a moment.
MAX_MS = 253_402_300_799_999
#: A position stamped further ahead of the site's clock than this is a phone's wrong clock, never the rider's newest
#: place: a satellite fix is not ahead, but the contract lets a fix without the satellites' time carry the phone's own
#: clock, and a place from the future would stand against every true one after it.
CLOCK_LEAD = datetime.timedelta(minutes=1)


class MalformedError(ValueError):
    """The site cannot read the piece: it is refused for good."""


@dataclass(frozen=True)
class Position:
    t: int
    clock: int
    lat: int
    lon: int
    acc: int
    speed: int
    battery: int
    flags: int

    @property
    def mocked(self) -> bool:
        return bool(self.flags & FLAG_MOCKED)

    def brief(self) -> dict:
        """The position as a track's row keeps one: its first, last or newest -- with its flags, which a seam with
        the next piece reads."""
        return {
            "t": self.t,
            "lat": self.lat,
            "lon": self.lon,
            "acc": self.acc,
            "battery": self.battery,
            "flags": self.flags,
        }


def is_whole(value: object) -> TypeIs[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def is_moment(value: object) -> TypeIs[int]:
    """Milliseconds since 1970 that a moment can be read from."""
    return is_whole(value) and 0 < value <= MAX_MS


def is_place(lat: object, lon: object) -> bool:
    """Millionths of a degree on the globe."""
    return is_whole(lat) and is_whole(lon) and abs(lat) <= LAT_MAX and abs(lon) <= LON_MAX


def canonical(piece: dict) -> bytes:
    """The piece as kept and summed: the same content always gives the same bytes."""
    return json.dumps(piece, sort_keys=True, separators=(",", ":")).encode()


def checksum(piece: dict) -> str:
    return hashlib.sha256(canonical(piece)).hexdigest()


def number(piece) -> tuple[str, int]:
    """The piece's source and number, which a refusal is kept under; MalformedError when they cannot be read."""
    if not isinstance(piece, dict):
        raise MalformedError("not an object")
    source, seq = piece.get("source"), piece.get("seq")
    if not isinstance(source, str) or not source or len(source) > 32 or not is_whole(seq) or not 1 <= seq <= MAX_SEQ:
        raise MalformedError("source or seq")
    return source, seq


def all_settled(settled: set[int], told: int) -> bool:
    """Every number from 1 to ``told`` is in ``settled``, counted, never spelled out: a phone's word may be huge."""
    return sum(1 for seq in settled if 1 <= seq <= told) == told


def positions(piece: dict) -> list[Position]:
    """The piece's positions, each value summed from its differences; MalformedError for anything the contract does not
    allow -- a column missing or of another length, a value not a whole number, a place off the globe."""
    count = piece.get("count")
    if not is_whole(count) or not 1 <= count <= MAX_POSITIONS:
        raise MalformedError("count")
    columns = []
    for name in COLUMNS:
        column = piece.get(name)
        if not isinstance(column, list) or len(column) != count or not all(is_whole(v) for v in column):
            raise MalformedError(name)
        summed, total = [], 0
        for value in column:
            total += value
            summed.append(total)
        columns.append(summed)
    found = [Position(*values) for values in zip(*columns, strict=True)]
    if any(not is_place(p.lat, p.lon) or not is_moment(p.t) for p in found):
        raise MalformedError("place or time")
    return found


def ranges(numbers) -> list[list[int]]:
    """Numbers as the answer names them: [[1, 7], [9, 12]]."""
    out: list[list[int]] = []
    for n in sorted(set(numbers)):
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


def encode(source: str, seq: int, points: list[Position]) -> dict:
    """Positions as a piece on the wire: the inverse of ``positions``, for a file's positions kept as pieces."""

    def column(values: list[int]) -> list[int]:
        return [values[0]] + [b - a for a, b in itertools.pairwise(values)]

    piece: dict = {"seq": seq, "source": source, "count": len(points)}
    # a Position's fields are the columns, in their order
    for name, values in zip(COLUMNS, zip(*(astuple(p) for p in points), strict=True), strict=True):
        piece[name] = column(list(values))
    return piece
