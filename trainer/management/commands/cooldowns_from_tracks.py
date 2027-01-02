"""Give the races saved before 2026-12-31 their cool-down from their tracks (trainer/cooldown.py), as a race saved now
has it -- and their tops the whole ride's, as its page sends them now: the power peaks, the top speed and the top
pulse, each where the cool-down's was the higher; one the ride keeps no value for is read off its whole track. Run after
the deploy that brings the cool-down's columns; run again, it finds nothing more. A ride in demo mode keeps no track to
read.

shortcut: a race an older page or app sends after the deploy gets its cool-down as it is saved, its tops the race's
alone, and is passed over here; read them at the save if such pages turn out to live on.

    manage.py cooldowns_from_tracks [--dry-run]
"""

from itertools import pairwise

from django.core.management.base import BaseCommand

from trainer import cooldown, records, tracks
from trainer.models import VirtualRide

from .peaks_from_tracks import POWER_W, best_average, by_second

# a track's point: ..., metres a second, watts, turns, beats (js/ride.js trackPoint)
SPEED_MS, HR_BPM = 5, 8


def tops(points: list, line: int) -> dict[str, float | None]:
    """The fields of a ride that keep a most of it, as the track's points from ``line`` on have them -- its cool-down's,
    or from 0 the whole ride's: its top speed and pulse, and the best average power of the seconds running that end in
    them, those before the line among them. None of them runs over a stop: a browser that froze in the race counted
    noughts there (js/loop.js standStill), a pause nothing, and a track does not tell the one from the other."""
    watts = [point[POWER_W] for point in points]
    stops = [
        i for i, (a, b) in enumerate(pairwise(points), 1) if b[cooldown.T_S] - a[cooldown.T_S] > tracks.PAUSE_FROM_S
    ]
    ridden = [(start, end) for start, end in pairwise([0, *stops, len(points)]) if end > line]

    def peak(seconds: int) -> int:
        return max(best_average(watts[max(a, line - seconds + 1) : b], seconds) or 0 for a, b in ridden)

    return {
        **{records.peak_field(seconds): peak(seconds) for seconds in records.PEAK_SECONDS},
        "max_speed_kmh": round(max(point[SPEED_MS] for point in points[line:]) * 3.6, 1),
        "max_hr_bpm": max(point[HR_BPM] for point in points[line:]),
    }


class Command(BaseCommand):
    help = "Read the cool-down of each race saved before it was kept off its track, and its tops with it."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Say what would be written, write nothing.")

    def handle(self, *args, dry_run=False, **options):
        races = (
            VirtualRide.objects.filter(kind=VirtualRide.Kind.RACE, cooldown_m=0, track__isnull=False)
            .exclude(power_source=VirtualRide.PowerSource.DEMO)
            .select_related("track")
            .order_by("pk")
        )
        given = 0
        for ride in races.iterator():
            read = tracks.read(ride.track)
            if read is None:
                self.stdout.write(f"ride {ride.pk}: its track file cannot be read")
                continue
            points = read[0]
            found: dict[str, float | None] = {**cooldown.ridden(ride.kind, ride.distance_m, points)}
            if not found["cooldown_m"]:
                continue
            line = len(points) - len(cooldown.after_line(ride.distance_m, points))
            # a peak the race keeps none of as peaks_from_tracks reads it: whichever runs first fills it in for good
            watts = by_second(points)
            peaks = {records.peak_field(seconds): best_average(watts, seconds) for seconds in records.PEAK_SECONDS}
            whole, after = tops(points, 0) | peaks, tops(points, line)
            for field in whole:
                kept = getattr(ride, field)
                top = whole[field] if kept is None else after[field]
                if top and top > (kept or 0):
                    found[field] = top
            given += 1
            self.stdout.write(f"ride {ride.pk}: " + ", ".join(f"{field}={value}" for field, value in found.items()))
            if not dry_run:
                VirtualRide.objects.filter(pk=ride.pk).update(**found)
        self.stdout.write(f"{given} race(s) {'would be given' if dry_run else 'given'} their cool-down")
