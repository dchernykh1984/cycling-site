"""A ride's track kept packed in a file on the media disk (trainer.tracks; the maintainer, 2026-12-05): written as the
ride is saved, read back as its activity is built, gone with the ride, and the tracks the database held moved there."""

import gzip
import json
import tempfile
from pathlib import Path
from unittest import mock

from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import translation
from django.utils.translation import gettext

from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer import tracks
from trainer.models import RideTrack, VirtualRide

NOT_WRITTEN = (
    "The ride was not saved: the site could not write its track file. The site's administrators have been told."
)


def _points(n=600):
    """Ten minutes as the trainer page writes them: tenths of a second, six places of a degree, tenths of a metre."""
    return [
        [
            round(i * 1.0 + (i % 3) / 10, 1),
            round(43.240211 + i * 0.000037, 6),
            round(76.929033 - i * 0.000021, 6),
            round(832.4 + (i % 50) / 10, 1),
            round(i * 8.3, 1),
            round(8.0 + (i % 7) / 100, 2),
            200 + i % 40,
            85 + i % 5,
            140 + i % 9,
        ]
        for i in range(n)
    ]


RR = [812, 799, 805, 790, 1210, 640, 802]


class PackingTests(TestCase):
    def test_a_track_reads_back_exactly_as_the_page_wrote_it(self):
        points = _points()
        self.assertEqual(tracks.unpack(tracks.pack(points, RR)), (points, RR))

    def test_the_file_takes_a_fraction_of_the_track_s_json(self):
        points = _points(3600)
        self.assertLess(len(tracks.pack(points, [])) * 4, len(json.dumps(points)))

    def test_a_value_past_its_precision_is_kept_to_it(self):
        point = [1.04, 43.2402114, 76.9290339, 832.44, 8.36, 8.004, 200.4, 85.4, 140.4]
        self.assertEqual(tracks.canonical([point]), [[1.0, 43.240211, 76.929034, 832.4, 8.4, 8.0, 200, 85, 140]])

    def test_a_file_of_another_format_is_not_read_as_a_track(self):
        with self.assertRaises(ValueError):
            tracks.unpack(gzip.compress(json.dumps({"v": 2, "cols": [], "rr": []}).encode()))


class SavedTrackTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client_m = self.member(self.user)

    def save(self, **overrides):
        saved = self.post(self.client_m, "/rides", _ride(**overrides))
        self.assertEqual(saved.status_code, 201, saved.content)
        return VirtualRide.objects.get(pk=saved.json()["ride"]["id"])

    def test_a_saved_ride_s_track_is_a_file_and_not_a_row_s_points(self):
        ride = self.save(track=_points(), rr=RR)
        row = RideTrack.objects.get(ride=ride)
        self.assertEqual((row.on_disk, row.points, row.rr), (True, None, []))
        self.assertTrue(tracks.path_of(ride.pk).is_file())
        self.assertEqual(tracks.of(ride), (_points(), RR))

    def test_a_ride_without_a_track_has_no_file(self):
        ride = self.save()
        self.assertIsNone(tracks.of(ride))
        self.assertFalse(tracks.path_of(ride.pk).exists())

    def test_the_files_are_kept_where_the_site_never_hands_out_a_file(self):
        media = tempfile.mkdtemp()
        with override_settings(RIDE_TRACKS_DIR="", MEDIA_ROOT=media):
            ride = self.save(track=_points(3))
            name = tracks.path_of(ride.pk).relative_to(media).as_posix()
            self.assertTrue(name.startswith("private/") and (Path(media) / name).is_file(), name)
            self.assertEqual(self.client_m.get(f"/media/{name}").status_code, 404)

    def test_deleting_the_ride_deletes_its_file(self):
        ride = self.save(track=_points(3))
        path = tracks.path_of(ride.pk)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client_m.delete(f"{API}/rides/{ride.pk}").status_code, 204)
        self.assertFalse(path.exists())

    def test_a_ride_whose_track_file_cannot_be_written_is_not_saved_and_its_page_is_told_why(self):
        """No database copy waits for the disk any more: a ride is not kept without its track (the maintainer,
        2026-12-06), and its page says so in its own language under "The ride was not saved"."""
        with (
            mock.patch("trainer.tracks.write", side_effect=OSError("No space left on device")),
            self.assertLogs("trainer.tracks", "ERROR"),
        ):
            answer = self.client_m.post(
                f"{API}/rides",
                data=json.dumps(_ride(track=_points(), rr=RR)),
                content_type="application/json",
                HTTP_X_PAGE_LANGUAGE="kk",
            )
        self.assertEqual(answer.status_code, 503, answer.content)
        with translation.override("kk"):
            said = gettext(NOT_WRITTEN)
        self.assertNotEqual(said, NOT_WRITTEN)  # in Kazakh, not the English it is written in
        self.assertEqual(answer.json()["detail"], said)
        self.assertEqual((VirtualRide.objects.count(), RideTrack.objects.count()), (0, 0))

    def test_a_file_that_cannot_be_written_leaves_no_part_of_it(self):
        with mock.patch("trainer.tracks.pack", side_effect=OSError("disk")), self.assertRaises(OSError):
            tracks.write(41, _points(3), [])
        self.assertEqual(list(tracks.path_of(41).parent.iterdir()), [])


