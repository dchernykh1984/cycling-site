"""What each reader is given of an event's riders (issue #447, research R10, SC-007, SC-010): editors everything at
once, any other reader only riders whose window has opened by their shown moment, late by the event's delay, and
never a moment more than that."""

import datetime
import json
import time
import uuid
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from api.endpoints import event_tracking
from api.tests import ApiTestMixin, _registration, _user
from calendar_app.models import Competition
from registrations.models import CompetitionRegistration, RegistrationCategory, Team
from tests.test_tracking_crossings import LINE_LAT, LON, PHONE, TrackedRiderCase, _piece
from tracking import analysis, line, recount, shown
from tracking import help as help_calls
from tracking.models import (
    GROUP_STARTS_POINT,
    Audience,
    EventTracking,
    Gate,
    GateKind,
    HelpCall,
    LinePoint,
    ShownLevel,
    ShownMarks,
    StreamChange,
    Track,
)

DELAY_S = 600


class ShownTest(TrackedRiderCase, ApiTestMixin):
    def setUp(self):
        super().setUp()
        Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=(LINE_LAT - 2000) / 1e6,
            lon=LON / 1e6,
            radius_m=50,
            is_start=True,
        )
        self.tracking.audience = Audience.EVERYONE
        self.tracking.save(update_fields=["audience"])
        self.author = self.comp.submitted_by
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        # half an hour ago near the start, moving north a position a minute up to now
        rows = [(-1800 + 60 * i, LINE_LAT - 2500 + 300 * i, 0) for i in range(31)]
        self._send(_piece(1, rows))
        self.now_ms = int(timezone.now().timestamp() * 1000)

    def _build(self):
        recount.run_once()
        recount.run_once()
        event_tracking._kept.clear()  # the process's copy of the marks, a few seconds old
        event_tracking._ways_kept.clear()  # and of the ways, a minute old

    def _positions(self, user=None):
        resp = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions", user=user)
        if resp.status_code == 200:  # an answer that carries positions is kept by no cache
            self.assertEqual(resp["Cache-Control"], "no-store")
        return resp

    def _delay(self, seconds, moving_only=False):
        self.tracking.delay_s, self.tracking.delay_moving_only = seconds, moving_only
        self.tracking.save(update_fields=["delay_s", "delay_moving_only"])

    def test_its_editor_sees_every_rider_now(self):
        self._delay(DELAY_S)
        self._build()
        data = self._positions(self.author).json()
        self.assertEqual(data["late_s"], 0)
        rider = data["riders"][0]
        self.assertGreater(rider["at"], self.now_ms - 120_000)
        self.assertIn("silent_s", rider)

    def test_a_reader_sees_the_rider_late_by_the_delay_and_not_how_long_silent(self):
        self._delay(DELAY_S)
        self._build()
        data = self._positions().json()
        self.assertEqual(data["late_s"], DELAY_S)
        self.assertEqual(data["silent_after_s"], self.tracking.silent_after_s)  # which riders the map marks silent
        rider = data["riders"][0]
        self.assertLessEqual(rider["at"], int(time.time() * 1000) - DELAY_S * 1000)
        self.assertNotIn("silent_s", rider)
        self.assertEqual(rider["fields"], {"bib": ""})

    def test_a_round_of_more_riders_asks_the_database_no_more_often(self):
        # every five seconds, whether anybody looks or not (audit, 2026-12-24)
        self._build()
        now, asked = timezone.now(), {}
        for riders in (1, 4):
            for n in range(1, riders):
                rider = _user(f"rider{n}")
                track = Track.objects.create(
                    tracking=self.tracking,
                    user=rider,
                    registration=_registration(self.comp, user=rider),
                    newest_at=now,
                    shown_from=now - datetime.timedelta(hours=2),
                    analysed_to=now,
                )
                for ago in (0, DELAY_S + 60):
                    moment = now - datetime.timedelta(seconds=ago)
                    LinePoint.objects.create(track=track, moment=moment, lat=LINE_LAT / 1e6, lon=LON / 1e6)
            for late in ((0, False), (DELAY_S, False), (DELAY_S, True)):
                self._delay(*late)
                shown.build(self.tracking)  # by movement, a track's pieces are read once an analysis
                with CaptureQueriesContext(connection) as queries:
                    shown.build(self.tracking)
                asked.setdefault(late, []).append(len(queries))
            self.assertEqual(len(ShownMarks.objects.get(level=ShownLevel.EDITOR).riders), riders)
        for late, (one, four) in asked.items():
            self.assertEqual(one, four, late)

    def test_a_delay_under_a_minute_is_told_as_a_minute_late_never_as_they_ride(self):
        self._delay(30)
        with override("en"):
            page = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertContains(page, "The map shows the riders 1 minute late.")
        self.assertNotContains(page, "as they ride")

    def test_a_delay_by_movement_is_told_as_such_under_the_map(self):
        self._delay(DELAY_S, moving_only=True)
        with override("en"):
            page = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertContains(page, "The map shows the riders 10 minutes behind, counting only the time they move.")

    def test_by_movement_a_reader_is_told_no_moment(self):
        self._delay(DELAY_S, moving_only=True)
        self._build()
        rider = self._positions().json()["riders"][0]
        self.assertNotIn("at", rider)

    # riders are the entries not rejected (R9, FR-003)
    def test_a_rejected_rider_is_given_to_readers_no_more_and_editors_still_see_them(self):
        self._build()
        self.assertEqual(len(self._positions().json()["riders"]), 1)
        self.entry.is_rejected = True
        with self.captureOnCommitCallbacks(execute=True):
            self.entry.save()
        self.assertIsNotNone(EventTracking.objects.get(pk=self.tracking.pk).shown_asked_at)  # after the days too
        self.assertTrue(StreamChange.objects.filter(point=GROUP_STARTS_POINT).exists())  # starts count riders alone
        self._build()
        self.assertEqual(self._positions().json()["riders"], [])
        self.assertEqual(len(self._positions(self.author).json()["riders"]), 1)

    def test_no_file_of_a_rejected_entry_is_taken(self):
        self.entry.is_rejected = True
        self.entry.save()
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}/file"
        sent = self.client.post(
            url,
            {"file": SimpleUploadedFile("ride.gpx", b"<gpx/>")},
            HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}",
        )
        self.assertEqual(sent.status_code, 409)

    def test_a_hidden_rider_and_one_with_no_start_gate_are_not_given_to_readers(self):
        Track.objects.update(hidden_at=timezone.now())
        self._build()
        self.assertEqual(self._positions().json()["riders"], [])
        self.assertEqual(len(self._positions(self.author).json()["riders"]), 1)
        Track.objects.update(hidden_at=None)
        Gate.objects.filter(is_start=True).delete()
        Track.objects.update(shown_from=None, analysed_to=None)
        self._build()
        self.assertEqual(self._positions().json()["riders"], [])

    def _days_over(self):
        """Readers were given the rider; then the event's days, margin and delay are long over."""
        self._build()
        self.assertEqual(len(self._positions().json()["riders"]), 1)
        days_ago = timezone.localdate() - datetime.timedelta(days=10)
        Competition.objects.filter(pk=self.comp.pk).update(date_start=days_ago, date_end=days_ago)

    def test_a_rider_hidden_after_the_event_is_given_to_readers_no_more_nor_their_track(self):
        self._days_over()
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}"
        self.assertEqual(self.post(f"{url}/hide", {}, user=self.author).status_code, 204)
        self._build()
        self.assertEqual(self._positions().json()["riders"], [])
        self.assertEqual(self.get(url).status_code, 404)
        self.assertEqual(self.delete(f"{url}/hide", user=self.author).status_code, 204)
        self._build()
        self.assertEqual(len(self._positions().json()["riders"]), 1)

    def test_a_rider_whose_entry_is_deleted_after_the_event_is_given_to_readers_no_more(self):
        self._days_over()
        self.entry.delete()
        self._build()
        self.assertEqual(self._positions().json()["riders"], [])

    def test_where_the_event_shows_no_one_its_riders_are_404(self):
        self.tracking.audience = Audience.EDITORS
        self.tracking.save(update_fields=["audience"])
        self.assertEqual(self._positions().status_code, 404)

    def test_a_readers_track_is_cut_at_their_shown_moment(self):
        self._delay(DELAY_S)
        self._build()
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}"
        line = self.get(url).json()["line"]
        cut = int(time.time() * 1000) - DELAY_S * 1000
        self.assertTrue(line and all(point[2] <= cut for point in line))
        full = self.get(url, user=self.author).json()["line"]
        self.assertGreater(len(full), len(line))
        self.assertEqual(self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/999999").status_code, 404)

    def _history(self, user=None):
        resp = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/history", user=user)
        if resp.status_code == 200:
            self.assertEqual(resp["Cache-Control"], "no-store")
        return resp

    def test_the_slider_gives_each_rider_seen_their_way_cut_as_their_track_is(self):
        # issue #679: a reader's ways stop at their shown moment, an editor's run to now
        self._delay(DELAY_S)
        self._build()
        url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}"
        reader = self._history().json()
        self.assertTrue(reader["moments"])
        [rider] = reader["riders"]
        self.assertEqual((rider["registration"], rider["fields"]), (self.entry.pk, {"bib": ""}))
        self.assertEqual({k: rider[k] for k in ("line", "points", "breaks")}, self.get(url).json())
        cut = int(time.time() * 1000) - DELAY_S * 1000
        self.assertTrue(rider["line"] and all(point[2] <= cut for point in rider["line"] + rider["points"]))
        [whole] = self._history(self.author).json()["riders"]
        self.assertEqual({k: whole[k] for k in ("line", "points", "breaks")}, self.get(url, user=self.author).json())

    def test_the_riders_are_given_as_the_api_describes_them(self):
        # given as they were built, no answer read over against its description: here they are
        for user in (None, self.author):
            for delay in ((0, False), (DELAY_S, False), (DELAY_S, True)):
                self._delay(*delay)
                self._build()
                track = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}"
                for described, answer in (
                    (event_tracking.PositionsOut, self._positions(user)),
                    (event_tracking.WayOut, self.get(track, user=user)),
                    (event_tracking.HistoryOut, self._history(user)),
                ):
                    with self.subTest(described=described.__name__, reader=user is None, delay=delay):
                        self.assertEqual(answer["Cache-Control"], "no-store")
                        told = described.model_validate(answer.json()).model_dump(exclude_unset=True)
                        self.assertEqual(told, answer.json())

    def test_the_sliders_ways_are_read_at_once_however_many_the_riders(self):
        # every opened event page asks for them (audit, 2026-12-24)
        self.enterContext(mock.patch.object(event_tracking, "WAYS_KEPT_S", -1.0))  # each ask makes them
        self._build()
        address = f"/api/v1/competitions/{self.comp.pk}/tracking/history"
        self.get(address, user=self.author)
        with CaptureQueriesContext(connection) as one:
            self.get(address, user=self.author)
        for n in range(3):
            rider = _user(f"rider{n}")
            track = Track.objects.create(
                tracking=self.tracking, user=rider, registration=_registration(self.comp, user=rider)
            )
            LinePoint.objects.create(track=track, moment=timezone.now(), lat=LINE_LAT / 1e6, lon=LON / 1e6)
        self._build()
        self.get(address, user=self.author)  # the marks built anew are read once and kept a few seconds
        with CaptureQueriesContext(connection) as four:
            riders = self.get(address, user=self.author).json()["riders"]
        self.assertEqual([len(rider["line"]) > 0 for rider in riders], [True] * 4)
        self.assertEqual(len(four), len(one))

    def test_the_ways_are_made_once_a_minute_for_all_readers_of_one_level(self):
        """With 300 riders they are 7 MB, made anew for each page opened (the maintainer, 2026-12-24)."""
        self._delay(DELAY_S)
        self._build()
        first = self._history().content
        with CaptureQueriesContext(connection) as asked:
            self.assertEqual(self._history(_user("another")).content, first)
        self.assertEqual([query["sql"] for query in asked if "tracking_linepoint" in query["sql"]], [])
        self.assertNotEqual(self._history(self.author).content, first)  # an editor's own, up to now
        shown_ms = json.loads(first)["riders"][0]["line"][-1][2]
        LinePoint.objects.create(track=Track.objects.get(), moment=line._moment(shown_ms - 1000), lat=43.3, lon=76.3)
        self.assertEqual(self._history().content, first)
        with mock.patch.object(event_tracking.time, "monotonic", return_value=time.monotonic() + 61):
            self.assertIn([43.3, 76.3], [point[:2] for point in self._history().json()["riders"][0]["line"]])

    def test_a_rider_hidden_or_named_otherwise_changes_the_ways_at_once(self):
        self._build()
        self.assertEqual([rider["fields"] for rider in self._history().json()["riders"]], [{"bib": ""}])
        self.tracking.mark_fields = ["name"]
        self.tracking.save(update_fields=["mark_fields"])
        shown.build(self.tracking)
        event_tracking._kept.clear()  # the marks as built, the minute of the ways not over
        self.assertEqual([list(rider["fields"]) for rider in self._history().json()["riders"]], [["name"]])
        Track.objects.update(hidden_at=timezone.now())
        shown.build(self.tracking)
        event_tracking._kept.clear()
        self.assertEqual(self._history().json()["riders"], [])

    def test_a_rider_back_after_a_break_changes_the_ways_at_once(self):
        # the map asks for the ways again as it sees the break, once: given those kept from before, it had the rider
        # stand through the whole stretch ridden without a network (review)
        self._build()
        first = self._history().content
        marks = ShownMarks.objects.get(tracking=self.tracking, level=ShownLevel.READER)
        seen = marks.riders[0]["at"]
        for later, kept in ((event_tracking.HOLE_MS, True), (event_tracking.HOLE_MS + 1, False)):
            marks.riders[0]["at"] = seen + later
            marks.save(update_fields=["riders"])
            event_tracking._kept.clear()
            self.assertEqual(self._history().content == first, kept, later)

    def test_the_slider_way_ends_where_the_riders_mark_stands(self):
        # the mark may be a held piece's own last place, which the thinned line need not keep: the way ended up to
        # 250 m behind it, and opening the slider moved the rider back (review)
        self._build()
        before = self._history(self.author).json()["riders"][0]
        newest = max(point[2] for point in before["line"] + before["points"])
        # the held piece's last place a minute past the line's last point, as thinning leaves it
        marks = ShownMarks.objects.get(tracking=self.tracking, level=ShownLevel.EDITOR)
        marks.riders[0].update(lat=43.1, lon=76.1, at=newest + 60_000)
        marks.save(update_fields=["riders"])
        event_tracking._kept.clear()
        event_tracking._ways_kept.clear()
        rider = self._history(self.author).json()["riders"][0]
        self.assertEqual(
            max(rider["line"] + rider["points"], key=lambda point: point[2]), [43.1, 76.1, newest + 60_000]
        )

    def test_a_map_late_by_movement_gives_the_slider_no_moments_and_its_editor_all(self):
        self._delay(DELAY_S, moving_only=True)
        self._build()
        self.assertEqual(self._history().json(), {"moments": False, "riders": []})
        self.assertTrue(self._history(self.author).json()["moments"])
        with override("en"):
            page = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertNotContains(page, 'id="tracking-time-panel"')  # no slider, nor its room

    def test_a_rider_hidden_or_where_no_one_is_shown_is_not_on_the_slider(self):
        self._days_over()
        hide = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}/hide"
        self.assertEqual(self.post(hide, {}, user=self.author).status_code, 204)
        self._build()
        self.assertEqual(self._history().json()["riders"], [])
        self.tracking.audience = Audience.EDITORS
        self.tracking.save(update_fields=["audience"])
        self.assertEqual(self._history().status_code, 404)

    def test_a_riders_open_call_is_on_their_mark_for_everyone_who_sees_them(self):
        track = Track.objects.get()
        call = HelpCall.objects.create(
            track=track, source=track.sources.first(), call_id="c1", at=timezone.now(), lat=43.0, lon=76.0
        )
        self._build()
        self.assertTrue(self._positions(self.author).json()["riders"][0]["help"])
        self.assertTrue(self._positions().json()["riders"][0]["help"])
        watched = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/riders", user=self.author).json()
        self.assertTrue(watched[0]["help"])
        call.answered_at = timezone.now()
        call.save(update_fields=["answered_at"])
        self._build()
        self.assertFalse(self._positions().json()["riders"][0]["help"])


