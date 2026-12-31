"""The rides that wait for a service, sent by the site itself (trainer.sending; the maintainer, 2026-12-05): those saved
before the member connected it, those it refused -- tried three times more, then left to "Send again" -- and those
Strava's limits held back past half of any of them; intervals.icu's "wait" holds its rides back too."""

import json
import runpy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import requests
from django.db import connection
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.translation import gettext, ngettext, pgettext

from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from tests.test_virtual_ride_intervals import _connected
from tests.test_virtual_ride_strava import STRAVA_ON, _answer, _connect, _track
from trainer import intervals, limits, secret_box, sending, services, strava, tracks
from trainer.models import (
    IntervalsConnection,
    IntervalsUpload,
    Service,
    ServicePause,
    StravaConnection,
    StravaUpload,
    VirtualRide,
)

ON_ITS_WAY = {"id_str": "991", "status": "Your activity is still being processed."}


def _saved(user, minutes_ago=10, track=True, power_source="measured"):
    """A ride the member saved ``minutes_ago`` -- past the minutes its own saving request has to send it -- its track
    kept as the site keeps it."""
    ride = VirtualRide.objects.create(
        user=user,
        route="center",
        route_name="Center loop",
        duration_s=600,
        distance_m=5000,
        power_source=power_source,
        finished_at=timezone.now() - timedelta(minutes=minutes_ago),
    )
    if track:
        tracks.keep(ride, _track(), [])
    return ride


def _sent_ids(call):
    """The rides an upload mock was asked to send, in order, by their external ids."""
    return [
        int(c.kwargs["data"]["external_id"].rsplit("-", 1)[1])
        for c in call.call_args_list
        if c.args[0] == "POST" and c.args[1] == strava.UPLOADS_URL
    ]


