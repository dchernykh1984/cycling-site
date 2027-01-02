"""Training and intervals.icu (FR-712-060..065, FR-712-042): rides read a week or a year at a time, their twins marked,
Strava's and runs left out, the service's FTP kept, a workout sent as a .zwo and one brought back. Every call to
intervals.icu is a patched ``requests.request``."""

import datetime
import json
import uuid
from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import ManagedMember, User
from api.tests import ApiTestMixin
from tests.test_virtual_ride_intervals import COUNTING_CACHE, _connected
from trainer import intervals
from trainer.models import IntervalsConnection, VirtualRide
from training.estimates import CP_SECONDS
from training.models import FtpValue, ServiceRide, Workout

API = "/api/v1/training"
ZWO = (
    b'<?xml version="1.0"?><workout_file><name>VO2</name><workout>'
    b'<Warmup Duration="600" PowerLow="0.5" PowerHigh="0.75"/>'
    b'<SteadyState Duration="180" Power="1.15" Cadence="95"><textevent timeoffset="10" message="Go"/></SteadyState>'
    b'<FreeRide Duration="300"/></workout></workout_file>'
)


def _user(name):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", api_token=uuid.uuid4(), role=User.Role.PARTICIPANT
    )


def _answer(body, status=200):
    response = mock.Mock(status_code=status, content=body if isinstance(body, bytes) else json.dumps(body).encode())
    response.json.return_value = body
    return response


def _activity(activity_id, start, **fields):
    return {
        "id": activity_id, "type": "Ride", "source": "GARMIN_CONNECT",
        "start_date": start.isoformat().replace("+00:00", "Z"), "start_date_local": start.isoformat()[:19],
        "elapsed_time": 3700, "moving_time": 3600, "distance": 30000.0,
        "total_elevation_gain": 300.0, "icu_joules": 720000, "device_watts": True, **fields,
    }  # fmt: skip


