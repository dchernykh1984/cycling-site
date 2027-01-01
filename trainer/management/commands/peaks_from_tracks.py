"""Give the rides their peak powers from their tracks: each peak a ride keeps no value for -- the durations added on
2026-12-18, the hour of those saved before issue #827 --, the best average power over that many of its seconds, as its
page counts its peaks (js/records.js), a race's cool-down with it (the maintainer, 2026-12-31).
A peak a ride has keeps it; a ride in demo mode keeps no track to read.

    manage.py peaks_from_tracks [--dry-run]
"""

import math

from django.core.management.base import BaseCommand
from django.db.models import Q

from trainer import records, tracks
from trainer.cooldown import T_S
from trainer.models import VirtualRide
from trainer.tracks import PAUSE_FROM_S

# a track's point: ..., whole watts (js/ride.js trackPoint)
POWER_W = 6
SECOND_S = 0.999  # as a page's steps add up to one


def by_second(points: list) -> list[float]:
    """The ride's power second by second off its track, as its page logs it (js/ride.js logPower). The points are read
    by their times: a page before issue #827 laid them a little more than a second apart, 3580 of them to an hour. Of
    a pause, a gap longer than PAUSE_FROM_S, one second was ridden."""
    log: list[float] = []
    joules = length = at = 0.0
    for point in points:
        watts, step = point[POWER_W], point[T_S] - at
        at, step = point[T_S], step if step <= PAUSE_FROM_S else 1.0
        joules, length = joules + watts * step, length + step
        while length >= SECOND_S:
            length -= 1
            log.append(joules - watts * length)
            joules = watts * length
    return log


def best_average(watts: list[int] | list[float], seconds: int) -> int | None:
    """The best average of ``seconds`` seconds running, None for a ride shorter than them."""
    if len(watts) < seconds:
        return None
    window = top = sum(watts[:seconds])
    for i in range(seconds, len(watts)):
        window += watts[i] - watts[i - seconds]
        top = max(top, window)
    return math.floor(top / seconds + 0.5)  # as the page's Math.round: a half up, never to the even


class Command(BaseCommand):
    help = "Fill the peak powers each ride keeps no value for from its track."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Say what would be written, write nothing.")

    def handle(self, *args, dry_run=False, **options):
        missing = Q()
        for field in records.PEAK_FIELDS:
            missing |= Q(**{f"{field}__isnull": True})
        rides = (
            VirtualRide.objects.filter(missing, track__isnull=False)
            .exclude(power_source=VirtualRide.PowerSource.DEMO)
            .select_related("track")
            .order_by("pk")
        )
        given = 0
        for ride in rides.iterator():
            read = tracks.read(ride.track)
            if read is None:
                self.stdout.write(f"ride {ride.pk}: its track file cannot be read")
                continue
            watts = by_second(read[0])
            found = {}
            for seconds in records.PEAK_SECONDS:
                field = records.peak_field(seconds)
                value = best_average(watts, seconds) if getattr(ride, field) is None else None
                if value:
                    found[field] = value
            if not found:
                continue
            given += 1
            self.stdout.write(f"ride {ride.pk}: " + ", ".join(f"{field}={value}" for field, value in found.items()))
            if not dry_run:
                VirtualRide.objects.filter(pk=ride.pk).update(**found)
        self.stdout.write(f"{given} ride(s) {'would be given' if dry_run else 'given'} peaks")
