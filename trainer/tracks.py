"""A ride's track kept packed in a file on the media disk (the maintainer, 2026-12-05: a hundred riders would add a
hundred megabytes a week to the database, and the disk grows more easily).

A file a ride, ``<root>/<thousands>/<ride>.json.gz``: the points' nine columns, each value counted in the unit its
precision asks (tenths of a second, millionths of a degree...) and kept as its difference from the one before, the
gear's four beside them when the rider's shifter told it, and the RR intervals the same way, gzipped -- 14 KB an hour
of riding where the database kept 97 (the site's 36 tracks, 2026-12-05). The root is MEDIA_ROOT's private part, which
serve_media never hands out (RIDE_TRACKS_DIR moves it). A file is written whole or not at all, a temporary one renamed
over it.
"""

import gzip
import itertools
import json
import logging
import os
import tempfile
import zlib
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from . import alarms
from .models import RideTrack, VirtualRide

logger = logging.getLogger(__name__)

FORMAT = 1
# What a point's nine values are kept to, as the trainer page writes them (js/ride.js trackPoint): tenths of a second;
# millionths of a degree; tenths of a metre, up and along; hundredths of a metre a second; whole watts, turns, beats
SCALES = (10, 10**6, 10**6, 10, 10, 100, 1, 1, 1)
# A point's gear after the nine, where the rider's ANT+ shifter told it (the maintainer, 2026-12-11): the front gear and
# its teeth, the rear gear and its teeth, whole numbers, 0 where unknown. Kept apart from the nine, which a release
# before reads alone as it always did
GEAR_VALUES = 4
# points are a second apart while the rider rides: a longer gap is a pause, which a ride's own time leaves out
PAUSE_FROM_S = 3.0
_PER_FOLDER = 1000  # rides a folder: none grows past what a listing reads at once


def root() -> Path:
    return Path(settings.RIDE_TRACKS_DIR or Path(settings.MEDIA_ROOT) / settings.PRIVATE_MEDIA_PREFIX / "ride_tracks")


def path_of(ride_id: int) -> Path:
    return root() / str(ride_id // _PER_FOLDER) / f"{ride_id}.json.gz"


def size(ride_id: int) -> int:
    """How much of the disk the ride's track file takes; nothing for a file missing from it."""
    try:
        return path_of(ride_id).stat().st_size
    except OSError:
        return 0


def _value(count: int, scale: int) -> int | float:
    return count if scale == 1 else count / scale


def _counts(points: list) -> list[list[int]]:
    """Each of the nine columns in its own unit's whole counts."""
    return [[round(point[i] * scale) for point in points] for i, scale in enumerate(SCALES)]


def _gear(points: list) -> list[list[int]]:
    """The gear's four columns, none for a track without them."""
    if not points or len(points[0]) == len(SCALES):
        return []
    return [[round(point[i]) for point in points] for i in range(len(SCALES), len(SCALES) + GEAR_VALUES)]


def canonical(points: list) -> list:
    """The points as their file keeps them: each value to its precision, a ride's own digits past it dropped."""
    gear = list(zip(*_gear(points), strict=True)) or [()] * len(points)
    return [
        [*(_value(count, scale) for count, scale in zip(row, SCALES, strict=True)), *its_gear]
        for row, its_gear in zip(zip(*_counts(points), strict=True), gear, strict=True)
    ]


def _differences(values: list[int]) -> list[int]:
    return [value - before for before, value in zip([0, *values], values, strict=False)]


def pack(points: list, rr: list) -> bytes:
    body = {"v": FORMAT, "cols": [_differences(column) for column in _counts(points)], "rr": _differences(list(rr))}
    if gear := _gear(points):
        body["gear"] = [_differences(column) for column in gear]
    return gzip.compress(json.dumps(body, separators=(",", ":")).encode(), mtime=0)


def unpack(data: bytes) -> tuple[list, list]:
    body = json.loads(gzip.decompress(data))
    if body.get("v") != FORMAT:
        raise ValueError(f"a ride track of format {body.get('v')!r}")
    columns = [list(itertools.accumulate(column)) for column in body["cols"]]
    points = [
        [_value(count, scale) for count, scale in zip(row, SCALES, strict=True)] for row in zip(*columns, strict=True)
    ]
    if "gear" in body:
        gear = zip(*(itertools.accumulate(column) for column in body["gear"]), strict=True)
        points = [[*point, *its_gear] for point, its_gear in zip(points, gear, strict=True)]
    return points, list(itertools.accumulate(body["rr"]))


def write(ride_id: int, points: list, rr: list) -> None:
    path = path_of(ride_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{ride_id}.", suffix=".part")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(pack(points, rr))
            out.flush()
            os.fsync(out.fileno())  # on the disk before its name says it is there: a crash leaves the old or the new
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


class NotWrittenError(Exception):
    """A ride's track file could not be written: the disk full or gone."""


def keep(ride: VirtualRide, points: list, rr: list) -> RideTrack:
    """A ride's track as it is saved: its file first, then the row that says it is there. A file that cannot be
    written -- the disk full or gone -- fails the save, the admins told: a ride is not kept without its track (the
    maintainer, 2026-12-06)."""
    try:
        write(ride.pk, points, rr)
    except OSError as error:
        alarms.report(logger, "track-write", "the track of ride %s cannot be written: the ride is not saved", ride.pk)
        raise NotWrittenError from error
    return RideTrack.objects.create(ride=ride)


def read(track: RideTrack) -> tuple[list, list] | None:
    """The track's points and RR intervals, from its file; None for a file missing, cut short or garbled -- the disk
    lost it -- the admins told."""
    try:
        return unpack(path_of(track.ride_id).read_bytes())
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError, AttributeError):
        alarms.report(logger, "track-read", "the track file of ride %s cannot be read", track.ride_id)
        return None


def of(ride: VirtualRide) -> tuple[list, list] | None:
    """The ride's points and RR intervals; None for a ride without a track."""
    track = RideTrack.objects.filter(ride=ride).first()
    return read(track) if track is not None else None


@receiver(post_delete, sender=RideTrack)
def drop_the_file(sender, instance: RideTrack, **kwargs) -> None:
    """A ride deleted -- by its member, with their account -- takes its file along once the deletion holds."""
    path = path_of(instance.ride_id)
    transaction.on_commit(lambda: path.unlink(missing_ok=True))