class SetBackTest(TrackedRiderCase, ApiTestMixin):
    """While a track's analysis is set back -- a recount, a hole filled, a rider's file -- readers keep what was last
    built of the rider, and are never given what came before the window's opening (R10)."""

    def setUp(self):
        super().setUp()
        Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=(LINE_LAT - 2000) / 1e6,
            lon=LON / 1e6,
            radius_m=50,
            is_start=True,
        )
        self.tracking.audience = Audience.EVERYONE
        self.tracking.save(update_fields=["audience"])
        # from home, two kilometres south of the start, a position a minute towards it and past it
        rows = [(-1800 + 60 * i, LINE_LAT - 20000 + 1000 * i, 0) for i in range(31)]
        self._send(_piece(1, rows))
        recount.run_once()
        recount.run_once()
        event_tracking._kept.clear()
        self.opened = int(Track.objects.get().shown_from.timestamp() * 1000)
        self.url = f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}"

    def _set_back(self):
        analysis.set_back(Track.objects.all())
        shown.build(self.tracking)  # a round's marks come before its analysis
        event_tracking._kept.clear()

    def test_a_readers_track_never_starts_before_the_window_opened_while_set_back(self):
        line = self.get(self.url).json()["line"]
        self.assertTrue(line and all(point[2] >= self.opened for point in line))
        analysis.set_back(Track.objects.all())  # the marks are those built before
        line = self.get(self.url).json()["line"]
        self.assertTrue(line and all(point[2] >= self.opened for point in line))

    def test_a_rider_set_back_stays_on_readers_maps_as_last_built(self):
        before = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"]
        self._set_back()
        after = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"]
        self.assertEqual(
            [(r["registration"], r["lat"]) for r in after], [(r["registration"], r["lat"]) for r in before]
        )
        line = self.get(self.url).json()["line"]
        self.assertTrue(line and all(point[2] >= self.opened for point in line))

    def test_a_rider_hidden_while_set_back_is_not_kept(self):
        Track.objects.update(hidden_at=timezone.now())
        self._set_back()
        self.assertEqual(self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"], [])
        self.assertEqual(self.get(self.url).status_code, 404)

    def test_a_reader_is_never_given_a_place_from_before_the_window_opened(self):
        """A shown moment just after the opening: the line's last point before it lies on the way from home."""
        self.tracking.delay_s = int(timezone.now().timestamp() - self.opened / 1000) - 10
        self.tracking.save(update_fields=["delay_s"])
        shown.build(self.tracking)
        event_tracking._kept.clear()
        for rider in self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"]:
            self.assertGreaterEqual(rider["at"], self.opened)

    def test_a_delay_raised_while_set_back_holds_for_the_kept_rider(self):
        """The kept rider is cut at their shown moment now, never shown nearer than the delay now asks (R10)."""
        riders = f"/api/v1/competitions/{self.comp.pk}/tracking/positions"
        newest = self.get(riders).json()["riders"][0]["lat"]
        self.tracking.delay_s = 800  # after the window opened, 16 minutes ago, before the finish, 10 minutes ago
        self.tracking.save(update_fields=["delay_s"])
        self._set_back()
        kept = self.get(riders).json()["riders"][0]
        self.assertLess(kept["lat"], newest)  # back on the way north
        self.assertLessEqual(kept["at"], int(timezone.now().timestamp() * 1000) - 800_000)
        self.assertGreaterEqual(kept["at"], self.opened)
        self.assertFalse(kept["finished"])
        self.assertNotIn("silent_s", kept)
        line = self.get(self.url).json()["line"]
        self.assertTrue(all(point[2] <= kept["at"] for point in line))
        self.tracking.delay_s = 1200  # before the window opened: the way from home is never shown
        self.tracking.save(update_fields=["delay_s"])
        self._set_back()
        self.assertEqual(self.get(riders).json()["riders"], [])
        self.tracking.delay_s, self.tracking.delay_moving_only = 800, True
        self.tracking.save(update_fields=["delay_s", "delay_moving_only"])
        self._set_back()
        self.assertEqual(self.get(riders).json()["riders"], [])  # by movement: the analysis alone knows the moment


class AheadFinishTest(TrackedRiderCase, ApiTestMixin):
    """The positions ahead of the track are looked through for the rider's finish as they come: a reader is never
    shown one past it, before the piece that holds it is read (R10)."""

    def setUp(self):
        super().setUp()
        Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=(LINE_LAT - 2000) / 1e6,
            lon=LON / 1e6,
            radius_m=50,
            is_start=True,
        )
        self.tracking.audience = Audience.EVERYONE
        self.tracking.save(update_fields=["audience"])
        # ten minutes ago south of the start, a position a minute north, the last 100 short of the finish line
        self._send(_piece(1, [(-600 + 60 * i, LINE_LAT - 2500 + 300 * i, 0) for i in range(9)]))
        recount.run_once()
        recount.run_once()

    def _now(self, seconds, lat):
        t = int(timezone.now().timestamp() * 1000) + 1000 * seconds
        self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, "now": {"t": t, "lat": lat, "lon": LON}}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )

    def test_a_finish_among_the_positions_ahead_shows_no_reader_a_place_past_it(self):
        self._now(-60, LINE_LAT + 1000)  # over the finish line, no piece yet
        self._now(-5, LINE_LAT + 5000)  # and on, home
        recount.run_once()
        event_tracking._kept.clear()
        rider = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"][0]
        self.assertLessEqual(rider["lat"], LINE_LAT / 1e6)
        track = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}").json()
        self.assertTrue(all(point[0] <= LINE_LAT / 1e6 for point in track["line"] + track["points"]))

    def test_a_position_told_before_the_window_opened_is_no_readers_point(self):
        """The way from home, told as positions before the start, never reaches a reader's track."""
        self._now(-1500, LINE_LAT - 20000)  # at home, 2 km south of the start, before the piece's moments
        recount.run_once()
        event_tracking._kept.clear()
        track = self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}").json()
        self.assertTrue(all(point[0] > (LINE_LAT - 10000) / 1e6 for point in track["line"] + track["points"]))

    def test_after_the_days_moved_the_old_days_positions_open_no_window(self):
        """Postponed by a week: what the rider rode on the old day -- past its finish, home -- is no rider of the new
        days."""
        self._send(_piece(2, [(-60, LINE_LAT - 100, 0), (-40, LINE_LAT + 1000, 0), (-1, LINE_LAT + 5000, 0)]))
        for _ in range(3):
            recount.run_once()
        self.assertIsNotNone(Track.objects.get().finished_at)  # over the finish line, and on home
        with self.captureOnCommitCallbacks(execute=True):
            self.comp.date_start = timezone.localdate() + datetime.timedelta(days=7)
            self.comp.save()
        for _ in range(6):
            recount.run_once()
        self.tracking.refresh_from_db()
        shown.build(self.tracking, now=timezone.now() + datetime.timedelta(days=7))
        event_tracking._kept.clear()
        self.assertEqual(self.get(f"/api/v1/competitions/{self.comp.pk}/tracking/positions").json()["riders"], [])


