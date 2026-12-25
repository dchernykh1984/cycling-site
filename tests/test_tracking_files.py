"""A rider's track file uploaded by the event's editor (issue #447, US6, research R13, FR-014 - FR-016): read by the
thread, added where it fills or runs beside the track held, left for the organizer's yes where it is far from it."""

import datetime
import uuid
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext, override

from api.tests import ApiTestMixin, _user
from cycling_site.storage import NO_ROOM
from event_photos.models import IssuedBib
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload
from tests.test_tracking_crossings import LINE_LAT, LON, TrackedRiderCase, _piece
from tracking import files, recount, store
from tracking.models import Crossing, FileState, Piece, SourceKind, Track, TrackSource


def _gpx(points) -> bytes:
    """(seconds from now, millionths of latitude) positions on the road, as a GPX file with their times."""
    now = timezone.now()
    rows = "".join(
        f'<trkpt lat="{lat / 1e6}" lon="{LON / 1e6}">'
        f"<time>{(now + datetime.timedelta(seconds=s)).isoformat()}</time></trkpt>"
        for s, lat in points
    )
    return f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{rows}</trkseg></trk></gpx>'.encode()


CROSSING = [(0, LINE_LAT - 200), (1, LINE_LAT - 100), (2, LINE_LAT + 100), (3, LINE_LAT + 200)]


