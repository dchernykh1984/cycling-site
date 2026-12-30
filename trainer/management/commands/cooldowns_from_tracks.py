"""Give the races saved before 2026-12-31 their cool-down from their tracks (trainer/cooldown.py), as a race saved now
has it -- and their tops the whole ride's, as its page sends them now: the power peaks, the top speed and the top
pulse, each where the cool-down's was the higher. Run after the deploy that brings the cool-down's columns; run again,
it finds nothing more. A ride in demo mode keeps no track to read.

    manage.py cooldowns_from_tracks [--dry-run]
"""

from django.core.management.base import BaseCommand

from trainer import cooldown, records, tracks
from trainer.models import VirtualRide

from .peaks_from_tracks import POWER_W, best_average

# a track's point: ..., metres a second, watts, turns, beats (js/ride.js trackPoint)
SPEED_MS, HR_BPM = 5, 8


def tops(points: list) -> dict[str, float | None]:
    """The fields of a ride that keep a most of it, over all its track."""
    watts = [point[POWER_W] for point in points]
    return {
        **{records.peak_field(seconds): best_average(watts, seconds) for seconds in records.PEAK_SECONDS},
        "max_speed_kmh": round(max(point[SPEED_MS] for point in points) * 3.6, 1),
        "max_hr_bpm": max(point[HR_BPM] for point in points),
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
            found: dict[str, float | None] = {**cooldown.ridden(ride.kind, ride.distance_m, read[0])}
            if not found["cooldown_m"]:
                continue
            found.update(
                {field: top for field, top in tops(read[0]).items() if top and top > (getattr(ride, field) or 0)}
            )
            given += 1
            self.stdout.write(f"ride {ride.pk}: " + ", ".join(f"{field}={value}" for field, value in found.items()))
            if not dry_run:
                VirtualRide.objects.filter(pk=ride.pk).update(**found)
        self.stdout.write(f"{given} race(s) {'would be given' if dry_run else 'given'} their cool-down")
