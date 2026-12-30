"""The gear a rider's ANT+ shifter tells, kept with the ride's track a second at a time and sent as the FIT file's gear
changes (the maintainer, 2026-12-11: recorded for analysis, its teeth from the bike set on the trainer page)."""

import gzip
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase, override_settings

from tests.test_ride_tracks import _points
from tests.test_virtual_ride_api import MemberClientMixin, _ride, _user
from tests.test_virtual_ride_hrv import _messages
from tests.test_virtual_ride_intervals import _calls, _connected
from tests.test_virtual_ride_strava import STRAVA_ON, _answer, _connect, _track
from trainer import fit, tracks
from trainer.models import VirtualRide

# the big ring's 50 teeth and the 6th sprocket's 18, as on the maintainer's bike
BIG_6 = [2, 50, 6, 18]


def _geared(points, gears):
    """The points, each followed by its gear: [front, its teeth, rear, its teeth]."""
    return [[*point, *gear] for point, gear in zip(points, gears, strict=True)]


def _gear_events(messages):
    """The gear changes as (event, event type, the gear's four bytes from the lowest), in the file's order."""
    return [
        (values[0][0], values[1][0], [values[3][0] >> shift & 0xFF for shift in (0, 8, 16, 24)])
        for number, values in messages
        if number == fit.EVENT and values[0][0] in (42, 43)
    ]


class TrackFileTests(TestCase):
    def test_a_track_with_its_gear_reads_back_with_it(self):
        points = _geared(_points(120), [BIG_6] * 60 + [[1, 34, 7, 16]] * 60)
        self.assertEqual(tracks.unpack(tracks.pack(points, [])), (points, []))

    def test_the_gear_is_kept_apart_from_the_nine_a_release_before_reads(self):
        body = json.loads(gzip.decompress(tracks.pack(_geared(_points(3), [BIG_6] * 3), [])))
        self.assertEqual((len(body["cols"]), len(body["gear"])), (9, 4))
        self.assertNotIn("gear", json.loads(gzip.decompress(tracks.pack(_points(3), []))))

    def test_a_gear_is_kept_whole(self):
        point = [1.04, 43.2402114, 76.9290339, 832.44, 8.36, 8.004, 200.4, 85.4, 140.4, 2.0, 50.0, 6.0, 18.0]
        self.assertEqual(
            tracks.canonical([point]), [[1.0, 43.240211, 76.929034, 832.4, 8.4, 8.0, 200, 85, 140, 2, 50, 6, 18]]
        )


