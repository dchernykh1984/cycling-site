"""The rides saved before a ride's time on its route was kept get it from their tracks (trainer's
route_times_from_tracks command; the maintainer, 2026-12-13: every ride counts for a route's best time)."""

import io
import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings

from tests.test_virtual_ride_api import _user
from trainer import tracks
from trainer.management.commands.route_times_from_tracks import time_over
from trainer.models import VirtualRide


def _points(seconds: int, speed: float = 8.0, pause_at: int | None = None, pause_s: float = 0) -> list:
    """A point a second at an even speed; from ``pause_at`` on, every point ``pause_s`` later: a pause there."""
    late = [pause_s if pause_at is not None and i >= pause_at else 0 for i in range(seconds + 1)]
    return [[float(i) + late[i], 43.24, 76.92, 800.0, i * speed, speed, 200, 85, 140] for i in range(seconds + 1)]


class TimeOverTests(TestCase):
    def test_the_time_is_taken_between_the_two_points_the_route_s_end_lies_between(self):
        self.assertEqual(time_over(_points(600), 1004), 125.5)

    def test_a_pause_on_the_way_is_left_out_as_a_ride_s_own_time_leaves_it(self):
        self.assertEqual(time_over(_points(600, pause_at=60, pause_s=90), 1004), 125.5)

    def test_a_line_passed_across_a_pause_takes_the_ridden_second_s_share_not_the_pause_s(self):
        # 1000 m at 125 s, a pause of 90 s, 1008 m: the line at 1004 m halfway through the one second ridden
        self.assertEqual(time_over(_points(600, pause_at=126, pause_s=90), 1004), 125.5)

    def test_a_ride_come_late_counts_from_its_first_point_and_one_begun_further_on_has_no_time(self):
        late = [[point[0] + 600, *point[1:]] for point in _points(600)]
        self.assertEqual(time_over(late, 1004), 125.5)
        # its first point 2 km on: another browser's ride come back to
        further = [[*point[:4], point[4] + 2000, *point[5:]] for point in _points(600)]
        self.assertIsNone(time_over(further, 3004))

    def test_a_track_that_never_covers_the_route_has_no_time_on_it(self):
        self.assertIsNone(time_over(_points(100), 1004))
        self.assertIsNone(time_over([], 1004))


class CommandTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(RIDE_TRACKS_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = _user("anna")
        self.lengths = Path(folder.name) / "lengths.json"
        self.lengths.write_text(json.dumps({"center": 1004}), encoding="utf-8")

    def ride(self, seconds=600, track=True, **fields) -> VirtualRide:
        values = {"route": "center", "kind": "free", "duration_s": seconds, "distance_m": seconds * 8.0}
        ride = VirtualRide.objects.create(user=self.user, **{**values, **fields})
        if track:
            tracks.keep(ride, _points(seconds), [])
        return ride

    def run_it(self, *more) -> str:
        said = io.StringIO()
        call_command("route_times_from_tracks", str(self.lengths), *more, stdout=said)
        return said.getvalue()

    def test_a_ride_that_covered_the_route_from_its_start_gets_its_time_and_the_others_none(self):
        free, workout = self.ride(), self.ride(kind="plan")
        short, further = self.ride(seconds=100), self.ride(start_m=500)
        elsewhere, trackless = self.ride(route="medeu"), self.ride(track=False)
        race = self.ride(kind="race", route_time_s=600.0)  # its own already, from the migration
        self.assertIn("2 rides given", self.run_it())
        times = {r.pk: r.route_time_s for r in VirtualRide.objects.all()}
        self.assertEqual([times[r.pk] for r in (free, workout)], [125.5, 125.5])
        self.assertEqual([times[r.pk] for r in (short, further, elsewhere, trackless)], [None] * 4)
        self.assertEqual(times[race.pk], 600.0)
        self.assertIn("0 rides given", self.run_it())  # run again, nothing left to set

    def test_a_dry_run_says_what_it_would_set_and_changes_nothing(self):
        ride = self.ride()
        said = self.run_it("--dry-run")
        self.assertIn(f"ride {ride.pk} center free: 125.5 s", said)
        self.assertIn("1 rides would be given", said)
        self.assertIsNone(VirtualRide.objects.get(pk=ride.pk).route_time_s)
