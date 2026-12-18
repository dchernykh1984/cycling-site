"""Give the rides their peak powers from their tracks: each peak a ride keeps no value for -- the durations added on
2026-12-18 above all --, the best average power over that many of its seconds. A track has a point a second while
its rider rides and none while they pause, so its points' power is the ride's second by second, as its page counted
its peaks (js/records.js) -- a race's as far as its finish line: its track runs on through its cool-down, which its
page leaves out of its peaks, and a point is a little more than a second, so a race's own time reached into the
cool-down's first seconds -- its sprint through the line (review). The line is where the track's distance reaches the
race's, kept to ten metres (js/records.js); a track that never reaches it -- a ride together or a race left midway,
saved where it stood, its last point up to a second short of it -- has no cool-down in it, and is read whole (review).
A peak a ride has keeps it; a ride in demo mode keeps no track to read.

    manage.py peaks_from_tracks [--dry-run]
"""

import math

from django.core.management.base import BaseCommand
from django.db.models import Q

from trainer import records, tracks
from trainer.models import VirtualRide

# a track's point: ... metres ridden, ..., whole watts (js/ride.js trackPoint)
DISTANCE_M, POWER_W = 4, 6
# a race's distance is kept to ten metres (js/records.js): its line lies within half of that of it. Cut ten metres short
# of it the track never reaches into the cool-down -- at half, the first point past the line came in -- though a last
# second or so before the line may stay out (review)
LINE_SLACK_M = 10.0


def raced(points: list, ride: VirtualRide) -> list:
    """The points a ride's peaks are read from: a race's up to its finish line, any other ride's every one."""
    if ride.kind != VirtualRide.Kind.RACE:
        return points
    for i, point in enumerate(points):
        if point[DISTANCE_M] >= ride.distance_m - LINE_SLACK_M:
            return points[: i + 1]
    return points


def best_average(watts: list[int], seconds: int) -> int | None:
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
            watts = [point[POWER_W] for point in raced(read[0], ride)]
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
