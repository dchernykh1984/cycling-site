"""The peaks of rides saved before their durations were kept (the maintainer, 2026-12-18; 4 and 15 min, 2026-12-19):
worked out from their tracks by ``manage.py peaks_from_tracks``, each peak a ride keeps no value for, a point's power a
second of the ride."""

import io
import re
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings

from tests.test_virtual_ride_api import _user
from trainer import records, tracks
from trainer.management.commands.peaks_from_tracks import best_average, by_second
from trainer.models import VirtualRide


def _points(watts: list[int], step_s: float = 1.0) -> list:
    """A track a point a step, each its power: seconds, lat, lon, height, metres, m/s, watts, rpm, beats."""
    return [[(i + 1) * step_s, 43.0, 76.0, 0.0, i * 8.0 * step_s, 8.0, w, 90, 140] for i, w in enumerate(watts)]


def test_the_best_average_runs_over_every_window_and_none_for_a_shorter_ride():
    assert best_average([100, 300, 200, 100], 2) == 250
    assert best_average([100, 300], 3) is None
    assert best_average([100, 101], 2) == 101  # a half up, as the page's Math.round


def test_a_track_is_read_by_its_points_times_each_second_s_power_its_own():
    # points a second and a quarter apart, as a slow page laid them, then a pause of a minute, one second ridden of it
    track = [[t, 0, 0, 0, 0, 0, w, 0, 0] for t, w in ((1.25, 100), (2.5, 200), (3.75, 300), (5, 400), (65, 500))]
    assert by_second(track) == [100, 175, 250, 325, 400, 500]
    # an hour ridden, a pause after its second second: the tenths of its times add up a hair short of whole seconds
    hour = [1, 2, *(round(7.1 + i, 1) for i in range(3598))]
    assert len(by_second([[t, 0, 0, 0, 0, 0, 200, 0, 0] for t in hour])) == 3600


class CommandTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(RIDE_TRACKS_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = _user("anna")

    def ride(self, watts, step_s=1.0, **fields) -> VirtualRide:
        values = {"route": "center", "kind": "free", "duration_s": len(watts), "distance_m": len(watts) * 8.0}
        ride = VirtualRide.objects.create(user=self.user, **{**values, **fields})
        tracks.keep(ride, _points(watts, step_s), [])
        return ride

    def run_it(self, *more) -> str:
        said = io.StringIO()
        call_command("peaks_from_tracks", *more, stdout=said)
        return said.getvalue()

    def test_a_ride_gets_the_peaks_it_kept_none_of_and_keeps_its_own(self):
        # ten minutes at 200 W with a 30 s effort at 600 W in it, its 5 s peak as its page counted it
        ride = self.ride([200] * 300 + [600] * 30 + [200] * 270, peak_5s_w=650)
        self.run_it()
        ride.refresh_from_db()
        self.assertEqual((ride.peak_5s_w, ride.peak_10s_w, ride.peak_30s_w), (650, 600, 600))
        self.assertEqual((ride.peak_8m_w, ride.peak_10m_w), (round((200 * 450 + 600 * 30) / 480), 220))
        self.assertIsNone(ride.peak_20m_w)  # longer than the ride
        self.assertEqual(records.summary(self.user)["peaks"]["peak_30s_w"], 600)

    def test_an_hour_kept_in_fewer_points_than_its_seconds_gets_its_best_hour(self):
        # 1:00:09 at 287 W, its page's seconds a step too long each: 3580 points (issue #827); a pause is no time ridden
        hour = self.ride([287] * 3580, 3609 / 3580, duration_s=3609, peak_30m_w=290)
        points = [[round(t, 1), *rest] for t, *rest in _points([250] * 3570, 3590 / 3570)]
        paused = VirtualRide.objects.create(user=self.user, route="center", duration_s=3590, distance_m=28720)
        tracks.keep(paused, [*points[:1000], *([p[0] + 600, *p[1:]] for p in points[1000:])], [])
        self.run_it()
        hour.refresh_from_db()
        paused.refresh_from_db()
        self.assertEqual((hour.peak_60m_w, hour.peak_30m_w), (287, 290))
        self.assertEqual((paused.peak_60m_w, paused.peak_30m_w), (None, 250))

    def test_a_races_peaks_take_in_its_cool_down_as_its_page_does(self):
        # fifteen minutes raced at 250 W to the line at 7200 m, then the cool-down a race's track runs on through, a
        # 10 s sprint at 700 W in it: it counts everywhere but in the race's result (the maintainer, 2026-12-31)
        ride = self.ride([250] * 900 + [700] * 10 + [120] * 300, kind="race", duration_s=900, distance_m=7200)
        self.run_it()
        ride.refresh_from_db()
        self.assertEqual((ride.peak_10s_w, ride.peak_30s_w, ride.peak_10m_w), (700, 400, 258))
        self.assertEqual(ride.peak_20m_w, round((250 * 900 + 700 * 10 + 120 * 290) / 1200))

    def test_a_dry_run_writes_nothing_and_a_demo_ride_is_left_alone(self):
        ride = self.ride([300] * 60)
        demo = self.ride([900] * 60, power_source=VirtualRide.PowerSource.DEMO)
        said = self.run_it("--dry-run")
        self.assertIn(f"ride {ride.pk}: ", said)
        self.assertNotIn(f"ride {demo.pk}:", said)
        ride.refresh_from_db()
        self.assertIsNone(ride.peak_10s_w)
        self.run_it()
        demo.refresh_from_db()
        self.assertIsNone(demo.peak_10s_w)

    def test_a_ride_with_the_older_peaks_is_given_the_4_and_15_minute_ones_alone(self):
        # the rides peaks_from_tracks gave the twelve durations of 2026-12-18 keep them; the two added since are read
        # from the track: a 4 x 4 session's best 4 min and its best quarter of an hour
        older = {field: 100 for field in records.PEAK_FIELDS if field not in ("peak_4m_w", "peak_15m_w")}
        ride = self.ride(([180] * 120 + [350] * 240) * 4, **older)
        said = self.run_it()
        ride.refresh_from_db()
        self.assertEqual((ride.peak_4m_w, ride.peak_15m_w), (350, round((350 * 660 + 180 * 240) / 900)))  # 305
        self.assertEqual({field: getattr(ride, field) for field in older}, older)
        self.assertIn(f"ride {ride.pk}: peak_4m_w=350, peak_15m_w=", said)


def test_the_ride_page_keeps_the_peaks_the_site_keeps():
    """The page counts a ride's peaks (js/records.js PEAKS) and the site keeps them: the same durations, in order."""
    page = (
        Path(__file__).resolve().parent.parent / "trainer" / "static" / "trainer" / "virtual-ride" / "js" / "records.js"
    )
    found = re.search(r"const PEAKS = \[([\d, ]+)\]", page.read_text(encoding="utf-8"))
    assert found, "PEAKS not found in records.js"
    assert tuple(int(n) for n in found.group(1).split(",")) == records.PEAK_SECONDS