class FilesTest(TrackedRiderCase, ApiTestMixin):
    def setUp(self):
        super().setUp()
        self.author = self.comp.submitted_by
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        self.url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}/file"

    def _upload(self, name, data, user=None):
        return self.client.post(
            self.url,
            {"file": SimpleUploadedFile(name, data)},
            HTTP_AUTHORIZATION=f"Bearer {(user or self.author).api_token}",
        )

    def _rounds(self, count=3):
        for _ in range(count):
            recount.run_once()

    def _file(self):
        return TrackSource.objects.get(kind=SourceKind.FILE)

    def _both_files(self):
        """The track's own file of the phone's pieces, and a file uploaded for the rider."""
        self._send(_piece(1, [(-600, LINE_LAT, 0), (-590, LINE_LAT + 10, 0)]))
        self.assertEqual(self._upload("ride.gpx", _gpx(CROSSING)).status_code, 200)
        found = store.path_of(Track.objects.get()), files.path_of(self._file())
        self.assertTrue(all(path.exists() for path in found))
        return found

    def test_the_track_files_leave_the_disk_with_the_riders_account(self):
        """FR-012: tracks are removed with the rider's account -- their files too, not the rows alone."""
        found = self._both_files()
        with self.captureOnCommitCallbacks(execute=True):
            self.rider.delete()
        self.assertFalse(any(path.exists() for path in found))

    def test_the_track_files_leave_the_disk_with_their_event(self):
        found = self._both_files()
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.delete()
        self.assertFalse(any(path.exists() for path in found))

    def test_a_file_with_no_track_held_is_added_and_its_crossings_count(self):
        resp = self._upload("ride.gpx", _gpx(CROSSING))
        self.assertEqual(resp.json()["result"], "reading")
        self._rounds()
        source = self._file()
        self.assertEqual(source.file_state, FileState.ADDED)
        self.assertGreater(source.rank, 0)
        self.assertEqual(Piece.objects.filter(source=source).count(), 1)
        self.assertTrue(Crossing.objects.filter(source=source, counted=True).exists())

    def test_a_file_without_times_or_of_another_kind_is_refused_at_once(self):
        self.assertEqual(
            self._upload("route.kml", b"<kml/>").json(),
            {"file": self._file().pk, "result": "refused", "reason": "no_times"},
        )
        TrackSource.objects.filter(kind=SourceKind.FILE).delete()
        self.assertEqual(self._upload("photo.jpg", b"\xff\xd8").json()["reason"], "format")

    def test_a_route_with_no_moments_is_refused_as_keeping_no_times(self):
        """A GPX of where to ride, its points with no times: no times, not no positions."""
        route = (
            b'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
            b'<trkpt lat="43.238" lon="76.94"/><trkpt lat="43.239" lon="76.94"/><trkpt lat="43.24" lon="76.94"/>'
            b"</trkseg></trk></gpx>"
        )
        self._upload("route.gpx", route)
        self._rounds()
        self.assertEqual((self._file().file_state, self._file().file_reason), (FileState.REFUSED, "no_times"))

    def test_a_cut_file_is_refused_once_and_never_read_again(self):
        self._upload("ride.gpx", _gpx(CROSSING)[:-40])  # cut short in the middle of its last position
        self._rounds(1)
        self.assertEqual((self._file().file_state, self._file().file_reason), (FileState.REFUSED, "format"))

    def test_a_file_is_left_to_the_thread_only_once_it_is_whole_on_the_disk(self):
        seen = []

        class Watched(SimpleUploadedFile):
            def chunks(self, chunk_size=None):
                seen.append(TrackSource.objects.filter(file_state=FileState.READING).exists())
                yield from super().chunks(chunk_size)

        track, _ = Track.objects.get_or_create(tracking=self.tracking, registration=self.entry, user=self.rider)
        source = files.take(track, Watched("ride.gpx", _gpx(CROSSING)), "ride.gpx")
        self.assertEqual((seen, source.file_state), ([False], FileState.READING))

    def test_a_file_of_another_day_is_refused(self):
        """Last week's ride for today's race: added, it timed nothing and nobody was told (audit, 2026-12-24)."""
        self._upload("ride.gpx", _gpx([(s - 7 * 24 * 3600, lat) for s, lat in CROSSING]))
        self._rounds()
        self.assertEqual((self._file().file_state, self._file().file_reason), (FileState.REFUSED, "other_days"))

    def test_a_file_of_another_day_is_added_once_the_events_days_are_put_right(self):
        """(review) The day corrected, the file stayed refused as of another day, and its rider without a time."""
        self._upload("ride.gpx", _gpx([(seconds - 5 * 86400, lat) for seconds, lat in CROSSING]))
        self._rounds()
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.date_start = self.comp.date_end = timezone.localdate() - datetime.timedelta(days=5)
            self.comp.save()
        self._rounds()
        self.assertEqual((self._file().file_state, self._file().file_reason), (FileState.ADDED, ""))
        self.assertTrue(Crossing.objects.filter(counted=True).exists())

    def test_the_apps_file_of_another_ride_is_refused(self):
        header = f"# ride-track v1 event={self.comp.pk + 1} entry={self.entry.pk}\n"
        data = header + "1797236400000#43238900#76945600#5#80#70#0#\n"
        self._upload("ride.track", data.encode())
        self._rounds()
        self.assertEqual((self._file().file_state, self._file().file_reason), (FileState.REFUSED, "another_ride"))

    def test_the_apps_file_keeps_only_lines_a_phones_piece_could_hold(self):
        base = int(timezone.now().timestamp() * 1000)
        lines = [
            f"{base}#{LINE_LAT - 200}#{LON}#5#80#70#0#",
            "253402300800000#43238900#76945600#5#80#70#0#",  # the year 10000
            f"{base + 1000}#900000001#{LON}#5#80#70#0#",  # off the globe
            f"{base + 2000}#{LINE_LAT + 200}#{LON}#5#80#70#0#",
        ]
        header = f"# ride-track v1 event={self.comp.pk} entry={self.entry.pk}\n"
        self._upload("ride.track", (header + "\n".join(lines) + "\n").encode())
        self._rounds()
        self.assertEqual(self._file().file_state, FileState.ADDED)
        self.assertEqual(Piece.objects.get(source=self._file()).count, 2)

    def test_a_file_far_from_the_track_held_waits_for_the_organizers_yes_and_then_replaces(self):
        self._send(_piece(1, [(s, lat, 0) for s, lat in CROSSING]))  # the phone crosses
        far = [(s, lat + 30_000) for s, lat in CROSSING]  # 3 km north, never at the line
        self._upload("other.gpx", _gpx(far))
        self._rounds()
        source = self._file()
        self.assertEqual(source.file_state, FileState.DIFFERS)
        self.assertGreater(source.median_m, 200)
        resp = self.client.post(f"{self.url}/{source.pk}/replace", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}")
        self.assertEqual(resp.status_code, 200)
        self._rounds()
        source.refresh_from_db()
        self.assertEqual((source.file_state, source.replaces), (FileState.ADDED, True))
        self.assertLess(source.rank, 0)
        self.assertFalse(Crossing.objects.filter(counted=True).exists())  # the phone's crossing is inside its time

    def test_a_filling_files_crossing_does_not_count_where_a_phone_covered_the_moment(self):
        self._send(_piece(1, [(0, LINE_LAT - 400, 0), (3, LINE_LAT - 350, 0)]))  # the phone was south all along
        beside = [(s, lat) for s, lat in CROSSING]  # the file, within 200 m, says the line was crossed
        self._upload("ride.gpx", _gpx(beside))
        self._rounds(4)
        self.assertEqual(self._file().file_state, FileState.ADDED)
        self.assertFalse(Crossing.objects.filter(counted=True).exists())

    def test_a_file_is_dropped_and_shows_in_the_watch(self):
        self._upload("ride.gpx", _gpx(CROSSING))
        self._rounds()
        watched = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/riders", user=self.author).json()
        self.assertEqual(watched[0]["files"][0]["state"], "added")
        source = self._file()
        resp = self.client.delete(f"{self.url}/{source.pk}", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}")
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(TrackSource.objects.filter(kind=SourceKind.FILE).exists())
        self.assertIsNotNone(Track.objects.get().recount_asked_at)

    def test_a_dropped_files_crossing_leaves_the_online_judges_lines(self):
        IssuedBib.objects.create(registration=self.entry, competition=self.comp, bib="7", state=IssuedBib.State.ACTIVE)
        self._upload("ride.gpx", _gpx(CROSSING))
        self._rounds()
        self.assertEqual([line.split("#")[0] for line in self._finish()], ["7"])
        self.client.delete(f"{self.url}/{self._file().pk}", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}")
        self._rounds()
        self.assertEqual(self._finish(), [])

    def _finish(self):
        return FinishTimesUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE).items

    def test_only_its_editor_uploads(self):
        stranger = _user("stranger")
        stranger.api_token = uuid.uuid4()
        stranger.save(update_fields=["api_token"])
        self.assertEqual(self._upload("ride.gpx", _gpx(CROSSING), user=stranger).status_code, 404)

    def test_the_settings_page_says_why_it_refuses_a_file(self):
        with override("en"):
            upload = reverse("tracking_file_upload", args=[self.comp.pk])
        self.client.force_login(self.author)
        ride = {"entry": self.entry.pk, "file": SimpleUploadedFile("ride.gpx", _gpx(CROSSING))}
        with mock.patch("tracking.files.MAX_BYTES", 10):
            page = self.client.post(upload, ride, follow=True)
        with override("en"):
            self.assertContains(page, gettext("The file is over %(mb)d MB: it was not added.") % {"mb": 0})
        ride["file"].seek(0)
        with mock.patch("tracking.views.has_room", return_value=False):
            page = self.client.post(upload, ride, follow=True)
        with override("en"):
            self.assertContains(page, escape(gettext(NO_ROOM)))  # its apostrophe as the page writes it
        page = self.client.post(upload, {"entry": self.entry.pk}, follow=True)
        with override("en"):
            self.assertContains(page, gettext("Choose a rider with an account and their file."))
        # a crafted entry is no rider, never a 500: letters, a digit int() refuses, one past any id
        for crafted in ("x1", "\u00b2", "9" * 30):
            page = self.client.post(
                upload, {"entry": crafted, "file": SimpleUploadedFile("ride.gpx", b"")}, follow=True
            )
            with override("en"):
                self.assertContains(page, gettext("Choose a rider with an account and their file."))
        self.assertFalse(TrackSource.objects.filter(kind=SourceKind.FILE).exists())

    def test_the_settings_page_says_why_a_file_was_refused(self):
        """Refused in the background or at once, the page names the reason beside "refused" (spec story 7.2)."""
        self._upload("route.kml", b"<kml/>")
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        with override("en"):
            self.assertContains(self.client.get(page), gettext("its kind of file keeps no times"))

    def test_the_settings_page_takes_a_file_for_a_registered_rider_and_drops_it(self):
        with override("en"):
            upload = reverse("tracking_file_upload", args=[self.comp.pk])
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), 'id="tracking-file-entry"')
        self.client.post(upload, {"entry": self.entry.pk, "file": SimpleUploadedFile("ride.gpx", _gpx(CROSSING))})
        source = self._file()
        self.assertEqual(source.file_state, FileState.READING)
        with override("en"):
            act = reverse("tracking_file_act", args=[self.comp.pk, source.pk])
        self.client.post(act, {"action": "drop"})
        self.assertFalse(TrackSource.objects.filter(kind=SourceKind.FILE).exists())