class SyncTests(ApiTestMixin, TestCase):
    def setUp(self):
        self.member, self.coach = _user("member"), _user("coach")
        ManagedMember.objects.create(manager=self.coach, member=self.member, accepted_at=timezone.now())
        _connected(self.member)
        self.start = timezone.now().replace(microsecond=0) - datetime.timedelta(days=2)
        self.activities = [
            _activity("i1", self.start, paired_event_id=None),
            _activity("i2", self.start, source="STRAVA"),  # Strava's: never read
            _activity("i3", self.start, type="Run"),  # not a ride
        ]
        self.sent = []

    def route(self, method, url, **kwargs):
        self.sent.append((method, url, kwargs))
        path = url.split("/api/v1", 1)[1]
        if method == "POST" and path.endswith("/events"):
            return _answer({"id": 77})
        if method == "PUT" and path.endswith("/events/5"):
            return _answer({"id": 5})
        if path.endswith("/activity-power-curves"):
            return _answer({"secs": [5, 1200], "curves": [{"id": "i1", "watts": [900, 270]}]})
        if path.endswith("/activities"):
            older = kwargs["params"].get("limit") == 1
            return _answer([{"id": "i0"}] if older else self.activities)
        if path.endswith("/events/5/download.zwo"):
            return _answer(ZWO)
        if path.endswith("/events/5"):
            return _answer({"id": 5, "category": "WORKOUT", "type": "Ride", "name": "VO2",
                            "start_date_local": "2026-12-24T00:00:00", "description": "Hard"})  # fmt: skip
        if path.endswith("/events/6"):  # planned without steps: its .zwo answers 404
            return _answer({"id": 6, "category": "WORKOUT", "type": "Ride", "name": "Easy",
                            "start_date_local": "2026-12-24T00:00:00"})  # fmt: skip
        if path.endswith("/athlete/i42"):
            return _answer({"sportSettings": [{"types": ["Ride", "VirtualRide"], "ftp": 255}]})
        return _answer({}, 404)

    @mock.patch("trainer.intervals.requests.request")
    def test_a_member_s_first_week_read_estimates_against_the_ftp_it_brings(self, request):
        # a hard hour with efforts of every length the estimate fits (CP 250 W, W' 20 kJ): intervals.icu's FTP, 255 W,
        # is the member's first, kept before the week's rides are measured against it (review)
        curve = {"secs": list(CP_SECONDS), "curves": [{"id": "i1", "watts": [250 + 20000 / s for s in CP_SECONDS]}]}

        def answer(method, url, **kwargs):
            return _answer(curve) if url.endswith("/activity-power-curves") else self.route(method, url, **kwargs)

        request.side_effect = answer
        assert self.post(f"{API}/sync/week", {}, user=self.member).status_code == 200
        estimate = FtpValue.objects.get(user=self.member, kind="estimate")
        assert (estimate.day, estimate.watts, estimate.proposed) == (timezone.localdate(), 250, True)

    @mock.patch("trainer.intervals.requests.request")
    def test_the_week_s_hard_rides_make_today_s_estimate_when_intervals_icu_s_ftp_cannot_be_read(self, request):
        # the rides are kept as they come: a read failing after them is their one chance to feed an estimate (review)
        FtpValue.objects.create(user=self.member, day=timezone.localdate(), watts=240, kind="accepted")
        curve = {"secs": list(CP_SECONDS), "curves": [{"id": "i1", "watts": [250 + 20000 / s for s in CP_SECONDS]}]}

        def answer(method, url, **kwargs):
            if url.endswith("/athlete/i42"):
                return _answer({}, 500)
            return _answer(curve) if url.endswith("/activity-power-curves") else self.route(method, url, **kwargs)

        request.side_effect = answer
        assert self.post(f"{API}/sync/week", {}, user=self.member).status_code == 503
        assert FtpValue.objects.get(user=self.member, kind="estimate").watts == 250

    @mock.patch("trainer.intervals.requests.request")
    def test_a_coach_reads_their_member_s_week_its_rides_and_ftp_kept_strava_s_and_runs_left_out(self, request):
        request.side_effect = self.route
        read = self.post(f"{API}/sync/week?member={self.member.pk}", {}, user=self.coach)
        assert read.status_code == 200, read.content
        assert read.json() == {"came": 1, "already": 0, "failed": [], "older": None, "kept": False}
        (ride,) = ServiceRide.objects.filter(user=self.member)
        assert (ride.external_id, ride.work_kj, ride.peak_5s_w, ride.peak_20m_w) == ("i1", 720.0, 900, 270)
        assert ride.ridden_on == self.start.date() and ride.measured_power is True
        assert FtpValue.objects.get(user=self.member, kind="service").watts == 255  # the starting value
        assert self.post(f"{API}/sync/week?member={self.member.pk}", {}, user=self.coach).json()["already"] == 1

    @override_settings(CACHES=COUNTING_CACHE)
    @mock.patch("trainer.intervals.requests.request")
    def test_the_week_is_read_at_most_once_in_ten_minutes_and_a_year_once_an_hour(self, request):
        request.side_effect = self.route
        assert self.post(f"{API}/sync/week", {}, user=self.member).status_code == 200
        again = self.post(f"{API}/sync/week", {}, user=self.member)
        assert again.status_code == 429 and "600 s" in again.json()["detail"]
        year = self.start.year - 1
        found = {"came": 1, "already": 0, "failed": [], "older": True, "kept": False}
        self.activities = [_activity("i9", self.start - datetime.timedelta(days=365))]
        assert self.post(f"{API}/sync/year/{year}", {}, user=self.member).json() == found
        asked = request.call_count
        # as it was left, nothing new in it: a run begun again goes past it, and knows where to end (#834 review)
        left = {**found, "came": 0, "already": 1, "kept": True}
        assert self.post(f"{API}/sync/year/{year}", {}, user=self.member).json() == left
        assert request.call_count == asked
        assert self.post(f"{API}/sync/year/{year - 1}", {}, user=self.member).status_code == 200  # another year
        assert request.call_count > asked

    @override_settings(CACHES=COUNTING_CACHE)
    @mock.patch("trainer.intervals.requests.request")
    def test_a_year_whose_read_fails_is_read_by_who_asks_next_be_it_while_that_read_goes_on(self, request):
        # (review) held for the hour as its read began, the failed year stopped the run; another part of Training opened
        # meanwhile passed it by, and the history was told as read without it; each one opened so held one more of the
        # site's few threads till intervals.icu answered (#834 review)
        year, meanwhile = self.start.year - 2, []

        def times_out(method, url, **kwargs):
            request.side_effect = self.route
            meanwhile.append(self.post(f"{API}/sync/year/{year}", {}, user=self.member).status_code)
            raise requests.ConnectionError("intervals.icu is down")

        request.side_effect = times_out
        assert self.post(f"{API}/sync/year/{year}", {}, user=self.member).status_code == 503
        assert meanwhile == [423] and request.call_count == 1
        assert self.post(f"{API}/sync/year/{year}", {}, user=self.member).json()["came"] == 1
        request.side_effect = requests.ConnectionError("intervals.icu is down")
        assert self.post(f"{API}/sync/year/{year - 1}", {}, user=self.member).status_code == 503
        request.side_effect = self.route
        assert self.post(f"{API}/sync/year/{year - 1}", {}, user=self.member).status_code == 200

    @override_settings(CACHES=COUNTING_CACHE)
    @mock.patch("trainer.intervals.requests.request")
    def test_the_last_year_read_marks_the_connection_it_was_read_through_alone(self, request):
        # (#834 review) taken off meanwhile, the answer was a 500; another athlete connected, theirs was told as read
        theirs = IntervalsConnection.objects.filter(user=self.member)

        def meanwhile(change):
            def answer(method, url, **kwargs):
                if (kwargs.get("params") or {}).get("limit") != 1:
                    return self.route(method, url, **kwargs)
                change()
                return _answer([])

            return answer

        for change in (lambda: theirs.update(athlete_id="i43"), lambda: theirs.delete()):
            request.side_effect = meanwhile(change)
            assert self.post(f"{API}/sync/year/{self.start.year}", {}, user=self.member).json()["older"] is False
            assert not theirs.exclude(history_read_at=None).exists()

    @mock.patch("trainer.intervals.requests.request")
    def test_the_history_ends_at_its_first_year_whatever_a_clock_never_set_dated_before_it(self, request):
        request.side_effect = self.route  # has activities before any year
        assert self.post(f"{API}/sync/year/1990", {}, user=self.member).json()["older"] is False
        assert IntervalsConnection.objects.get(user=self.member).history_read_at is not None

    @mock.patch("trainer.intervals.requests.request")
    def test_the_history_is_here_once_a_year_has_nothing_before_it_until_another_athlete_is_connected(self, request):
        year, athlete = self.start.year, ["i42"]

        def answer(method, url, **kwargs):
            if url.endswith("/athlete/0"):
                return _answer({"id": athlete[0], "name": "Anna"})
            if (kwargs.get("params") or {}).get("limit") == 1 and kwargs["params"]["newest"] < str(year - 1):
                return _answer([])
            return self.route(method, url, **kwargs)

        def here():
            return IntervalsConnection.objects.get(user=self.member).history_read_at is not None

        request.side_effect = answer
        assert self.post(f"{API}/sync/year/{year}", {}, user=self.member).json()["older"] is True
        assert not here()
        assert self.post(f"{API}/sync/year/{year - 1}", {}, user=self.member).json()["older"] is False
        assert here()
        intervals.connect(self.member, "a new key of the same athlete")
        assert here()
        athlete[0] = "i43"
        intervals.connect(self.member, "another athlete's")
        assert not here()

    @mock.patch("trainer.intervals.requests.request")
    def test_a_ride_read_that_is_the_site_s_own_is_kept_once(self, request):
        request.side_effect = self.route
        site = VirtualRide.objects.create(
            user=self.member, route="center", duration_s=3600, distance_m=30000, power_source="measured",
            finished_at=self.start + datetime.timedelta(seconds=3650),
            started_at=self.start + datetime.timedelta(seconds=60),
        )  # fmt: skip
        self.post(f"{API}/sync/week", {}, user=self.member)
        assert ServiceRide.objects.get(external_id="i1").duplicate_of_ride == site

    @mock.patch("trainer.intervals.requests.request")
    def test_a_workout_goes_to_the_calendar_as_a_zwo_on_its_day_and_comes_back_in_shares(self, request):
        request.side_effect = self.route
        undated = Workout.objects.create(
            owner=self.member, name="Tempo", steps=[{"kind": "power", "min": 20, "pct": 80}]
        )
        refused = self.post(f"{API}/workouts/{undated.pk}/intervals", {}, user=self.member)
        assert refused.status_code == 422 and "date" in refused.json()["detail"]
        # the member's calendar is theirs to fill: their mentor does not send (the maintainer, 2026-12-22)
        refused = self.post(
            f"{API}/workouts/{undated.pk}/intervals?date=2026-12-25&member={self.member.pk}", {}, self.coach
        )
        assert refused.status_code == 403 and not any(call[0] == "POST" for call in self.sent)
        sent = self.post(f"{API}/workouts/{undated.pk}/intervals?date=2026-12-25", {}, user=self.member)
        assert sent.status_code == 200 and sent.json()["date"] == "2026-12-25"
        _method, _url, kwargs = next(call for call in self.sent if call[0] == "POST")
        assert kwargs["params"] == {"upsertOnUid": "true"} and kwargs["json"]["uid"] == str(undated.uid)
        assert "<SteadyState" in kwargs["json"]["file_contents"] and kwargs["json"]["start_date_local"].startswith(
            "2026-12-25"
        )
        assert Workout.objects.get(pk=undated.pk).intervals_event_id == 77
        brought = self.post(f"{API}/intervals/fetch/5?member={self.member.pk}", {}, user=self.coach)
        assert brought.status_code == 201, brought.content
        warm, on, free = brought.json()["steps"]
        assert warm == {"kind": "ramp", "min": 10, "from": {"pct": 50.0}, "to": {"pct": 75.0}}
        assert on == {"kind": "power", "min": 3, "pct": 115.0, "cad": 95, "cues": [{"at_s": 10.0, "text": "Go"}]}
        assert free == {"kind": "free", "min": 5} and brought.json()["date"] == "2026-12-24"
        again = self.post(f"{API}/intervals/fetch/5", {}, user=self.member)
        assert again.json()["id"] == brought.json()["id"]  # brought again: replaced, not doubled
        # sent back, it changes its own event in place: no second one on the calendar (review, cycle 1)
        self.sent.clear()
        back = self.post(f"{API}/workouts/{again.json()['id']}/intervals", {}, user=self.member)
        assert back.status_code == 200 and back.json()["intervals_event_id"] == 5
        assert [call[0] for call in self.sent if "/events" in call[1]] == ["PUT"]

    @mock.patch("trainer.intervals.requests.request")
    def test_a_workout_only_sent_keeps_who_changed_it_last(self, request):
        # (review) a rider who put their mentor's workout on their calendar was told to the mentor as having changed it
        request.side_effect = self.route
        theirs = Workout.objects.create(
            owner=self.member, author=self.coach, changed_by=self.coach, name="Tempo", date=timezone.localdate(),
            steps=[{"kind": "power", "min": 20, "pct": 80}],
        )  # fmt: skip
        sent = self.post(f"{API}/workouts/{theirs.pk}/intervals", {}, user=self.member)
        assert sent.status_code == 200 and sent.json()["intervals_event_id"] == 77
        kept = Workout.objects.get(pk=theirs.pk)
        assert (kept.changed_by, kept.changed_at, kept.intervals_event_id) == (self.coach, theirs.changed_at, 77)

    @mock.patch("trainer.intervals.requests.request")
    def test_a_workout_there_that_cannot_be_brought_says_why_and_not_that_it_is_gone(self, request):
        # (review) planned without steps it stood in the list, and the page said it was no longer there
        request.side_effect = self.route
        answer = self.post(f"{API}/intervals/fetch/6", {}, user=self.member, HTTP_ACCEPT_LANGUAGE="en")
        assert answer.status_code == 422
        assert answer.json()["detail"] == "intervals.icu hands out no steps of this workout"
        assert self.post(f"{API}/intervals/fetch/7", {}, user=self.member).status_code == 404  # gone there

    @mock.patch("trainer.intervals.requests.request")
    def test_a_workout_planned_there_is_read_with_its_steps_and_nothing_is_saved(self, request):
        # issue #800: looked at in the list before it is brought, by the member and by their mentor
        request.side_effect = self.route
        url = f"{API}/intervals/workouts"
        for reader, whose in ((self.member, ""), (self.coach, f"?member={self.member.pk}")):
            answer = self.get(f"{url}/5{whose}", user=reader)
            assert answer.status_code == 200, answer.content
            found = answer.json()
            assert [step["kind"] for step in found["steps"]] == ["ramp", "power", "free"]
            told = [found[key] for key in ("id", "date", "name", "description", "workout_id")]
            assert told == [5, "2026-12-24", "VO2", "Hard", None]
        assert not Workout.objects.exists()
        brought = self.post(f"{API}/intervals/fetch/5", {}, user=self.member).json()
        assert self.get(f"{url}/5", user=self.member).json()["workout_id"] == brought["id"]
        assert self.get(f"{url}/6", user=self.member).status_code == 422  # no steps handed out there
        assert self.get(f"{url}/7", user=self.member).status_code == 404  # gone there
        assert self.get(f"{url}/5?member={self.member.pk}", user=_user("other")).status_code == 404

    @mock.patch("trainer.intervals.requests.request")
    def test_a_workout_its_zwo_cannot_hold_is_refused_saying_why(self, request):
        request.side_effect = self.route
        mixed = Workout.objects.create(
            owner=self.member, name="Mixed", date=timezone.localdate(),
            steps=[{"kind": "power", "min": 5, "w": 150}, {"kind": "power", "min": 3, "pct": 105}],
        )  # fmt: skip
        refused = self.post(f"{API}/workouts/{mixed.pk}/intervals", {}, user=self.member)  # no FTP to turn the shares
        assert refused.status_code == 422 and "FTP" in refused.json()["detail"]

    def test_without_intervals_icu_connected_the_reads_say_so(self):
        other = _user("other")
        answer = self.post(f"{API}/sync/week", {}, user=other)
        assert answer.status_code == 409