class FitGearChangeTests(TestCase):
    ride = SimpleNamespace(
        pk=7, finished_at=datetime(2026, 12, 11, 13, 0, tzinfo=UTC), duration_s=5.0, distance_m=40.0,
        avg_power_w=201, elevation_gain_m=2, max_speed_kmh=30, cooldown_s=0, cooldown_climb_m=0,
    )  # fmt: skip

    def test_each_shift_is_a_marker_of_its_derailleur_carrying_the_gear_after_it(self):
        gears = [BIG_6, BIG_6, [2, 50, 7, 16], [1, 34, 7, 16], [2, 50, 5, 20]]
        changes = _gear_events(_messages(fit.activity(self.ride, _geared(_track(5), gears), [])))
        # the first gear known as a rear change; a front and a rear shift in one second are two events
        self.assertEqual(
            changes,
            [
                (43, 3, [6, 18, 2, 50]),
                (43, 3, [7, 16, 2, 50]),
                (42, 3, [7, 16, 1, 34]),
                (42, 3, [5, 20, 2, 50]),
                (43, 3, [5, 20, 2, 50]),
            ],
        )

    def test_a_side_not_known_for_a_moment_keeps_its_gear(self):
        # a shifter's "unknown" rear for a second is no shift to gear 0 and back (review, 2026-12-11); a first gear
        # with the front alone known is the front's change
        gears = [[2, 50, 0, 0], BIG_6, [2, 50, 0, 0], BIG_6, [0, 0, 7, 16]]
        changes = _gear_events(_messages(fit.activity(self.ride, _geared(_track(5), gears), [])))
        self.assertEqual(changes, [(42, 3, [0, 0, 2, 50]), (43, 3, [6, 18, 2, 50]), (43, 3, [7, 16, 2, 50])])

    def test_a_change_comes_just_before_the_record_of_its_second(self):
        gears = [BIG_6, [2, 50, 7, 16], [2, 50, 7, 16]]
        messages = _messages(fit.activity(self.ride, _geared(_track(3), gears), []))
        timed = [(number, values[253][0]) for number, values in messages if number in (fit.RECORD, fit.EVENT)]
        records = [moment for number, moment in timed if number == fit.RECORD]
        changes = [i for i, (number, _) in enumerate(timed) if number == fit.EVENT and i and i + 1 < len(timed)]
        self.assertEqual([timed[i + 1] for i in changes], [(fit.RECORD, records[0]), (fit.RECORD, records[1])])
        self.assertEqual([timed[i][1] for i in changes], records[:2])

    def test_a_gear_not_known_yet_makes_no_change_and_a_track_without_gears_none(self):
        gears = [[0, 0, 0, 0], [0, 0, 0, 0], BIG_6]
        self.assertEqual(
            [gear for _, _, gear in _gear_events(_messages(fit.activity(self.ride, _geared(_track(3), gears), [])))],
            [[6, 18, 2, 50]],
        )
        self.assertEqual(_gear_events(_messages(fit.activity(self.ride, _track(3), []))), [])


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class GearsSavedAndSentTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client_m = self.member(self.user)

    def save(self, track):
        return self.post(self.client_m, "/rides", _ride(track=track))

    def test_a_track_s_gear_is_kept_with_it(self):
        self.assertEqual(self.save(_geared(_track(), [BIG_6] * 3)).status_code, 201)
        self.assertEqual([point[9:] for point in tracks.of(VirtualRide.objects.get())[0]], [BIG_6] * 3)

    def test_a_gear_out_of_its_bounds_or_on_some_points_only_is_refused(self):
        wrong = {
            "an eighth chainring": [8, 50, 6, 18],
            "a 32nd sprocket": [2, 50, 32, 18],
            "teeth past a FIT file's byte": [2, 255, 6, 18],
            "half a gear": [2, 50, 6.5, 18],
            "a gear of three values": [2, 50, 6],
        }
        for why, gear in wrong.items():
            with self.subTest(why):
                self.assertEqual(self.save(_geared(_track(), [gear] * 3)).status_code, 422)
        with self.subTest("some points only"):
            track = _track()
            track[1] = [*track[1], *BIG_6]
            self.assertEqual(self.save(track).status_code, 422)
        self.assertFalse(VirtualRide.objects.exists())

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_with_its_gears_goes_to_strava_as_a_fit_file_with_its_shifts(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        self.save(_geared(_track(), [BIG_6, BIG_6, [2, 50, 7, 16]]))
        sent = call.call_args.kwargs
        name, content, _type = sent["files"]["file"]
        self.assertEqual((sent["data"]["data_type"], name[-4:]), ("fit", ".fit"))
        self.assertEqual([event for event, _, _ in _gear_events(_messages(content))], [43, 43])

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_whose_gear_was_never_known_goes_with_no_shift_in_its_file(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991"})
        self.save(_geared(_track(), [[0, 0, 0, 0]] * 3))
        _name, content, _type = call.call_args.kwargs["files"]["file"]
        self.assertEqual(_gear_events(_messages(content)), [])

    @mock.patch("trainer.intervals.requests.request")
    def test_a_ride_with_its_gears_goes_to_intervals_icu_as_a_fit_file(self, call):
        _connected(self.user)
        call.side_effect = [_answer(201, {"id": "i9876", "activities": [{"id": "i9876"}]}), _answer(200)]
        self.save(_geared(_track(), [BIG_6] * 3))
        name, content, _type = _calls(call, "POST")[0].kwargs["files"]["file"]
        self.assertTrue(name.endswith(".fit"))
        self.assertEqual([event for event, _, _ in _gear_events(_messages(content))], [43])
