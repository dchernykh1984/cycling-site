"""The peaks of rides saved before their durations were kept (the maintainer, 2026-12-18; 4 and 15 min, 2026-12-19):
worked out from their tracks by ``manage.py peaks_from_tracks``, each peak a ride keeps no value for, a point's power a
second of the ride."""

import io
import re
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import translation

from tests.test_virtual_ride_api import _user
from trainer import records, tracks
from trainer.management.commands.peaks_from_tracks import best_average
from trainer.models import VirtualRide


def _points(watts: list[int], step_s: float = 1.0) -> list:
    """A track a point a step, each its power: seconds, lat, lon, height, metres, m/s, watts, rpm, beats."""
    return [[(i + 1) * step_s, 43.0, 76.0, 0.0, i * 8.0 * step_s, 8.0, w, 90, 140] for i, w in enumerate(watts)]


def test_the_best_average_runs_over_every_window_and_none_for_a_shorter_ride():
    assert best_average([100, 300, 200, 100], 2) == 250
    assert best_average([100, 300], 3) is None
    assert best_average([100, 101], 2) == 101  # a half up, as the page's Math.round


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

    def test_a_races_peaks_leave_out_its_cool_down_as_its_page_does(self):
        # fifteen minutes raced at 250 W to the line at 7200 m, then the cool-down a race's track runs on through: a
        # 10 s sprint at 700 W; a point a little more than a second, as the page writes them -- fewer than its seconds
        ride = self.ride(
            [250] * 885 + [700] * 10 + [120] * 300, step_s=1.017, kind="race", duration_s=900, distance_m=7200
        )
        self.run_it()
        ride.refresh_from_db()
        self.assertEqual((ride.peak_10s_w, ride.peak_30s_w, ride.peak_10m_w), (250, 250, 250))
        self.assertIsNone(ride.peak_20m_w)  # no 20 minutes raced

    def test_a_race_saved_where_it_stood_short_of_its_distance_is_read_whole(self):
        # a ride together or a race left midway: its distance is where it stood, rounded to ten metres, and its last
        # point up to a second short of it -- no cool-down in its track, every second of it its own (review)
        ride = self.ride([300] * 120, kind="race", duration_s=120, distance_m=120 * 8.0 + 12)
        self.run_it()
        ride.refresh_from_db()
        self.assertEqual((ride.peak_10s_w, ride.peak_2m_w), (300, 300))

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

    def test_the_cabinet_names_every_peak_as_the_ride_page_does(self):
        with translation.override("en"):
            labels = [label for label, _watts in records.profile_context(self.user)["peak_list"]]
        self.assertEqual(
            labels,
            [
                *("5 s", "10 s", "30 s", "1 min", "2 min", "3 min", "4 min", "5 min", "8 min", "10 min", "15 min"),
                *("20 min", "30 min", "1 h"),
            ],
        )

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