class AfterTheDaysTest(TrackedRiderCase, ApiTestMixin):
    """After the event's days no round builds readers' marks by itself: what the thread lands asks for them, and so
    do a call's answer and its calling off (R10)."""

    def setUp(self):
        super().setUp()
        Gate.objects.filter(pk=self.gate.pk).update(point=1)  # the line set up as an intermediate point by mistake
        Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.CIRCLE,
            lat=(LINE_LAT - 2000) / 1e6,
            lon=LON / 1e6,
            radius_m=50,
            is_start=True,
        )
        self.tracking.audience = Audience.EVERYONE
        self.tracking.save(update_fields=["audience"])
        self._send(_piece(1, [(-1800 + 60 * i, LINE_LAT - 2500 + 300 * i, 0) for i in range(31)]))
        self.positions = f"/api/v1/competitions/{self.comp.pk}/tracking/positions"

    def _rounds(self):
        for _ in range(3):
            recount.run_once()
        event_tracking._kept.clear()

    def test_a_finish_fixed_after_the_days_reaches_readers(self):
        self._rounds()
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            url = f"/api/v1/competitions/{self.comp.pk}/tracking/gates/{self.gate.pk}"
            self.assertEqual(self.patch(url, {"point": 0}, user=self.comp.submitted_by).status_code, 200)
            self._rounds()
            rider = self.get(self.positions).json()["riders"][0]
        self.assertLessEqual(rider["lat"], LINE_LAT / 1e6)  # at the finish line, not past it

    def test_an_account_deleted_after_the_days_leaves_every_map(self):
        """Its track goes with the account while its entry stays: no level keeps the rider's last place."""
        self._rounds()
        self.assertEqual(len(self.get(self.positions).json()["riders"]), 1)
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            with self.captureOnCommitCallbacks(execute=True):
                self.rider.delete()
            self._rounds()
            self.assertEqual(self.get(self.positions).json()["riders"], [])
        self.assertEqual(ShownMarks.objects.get(tracking=self.tracking, level=ShownLevel.EDITOR).riders, [])

    def test_what_a_mark_says_put_right_after_the_days_reaches_readers(self):
        """A name, a group or a team put right after the event's days is on the marks too, as in the protocol."""
        group, team = (
            RegistrationCategory.objects.create(competition=self.comp, name="Open"),
            Team.objects.create(name="Old team"),
        )
        CompetitionRegistration.objects.filter(pk=self.entry.pk).update(category=group, team=team)
        self.tracking.mark_fields = ["name", "group", "team"]
        self.tracking.save(update_fields=["mark_fields"])
        self._rounds()
        entry = CompetitionRegistration.objects.get(pk=self.entry.pk)
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            for row, field, value, shown_as in (
                (entry, "last_name", "Fixed", "name"),
                (group, "name", "Masters", "group"),
                (team, "name", "New team", "team"),
            ):
                with self.captureOnCommitCallbacks(execute=True):
                    setattr(row, field, value)
                    row.save()
                self._rounds()
                fields = self.get(self.positions).json()["riders"][0]["fields"]
                self.assertIn(value, fields[shown_as])

    def test_a_new_entry_or_a_field_no_mark_shows_asks_no_build(self):
        """Hundreds of entries added at once, or an entry approved, cost no build of the marks each."""
        EventTracking.objects.filter(pk=self.tracking.pk).update(shown_asked_at=None)
        with self.captureOnCommitCallbacks(execute=True):
            _registration(self.comp, user=_user("another"))
            CompetitionRegistration.objects.get(pk=self.entry.pk).save(update_fields=["is_approved"])
        self.assertIsNone(EventTracking.objects.get(pk=self.tracking.pk).shown_asked_at)
        with self.captureOnCommitCallbacks(execute=True):
            CompetitionRegistration.objects.get(pk=self.entry.pk).save(update_fields=["last_name"])
        self.assertIsNotNone(EventTracking.objects.get(pk=self.tracking.pk).shown_asked_at)

    def test_a_setting_changed_while_a_round_builds_is_built_again(self):
        """The round read the event's row before the change: the change's ask is not spent on the old settings."""
        self._rounds()
        read = EventTracking.objects.get(pk=self.tracking.pk)
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            EventTracking.objects.filter(pk=self.tracking.pk).update(mark_fields=["name"])
            shown.ask(self.comp.pk)
            shown.build(read)
            self._rounds()
            fields = self.get(self.positions).json()["riders"][0]["fields"]
        self.assertEqual(list(fields), ["name"])

    def _call(self, **fields):
        now_ms = int(timezone.now().timestamp() * 1000)
        self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, "help": {"id": "c1", "t": now_ms} | fields}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )

    def test_a_call_made_and_called_off_after_the_days_reaches_readers(self):
        """The phone's own word -- a call, then its calling off -- after the event's days, not only an editor's."""
        self._rounds()
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self._call()
            self._rounds()
            self.assertTrue(self.get(self.positions).json()["riders"][0]["help"])
            self._call(called_off=True)
            self._rounds()
            self.assertFalse(self.get(self.positions).json()["riders"][0]["help"])

    def test_a_riders_file_read_after_the_days_reaches_readers(self):
        """The organizer adds the rest of the ride from the rider's file after the days: readers see it too."""
        self._rounds()
        before = self.get(self.positions).json()["riders"][0]["lat"]
        now = timezone.now()
        rows = "".join(  # the next two minutes of the ride, inside the event's days, further up the road
            f'<trkpt lat="{(LINE_LAT + 7000 + 300 * i) / 1e6}" lon="{LON / 1e6}">'
            f"<time>{(now + datetime.timedelta(seconds=60 * i)).isoformat()}</time></trkpt>"
            for i in range(1, 3)
        )
        gpx = f'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>{rows}</trkseg></trk></gpx>'
        later = now + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            author = self.comp.submitted_by
            author.api_token = uuid.uuid4()
            author.save(update_fields=["api_token"])
            resp = self.client.post(
                f"/api/v1/competitions/{self.comp.pk}/tracking/tracks/{self.entry.pk}/file",
                {"file": SimpleUploadedFile("ride.gpx", gpx.encode())},
                HTTP_AUTHORIZATION=f"Bearer {author.api_token}",
            )
            self.assertEqual(resp.status_code, 200)
            self._rounds()
            self._rounds()
            after = self.get(self.positions).json()["riders"][0]["lat"]
        self.assertGreater(after, before)

    def test_a_call_answered_after_the_days_leaves_the_riders_mark(self):
        now_ms = int(timezone.now().timestamp() * 1000)
        self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, "help": {"id": "c1", "t": now_ms}}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )
        self._rounds()
        self.assertTrue(self.get(self.positions).json()["riders"][0]["help"])
        later = timezone.now() + datetime.timedelta(days=3)
        with mock.patch("django.utils.timezone.now", return_value=later):
            help_calls.answer(HelpCall.objects.get(), self.comp.submitted_by)
            self._rounds()
            self.assertFalse(self.get(self.positions).json()["riders"][0]["help"])