class MovedTrackTests(TestCase):
    """A track the database held before the files: read from there, then moved, each checked, its copy kept."""

    def setUp(self):
        self.ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=600, distance_m=5000, power_source="measured"
        )
        self.track = RideTrack.objects.create(ride=self.ride, points=_points(), rr=RR)

    def test_a_track_not_moved_yet_is_read_from_the_database(self):
        self.assertEqual(tracks.of(self.ride), (_points(), RR))

    def test_moving_writes_its_file_checks_it_and_keeps_the_database_copy(self):
        self.assertEqual(tracks.move(), 1)
        self.track.refresh_from_db()
        self.assertTrue(self.track.on_disk)
        self.assertEqual(self.track.points, _points())  # the copy the migration after the move drops
        self.assertEqual(tracks.unpack(tracks.path_of(self.ride.pk).read_bytes()), (_points(), RR))
        self.assertEqual(tracks.move(), 0)

    def test_a_ride_deleted_while_its_track_moves_leaves_no_file(self):
        """Its file was written after the deletion had taken the old one away (review, 2026-12-06)."""
        real = tracks.write

        def write_as_the_ride_goes(ride_id, points, rr):
            real(ride_id, points, rr)
            VirtualRide.objects.filter(pk=ride_id).delete()  # its file's removal waits for the commit

        with mock.patch("trainer.tracks.write", side_effect=write_as_the_ride_goes):
            self.assertEqual(tracks.move(), 0)
        self.assertFalse(tracks.path_of(self.ride.pk).exists())

    def test_a_track_that_cannot_be_moved_stops_none_of_the_others(self):
        other = VirtualRide.objects.create(
            user=self.ride.user, route="center", duration_s=600, distance_m=5000, power_source="measured"
        )
        RideTrack.objects.create(ride=other, points=_points(3), rr=[])
        real = tracks.write

        def write(ride_id, points, rr):
            if ride_id == self.ride.pk:
                raise OSError("No space left on device")
            real(ride_id, points, rr)

        with mock.patch("trainer.tracks.write", side_effect=write), self.assertLogs("trainer.tracks", "ERROR"):
            self.assertEqual(tracks.move(), 1)
        self.assertEqual(list(RideTrack.objects.filter(on_disk=True).values_list("ride", flat=True)), [other.pk])

    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "a"}}
    )
    def test_a_disk_that_takes_no_file_mails_once_an_hour_not_once_a_track(self):
        """Every track, every round, was a letter to the admins: a full disk would spend the mail account's daily
        allowance the site's own letters need (review, 2026-12-06)."""
        cache.clear()
        for _ in range(2):
            ride = VirtualRide.objects.create(
                user=self.ride.user, route="center", duration_s=600, distance_m=5000, power_source="measured"
            )
            RideTrack.objects.create(ride=ride, points=_points(3), rr=[])
        with (
            mock.patch("trainer.tracks.write", side_effect=OSError("No space left on device")),
            self.assertLogs("trainer.tracks", "WARNING") as seen,
        ):
            tracks.move()
        self.assertEqual(sorted(record.levelname for record in seen.records), ["ERROR", "WARNING", "WARNING"])

    def test_a_file_that_reads_back_otherwise_is_not_counted_moved(self):
        other = tracks.pack(_points(5), [])
        with mock.patch("trainer.tracks.pack", return_value=other), self.assertLogs("trainer.tracks", "ERROR"):
            self.assertEqual(tracks.move(), 0)
        self.track.refresh_from_db()
        self.assertFalse(self.track.on_disk)
        self.assertEqual(tracks.of(self.ride), (_points(), RR))

    def test_a_moved_track_whose_file_is_cut_short_or_garbled_is_read_from_its_copy(self):
        """A truncated file raised past the copy, a 500 where the copy would do (review, 2026-12-06)."""
        tracks.move()
        path = tracks.path_of(self.ride.pk)
        whole = path.read_bytes()
        for broken in (whole[: len(whole) // 2], whole[:10] + bytes(len(whole) - 10)):
            path.write_bytes(broken)
            with self.subTest(size=len(broken)), self.assertLogs("trainer.tracks", "ERROR"):
                self.assertEqual(tracks.of(self.ride), (_points(), RR))

    def test_a_moved_track_whose_file_is_lost_is_read_from_its_copy_and_one_without_is_none(self):
        tracks.move()
        tracks.path_of(self.ride.pk).unlink()
        with self.assertLogs("trainer.tracks", "ERROR"):
            self.assertEqual(tracks.of(self.ride), (_points(), RR))
        RideTrack.objects.filter(pk=self.track.pk).update(points=None, rr=[])
        with self.assertLogs("trainer.tracks", "ERROR"):
            self.assertIsNone(tracks.of(self.ride))


class ReleaseBeforeTests(TestCase):
    """Render migrates in its pre-deploy while the release before still serves: the columns it does not know keep
    their defaults in the database, or its rows -- a ride saved, a track, an upload -- were refused (review,
    2026-12-06)."""

    COLUMNS = frozenset(
        {
            ("trainer_ridetrack", "on_disk"),
            ("trainer_stravaupload", "retries"),
            ("trainer_intervalsupload", "retries"),
            ("trainer_virtualride", "language"),
        }
    )

    def test_the_new_columns_keep_their_defaults_in_the_database(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT table_name, column_name, column_default FROM information_schema.columns "
                "WHERE table_name IN %s AND column_name IN %s",
                [tuple({table for table, _ in self.COLUMNS}), tuple({column for _, column in self.COLUMNS})],
            )
            defaults = {(table, column): default for table, column, default in cursor.fetchall()}
        self.assertEqual(
            {key: defaults.get(key) is not None for key in self.COLUMNS}, dict.fromkeys(self.COLUMNS, True)
        )

    def test_a_track_written_as_the_release_before_writes_it_is_taken(self):
        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=600, distance_m=5000, power_source="measured"
        )
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO trainer_ridetrack (ride_id, points, rr) VALUES (%s, %s, %s)",
                [ride.pk, json.dumps(_points(3)), "[]"],
            )
        self.assertEqual(tracks.of(ride), (_points(3), []))
