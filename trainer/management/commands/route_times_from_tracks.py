"""Give the rides saved before the route time was kept (VirtualRide.route_time_s) their time on their route, from their
tracks: a free ride, a workout or a ride together that started at its route's start and rode the whole of it has the
time its track took to cover the route once (the maintainer, 2026-12-13). A race ridden whole got its own time from the
migration; this is for the rest. Run once after the release that brings the field:

    manage.py route_times_from_tracks lengths.json [--dry-run]

``lengths.json`` is {route id: metres from its start line to where a race on it finishes}, as the trainer page lays the
routes out (js/track.js buildCourse: its length less the line's way back): the site does not build the routes itself.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand

from trainer import tracks
from trainer.models import VirtualRide

# a track's point: seconds from the ride's start, pauses kept (js/ride.js trackPoint) ... metres ridden
T_S, DISTANCE_M = 0, 4
# points are a second apart while the rider rides: a longer gap is a pause, which a ride's own time leaves out
PAUSE_FROM_S = 3.0


# a track begins where its ride did: one whose first point is further on than this was begun elsewhere -- another
# browser's ride come back to -- and has no start to count from, as on the page (js/ride.js, noRoute)
STARTS_WITHIN_M = 100.0


def time_over(points: list, metres: float) -> float | None:
    """How long the ride took to cover its first ``metres`` from its own start, pauses left out; None for a track
    that never did, or that begins further on. A ride come late to its start counts from its first point, as the
    page counts it (review, 2026-12-13)."""
    if not points or points[0][DISTANCE_M] > STARTS_WITHIN_M:
        return None
    # the wait of a ride come late: its first point's time, where that is no ordinary first second
    paused, before = (points[0][T_S] if points[0][T_S] > PAUSE_FROM_S else 0.0), None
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
                return round(before[T_S] - paused + ridden * share, 1)
            paused += gap - ridden
        elif point[DISTANCE_M] >= metres:
            return None  # its first point already past the route's end: no track of the route itself
        before = point
    return None


class Command(BaseCommand):
    help = "Set the route time of rides saved before it was kept, from their tracks."

    def add_arguments(self, parser):
        parser.add_argument("lengths", type=Path, help="JSON: {route id: metres of the route ridden once}")
        parser.add_argument("--dry-run", action="store_true", help="say what would be set, change nothing")

    def handle(self, *args, **options):
        lengths = json.loads(options["lengths"].read_text(encoding="utf-8"))
        rides = VirtualRide.objects.filter(route_time_s__isnull=True, start_m=0, route__in=lengths).order_by("pk")
        found = 0
        for ride in rides:
            read = tracks.of(ride)
            if read is None:
                continue
            took = time_over(read[0], lengths[ride.route])
            if took is None or took <= 0 or took > ride.duration_s + 1:
                continue
            found += 1
            self.stdout.write(f"ride {ride.pk} {ride.route} {ride.kind}: {took} s of {ride.duration_s:.0f}")
            if not options["dry_run"]:
                VirtualRide.objects.filter(pk=ride.pk).update(route_time_s=took)
        self.stdout.write(f"{found} rides{' would be' if options['dry_run'] else ''} given their time on their route")