def _limits(usage, limit="600,6000", read_usage="0,0", read_limit="300,3000"):
    answer = _answer(201, ON_ITS_WAY)
    answer.headers = {
        "X-RateLimit-Usage": usage,
        "X-RateLimit-Limit": limit,
        "X-ReadRateLimit-Usage": read_usage,
        "X-ReadRateLimit-Limit": read_limit,
    }
    return answer


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaQueueTests(TestCase):
    def setUp(self):
        self.user = _user("anna")

    @mock.patch("trainer.strava.requests.request")
    def test_a_round_sends_a_connected_member_s_waiting_rides_newest_first(self, call):
        older, newer = _saved(self.user, 30), _saved(self.user, 5)
        _saved(self.user, 1, track=False)  # nothing to send
        _saved(self.user, 2, power_source="demo")  # not a ride to show
        _saved(_user("bob"), 3)  # Strava not connected
        _connect(self.user)
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        self.assertEqual(_sent_ids(call), [newer.pk, older.pk])
        self.assertEqual(set(StravaUpload.objects.values_list("status", flat=True)), {StravaUpload.Status.PROCESSING})

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_saved_this_minute_is_left_to_the_request_that_saved_it(self, call):
        """A round taking a ride its saving request was sending sent it twice (review, 2026-12-06)."""
        _connect(self.user)
        fresh = _saved(self.user, minutes_ago=1)
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        call.assert_not_called()
        VirtualRide.objects.filter(pk=fresh.pk).update(finished_at=timezone.now() - timedelta(minutes=3))
        sending.run_once()
        self.assertEqual(_sent_ids(call), [fresh.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_sent_while_the_round_went_on_is_not_sent_again(self, call):
        _connect(self.user)
        first, second = _saved(self.user, 5), _saved(self.user, 6)

        def answer(method, url, **kwargs):
            # the member's "Send again" sends the second meanwhile
            StravaUpload.objects.update_or_create(ride=second, defaults={"status": StravaUpload.Status.DONE})
            return _answer(201, ON_ITS_WAY)

        call.side_effect = answer
        sending.run_once()
        self.assertEqual(_sent_ids(call), [first.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_an_upload_takes_its_ride_or_leaves_one_on_strava_or_on_its_way(self, call):
        _connect(self.user)
        done, on_its_way, refused = _saved(self.user), _saved(self.user), _saved(self.user)
        StravaUpload.objects.create(ride=done, status=StravaUpload.Status.DONE, activity_id="1")
        StravaUpload.objects.create(ride=on_its_way, status=StravaUpload.Status.PROCESSING, upload_id="2")
        StravaUpload.objects.create(ride=refused, status=StravaUpload.Status.FAILED, error="Strava answered 500")
        call.return_value = _answer(201, ON_ITS_WAY)
        self.assertEqual(strava.upload(done).activity_id, "1")
        self.assertEqual(strava.upload(on_its_way).upload_id, "2")
        self.assertEqual(
            (strava.upload(refused).status, StravaUpload.objects.get(ride=refused).error), ("processing", "")
        )
        self.assertEqual(_sent_ids(call), [refused.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_on_strava_or_on_its_way_there_is_not_sent_again(self, call):
        _connect(self.user)
        done, processing = _saved(self.user), _saved(self.user)
        StravaUpload.objects.create(ride=done, status=StravaUpload.Status.DONE, activity_id="1")
        StravaUpload.objects.create(ride=processing, status=StravaUpload.Status.PROCESSING, upload_id="2")
        sending.run_once()
        call.assert_not_called()

    @mock.patch("trainer.strava.requests.request")
    def test_a_refused_ride_is_tried_three_times_more_then_left_to_send_again(self, call):
        _connect(self.user)
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.FAILED, error="Strava answered 500")
        call.return_value = _answer(500, text="Server error")
        for _ in range(5):
            StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=11))  # its last try a round ago
            sending.run_once()
        self.assertEqual(len(_sent_ids(call)), 3)
        self.assertEqual(StravaUpload.objects.get().retries, 3)
        self.assertEqual(services.sending(self.user)[services.STRAVA]["failed"], 1)
        call.return_value = _answer(201, ON_ITS_WAY)
        with mock.patch("trainer.sending.wake") as woken:
            self.assertTrue(services.again(self.user, services.STRAVA))
        woken.assert_called_once()
        sending.run_once()
        self.assertEqual(StravaUpload.objects.get().status, StravaUpload.Status.PROCESSING)

    @mock.patch("trainer.strava.requests.request")
    def test_a_refused_ride_is_tried_again_a_round_later_not_in_a_burst_of_rounds(self, call):
        """Rounds woken one after another -- members connecting, sending again -- spent a refused ride's three tries in
        a minute of Strava trouble (review, 2026-12-06)."""
        _connect(self.user)
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.FAILED, error="Strava answered 500")
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        call.assert_not_called()
        StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=11))
        sending.run_once()
        self.assertEqual(_sent_ids(call), [ride.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_strava_refuses_after_taking_it_spends_its_tries_too(self, call):
        """Strava mostly takes an upload and refuses it later, in its answer to how it went: the try was never
        counted, and the ride went up every twenty minutes for ever (review, 2026-12-06)."""
        _connect(self.user)
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.FAILED, error="Improperly formatted data")

        def answer(method, url, **kwargs):
            if method == "POST":
                return _answer(201, ON_ITS_WAY)
            return _answer(200, {"id_str": "991", "error": "Improperly formatted data"})

        call.side_effect = answer
        for _ in range(10):
            StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=11))  # a round apart
            sending.run_once()
        record = StravaUpload.objects.get()
        self.assertEqual((len(_sent_ids(call)), record.retries, record.status), (3, 3, StravaUpload.Status.FAILED))

    @mock.patch("trainer.strava.requests.request")  # requests is one module: Strava's calls and intervals.icu's
    def test_a_resend_on_its_way_is_not_taken_for_one_cut_off_and_sent_again(self, call):
        """Taken from a refusal its "Send again" had dated a round back, an upload on its way read as one cut off
        long ago to a round settling meanwhile, which sent it again: a second activity (review, 2026-12-06)."""
        _connect(self.user)
        _connected(self.user)
        ride = _saved(self.user)
        for model in (StravaUpload, IntervalsUpload):
            model.objects.create(ride=ride, status=model.Status.FAILED, error="500")
        services.again_one(ride, services.STRAVA)
        services.again_one(ride, services.INTERVALS)

        def answer(method, url, **kwargs):
            if method == "POST" and url == strava.UPLOADS_URL:
                sending._settle_strava()  # a round settling while the upload is on its way
                strava.upload(ride)  # and a round sending what it found refused
                return _answer(201, ON_ITS_WAY)
            if method == "POST":
                sending._settle_intervals()
                intervals.upload(ride)
                return _answer(201, {"id": "i1", "activities": [{"id": "i1"}]})
            return _answer(200)

        call.side_effect = answer
        strava.upload(ride)
        intervals.upload(ride)
        posts = [c.args[1] for c in call.call_args_list if c.args[0] == "POST"]
        self.assertEqual(sorted(posts), sorted([strava.UPLOADS_URL, f"{intervals.API}/athlete/i42/activities"]))

    @mock.patch("trainer.strava.requests.request")
    def test_connecting_strava_sends_what_was_saved_before_and_tries_the_refused_anew(self, call):
        never, refused = _saved(self.user, 10), _saved(self.user, 20)
        StravaUpload.objects.create(ride=refused, status=StravaUpload.Status.FAILED, retries=3, error="old")
        with mock.patch("trainer.sending.wake") as woken:
            strava.keep(self.user, {"id": 7}, "a", "r", timezone.now() + timedelta(hours=6), "read,activity:write")
        woken.assert_called_once()
        self.assertEqual(StravaUpload.objects.get().retries, 0)
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        self.assertEqual(_sent_ids(call), [never.pk, refused.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_signing_in_again_leaves_the_tries_as_they_were(self, call):
        _connect(self.user)
        refused = _saved(self.user)
        StravaUpload.objects.create(ride=refused, status=StravaUpload.Status.FAILED, retries=3, error="old")
        with mock.patch("trainer.sending.wake"):
            strava.keep(self.user, {"id": 7}, "a", "r", timezone.now() + timedelta(hours=6), "read,activity:write")
        self.assertEqual(StravaUpload.objects.get().retries, 3)

    @mock.patch("trainer.strava.requests.post")  # the first account's grant revoked at Strava
    @mock.patch("trainer.strava.requests.request")
    def test_another_strava_account_gets_the_rides_the_first_never_had(self, call, _revoke):
        _connect(self.user)
        on_the_first, never = _saved(self.user, 10), _saved(self.user, 5)
        StravaUpload.objects.create(ride=on_the_first, status=StravaUpload.Status.DONE, activity_id="1")
        with mock.patch("trainer.sending.wake"):
            strava.keep(self.user, {"id": 8}, "a", "r", timezone.now() + timedelta(hours=6), "read,activity:write")
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        self.assertEqual(_sent_ids(call), [never.pk])

    @mock.patch("trainer.strava.requests.post")  # the first account's grant revoked at Strava
    @mock.patch("trainer.strava.requests.request")
    def test_an_upload_still_processing_stays_the_first_account_s_when_another_is_connected(self, call, _revoke):
        """Asked about with the second account's grant, it would come back unknown and go to that account too
        (review, 2026-12-06)."""
        _connect(self.user)
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.PROCESSING, upload_id="11")
        StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=5))
        with mock.patch("trainer.sending.wake"):
            strava.keep(self.user, {"id": 8}, "a", "r", timezone.now() + timedelta(hours=6), "read,activity:write")
        sending.run_once()
        call.assert_not_called()
        self.assertEqual(StravaUpload.objects.get().status, StravaUpload.Status.DONE)

    @mock.patch("trainer.strava.requests.post")  # the first account's grant revoked at Strava
    @mock.patch("trainer.strava.requests.request")
    def test_an_upload_stays_its_athlete_s_however_the_member_comes_to_another(self, call, _revoke):
        """Disconnected first and then connected as another athlete, the member's uploads still processing were asked
        about with the new grant, came back unknown and went to the new athlete too (review, 2026-12-06)."""
        connection = _connect(self.user)
        sent, cut_off, silent = _saved(self.user), _saved(self.user), _saved(self.user)
        call.return_value = _answer(201, ON_ITS_WAY)
        strava.upload(sent)
        self.assertEqual(StravaUpload.objects.get(ride=sent).athlete_id, 7)
        StravaUpload.objects.create(ride=cut_off, status=StravaUpload.Status.PROCESSING, athlete_id=7)
        StravaUpload.objects.create(ride=silent, status=StravaUpload.Status.PROCESSING, upload_id="13", athlete_id=7)
        StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=5))
        StravaUpload.objects.filter(ride=silent).update(updated_at=timezone.now() - timedelta(days=1, minutes=1))
        connection.delete()
        StravaConnection.objects.create(
            user=self.user,
            athlete_id=8,
            access_token=secret_box.seal("a"),
            refresh_token=secret_box.seal("r"),
            expires_at=timezone.now() + timedelta(hours=5),
        )
        call.reset_mock()
        sending.run_once()
        self.assertEqual([c.args[0] for c in call.call_args_list], [])  # nothing asked with the new grant
        states = dict(StravaUpload.objects.values_list("ride", "status"))
        done, failed = StravaUpload.Status.DONE, StravaUpload.Status.FAILED
        self.assertEqual((states[sent.pk], states[silent.pk], states[cut_off.pk]), (done, done, failed))

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_the_site_cannot_send_is_a_refusal_and_the_round_goes_on(self, call):
        _connect(self.user)
        broken, fine = _saved(self.user, 3), _saved(self.user, 9)
        call.return_value = _answer(201, ON_ITS_WAY)
        real = strava.ride_file

        def build(ride, *args, **kwargs):
            if ride.pk == broken.pk:
                raise ValueError("a point out of its bounds")
            return real(ride, *args, **kwargs)

        with mock.patch("trainer.strava.ride_file", side_effect=build), self.assertLogs("trainer.sending", "ERROR"):
            sending.run_once()
        self.assertEqual(StravaUpload.objects.get(ride=broken).status, StravaUpload.Status.FAILED)
        self.assertEqual(_sent_ids(call), [fine.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_an_upload_cut_off_before_strava_answered_is_sent_again(self, call):
        _connect(self.user)
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.PROCESSING)
        StravaUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=15))
        sending.run_once()
        self.assertEqual(StravaUpload.objects.get().status, StravaUpload.Status.FAILED)
        call.return_value = _answer(201, {"id_str": "992", "error": "duplicate of activity 4242"})
        sending.run_once()  # Strava had it: the copy it names is the ride's
        record = StravaUpload.objects.get()
        self.assertEqual((record.status, record.activity_id), (StravaUpload.Status.DONE, "4242"))

    @mock.patch("trainer.strava.requests.request")
    def test_a_round_asks_strava_about_uploads_no_page_asks_about_any_more(self, call):
        _connect(self.user)
        old, fresh = _saved(self.user), _saved(self.user)
        StravaUpload.objects.create(ride=old, status=StravaUpload.Status.PROCESSING, upload_id="11")
        StravaUpload.objects.create(ride=fresh, status=StravaUpload.Status.PROCESSING, upload_id="12")
        StravaUpload.objects.filter(ride=old).update(updated_at=timezone.now() - timedelta(minutes=2))
        call.return_value = _answer(200, {"id_str": "11", "activity_id": 77})
        sending.run_once()
        self.assertEqual([c.args for c in call.call_args_list], [("GET", f"{strava.UPLOADS_URL}/11")])
        self.assertEqual(StravaUpload.objects.get(ride=old).activity_id, "77")

    @mock.patch("trainer.intervals.requests.request")
    @mock.patch("trainer.strava.requests.request")
    def test_without_the_site_s_key_a_round_leaves_the_services_and_their_connections_alone(self, call, icu):
        """The key gone from the settings, a grant the site cannot read was dropped as revoked: every member with a
        ride waiting lost their connections at the first round (review, 2026-12-06)."""
        _connect(self.user)
        _connected(self.user)
        ride = _saved(self.user)
        with override_settings(INTEGRATIONS_ENCRYPTION_KEY=""):
            sending.run_once()
            self.assertIsNone(services.queued(ride, services.STRAVA))
        call.assert_not_called()
        icu.assert_not_called()
        self.assertTrue(StravaConnection.objects.filter(user=self.user).exists())
        self.assertTrue(IntervalsConnection.objects.filter(user=self.user).exists())
        self.assertFalse(StravaUpload.objects.exists() or IntervalsUpload.objects.exists())

    @mock.patch("trainer.intervals.requests.request")
    def test_a_step_that_fails_stops_none_of_the_others(self, icu):
        _connected(self.user)
        ride = _saved(self.user)
        icu.side_effect = lambda method, url, **kwargs: (
            _answer(201, {"id": "i9876", "activities": [{"id": "i9876"}]}) if method == "POST" else _answer(200)
        )
        with (
            mock.patch("trainer.sending._settle_strava", side_effect=RuntimeError("an answer the site cannot read")),
            self.assertLogs("trainer.sending", "ERROR"),
        ):
            sending.run_once()
        self.assertEqual(IntervalsUpload.objects.get(ride=ride).status, IntervalsUpload.Status.DONE)

    @mock.patch("trainer.strava.requests.request")
    def test_an_upload_strava_no_longer_knows_or_says_nothing_of_for_a_day_is_asked_about_no_more(self, call):
        """A status Strava never answered was asked every round for ever, the read limit spent (review, 2026-12-06):
        a refusal now, sent again a round later -- where Strava has it, it names the activity."""
        _connect(self.user)
        unknown, silent = _saved(self.user), _saved(self.user)
        StravaUpload.objects.create(ride=unknown, status=StravaUpload.Status.PROCESSING, upload_id="11")
        StravaUpload.objects.create(ride=silent, status=StravaUpload.Status.PROCESSING, upload_id="12")
        StravaUpload.objects.filter(ride=unknown).update(updated_at=timezone.now() - timedelta(minutes=2))
        StravaUpload.objects.filter(ride=silent).update(updated_at=timezone.now() - timedelta(days=1, minutes=1))
        call.return_value = _answer(404)
        sending.run_once()
        self.assertEqual([c.args for c in call.call_args_list], [("GET", f"{strava.UPLOADS_URL}/11")])
        self.assertEqual(set(StravaUpload.objects.values_list("status", flat=True)), {StravaUpload.Status.FAILED})

    @mock.patch("trainer.strava.requests.request")
    def test_strava_saying_still_processing_leaves_the_upload_s_day_running(self, call):
        """Each "still processing" saved the record anew, so a day of Strava saying nothing more never ran out
        (review, 2026-12-06)."""
        _connect(self.user)
        StravaUpload.objects.create(ride=_saved(self.user), status=StravaUpload.Status.PROCESSING, upload_id="11")
        sent_at = timezone.now() - timedelta(hours=23)
        StravaUpload.objects.update(updated_at=sent_at)
        call.return_value = _answer(200, {"id_str": "11", "status": "Your activity is still being processed."})
        sending.run_once()
        self.assertEqual(call.call_count, 1)
        self.assertEqual(StravaUpload.objects.get().updated_at, sent_at)

    @mock.patch("trainer.strava.requests.request")
    def test_a_proxy_s_page_in_place_of_strava_s_answer_is_a_refusal_or_a_wait_and_alarms_nobody(self, call):
        """It is not JSON, and read as such it crashed the ride's operations and the round: the admins were mailed."""
        _connect(self.user)
        ride = _saved(self.user)
        page = call.return_value = _answer(201)
        page.json.side_effect = requests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
        with self.assertNoLogs("trainer.sending", "WARNING"):
            sending.run_once()
        upload = StravaUpload.objects.get()
        self.assertEqual((upload.status, upload.error), (StravaUpload.Status.FAILED, "Strava answered without JSON"))
        sent_at = timezone.now() - timedelta(hours=1)
        StravaUpload.objects.update(status=StravaUpload.Status.PROCESSING, upload_id="11", updated_at=sent_at)
        page.status_code = 200
        self.client.force_login(self.user)
        with self.assertNoLogs("trainer.sending", "WARNING"):
            sending.run_once()
            for ask in (self.client.get, self.client.post):
                answer = ask(f"{API}/rides/{ride.pk}/strava")
                self.assertEqual((answer.status_code, answer.json()["status"]), (200, "processing"))
        self.assertEqual(call.call_count, 4)
        self.assertEqual(StravaUpload.objects.get().updated_at, sent_at)


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaLimitsTests(MemberClientMixin, TestCase):
    """Past half of any of Strava's limits the rides wait for its window to start anew (the maintainer, 2026-12-05)."""

    NOON = datetime(2026, 12, 6, 12, 7, 30, tzinfo=UTC)

    def setUp(self):
        self.user = _user("anna")
        _connect(self.user)

    def noted(self, **headers):
        with mock.patch("django.utils.timezone.now", return_value=self.NOON):
            limits.note_strava(_limits(**headers).headers)
        pause = ServicePause.objects.filter(service=Service.STRAVA).first()
        return pause.until if pause else None

    def test_past_half_of_a_quarter_of_an_hour_the_rides_wait_for_the_next_quarter(self):
        self.assertEqual(self.noted(usage="301,1000"), datetime(2026, 12, 6, 12, 15, tzinfo=UTC))

    def test_past_half_of_a_day_they_wait_for_midnight_utc(self):
        self.assertEqual(self.noted(usage="10,3001"), datetime(2026, 12, 7, tzinfo=UTC))

    def test_the_read_limit_counts_as_much(self):
        self.assertEqual(self.noted(usage="10,10", read_usage="151,200"), datetime(2026, 12, 6, 12, 15, tzinfo=UTC))

    def test_half_and_less_and_what_is_not_a_count_hold_nothing(self):
        self.assertIsNone(self.noted(usage="300,3000", read_usage="150,1500"))
        self.assertIsNone(self.noted(usage="lots", limit="600"))

    def test_a_longer_pause_stands_against_a_shorter_one(self):
        self.noted(usage="10,3001")
        self.assertEqual(self.noted(usage="301,1000"), datetime(2026, 12, 7, tzinfo=UTC))

    @mock.patch("trainer.strava.requests.request")
    def test_while_strava_waits_a_saved_ride_is_queued_and_sent_once_it_may(self, call):
        until = (timezone.now() + timedelta(minutes=9)).replace(microsecond=0)  # the API says milliseconds
        limits.pause(Service.STRAVA, until)
        saved = self.post(self.member(self.user), "/rides", _ride(track=_track()))
        self.assertEqual(saved.json()["strava"]["status"], services.QUEUED)
        self.assertEqual(datetime.fromisoformat(saved.json()["strava"]["resume_at"]), until)
        ride = VirtualRide.objects.get()
        status = self.member(self.user).get(f"{API}/rides/{ride.pk}/strava").json()
        self.assertEqual(status["status"], services.QUEUED)
        sending.run_once()
        call.assert_not_called()
        ServicePause.objects.update(until=timezone.now() - timedelta(seconds=1))
        call.return_value = _answer(201, ON_ITS_WAY)
        VirtualRide.objects.update(finished_at=timezone.now() - timedelta(minutes=3))  # past its request's minutes
        sending.run_once()
        self.assertEqual(_sent_ids(call), [ride.pk])

    @override_settings(SITE_BASE_URL="https://ride.test", ORGANIZATION_SHORT_NAME="UBT")
    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_sent_later_speaks_the_language_of_the_page_it_was_saved_on(self, call):
        """Sent by a round, a ride's invitation came in the site's default language whatever page it was saved on
        (review, 2026-12-06)."""
        limits.pause(Service.STRAVA, timezone.now() + timedelta(minutes=5))  # held back as it is saved
        saved = self.member(self.user).post(
            f"{API}/rides",
            json.dumps(_ride(track=_track())),
            content_type="application/json",
            HTTP_X_PAGE_LANGUAGE="en",
        )
        self.assertEqual(saved.json()["strava"]["status"], services.QUEUED)
        ServicePause.objects.all().delete()
        VirtualRide.objects.update(finished_at=timezone.now() - timedelta(minutes=3))
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        with translation.override("en"):
            words = gettext("Ride with %(club)s!") % {"club": "UBT"}
        self.assertEqual(call.call_args.kwargs["data"]["description"], f"{words}\nhttps://ride.test/en/virtual-ride/")

    @mock.patch("trainer.strava.requests.request")
    def test_send_again_on_the_results_while_strava_waits_puts_a_given_up_ride_back_in_line(self, call):
        """Answered "queued" while Strava waited, a ride the rounds had given up on never went (review, 2026-12-06)."""
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.FAILED, retries=3, error="500")
        limits.pause(Service.STRAVA, timezone.now() + timedelta(minutes=5))
        answer = self.member(self.user).post(f"{API}/rides/{ride.pk}/strava").json()
        self.assertEqual(answer["status"], services.QUEUED)
        ServicePause.objects.all().delete()
        call.return_value = _answer(201, ON_ITS_WAY)
        sending.run_once()
        self.assertEqual(_sent_ids(call), [ride.pk])

    @mock.patch("trainer.strava.requests.request")
    def test_an_answer_past_half_stops_the_round_there(self, call):
        first, second = _saved(self.user, 3), _saved(self.user, 4)
        call.return_value = _limits(usage="301,1000")
        sending.run_once()
        self.assertEqual(_sent_ids(call), [first.pk])
        self.assertFalse(StravaUpload.objects.filter(ride=second).exists())

    @mock.patch("trainer.strava.requests.request")
    def test_while_strava_waits_no_one_asks_it_how_an_upload_went(self, call):
        ride = _saved(self.user)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.PROCESSING, upload_id="11")
        limits.pause(Service.STRAVA, timezone.now() + timedelta(minutes=5))
        self.assertEqual(self.member(self.user).get(f"{API}/rides/{ride.pk}/strava").json()["status"], "processing")
        call.assert_not_called()


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class IntervalsQueueTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")

    @mock.patch("trainer.intervals.requests.request")
    def test_connecting_intervals_icu_sends_the_rides_saved_before(self, call):
        ride = _saved(self.user)
        call.side_effect = [
            _answer(200, {"id": "i42", "name": "Anna R"}),
            _answer(201, {"id": "i9876", "activities": [{"id": "i9876"}]}),
            _answer(200),
        ]
        with mock.patch("trainer.sending.wake") as woken:
            intervals.connect(self.user, "a-key")
        woken.assert_called_once()
        sending.run_once()
        self.assertEqual(IntervalsUpload.objects.get(ride=ride).status, IntervalsUpload.Status.DONE)

    @mock.patch("trainer.intervals.requests.request")
    def test_a_ride_on_its_way_to_intervals_icu_is_not_sent_by_a_second_sender(self, call):
        """A round and the results' "Send again" sent one ride at once: two activities (review, 2026-12-06)."""
        _connected(self.user)
        on_its_way, refused = _saved(self.user), _saved(self.user)
        IntervalsUpload.objects.create(ride=on_its_way, status=IntervalsUpload.Status.SENDING)
        IntervalsUpload.objects.create(ride=refused, status=IntervalsUpload.Status.FAILED, error="500")
        call.side_effect = [_answer(201, {"id": "i1", "activities": [{"id": "i1"}]}), _answer(200)]
        self.assertEqual(intervals.upload(on_its_way).status, IntervalsUpload.Status.SENDING)
        self.assertEqual(intervals.upload(refused).status, IntervalsUpload.Status.DONE)
        self.assertEqual(call.call_count, 2)  # the refused one's upload and its marking, nothing for the other
        status = self.member(self.user).get(f"{API}/rides/{on_its_way.pk}/intervals").json()["status"]
        self.assertEqual(status, services.QUEUED)

    @mock.patch("trainer.intervals.requests.request")
    def test_a_wait_gives_the_ride_back_as_it_was_and_a_cut_off_send_is_sent_again(self, call):
        _connected(self.user)
        never, refused, cut_off = _saved(self.user), _saved(self.user), _saved(self.user)
        IntervalsUpload.objects.create(ride=refused, status=IntervalsUpload.Status.FAILED, error="500", retries=2)
        IntervalsUpload.objects.create(ride=cut_off, status=IntervalsUpload.Status.SENDING)
        IntervalsUpload.objects.filter(ride=cut_off).update(updated_at=timezone.now() - timedelta(minutes=2))
        call.return_value = _answer(429)
        self.assertIsNone(intervals.upload(never))
        ServicePause.objects.all().delete()
        self.assertIsNone(intervals.upload(refused))
        self.assertFalse(IntervalsUpload.objects.filter(ride=never).exists())
        kept = IntervalsUpload.objects.get(ride=refused)
        self.assertEqual((kept.status, kept.retries), (IntervalsUpload.Status.FAILED, 2))
        sending._settle_intervals()
        self.assertEqual(IntervalsUpload.objects.get(ride=cut_off).status, IntervalsUpload.Status.FAILED)

    @mock.patch("trainer.intervals.requests.request")
    def test_a_ride_another_sender_let_go_of_meanwhile_waits_with_the_others(self, call):
        """Its claim let go between the two looks -- intervals.icu asked the other sender to wait -- the ride raised a
        server error here (review, 2026-12-06)."""
        _connected(self.user)
        ride = _saved(self.user)
        with mock.patch("trainer.intervals._take", return_value=None):
            self.assertIsNone(intervals.upload(ride))
        call.assert_not_called()

    @mock.patch("trainer.intervals.requests.request")
    def test_asked_to_wait_spends_none_of_a_refused_ride_s_tries(self, call):
        """A try was counted before the call: three rounds of "too many requests" gave up a ride intervals.icu never
        refused again (review, 2026-12-06)."""
        _connected(self.user)
        IntervalsUpload.objects.create(ride=_saved(self.user), status=IntervalsUpload.Status.FAILED, error="500")
        IntervalsUpload.objects.update(updated_at=timezone.now() - timedelta(minutes=11))  # its last try a round ago
        call.return_value = _answer(429)
        sending.run_once()
        self.assertEqual((IntervalsUpload.objects.get().retries, call.call_count), (0, 1))

    @mock.patch("trainer.intervals.requests.request")
    def test_too_many_requests_holds_its_rides_back_till_the_next_round_unrefused(self, call):
        _connected(self.user)
        call.return_value = _answer(429)
        saved = self.post(self.member(self.user), "/rides", _ride(track=_track()))
        self.assertEqual(saved.json()["intervals"]["status"], services.QUEUED)
        self.assertFalse(IntervalsUpload.objects.exists())
        until = limits.paused_until(Service.INTERVALS)
        self.assertIsNotNone(until)
        sending.run_once()
        self.assertEqual(call.call_count, 1)  # not asked again while it waits


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class SendingApiTests(MemberClientMixin, TestCase):
    """What the profile's card says, through /api/v1/ too: what goes on connecting, what waits, "Send again"."""

    def setUp(self):
        self.user = _user("anna")
        self.client_m = self.member(self.user)

    def services(self):
        return self.client_m.get(f"{API}/services").json()["strava"]

    def test_before_connecting_it_says_how_many_rides_go_then(self):
        _saved(self.user)
        _saved(self.user, track=False)
        self.assertEqual((self.services()["connected"], self.services()["on_connect"]), (False, 1))

    def test_once_connected_it_says_what_waits_what_was_given_up_and_until_when_strava_waits(self):
        _connect(self.user)
        _saved(self.user)
        given_up = _saved(self.user)
        StravaUpload.objects.create(ride=given_up, status=StravaUpload.Status.FAILED, retries=3)
        until = (timezone.now() + timedelta(minutes=4)).replace(microsecond=0)
        limits.pause(Service.STRAVA, until)
        state = self.services()
        self.assertEqual((state["on_connect"], state["waiting"], state["failed"]), (0, 1, 1))
        self.assertEqual(datetime.fromisoformat(state["paused_until"]), until)

    def test_send_again_gives_the_refused_rides_their_tries_anew(self):
        _connect(self.user)
        StravaUpload.objects.create(ride=_saved(self.user), status=StravaUpload.Status.FAILED, retries=3)
        with mock.patch("trainer.sending.wake") as woken:
            answer = self.client_m.post(f"{API}/services/strava/resend")
        self.assertEqual(answer.status_code, 200)
        self.assertEqual((answer.json()["strava"]["waiting"], answer.json()["strava"]["failed"]), (1, 0))
        woken.assert_called_once()

    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
    def test_send_again_is_taken_once_a_minute(self):
        """Each "Send again" starts a round that builds and sends the member's rides anew (review, 2026-12-06)."""
        _connect(self.user)
        with mock.patch("trainer.sending.wake") as woken:
            self.assertEqual(self.client_m.post(f"{API}/services/strava/resend").status_code, 200)
            self.assertEqual(self.client_m.post(f"{API}/services/strava/resend").status_code, 429)
            card = self.client_m.post(reverse("virtual_ride_services_resend", args=["strava"]), follow=True)
        woken.assert_called_once()
        with translation.override("ru"):
            self.assertContains(card, gettext("Your rides are on their way already: send them again in a minute."))

    def test_send_again_needs_the_service_connected_and_named(self):
        self.assertEqual(self.client_m.post(f"{API}/services/strava/resend").status_code, 409)
        self.assertEqual(self.client_m.post(f"{API}/services/garmin/resend").status_code, 422)

    def test_a_ride_not_sent_yet_is_queued_for_a_connected_strava_and_unknown_otherwise(self):
        ride = _saved(self.user)
        self.assertEqual(self.client_m.get(f"{API}/rides/{ride.pk}/strava").status_code, 404)
        _connect(self.user)
        self.assertEqual(self.client_m.get(f"{API}/rides/{ride.pk}/strava").json()["status"], services.QUEUED)
        self.assertEqual(self.client_m.get(f"{API}/rides/{ride.pk}/intervals").status_code, 404)


