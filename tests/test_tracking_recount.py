"""Timing by tracks' background rounds (issue #447, research R6, R14): the marked streams written, tracks counted again
where a gate, a rider's category or the event's bibs changed, and what an entry deleted leaves out."""

import datetime
import logging
import uuid
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from api.tests import ApiTestMixin
from event_photos.bindings import recompute as recompute_bibs
from event_photos.models import IssuedBib
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload, RemotePointUpload
from registrations.models import RegistrationCategory
from tests.test_tracking_crossings import LINE_LAT, LON, NORTH, SOUTH, TrackedRiderCase, _piece
from tracking import recount
from tracking.models import Crossing, EventTracking, StreamChange, Track
from trainer import alarms


class RecountTest(TrackedRiderCase, ApiTestMixin):
    def setUp(self):
        super().setUp()
        IssuedBib.objects.create(registration=self.entry, competition=self.comp, bib="7", state=IssuedBib.State.ACTIVE)
        self.author = self.comp.submitted_by
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])

    def _lines(self):
        row = FinishTimesUpload.objects.filter(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE).first()
        return row.items if row else None

    def test_a_round_writes_the_marked_points(self):
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        self.assertEqual([line.split("#")[0] for line in self._lines()], ["7"])

    @override_settings(
        CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tracks-alarm"}}
    )
    def test_a_failing_round_is_told_once_an_hour_beside_the_rides_sending_s_own_alarm(self):
        # one letter an hour for both: a failed round of timing by tracks took the rides' sending's too (audit,
        # 2026-12-24)
        cache.clear()
        try:
            raise OSError("the disk is gone")
        except OSError:
            with self.assertLogs("trainer.sending", "WARNING") as rides:
                alarms.report(logging.getLogger("trainer.sending"), "round", "a round of sending rides failed")
        with (
            mock.patch("tracking.recount.shown.events_to_build", return_value=[self.tracking]),
            mock.patch("tracking.recount.shown.build", side_effect=OSError("the disk is gone")),
            self.assertLogs("tracking.recount", "WARNING") as tracks,
        ):
            recount.run_once()
            recount.run_once()
        self.assertEqual([record.levelname for record in rides.records], ["ERROR"])
        self.assertEqual([record.levelname for record in tracks.records], ["ERROR", "WARNING"])

    def test_a_recount_racing_a_phone_that_keeps_sending_is_left_asked_for_the_next_round(self):
        self._send(_piece(1, SOUTH + NORTH))
        track = Track.objects.get()
        Track.objects.filter(pk=track.pk).update(recount_asked_at=timezone.now())
        track.refresh_from_db()
        reads = []

        def a_piece_came_meanwhile(_track):
            reads.append(1)
            if len(reads) > 10:
                raise AssertionError("counted again for ever")
            return [], {-1}  # never what is held by the time the lock is taken

        with mock.patch("tracking.recount._all_crossings", side_effect=a_piece_came_meanwhile):
            recount.recount_track(track)
        self.assertEqual(len(reads), recount.RECOUNT_TRIES)
        self.assertIsNotNone(Track.objects.get().recount_asked_at)
        self.assertTrue(Crossing.objects.filter(track=track).exists())  # nothing written from a stale read

    def test_a_gate_moved_counts_the_tracks_again(self):
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/gates/{self.gate.pk}"
        far = {"a": [(LINE_LAT + 5000) / 1e6, (LON - 500) / 1e6], "b": [(LINE_LAT + 5000) / 1e6, (LON + 500) / 1e6]}
        self.client.patch(url, far, content_type="application/json", **self._auth())
        self.assertEqual(self._recount(), "waiting")
        recount.run_once()
        self.assertFalse(Crossing.objects.exists())
        recount.run_once()
        self.assertEqual(self._lines(), [])
        self.assertEqual(self._recount(), "idle")

    def test_a_gates_timing_point_changed_alone_moves_its_lines_to_the_new_point(self):
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        self.assertEqual(len(self._lines()), 1)
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/gates/{self.gate.pk}"
        self.assertEqual(self.patch(url, {"point": 3}, user=self.author).status_code, 200)
        recount.run_once()
        recount.run_once()
        self.assertEqual(self._lines(), [])
        point = RemotePointUpload.objects.get(competition=self.comp, point_number=3)
        self.assertEqual([line.split("#")[0] for line in point.items], ["7"])

    def test_a_rider_moved_to_a_category_the_gate_does_not_serve_leaves_its_lines(self):
        men, women = (RegistrationCategory.objects.create(competition=self.comp, name=n) for n in ("Men", "Women"))
        self.gate.categories.set([men])
        self.entry.category = men
        self.entry.save()
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        self.assertEqual(len(self._lines()), 1)
        self.entry.category = women
        self.entry.save()
        self.assertIsNotNone(Track.objects.get().recount_asked_at)
        recount.run_once()
        recount.run_once()
        self.assertEqual(self._lines(), [])

    def test_an_entry_deleted_leaves_its_track_and_takes_its_lines(self):
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        with self.captureOnCommitCallbacks(execute=True):  # the mark is made once the deletion commits
            self.entry.delete()
        recount.run_once()
        self.assertEqual(self._lines(), [])
        self.assertTrue(Track.objects.filter(registration__isnull=True).exists())

    def test_the_events_bibs_changed_mark_its_points(self):
        self._send(_piece(1, SOUTH + NORTH))
        StreamChange.objects.all().delete()
        with self.captureOnCommitCallbacks(execute=True):
            recompute_bibs(self.comp)
        self.assertEqual(list(StreamChange.objects.values_list("point", flat=True)), [0])

    def test_the_events_days_or_place_changed_count_its_tracks_again(self):
        """Its window moved: positions now in or out of it (R14), as a new margin does."""
        self.comp.title_en = "Brevet, renamed"
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.save()
        self.assertIsNone(EventTracking.objects.get(pk=self.tracking.pk).recount_asked_at)
        self.comp.date_start = self.comp.date_start - datetime.timedelta(days=1)
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.save()
        self.assertIsNotNone(EventTracking.objects.get(pk=self.tracking.pk).recount_asked_at)

    def test_its_editor_asks_a_recount(self):
        resp = self.client.post(
            f"/api/v1/competitions/{self.comp.pk}/tracking/recount", content_type="application/json", **self._auth()
        )
        self.assertEqual((resp.status_code, resp.json()["recount"]), (202, "waiting"))
        self._send(_piece(1, SOUTH + NORTH))
        recount.run_once()
        self.assertEqual(self._recount(), "idle")
        self.assertIsNone(EventTracking.objects.get().recount_asked_at)

    def _auth(self):
        return self.auth(self.author)

    def _recount(self):
        resp = self.client.get(f"/api/v1/competitions/{self.comp.pk}/tracking/", **self._auth())
        return resp.json()["recount"]
