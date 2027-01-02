"""The rides saved before a ride's time on its route was kept get it from their tracks (trainer's
route_times_from_tracks command; the maintainer, 2026-12-13: every ride counts for a route's best time)."""

import io
import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from tests.test_virtual_ride_api import _user
from trainer import tracks
from trainer.management.commands.route_times_from_tracks import best_lap, lap_times, time_over
from trainer.models import GroupRide, VirtualRide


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
        # as the page writes it: its first point a second after its own start, 600 s after the gun, 8 m on
        late = [[point[0] + 600, *point[1:]] for point in _points(600)[1:]]
        self.assertEqual(time_over(late, 1004), 125.5)
        # its first point 2 km on: another browser's ride come back to
        further = [[*point[:4], point[4] + 2000, *point[5:]] for point in _points(600)]
        self.assertIsNone(time_over(further, 3004))

    def test_a_track_that_never_covers_the_route_has_no_time_on_it(self):
        self.assertIsNone(time_over(_points(100), 1004))
        self.assertIsNone(time_over([], 1004))


def _up_and_back(far_m: float, seconds: int, speed: float = 8.0) -> list:
    """A point a second up a road for ``far_m`` metres, back down to its foot, and up again."""
    up = [far_m - abs(i * speed % (2 * far_m) - far_m) for i in range(seconds + 1)]
    return [[float(i), 43.24 + m / 111_320, 76.92, 800.0, i * speed, speed, 200, 85, 140] for i, m in enumerate(up)]


def _laps(speeds: list[float], lap_m: float = 1010, lead_m: float = 0, lead_speed: float = 5.0) -> list:
    """A point a second: ``lead_m`` metres at ``lead_speed`` to the route's line, then a lap at each of ``speeds``."""
    legs = ([(lead_m, lead_speed)] if lead_m else []) + [(lap_m, speed) for speed in speeds] + [(30, speeds[-1])]
    points: list = []
    t = 0
    while True:
        left, at = float(t), 0.0
        for metres, speed in legs:
            took = metres / speed
            at += metres if left >= took else left * speed
            if left < took:
                break
            left -= took
        else:
            return points
        points.append([float(t), 43.24, 76.92, 800.0, at, speed, 200, 85, 140])
        t += 1


