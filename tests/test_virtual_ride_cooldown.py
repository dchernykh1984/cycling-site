"""A race's cool-down (issue #810; the maintainer, 2026-12-31): what its rider rides on after its line counts wherever a
ride does -- the week, the totals, the statistics, the file Strava and intervals.icu get -- but in the race's result."""

import io
import re
import tempfile
from itertools import pairwise
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.formats import localize
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from stats import report
from tests import trainer_page
from tests.language_urls import in_language
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from tests.test_virtual_ride_hrv import _messages
from trainer import cooldown, fit, records, tracks
from trainer.models import VirtualRide
from training import progress

RACE_S, RACE_M, SPEED_MS = 900, 7200.0, 8.0


def _track(cool_s: int = 0, pause_s: int = 0) -> list:
    """A race of 15 minutes to its line at 7200 m, level at 200 W; then ``cool_s`` seconds more at the same speed and
    100 W, a pause in their middle, each second 0.2 m up and the last ten down."""
    points = [[i, 43.24, 76.92, 800.0, i * SPEED_MS, SPEED_MS, 200, 90, 150] for i in range(1, RACE_S + 1)]
    for i in range(1, cool_s + 1):
        at = RACE_S + i + (pause_s if i > cool_s // 2 else 0)
        height = 800 + 0.2 * (i if i <= cool_s - 10 else 2 * (cool_s - 10) - i)
        points.append([at, 43.24, 76.92, round(height, 1), RACE_M + i * SPEED_MS, SPEED_MS, 100, 80, 120])
    return points


def _race(cool_s: int = 0, pause_s: int = 0, **overrides) -> dict:
    told = {"duration_s": RACE_S, "distance_m": RACE_M, "elevation_gain_m": 30, "avg_power_w": 200}
    return _ride(**{**told, "track": _track(cool_s, pause_s), **overrides})


class CoolDownTests(MemberClientMixin, TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(RIDE_TRACKS_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = _user("anna")
        self.anna = self.member(self.user)

    def save(self, **race) -> VirtualRide:
        answer = self.post(self.anna, "/rides", _race(**race))
        self.assertEqual(answer.status_code, 201, answer.content)
        return VirtualRide.objects.get(pk=answer.json()["ride"]["id"])

    def test_it_is_kept_beside_the_race_s_result_and_counts_in_the_week_the_totals_and_the_statistics(self):
        ride = self.save(cool_s=600, pause_s=1200)  # ten minutes ridden, twenty more standing
        self.assertEqual((ride.duration_s, ride.distance_m, ride.elevation_gain_m), (RACE_S, RACE_M, 30))
        self.assertAlmostEqual(ride.cooldown_s, 600, delta=3)
        self.assertAlmostEqual(ride.cooldown_m, 4800, delta=1)
        self.assertAlmostEqual(ride.cooldown_climb_m, 118, delta=1)  # up 0.2 m a second but the last ten
        listed = self.anna.get(f"{API}/rides").json()[0]
        self.assertEqual((listed["duration_s"], listed["distance_m"]), (RACE_S, RACE_M))
        for field in ("cooldown_s", "cooldown_m", "cooldown_climb_m"):
            self.assertEqual(listed[field], getattr(ride, field), field)
        totals = self.anna.get(f"{API}/records").json()
        self.assertEqual((totals["rides"], totals["distance_km"], totals["elevation_m"]), (1, 12.0, 148))
        self.assertAlmostEqual(totals["time_s"], 1500, delta=3)
        (week,) = progress.volume(self.user)["weeks"]
        self.assertEqual((week["rides"], week["hours"], week["km"], week["climb_m"]), (1, 0.42, 12.0, 148))
        (rider,) = report.build("week")["site"]["riders"]
        self.assertAlmostEqual(rider["seconds"], 1500, delta=3)

    def test_a_race_saved_at_its_line_a_ride_that_is_no_race_and_one_with_no_track_have_none(self):
        for told in ({}, {"cool_s": 1}, {"cool_s": 600, "kind": "free"}, {"track": None}):
            with self.subTest(told):
                ride = self.save(**told)
                self.assertEqual((ride.cooldown_s, ride.cooldown_m, ride.cooldown_climb_m), (0, 0, 0))

    def test_its_kilometres_are_said_in_the_ride_s_row_in_every_language(self):
        self.save(cool_s=600)
        for language in ("ru", "kk", "en"):
            page = self.anna.get(in_language(reverse("account_profile"), language)).content.decode()
            with translation_override(language):
                said = gettext("cool-down %(km)s km") % {"km": localize(4.8)}
            self.assertIn(said, page, language)
        VirtualRide.objects.all().delete()
        self.save()
        self.assertNotIn("cool-down", self.anna.get(in_language(reverse("account_profile"), "en")).content.decode())

    def test_the_file_s_climb_and_average_power_are_the_whole_ride_s_as_its_time_and_distance(self):
        ride = self.save(cool_s=600)
        points = tracks.of(ride)[0]
        session = dict(_messages(fit.activity(ride, points, [])))[fit.SESSION]
        self.assertEqual((session[7], session[9]), ([1500 * 1000], [12000 * 100]))
        self.assertEqual((session[20], session[22]), ([160], [148]))  # 900 s at 200 W, 600 s at 100 W
        # a ride with none keeps its own
        ride = self.save()
        session = dict(_messages(fit.activity(ride, tracks.of(ride)[0], [])))[fit.SESSION]
        self.assertEqual((session[20], session[22]), ([200], [30]))

    def test_the_races_saved_before_are_given_theirs_and_the_tops_of_the_whole_ride(self):
        older = self.save(cool_s=600)
        kept = {field: getattr(older, field) for field in ("cooldown_s", "cooldown_m", "cooldown_climb_m")}
        track = _track(600)
        for point in track[1000:1010]:
            point[5:9] = [15.0, 700, 100, 180]  # a sprint in it
        tracks.write(older.pk, track, [])
        VirtualRide.objects.filter(pk=older.pk).update(**dict.fromkeys(kept, 0), peak_5s_w=600, peak_1m_w=300)
        plain = self.save()
        said = io.StringIO()
        call_command("cooldowns_from_tracks", "--dry-run", stdout=said)
        older.refresh_from_db()
        self.assertEqual(older.cooldown_m, 0)
        call_command("cooldowns_from_tracks", stdout=said)
        older.refresh_from_db()
        plain.refresh_from_db()
        self.assertEqual({field: getattr(older, field) for field in kept}, kept)
        self.assertEqual((older.duration_s, older.distance_m), (RACE_S, RACE_M))  # the race's result as it was
        self.assertEqual(
            (older.peak_5s_w, older.peak_1m_w, older.max_speed_kmh, older.max_hr_bpm), (700, 300, 54.0, 180)
        )
        self.assertEqual(plain.cooldown_m, 0)
        self.assertIn(f"ride {older.pk}: cooldown_s=", said.getvalue())
        self.assertNotIn(f"ride {plain.pk}:", said.getvalue())
        again = io.StringIO()
        call_command("cooldowns_from_tracks", stdout=again)
        self.assertEqual(again.getvalue(), "0 race(s) given their cool-down\n")

    def test_a_top_a_race_saved_before_keeps_no_value_for_is_the_whole_ride_s_not_its_cool_down_s(self):
        """Read off the cool-down alone, 100 W and 120 bpm after a race at 200 W and 150, it stood for good (review)."""
        older = self.save(cool_s=600)
        none = dict.fromkeys((*records.PEAK_FIELDS, "max_hr_bpm"))
        VirtualRide.objects.filter(pk=older.pk).update(cooldown_s=0, cooldown_m=0, **none)
        call_command("cooldowns_from_tracks", stdout=io.StringIO())
        older.refresh_from_db()
        self.assertEqual((older.peak_5s_w, older.peak_15m_w, older.max_hr_bpm), (200, 200, 150))
        self.assertEqual(older.peak_20m_w, 175)  # longer than the race: 15 minutes of it and 5 of its cool-down
        self.assertIsNone(older.peak_60m_w)

    def test_a_peak_a_race_saved_before_keeps_none_of_is_the_same_whichever_command_reads_it_first(self):
        """Each read it in its own way, over a stop or not, and the first run filled it in for good (#827 review)."""
        stopped = _track(600)
        for point in stopped[600:]:
            point[0] += 60
        none, found = dict.fromkeys(records.PEAK_FIELDS), []
        for commands in pairwise(("cooldowns_from_tracks", "peaks_from_tracks", "cooldowns_from_tracks")):
            older = self.save(track=stopped, duration_s=RACE_S + 60)
            VirtualRide.objects.filter(pk=older.pk).update(cooldown_s=0, cooldown_m=0, **none)
            for command in commands:
                call_command(command, stdout=io.StringIO())
            older.refresh_from_db()
            found.append({field: getattr(older, field) for field in none})
        self.assertEqual(found[0], found[1])
        self.assertEqual(found[0]["peak_15m_w"], 200)

    def test_a_browser_that_froze_in_a_race_saved_before_adds_nothing_to_its_peaks(self):
        """Its page counted the frozen seconds as nought, and the track has no points for them: read straight across,
        its best fifteen minutes went up from 133 W to 200."""
        frozen = _track(60)
        for point in frozen[600:]:
            point[0] += 300  # the lid closed for five minutes after ten
        older = self.save(track=frozen, duration_s=RACE_S + 300)
        page = {"peak_5m_w": 200, "peak_10m_w": 200, "peak_15m_w": 133, "peak_1m_w": 200, "peak_5s_w": 200}
        VirtualRide.objects.filter(pk=older.pk).update(cooldown_s=0, cooldown_m=0, cooldown_climb_m=0, **page)
        call_command("cooldowns_from_tracks", stdout=io.StringIO())
        older.refresh_from_db()
        self.assertEqual(older.cooldown_m, 480)
        self.assertEqual({field: getattr(older, field) for field in page}, page)


@pytest.mark.parametrize("left_m", [RACE_M + 10, RACE_M + 4000])
def test_a_race_left_midway_has_no_cool_down(left_m: float):
    """Its distance is where it was left, kept to ten metres: its track ends there."""
    assert cooldown.ridden("race", left_m, _track(1))["cooldown_m"] == 0


def test_the_cool_down_has_one_name_in_every_language():
    """(#810 review) In Kazakh the pause told a rider to save the race with one thing, and its results named another."""
    for language, words in trainer_page.texts().items():
        stem = words["role.cooldown"][:4]  # the word is inflected in the sentences
        for key in ("hud.raceOver", "race.coolDown", "pause.cool"):
            assert stem in words[key].lower(), (language, key)
        with translation_override(language):
            assert stem in gettext("cool-down %(km)s km"), language


def test_the_app_lists_a_ride_not_on_the_site_yet_with_the_fields_the_browser_keeps_of_one():
    """(#810 review) A race waiting to be sent, or refused, lost its cool-down from its line in the history."""
    kept = [
        re.findall(r"'(\w+)'", re.search(rf"const (?:.*, )?{name} = \[(.*?)\]", text, re.DOTALL)[1])
        for name, text in (
            ("REFUSED_FIELDS", (trainer_page.PAGE.parent / "virtual-ride/js/records.js").read_text(encoding="utf-8")),
            ("HISTORY_FIELDS", (Path(settings.BASE_DIR) / "desktop/main.js").read_text(encoding="utf-8")),
        )
    ]
    assert "cooldown_m" in kept[0] and kept[1] == [*kept[0], "refused"], kept