class BackgroundThreadTests(TestCase):
    def test_the_thread_starts_once_a_process_and_a_wake_up_brings_a_round_now(self):
        with mock.patch("trainer.sending._running", False), mock.patch("trainer.sending.threading.Thread") as thread:
            self.assertTrue(sending.start())
            self.assertFalse(sending.start())
        thread.assert_called_once()
        sending._wake.clear()
        sending.wake()
        self.assertTrue(sending._wake.is_set())
        sending._wake.clear()

    def test_a_round_that_fails_is_logged_and_the_next_one_comes(self):
        rounds = []

        def run_once():
            rounds.append(1)
            if len(rounds) == 1:
                raise RuntimeError("a database gone")

        waits = iter([True, StopIteration])

        def wait(timeout):
            step = next(waits)
            if step is StopIteration:
                raise KeyboardInterrupt  # out of the endless loop
            return step

        with (
            mock.patch("trainer.sending.run_once", side_effect=run_once),
            # the lock is the next test's: here, within the test's transaction, a round's closing of old connections
            # would close this one
            mock.patch("trainer.sending._alone", return_value=True),
            mock.patch("trainer.sending._let_go"),
            mock.patch.object(sending._wake, "wait", side_effect=wait),
            self.assertLogs("trainer.sending", "ERROR"),
            self.assertRaises(KeyboardInterrupt),
        ):
            sending._rounds()
        self.assertEqual(len(rounds), 2)

    def test_a_round_goes_only_where_no_other_process_holds_the_rounds(self):
        """Two gunicorn workers sent the same rides at once (review, 2026-12-06): a round takes Postgres's lock."""
        other = connection.copy()
        try:
            with other.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", [sending._LOCK])
            self.assertFalse(sending._alone())
            with other.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [sending._LOCK])
            self.assertTrue(sending._alone())
            sending._let_go()
        finally:
            other.close()
        with (
            mock.patch("trainer.sending._alone", return_value=False),
            mock.patch("trainer.sending.run_once") as run_once,
            mock.patch.object(sending._wake, "wait", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            sending._rounds()
        run_once.assert_not_called()

    def test_gunicorn_starts_it_as_its_worker_begins(self):
        config = runpy.run_path(str(Path(__file__).resolve().parent.parent / "gunicorn.conf.py"))
        with mock.patch("trainer.sending.start") as start, mock.patch("tracking.recount.start") as tracks:
            config["post_worker_init"](None)
        start.assert_called_once()
        tracks.assert_called_once()  # timing by tracks' own thread (issue #447), never a real one in a test
        self.assertEqual(config["threads"], 4)


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class CardTests(TestCase):
    """The card of connected services says what waits for each, "Send again" beside (the maintainer, 2026-12-05)."""

    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)

    def card(self):
        return self.client.get(reverse("account_profile")).content.decode()

    @staticmethod
    def said(singular, plural, count):
        with translation.override("ru"):  # the page's language: its address names none
            return ngettext(singular, plural, count) % {"counter": count}

    def test_before_connecting_strava_it_says_how_many_rides_go_there_then(self):
        _saved(self.user)
        _saved(self.user)
        _saved(self.user, track=False)
        words = self.said(
            "Once connected, it gets %(counter)s ride saved here.",
            "Once connected, it gets %(counter)s rides saved here.",
            2,
        )
        self.assertIn(words, self.card())

    def test_connected_it_says_what_waits_and_what_was_refused_with_send_again(self):
        _connect(self.user)
        _saved(self.user)
        StravaUpload.objects.create(ride=_saved(self.user), status=StravaUpload.Status.FAILED, retries=3)
        html = self.card()
        self.assertIn(self.said("%(counter)s ride waits to be sent.", "%(counter)s rides wait to be sent.", 1), html)
        self.assertIn(self.said("%(counter)s ride could not be sent.", "%(counter)s rides could not be sent.", 1), html)
        self.assertIn(f'action="{reverse("virtual_ride_services_resend", args=["strava"])}"', html)
        with translation.override("ru"):
            self.assertIn(pgettext("rides to a service", "Send again"), html)

    def test_while_the_limit_holds_the_rides_it_says_until_when_and_offers_no_button(self):
        # at 11:00 in Almaty, both clocks -- timezone.now() and the template's {% now %}, which reads datetime.now: run
        # in a day's last 7 minutes, the pause ran into the next day and the card rightly named it (CI, 2026-12-06)
        morning = datetime(2026, 12, 6, 6, 0, tzinfo=UTC)
        clock = type("Clock", (datetime,), {"now": classmethod(lambda cls, tz=None: morning.astimezone(tz))})
        until = morning + timedelta(minutes=7)
        with (
            mock.patch("django.utils.timezone.now", return_value=morning),
            mock.patch("django.template.defaulttags.datetime", clock),
        ):
            _connect(self.user)
            _saved(self.user)
            limits.pause(Service.STRAVA, until)
            html = self.card()
        with translation.override("ru"):
            words = gettext("Sending is paused by the service's request limit until %(time)s.")
        self.assertIn(words % {"time": timezone.localtime(until).strftime("%H:%M")}, html)
        self.assertNotIn(reverse("virtual_ride_services_resend", args=["strava"]), html)

    def test_a_pause_into_another_day_names_its_day(self):
        """A day's limit ends at midnight UTC: "until 05:00" said nothing of its being the next day (review,
        2026-12-06)."""
        _connect(self.user)
        _saved(self.user)
        until = timezone.now() + timedelta(days=1)
        limits.pause(Service.STRAVA, until)
        with translation.override("ru"):
            words = gettext("Sending is paused by the service's request limit until %(time)s.")
            when = date_format(timezone.localtime(until), "j E H:i")
        self.assertIn(words % {"time": when}, self.card())

    def test_send_again_gives_the_refused_their_tries_and_goes_back_to_the_card(self):
        _connect(self.user)
        StravaUpload.objects.create(ride=_saved(self.user), status=StravaUpload.Status.FAILED, retries=3)
        with mock.patch("trainer.sending.wake") as woken:
            answer = self.client.post(reverse("virtual_ride_services_resend", args=["strava"]))
        self.assertRedirects(answer, f"{reverse('account_profile')}#service-strava", fetch_redirect_response=False)
        self.assertEqual(StravaUpload.objects.get().retries, 0)
        woken.assert_called_once()

    def test_send_again_without_the_service_says_to_connect_it_and_an_unknown_one_is_not_found(self):
        answer = self.client.post(reverse("virtual_ride_services_resend", args=["intervals"]), follow=True)
        with translation.override("ru"):
            self.assertContains(answer, gettext("Connect the service in your profile first"))
        self.assertEqual(self.client.post(reverse("virtual_ride_services_resend", args=["garmin"])).status_code, 404)
        self.assertEqual(self.client.get(reverse("virtual_ride_services_resend", args=["strava"])).status_code, 405)
