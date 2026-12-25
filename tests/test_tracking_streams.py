"""The online judge's timing streams (issue #447, research R6, contracts/timing-streams.md): its counted crossings
written as one more device, at the event's tracks' priority, only while the site writes the event's timing."""

import datetime
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _registration, _user
from event_photos.models import IssuedBib
from locations.models import Location
from protocols.models import ONLINE_JUDGE_DEVICE, FinishTimesUpload, RemotePointUpload
from protocols.streams import clock
from tracking import crossings, streams
from tracking.forms import TrackingSettingsForm, settings_of
from tracking.models import (
    GROUP_STARTS_POINT,
    Crossing,
    EventTracking,
    Gate,
    GateKind,
    GroupStart,
    StreamChange,
    Track,
    TrackSource,
)


class OnlineJudgeStreamsTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.author = _user("org", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author, date_start=timezone.localdate())
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.finish = Gate.objects.create(
            tracking=self.tracking, kind=GateKind.CIRCLE, lat=43, lon=76, radius_m=20, point=0
        )
        self.cp = Gate.objects.create(
            tracking=self.tracking, kind=GateKind.CIRCLE, lat=44, lon=76, radius_m=20, point=2
        )
        self.noon = timezone.now().replace(microsecond=0)

    def _rider(self, name, bib):
        entry = _registration(self.comp, user=_user(name))
        if bib:
            IssuedBib.objects.create(registration=entry, competition=self.comp, bib=bib, state=IssuedBib.State.ACTIVE)
        track = Track.objects.create(tracking=self.tracking, registration=entry, user=entry.user)
        source = TrackSource.objects.create(track=track, source=name[:12])
        return track, source

    def _crossed(self, rider, gate, seconds):
        track, source = rider
        Crossing.objects.create(
            track=track,
            source=source,
            gate=gate,
            forward=not (gate.is_start and gate.kind == GateKind.CIRCLE),  # a start's circle is left, any other entered
            at=self.noon + datetime.timedelta(seconds=seconds),
            counted=True,
        )
        crossings.mark_changed(self.tracking, gate.points())

    def _finish_items(self):
        return FinishTimesUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE)

    def test_the_counted_crossings_are_written_in_time_order_with_their_bibs(self):
        first, second = self._rider("ann", "7"), self._rider("bob", "12")
        self._crossed(second, self.finish, 30)
        self._crossed(first, self.finish, 10)
        self._crossed(first, self.cp, 20)
        self.assertEqual(streams.write_marked(self.tracking), 2)
        row = self._finish_items()
        self.assertEqual([line.split("#")[0] for line in row.items], ["7", "12"])
        self.assertTrue(all(line.endswith("#nextLap#") for line in row.items))
        self.assertEqual(row.priority, 90)
        cp = RemotePointUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE, point_number=2)
        self.assertEqual(len(cp.items), 1)
        self.assertFalse(StreamChange.objects.exists())

    def test_a_rider_with_stage_bibs_is_written_under_their_lines_own_number(self):
        rider = self._rider("ann", "99")  # a line of two stages from 99: bibs 99 and 100
        IssuedBib.objects.create(
            registration=rider[0].registration, competition=self.comp, bib="100", state=IssuedBib.State.ACTIVE
        )
        self._crossed(rider, self.finish, 10)
        streams.write_marked(self.tracking)
        self.assertEqual([line.split("#")[0] for line in self._finish_items().items], ["99"])

    def test_a_new_stage_takes_the_days_before_it_out_and_one_race_again_brings_them_back(self):
        day = datetime.timedelta(days=1)
        self.comp.date_end = self.comp.date_start + day
        self.comp.save(update_fields=["date_end"])
        long, short = (self.comp.registration_categories.create(name=name) for name in ("Long", "Short"))
        riders = self._rider("ann", "7"), self._rider("bob", "12")
        for (track, _source), category in zip(riders, (long, short), strict=True):
            type(track.registration).objects.filter(pk=track.registration_id).update(category=category)
        Gate.objects.filter(pk=self.cp.pk).update(is_start=True, starts_groups=True, burst_s=60, burst_percent=100)
        self.cp.refresh_from_db()
        noon = datetime.datetime.combine(self.comp.date_start, datetime.time(12), tzinfo=self.comp.timezone)
        first, second = ((at - self.noon).total_seconds() for at in (noon, noon + day))
        for rider in riders:
            self._crossed(rider, self.cp, first)
            self._crossed(rider, self.finish, first + 3600)
        self._crossed(riders[0], self.finish, second - 1800)  # come to the start through the finish (review)
        self._crossed(riders[0], self.cp, second)  # the second morning: the short race goes no further
        self._crossed(riders[0], self.finish, second + 3600)
        last = f"7#{clock(noon + day + datetime.timedelta(hours=1), self.comp.timezone)}#nextLap#"
        for by_stages, expected in ((False, ["7", "12", "7", "7"]), (True, ["7"])):
            EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=by_stages)
            tracking = EventTracking.objects.get(pk=self.tracking.pk)
            crossings.mark_changed(tracking, {GROUP_STARTS_POINT} if by_stages else streams.all_points(tracking))
            while streams.write_marked(tracking):
                pass
            self.assertEqual([line.split("#")[0] for line in self._finish_items().items], expected)
            self.assertEqual(self._finish_items().items[-1], last)
        # switched off after all, the race is one again: the first day's marks come back (review)
        form = TrackingSettingsForm(settings_of(tracking) | {"stages_by_day": False}, instance=tracking)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        while streams.write_marked(tracking):
            pass
        self.assertEqual([line.split("#")[0] for line in self._finish_items().items], ["7", "12", "7", "7"])

    def test_a_phone_recording_past_midnight_does_not_turn_the_streams_to_the_next_stage(self):
        """The marks of the stage raced stand until a tenth of the riders are timed on a later day of the event."""
        day = datetime.timedelta(days=1)
        type(self.comp).objects.filter(pk=self.comp.pk).update(date_end=self.comp.date_start + day)
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=True)
        tracking = EventTracking.objects.get(pk=self.tracking.pk)
        noon = datetime.datetime.combine(self.comp.date_start, datetime.time(12), tzinfo=self.comp.timezone)
        first = (noon - self.noon).total_seconds()
        riders = [self._rider(f"rider{bib}", str(bib)) for bib in range(1, 12)]
        for rider in riders:
            self._crossed(rider, self.finish, first)
        told = []
        # one home past midnight and out again at eight; another at nine; two on the margin's day, no day of the event
        for rider, hours in ((0, 13), (0, 20), (1, 21), (2, 48), (3, 48)):
            self._crossed(riders[rider], self.finish, first + hours * 3600)
            streams.write_marked(tracking)
            told.append([line.split("#")[0] for line in self._finish_items().items])
        everyone = [str(bib) for bib in range(1, 12)]
        self.assertEqual(told, [everyone, everyone, *[["1", "1", "2"]] * 3])

    def test_a_day_raced_by_one_small_category_alone_is_a_stage(self):
        """The children's day of a race: fewer than a tenth of its riders, but half of their category."""
        day = datetime.timedelta(days=1)
        type(self.comp).objects.filter(pk=self.comp.pk).update(date_end=self.comp.date_start + day)
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=True)
        tracking = EventTracking.objects.get(pk=self.tracking.pk)
        noon = datetime.datetime.combine(self.comp.date_start, datetime.time(12), tzinfo=self.comp.timezone)
        first = (noon - self.noon).total_seconds()
        riders = [self._rider(f"rider{bib}", str(bib)) for bib in range(1, 33)]
        children = self.comp.registration_categories.create(name="Children")
        entries = [track.registration_id for track, _source in riders[-3:]]
        type(riders[0][0].registration).objects.filter(pk__in=entries).update(category=children)
        told = []
        for rider, hours in ((0, 0), (31, 1), (30, 24), (31, 25)):
            self._crossed(riders[rider], self.finish, first + hours * 3600)
            streams.write_marked(tracking)
            told.append([line.split("#")[0] for line in self._finish_items().items])
        self.assertEqual(told, [["1"], ["1", "32"], ["1", "32"], ["31", "32"]])

    def test_a_rider_off_before_their_stage_s_group_keeps_their_marks_from_the_start_line_on(self):
        """(review) The generator's start at will starts them by it: without it a rider who finished was told as not,
        and without the points after it they had no time there. What another passed on their way there is left out."""
        line = {"kind": GateKind.LINE_ONE_WAY, "is_start": True, "starts_groups": True, "burst_s": 60}
        Gate.objects.filter(pk=self.finish.pk).update(burst_percent=50, **line)
        self.finish.refresh_from_db()
        EventTracking.objects.filter(pk=self.tracking.pk).update(stages_by_day=True)
        noon = datetime.datetime.combine(self.comp.date_start, datetime.time(12), tzinfo=self.comp.timezone)
        start = (noon - self.noon).total_seconds()
        for bib, off in (("7", -1200), ("12", 0), ("13", 5)):
            rider = self._rider(f"rider{bib}", bib)
            self._crossed(rider, self.cp, start - 3600)
            self._crossed(rider, self.finish, start + off)
            self._crossed(rider, self.cp, start + off + 780)
            self._crossed(rider, self.finish, start + off + 1800)
        tracking = EventTracking.objects.get(pk=self.tracking.pk)
        crossings.mark_changed(tracking, streams.all_points(tracking))
        while streams.write_marked(tracking):
            pass
        self.assertEqual(GroupStart.objects.get().at, noon)
        point = RemotePointUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE, point_number=2)
        bibs = [[line.split("#")[0] for line in items] for items in (self._finish_items().items, point.items)]
        self.assertEqual(bibs, [["7", "12", "13"] * 2, ["7", "12", "13"]])
        # that mark found last -- a watch's file sent after the race -- or lost: the points after it follow
        early = Crossing.objects.filter(gate=self.finish).earliest("at")
        for counted, there in ((False, ["12", "13"]), (True, ["7", "12", "13"])):
            Crossing.objects.filter(pk=early.pk).update(counted=counted)
            crossings.mark_changed(tracking, self.finish.points())
            while streams.write_marked(tracking):
                pass
            point.refresh_from_db()
            self.assertEqual([line.split("#")[0] for line in point.items], there)

    def test_a_rider_without_a_bib_has_no_line_yet(self):
        self._crossed(self._rider("ann", ""), self.finish, 10)
        streams.write_marked(self.tracking)
        self.assertEqual(self._finish_items().items, [])

    def test_the_marks_wait_while_the_site_may_not_write_the_events_timing(self):
        self._crossed(self._rider("ann", "7"), self.finish, 10)
        type(self.comp).objects.filter(pk=self.comp.pk).update(upload_token=None)
        self.tracking.refresh_from_db()
        self.assertEqual(streams.write_marked(self.tracking), 0)
        self.assertTrue(StreamChange.objects.exists())
        self.tracking.enabled = False
        self.assertEqual(streams.write_marked(self.tracking), 0)

    def test_a_mark_moved_while_writing_outlives_the_writing(self):
        self._crossed(self._rider("ann", "7"), self.finish, 10)

        def write_and_move(*_point):
            StreamChange.objects.update(asked_at=timezone.now() + datetime.timedelta(seconds=1))

        with mock.patch("tracking.streams.write_point", side_effect=write_and_move):
            streams.write_marked(self.tracking)
        self.assertTrue(StreamChange.objects.exists())

    def test_a_new_priority_rewrites_the_streams_with_a_raised_revision(self):
        self._crossed(self._rider("ann", "7"), self.finish, 10)
        streams.write_marked(self.tracking)
        before = self._finish_items()
        resp = self.client.put(
            f"/api/v1/competitions/{self.comp.pk}/tracking/",
            {"priority": 70},
            content_type="application/json",
            **self.auth(self.author),
        )
        self.assertEqual(resp.status_code, 200)
        self.tracking.refresh_from_db()
        streams.write_marked(self.tracking)
        after = self._finish_items()
        self.assertEqual((after.priority, after.items), (70, before.items))
        self.assertGreater(after.client_revision, before.client_revision)
        answer = self.get(f"/api/v1/finish-times/?competition_token={self.comp.upload_token}").json()
        self.assertEqual([(d["device_id"], d["priority"]) for d in answer["devices"]], [(ONLINE_JUDGE_DEVICE, 70)])

    def test_a_new_place_writes_the_lines_in_its_zone(self):
        """The lines' clock is the event's place's zone: a place set or moved writes them anew, crossings unchanged."""
        self._crossed(self._rider("ann", "7"), self.finish, 10)
        streams.write_marked(self.tracking)
        before = self._finish_items().items
        self.comp.location = Location.add_root(name_ru="Tokyo", name_en="Tokyo", lat="35.689500", lng="139.691700")
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.save()
        streams.write_marked(self.tracking)
        moment = clock(self.noon + datetime.timedelta(seconds=10), ZoneInfo("Asia/Tokyo"))
        self.assertEqual(self._finish_items().items, [f"7#{moment}#nextLap#"])
        self.assertNotEqual(self._finish_items().items, before)

    def test_a_new_margin_counts_the_tracks_again(self):
        self.client.put(
            f"/api/v1/competitions/{self.comp.pk}/tracking/",
            {"margin_h": 6},
            content_type="application/json",
            **self.auth(self.author),
        )
        self.assertIsNotNone(EventTracking.objects.get().recount_asked_at)

    def _reject(self, rider, rejected=True):
        """Riders are the entries not rejected (R9): the entry rejected or let in again, its on-commit work run."""
        entry = rider[0].registration
        entry.is_rejected = rejected
        with self.captureOnCommitCallbacks(execute=True):
            entry.save()
        streams.write_marked(self.tracking)

    def test_a_rejected_entrys_crossings_leave_the_streams(self):
        ann, bob = self._rider("ann", "7"), self._rider("bob", "12")
        self._crossed(ann, self.finish, 10)
        self._crossed(bob, self.finish, 30)
        self._crossed(bob, self.cp, 20)
        streams.write_marked(self.tracking)
        self._reject(bob)
        self.assertEqual([line.split("#")[0] for line in self._finish_items().items], ["7"])
        cp = RemotePointUpload.objects.get(competition=self.comp, device_id=ONLINE_JUDGE_DEVICE, point_number=2)
        self.assertEqual(cp.items, [])

    def test_an_entry_let_in_again_comes_back(self):
        ann, bob = self._rider("ann", "7"), self._rider("bob", "12")
        self._crossed(ann, self.finish, 10)
        self._crossed(bob, self.finish, 30)
        streams.write_marked(self.tracking)
        self._reject(bob)
        self._reject(bob, rejected=False)
        self.assertEqual([line.split("#")[0] for line in self._finish_items().items], ["7", "12"])
