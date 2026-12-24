"""The organizer's watch of an event's riders (issue #447, US7, event-tracking-api.md "The watch"): the silent first,
holes, phones and batteries; hiding a rider from readers; an editor taking a phone's key back."""

import datetime
import json
import uuid

from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from api.tests import ApiTestMixin, _registration, _user
from event_photos.models import IssuedBib
from tests.test_tracking_crossings import LINE_LAT, LON, PHONE, TrackedRiderCase, _piece
from tracking import exchange, keys, watch
from tracking.models import EventTracking, Piece, PieceState, SourceKind, Track, TrackerKey, TrackSource


class WatchTest(TrackedRiderCase, ApiTestMixin):
    def setUp(self):
        super().setUp()
        self.author = self.comp.submitted_by
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        self.base = f"/api/v1/competitions/{self.comp.pk}/tracking"
        self._send(_piece(1, [(-600, LINE_LAT, 0), (-590, LINE_LAT + 10, 0)]))
        self._send(_piece(3, [(-300, LINE_LAT + 20, 0), (-290, LINE_LAT + 30, 0)]))  # piece 2 missing: a hole

    def test_its_editor_watches_holes_phones_and_batteries_the_silent_first(self):
        keyed = _registration(self.comp, user=_user("keyed"), first_name="Keyed")
        keys.exchange(keys.issue_code(keyed.user, keyed), "e" * 32)
        rows = self.get(f"{self.base}/riders", user=self.author).json()
        self.assertEqual(rows[0]["registration"], self.entry.pk)  # heard of; the keyed one has never been
        rider = rows[0]
        self.assertEqual(len(rider["missing"]), 1)
        self.assertEqual(rider["battery"], 70)
        self.assertEqual({p["source"] for p in rider["phones"]}, {PHONE[:12], "fedcba987654"})
        self.assertEqual([r["registration"] for r in rows][1:], [keyed.pk])

    def test_the_battery_is_the_newest_reading_never_a_phone_without_one(self):
        now_ms = int(timezone.now().timestamp() * 1000)

        def tell(age_s, battery):
            self.client.post(
                "/api/v1/tracker/exchange",
                json.dumps(
                    {"v": 1, "now": {"t": now_ms - age_s * 1000, "lat": LINE_LAT, "lon": LON, "battery": battery}}
                ),
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
            )

        tell(10, -1)  # no reading: the last piece's stays
        self.assertEqual(self.get(f"{self.base}/riders", user=self.author).json()[0]["battery"], 70)
        tell(5, 40)
        tell(60, 90)  # older, though it came last
        self.assertEqual(self.get(f"{self.base}/riders", user=self.author).json()[0]["battery"], 40)

    def test_the_watch_calls_a_recording_whole_as_the_phone_is_told_and_a_riders_file_does_not_undo_it(self):
        source = TrackSource.objects.get()
        Piece.objects.create(  # piece 2, waiting: every position of it a year before the event's days
            track=source.track,
            source=source,
            seq=2,
            state=PieceState.WAITING,
            t_first=timezone.now() - datetime.timedelta(days=365),
            t_last=timezone.now() - datetime.timedelta(days=365),
        )
        TrackSource.objects.filter(pk=source.pk).update(finished_pieces=3)
        TrackSource.objects.create(track=source.track, source="file-1", kind=SourceKind.FILE, rank=1000)
        key = TrackerKey.objects.get(installation=PHONE)
        self.assertTrue(exchange.holding(key, key.registration.competition.tracking)["whole"])
        rows = self.get(f"{self.base}/riders", user=self.author).json()
        self.assertTrue(rows[0]["whole"])

    def test_a_rider_silent_past_the_events_limit_is_marked_in_the_watch_and_the_map_is_given_the_limit(self):
        Track.objects.update(newest_at=timezone.now() - datetime.timedelta(seconds=1000))
        self.tracking.silent_after_s = 900
        self.tracking.save(update_fields=["silent_after_s"])
        self.assertTrue(self.get(f"{self.base}/riders", user=self.author).json()[0]["silent"])
        self.tracking.silent_after_s = 1800
        self.tracking.save(update_fields=["silent_after_s"])
        self.assertFalse(self.get(f"{self.base}/riders", user=self.author).json()[0]["silent"])
        with override("en"):
            event = reverse("competition_detail", args=[self.comp.pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(event), '"silent_after_s": 1800')

    def test_a_deleted_entrys_track_is_watched_read_only(self):
        self.entry.delete()
        rows = self.get(f"{self.base}/riders", user=self.author).json()
        self.assertEqual([(r["registration"], r["track"] is not None) for r in rows], [(None, True)])

    def test_every_track_whose_entry_is_gone_is_watched_not_one_of_them(self):
        other = _registration(self.comp, user=_user("other"), first_name="Other")
        Track.objects.create(tracking=self.tracking, registration=other, user=other.user)
        self.entry.delete()
        other.delete()
        rows = self.get(f"{self.base}/riders", user=self.author).json()
        self.assertEqual([(r["registration"], r["track"] is not None) for r in rows], [(None, True), (None, True)])

    def test_its_editor_hides_a_rider_from_readers_and_shows_them_again(self):
        url = f"{self.base}/tracks/{self.entry.pk}/hide"
        self.assertEqual(self.post(url, {}, user=self.author).status_code, 204)
        self.assertIsNotNone(Track.objects.get().hidden_at)
        self.assertEqual(self.delete(url, user=self.author).status_code, 204)
        self.assertIsNone(Track.objects.get().hidden_at)
        self.assertEqual(self.post(url, {}, user=_user("stranger")).status_code, 404)

    def test_its_editor_takes_a_riders_phone_back(self):
        key = TrackerKey.objects.filter(revoked_at__isnull=True).first()
        self.assertEqual(self.delete(f"{self.base}/keys/{key.pk}", user=self.author).status_code, 204)
        key.refresh_from_db()
        self.assertIsNotNone(key.revoked_at)
        self.assertEqual(self.delete(f"{self.base}/keys/{key.pk}", user=self.author).status_code, 404)

    def test_the_settings_page_shows_the_watch_and_acts_on_it(self):
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
            hide = reverse("tracking_watch_hide", args=[self.comp.pk, self.entry.pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), "Petrov Ivan")
        self.client.post(hide, {"action": "hide"})
        self.assertIsNotNone(Track.objects.get().hidden_at)
        key = TrackerKey.objects.filter(revoked_at__isnull=True).first()
        with override("en"):
            revoke = reverse("tracking_watch_revoke", args=[self.comp.pk, key.pk])
        self.client.post(revoke)
        key.refresh_from_db()
        self.assertIsNotNone(key.revoked_at)

    def test_a_phone_is_taken_back_only_after_a_question_that_names_it_and_its_rider(self):
        """(audit, 2026-12-24) One tap in a list of riders cut a phone off in the middle of a race."""
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        asked = (
            f'data-confirm="Revoke phone {PHONE[:4]} of Petrov Ivan? It sends nothing more until it is linked again."'
        )
        self.assertContains(self.client.get(page), asked)

    def test_the_organizer_sees_how_many_riders_have_a_phone_and_who_has_none(self):
        """(audit, 2026-12-24) Riders with no phone were nowhere on the page: the start was the first to tell."""
        sent_then_revoked = _registration(self.comp, user=_user("revoked"), first_name="Old", last_name="Phone")
        track = Track.objects.create(
            tracking=self.tracking, registration=sent_then_revoked, user=sent_then_revoked.user
        )
        TrackSource.objects.create(track=track, source="phone")
        by_file = _registration(self.comp, user=_user("filed"), first_name="By", last_name="File")
        track = Track.objects.create(tracking=self.tracking, registration=by_file, user=by_file.user)
        TrackSource.objects.create(track=track, source="file-1", kind=SourceKind.FILE)
        _registration(self.comp, user=_user("refused"), first_name="Not", last_name="Counted", is_rejected=True)
        _registration(self.comp, user=None, first_name="No", last_name="Account")
        entered, rest = watch.without_phone(self.tracking)
        self.assertEqual((entered, [entry.display_name for entry in rest]), (4, ["Account No", "File By"]))
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        shown = self.client.get(page)
        self.assertContains(shown, "With a phone: 2 of 4 entries")
        self.assertContains(shown, "<li>Account No</li><li>File By</li>")
        EventTracking.objects.update(enabled=False)
        self.assertNotContains(self.client.get(page), "With a phone:")

    def test_a_rider_without_a_bib_is_called_so_and_counted(self):
        """(audit, 2026-12-24) Their passings wait for a bib, and nothing said why none came."""
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        unnumbered = self.client.get(page)
        self.assertContains(unnumbered, "1 rider without a bib: their passings wait until a bib is given.")
        self.assertContains(unnumbered, "no bib: the passings wait until a bib is given")
        type(self.entry).objects.filter(pk=self.entry.pk).update(is_rejected=True)  # no bib makes their passings count
        self.assertNotContains(self.client.get(page), "no bib")
        self.assertNotContains(self.client.get(page), "without a bib")
        type(self.entry).objects.filter(pk=self.entry.pk).update(is_rejected=False)
        IssuedBib.objects.create(competition=self.comp, registration=self.entry, bib="7")
        numbered = self.client.get(page)
        self.assertNotContains(numbered, "without a bib")
        self.assertNotContains(numbered, "no bib:")

    def test_more_riders_cost_the_watch_no_more_queries(self):
        """An event of hundreds of riders is watched at one read of all their pieces, not a read each (speed)."""

        def reads():
            with CaptureQueriesContext(connection) as seen:
                watch.riders(self.tracking)
            return len(seen)

        before = reads()
        for n in range(5):
            entry = _registration(self.comp, user=_user(f"more{n}"))
            track = Track.objects.create(tracking=self.tracking, registration=entry, user=entry.user)
            source = TrackSource.objects.create(track=track, source=f"phone{n}")
            for seq in (1, 3):
                Piece.objects.create(track=track, source=source, seq=seq, state=PieceState.HELD, mocked=1)
        self.assertEqual(reads(), before)