class BestLapTests(TestCase):
    """(the maintainer, 2026-12-14) a ride's time on its route is the best of its whole laps -- three laps begun past
    the line had none, and a ride's later laps counted for nothing."""

    def test_the_fastest_of_a_ride_s_whole_laps_is_its_time_not_its_first(self):
        # laps of 1010 m at 8, 10 and 5 m/s; the route once is 1004 m of each
        self.assertAlmostEqual(best_lap(_laps([8, 10, 5]), 1004, 1010), 100.4, delta=0.15)
        self.assertEqual(time_over(_laps([8, 10, 5]), 1004), 125.5)  # its first pass alone

    def test_every_whole_lap_of_a_track_is_one_of_its_laps_in_their_order(self):
        """(the maintainer, 2026-12-14) a route's attempts are its passes, not its rides."""
        times = lap_times(_laps([8, 10, 5]), 1004, 1010)
        self.assertEqual(len(times), 3)
        for took, want in zip(times, (125.5, 100.4, 200.8), strict=True):
            self.assertAlmostEqual(took, want, delta=0.15)
        self.assertEqual(lap_times(_points(100), 1004, 1010), [])

    def test_a_ride_begun_further_on_is_timed_from_the_route_s_own_line(self):
        # 300 m to the line at 5 m/s, then two laps at 8 and 10 m/s: the 60 s to the line are no lap's
        track = _laps([8, 10], lead_m=300)
        self.assertAlmostEqual(best_lap(track, 1004, 1010, 300), 100.4, delta=0.15)
        self.assertAlmostEqual(best_lap(_laps([8], lead_m=300), 1004, 1010, 300), 125.5, delta=0.15)

    def test_a_lap_with_a_break_in_it_is_no_lap(self):
        """A gap in a track is a pause the page leaves out, or a browser frozen, which the page counts: the track
        cannot tell, and a lap timed across one came out minutes too short (review, 2026-12-14)."""
        # one lap at 8 m/s with the track silent for 300 s from its 50th second
        frozen = [[p[0] + (300 if i >= 50 else 0), *p[1:]] for i, p in enumerate(_laps([8]))]
        self.assertIsNone(best_lap(frozen, 1004, 1010))
        # a lap after it ridden without a break is one
        two = [[p[0] + (300 if i >= 50 else 0), *p[1:]] for i, p in enumerate(_laps([8, 10]))]
        self.assertAlmostEqual(best_lap(two, 1004, 1010), 100.4, delta=0.15)

    def test_metres_ridden_by_one_who_turned_round_on_the_road_are_no_lap(self):
        """A rider may turn round where the route rides a road both ways (issue #816, js/turn-round.js)."""
        # a route 505 m up a road and back down: each lap ends at the road's foot, where it began
        self.assertEqual(len(lap_times(_up_and_back(505, 300), 1004, 1010)), 2)
        # turned round 200 m up, twice and more: 1004 m on, the rider is up the road again
        self.assertEqual(lap_times(_up_and_back(200, 300), 1004, 1010), [])

    def test_a_break_across_a_lap_s_line_breaks_the_lap_and_one_wholly_outside_it_does_not(self):
        laps = _laps([8, 8, 8])  # lines at 1010 and 2020 m; lap 1 is 1010 to 2014 m

        def gap_at(metres):  # the track silent for 60 s from the point that reaches these metres
            return [[p[0] + (60 if p[4] >= metres else 0), *p[1:]] for p in laps]

        # a gap across lap 1's start breaks it and lap 0's end stands clear of it: laps 0 and 2 are left
        self.assertAlmostEqual(best_lap(gap_at(1012), 1004, 1010), 125.5, delta=0.15)
        only_second = [p for p in gap_at(1012) if p[4] < 2018]
        self.assertAlmostEqual(best_lap(only_second, 1004, 1010), 125.5, delta=0.15)  # lap 0 alone
        # across lap 0's end (1004 m): lap 0 is broken, lap 1 begins after it and is whole
        self.assertAlmostEqual(best_lap(gap_at(1000)[:260], 1004, 1010), 125.5, delta=0.15)
        self.assertIsNone(best_lap(gap_at(1000)[:200], 1004, 1010))
        # metres moved on in one go with no seconds between: a ride come back to
        jumped = [[p[0], *p[1:4], p[4] + (400 if i >= 50 else 0), *p[5:]] for i, p in enumerate(_laps([8]))]
        self.assertIsNone(best_lap(jumped, 1004, 1010))

    def test_a_race_saved_at_its_line_has_its_last_lap_timed_to_the_line_its_track_ends_before(self):
        """(the maintainer's race of four laps, 2026-12-05) its track ended 8 m before the line, and its fourth lap,
        the fastest, counted for nothing."""
        short = [p for p in _laps([8, 10]) if p[4] < 2014]  # two laps of 1010 m, the track ending before 2014 m
        self.assertAlmostEqual(best_lap(short, 1004, 1010), 125.5, delta=0.15)  # no race's end known: the first
        self.assertAlmostEqual(best_lap(short, 1004, 1010, ends_m=2010), 100.4, delta=0.15)
        # a race that ended elsewhere, a track that ends more than two of its seconds before the line (30 m at
        # 10 m/s), or on a pause: not timed
        self.assertAlmostEqual(best_lap(short, 1004, 1010, ends_m=2100), 125.5, delta=0.15)
        self.assertAlmostEqual(best_lap(short[:-1], 1004, 1010, ends_m=2010), 100.4, delta=0.15)
        self.assertAlmostEqual(best_lap(short[:-3], 1004, 1010, ends_m=2010), 125.5, delta=0.15)
        paused = [*short[:-1], [short[-1][0] + 60, *short[-1][1:]]]
        self.assertAlmostEqual(best_lap(paused, 1004, 1010, ends_m=2010), 125.5, delta=0.15)

    def test_a_track_begun_some_way_on_has_no_first_lap_from_its_start_and_its_later_laps_count(self):
        """A race come back to in another browser 90 m on: its track begins there, and a first lap timed from that
        point was the rest of the route alone, 12 s short (review, 2026-12-14)."""
        whole = _laps([8, 10])
        back = [point for point in whole if point[4] >= 90]
        self.assertIsNone(best_lap([p for p in back if p[4] < 1015], 1004, 1010))  # the first lap alone: none
        self.assertAlmostEqual(best_lap(back, 1004, 1010), 100.4, delta=0.15)  # the second, between two lines

    def test_a_track_with_no_whole_lap_has_no_time(self):
        self.assertIsNone(best_lap(_points(100), 1004, 1010))
        self.assertIsNone(best_lap(_laps([8], lead_m=300)[:150], 1004, 1010, 300))
        self.assertIsNone(best_lap([], 1004, 1010))


class CommandTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        settings = override_settings(RIDE_TRACKS_DIR=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        self.user = _user("anna")
        self.lengths = Path(folder.name) / "lengths.json"
        # the route once is 1004 m, its lap from line to line 1010 m
        self.lengths.write_text(json.dumps({"center": [1004, 1010]}), encoding="utf-8")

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

    def test_a_ride_that_covered_the_route_gets_its_time_and_the_others_none(self):
        free, workout = self.ride(), self.ride(kind="plan")
        # one begun 500 m on reaches the route's line 510 m into it, and rides whole laps from there; one of 150 s
        # begun there never rides a whole one
        short, further, brief = self.ride(seconds=100), self.ride(start_m=500), self.ride(seconds=150, start_m=500)
        elsewhere, trackless = self.ride(route="medeu"), self.ride(track=False)
        race = self.ride(kind="race", route_time_s=600.0)  # its own, of all its laps: one of them is its route's
        self.assertIn("4 rides given", self.run_it())
        times = {r.pk: r.route_time_s for r in VirtualRide.objects.all()}
        self.assertEqual([times[r.pk] for r in (free, workout, further)], [125.5, 125.5, 125.5])
        self.assertEqual([times[r.pk] for r in (short, brief, elsewhere, trackless)], [None] * 4)
        self.assertEqual(times[race.pk], 125.5)
        self.assertIn("0 rides given", self.run_it())  # run again, nothing left to set

    def test_a_ride_keeps_its_time_unless_a_lap_of_its_track_was_faster(self):
        """A race's own time stands against the same lap read from its track; a ride of three laps timed by its first
        gets the fastest of them."""
        race = self.ride(kind="race", route_time_s=125.9)  # its own count of the lap its track gives as 125.5
        three = self.ride(route_time_s=125.5, seconds=400, track=False)
        tracks.keep(three, _laps([8, 10, 5]), [])
        said = self.run_it()
        self.assertIn(f"ride {three.pk} center free: 100.", said)
        self.assertIn("(had 125.5 s), 3 laps (had 0)", said)
        # the race keeps its own time, and is told its four laps
        self.assertIn(f"ride {race.pk} center race: 125.9 s of 600 (had 125.9 s), 4 laps (had 0)", said)
        self.assertIn("2 rides given", said)
        times = {r.pk: r.route_time_s for r in VirtualRide.objects.all()}
        self.assertEqual(times[race.pk], 125.9)
        self.assertAlmostEqual(times[three.pk], 100.4, delta=0.15)
        self.assertEqual(VirtualRide.objects.get(pk=three.pk).route_laps, 3)

    def test_a_ride_whose_time_stands_gets_its_laps_all_the_same_and_one_of_one_lap_is_left_alone(self):
        """(the maintainer, 2026-12-14) two laps in one ride read as one attempt."""
        two = self.ride(route_time_s=100.4, seconds=260, track=False)
        tracks.keep(two, _laps([10, 8]), [])  # its first lap its best, kept by its page; a second lap after it
        # a lap and no more: a ride that names no laps counts for one already
        one = self.ride(route_time_s=125.5, seconds=150)
        # a ride whose page counted its laps keeps that count, less than its track's -- one lap of its two had demo
        # mode in it, which a track does not say -- or more: a lap across a pause is one to the page, none to a track
        counted = self.ride(route_time_s=100.4, route_laps=1, seconds=260, track=False)
        tracks.keep(counted, _laps([10, 8]), [])
        more = self.ride(route_time_s=100.4, route_laps=5, seconds=260, track=False)
        tracks.keep(more, _laps([10, 8]), [])
        # one that had no time and rode one lap gets its time, its laps left as not told: counted for one as it is
        first = self.ride(seconds=150)
        said = self.run_it()
        self.assertIn(f"ride {two.pk} center free: 100.4 s of 260 (had 100.4 s), 2 laps (had 0)", said)
        self.assertIn("2 rides given", said)
        self.assertIn(
            f"ride {first.pk} center free: 125.5 s of 150 (had none), one lap, its laps left as not told", said
        )
        laps = {r.pk: (r.route_time_s, r.route_laps) for r in VirtualRide.objects.all()}
        self.assertEqual((laps[two.pk], laps[one.pk], laps[counted.pk]), ((100.4, 2), (125.5, 0), (100.4, 1)))
        self.assertEqual((laps[more.pk], laps[first.pk]), ((100.4, 5), (125.5, 0)))

    def test_a_ride_with_a_time_keeps_it_against_a_lap_with_a_break_and_one_begun_further_on_is_bettered(self):
        frozen = self.ride(route_time_s=425.5, seconds=430, track=False)
        tracks.keep(frozen, [[p[0] + (300 if i >= 50 else 0), *p[1:]] for i, p in enumerate(_laps([8]))], [])
        further = self.ride(route_time_s=125.5, seconds=400, start_m=710, track=False)
        tracks.keep(further, _laps([8, 10], lead_m=300), [])  # the line 300 m into it, then laps at 8 and 10 m/s
        self.assertIn("1 rides given", self.run_it())
        times = {r.pk: r.route_time_s for r in VirtualRide.objects.all()}
        self.assertEqual(times[frozen.pk], 425.5)
        self.assertAlmostEqual(times[further.pk], 100.4, delta=0.15)

    def test_a_race_s_cool_down_lap_counts_and_a_race_saved_at_its_line_has_its_last_lap(self):
        """(the maintainer, 2026-12-14) every lap really ridden counts: its track goes on past the line through its
        cool-down; and one saved at the line, its track a point short of it, has its last lap all the same."""
        cooled = self.ride(kind="race", route_time_s=126.2, seconds=126, distance_m=1010, track=False)
        tracks.keep(cooled, _laps([8, 10]), [])
        # a race that rode no whole lap of the route -- a finish of its own at 500 m -- and a lap in its cool-down,
        # longer than the race itself
        own = self.ride(kind="race", seconds=63, distance_m=500, finish_m=500, track=False)
        tracks.keep(own, _laps([8]), [])
        at_line = self.ride(kind="race", route_time_s=126.2, seconds=227, distance_m=2010, track=False)
        tracks.keep(at_line, [p for p in _laps([8, 10]) if p[4] < 2014], [])
        left = self.ride(kind="race", route_time_s=126.2, seconds=227, distance_m=2010, finish_m=1000, track=False)
        tracks.keep(left, [p for p in _laps([8, 10]) if p[4] < 2014], [])  # left there: no line passed at its end
        # a ride together, kept as a race, ended 4 m before the line: no lap of it ended there (review, 2026-12-14)
        group = GroupRide.objects.create(route="center", host=self.user, start_at=timezone.now(), kind="ride")
        together = self.ride(kind="race", group=group, route_time_s=126.2, seconds=227, distance_m=2010, track=False)
        tracks.keep(together, [p for p in _laps([8, 10]) if p[4] < 2014], [])
        self.assertIn("3 rides given", self.run_it())
        times = {r.pk: r.route_time_s for r in VirtualRide.objects.all()}
        self.assertAlmostEqual(times[cooled.pk], 100.4, delta=0.15)
        self.assertAlmostEqual(times[own.pk], 125.5, delta=0.15)
        self.assertAlmostEqual(times[at_line.pk], 100.4, delta=0.15)
        self.assertEqual((times[left.pk], times[together.pk]), (126.2, 126.2))

    def test_lengths_in_another_shape_stop_the_command_before_it_sets_anything(self):
        ride = self.ride()
        for wrong in ({"center": 1004}, {"center": [1004, 0]}, {"center": [1010, 1004]}, {"center": [1.004, 1.01]}):
            self.lengths.write_text(json.dumps(wrong), encoding="utf-8")
            with self.assertRaises(CommandError):
                self.run_it()
        self.assertIsNone(VirtualRide.objects.get(pk=ride.pk).route_time_s)

    def test_a_dry_run_says_what_it_would_set_and_changes_nothing(self):
        ride = self.ride()
        said = self.run_it("--dry-run")
        self.assertIn(f"ride {ride.pk} center free: 125.5 s", said)
        self.assertIn("1 rides would be given", said)
        self.assertIsNone(VirtualRide.objects.get(pk=ride.pk).route_time_s)
