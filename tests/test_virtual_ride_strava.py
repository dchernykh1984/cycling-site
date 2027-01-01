"""Virtual rides sent to Strava as Virtual Ride activities: the grant, the track, the upload, the profile."""

import itertools
import json
import sys
from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import requests
from allauth.socialaccount.models import SocialAccount, SocialLogin, SocialToken
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.messages import get_messages
from django.core import checks
from django.db import connection as db
from django.db.migrations.executor import MigrationExecutor
from django.test import Client, RequestFactory, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from django.views.debug import ExceptionReporter

from accounts.adapters import SocialAccountAdapter
from accounts.models import User
from calendar_app.models import Competition
from tests.language_urls import in_language
from tests.test_ride_invitation import _wind
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer import fit, secret_box, strava, tracks
from trainer.models import GroupRide, GroupRideMember, RideTrack, StravaConnection, StravaUpload, VirtualRide

STRAVA_ON = {
    **settings.SOCIALACCOUNT_PROVIDERS,
    "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "65938", "secret": "s3cret"}},
}
# What an error report must never show; up here, apart from the source lines a report quotes around a frame
ACCESS, REFRESH = "tok-acc-5e1f", "tok-ref-9a2b"


def _track(n=3):
    """A few seconds along the central loop: [t, lat, lon, ele, distance, speed, power, cadence, pulse]."""
    return [
        [i, 43.2402 + i * 0.0001, 76.9290 + i * 0.0001, 832 + i, i * 8.0, 8.0, 200 + i, 88, 0 if i else 140]
        for i in range(n)
    ]


def _answer(status, body=None, text=""):
    response = mock.Mock(status_code=status, text=text)
    response.json.return_value = body or {}
    return response


def _connect(user, expires_in=timedelta(hours=5)):
    return StravaConnection.objects.create(
        user=user,
        athlete_id=7,
        athlete_name="Anna R",
        access_token=secret_box.seal("access"),
        refresh_token=secret_box.seal("refresh"),
        expires_at=timezone.now() + expires_in,
    )


def _tokens(connection):
    connection.refresh_from_db()
    return secret_box.open_sealed(connection.access_token), secret_box.open_sealed(connection.refresh_token)


ATHLETE = {"id": 7, "firstname": "Anna", "lastname": "R"}
# everything the site does with Strava, which signing in and connecting both ask for (the maintainer, 2026-12-05)
EVERYTHING = "read,activity:write,activity:read_all"


def _linked(user, athlete=ATHLETE):
    """The member signs in with Strava as ``athlete``."""
    return SocialAccount.objects.create(user=user, provider="strava", uid=str(athlete["id"]), extra_data=athlete)


def _json(body):
    return mock.Mock(
        status_code=200,
        headers={"content-type": "application/json"},
        text=json.dumps(body),
        content=b"",
        json=lambda: body,
    )


class _StravaAnswers:
    """Strava's side of allauth's round trip: the code traded for tokens, then whose they are."""

    def __init__(self, athlete):
        later = timezone.now() + timedelta(hours=6)
        self.tokens = {
            "access_token": ACCESS,
            "refresh_token": REFRESH,
            "expires_in": 21600,
            "expires_at": int(later.timestamp()),
        }
        self.athlete = athlete

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def request(self, method, url, **kwargs):
        return _json(self.tokens)

    def get(self, url, **kwargs):
        return _json(self.athlete)


def _way_back(client, started, scope, athlete=ATHLETE):
    """Strava sends the browser back with what its page allowed; allauth trades the code, Strava's answers stood in."""
    state = parse_qs(urlsplit(started["Location"]).query)["state"][0]
    with mock.patch.object(SocialAccountAdapter, "get_requests_session", return_value=_StravaAnswers(athlete)):
        return client.get("/accounts/strava/login/callback/", {"state": state, "code": "c", "scope": scope})


def _connecting(client, scope, athlete=ATHLETE, **start):
    """Connecting Strava as a browser does it: the site's button, then Strava's page answered with ``scope``."""
    return _way_back(client, client.get(reverse("virtual_ride_strava_connect"), start), scope, athlete)


def _signing_in(client, scope, athlete=ATHLETE):
    """Signing in with Strava as a browser does it: the sign-in page's button, then Strava's page."""
    return _way_back(
        client, client.post(in_language("/accounts/strava/login/", "en"), {"process": "login"}), scope, athlete
    )


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaUploadTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client_m = self.member(self.user)

    def save(self, **overrides):
        return self.post(self.client_m, "/rides", _ride(track=_track(), **overrides))

    @mock.patch("trainer.strava.requests.request")
    def test_a_connected_member_s_ride_goes_to_strava_as_a_virtual_ride(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        saved = self.save()
        self.assertEqual(saved.status_code, 201)
        self.assertEqual(saved.json()["strava"]["status"], "processing")
        method, url = call.call_args.args
        sent = call.call_args.kwargs
        self.assertEqual((method, url), ("POST", strava.UPLOADS_URL))
        self.assertEqual(sent["data"]["sport_type"], "VirtualRide")
        self.assertEqual(sent["data"]["data_type"], "fit")
        self.assertEqual(sent["headers"]["Authorization"], "Bearer access")
        ride = VirtualRide.objects.get()
        self.assertEqual(sent["data"]["external_id"], f"universalbicycle-virtual-ride-{ride.pk}")
        self.assertEqual(tracks.of(ride)[0], tracks.canonical(_track()))  # to the precision the page writes
        self.assertEqual(ride.strava.upload_id, "991")

    @override_settings(SITE_BASE_URL="https://ride.test", ORGANIZATION_SHORT_NAME="UBT")
    @mock.patch("trainer.strava.requests.request")
    def test_the_activity_invites_to_ride_here_in_the_rider_s_language(self, call):
        _connect(self.user)
        User.objects.filter(pk=self.user.pk).update(preferred_language="kk")
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        self.save()
        with translation_override("kk"):
            words = gettext("Ride with %(club)s!") % {"club": "UBT"}
        self.assertEqual(call.call_args.kwargs["data"]["description"], f"{words}\nhttps://ride.test/kk/virtual-ride/")

    @mock.patch("trainer.strava.requests.request")
    def test_the_activity_is_named_after_the_ride_s_event_else_its_route(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        self.save()
        self.assertEqual(call.call_args.kwargs["data"]["name"], "Center loop")
        event = Competition.objects.create(
            title_ru="Night race", date_start=timezone.localdate(), status=Competition.Status.APPROVED
        )
        group = GroupRide.objects.create(route="center", host=_user("host"), start_at=timezone.now(), competition=event)
        GroupRideMember.objects.create(group=group, user=self.user)
        self.save(group_id=group.pk)
        self.assertEqual(call.call_args.kwargs["data"]["name"], "Night race")

    @override_settings(SITE_BASE_URL="https://ride.test", ORGANIZATION_SHORT_NAME="UBT")
    @mock.patch("trainer.strava.requests.request")
    def test_without_a_choice_in_the_profile_the_page_s_language_invites(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        for page, chosen, said in (("kk", "", "kk"), ("kk", "en", "en"), ("xx", "", "ru")):
            User.objects.filter(pk=self.user.pk).update(preferred_language=chosen)
            self.client_m.post(
                f"{API}/rides",
                data=json.dumps(_ride(track=_track())),
                content_type="application/json",
                HTTP_X_PAGE_LANGUAGE=page,
            )
            with translation_override(said):
                words = gettext("Ride with %(club)s!") % {"club": "UBT"}
            description = call.call_args.kwargs["data"]["description"]
            self.assertEqual(description, f"{words}\nhttps://ride.test/{said}/virtual-ride/", (page, chosen))

    @override_settings(SITE_BASE_URL="https://ride.test", ORGANIZATION_SHORT_NAME="UBT")
    @mock.patch("trainer.strava.requests.request")
    def test_the_wind_a_rider_turned_on_closes_the_description(self, call):
        # Strava takes no weather with an activity: its own weather block comes from a weather service
        _connect(self.user)
        User.objects.filter(pk=self.user.pk).update(preferred_language="en")
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        self.save(wind_ms=4, wind_from_deg=270)
        wind = _wind("en", 4, 14, "from the west")
        with translation_override("en"):
            words = gettext("Ride with %(club)s!") % {"club": "UBT"}
        description = call.call_args.kwargs["data"]["description"]
        self.assertEqual(description, f"{words}\nhttps://ride.test/en/virtual-ride/\n{wind}")

    @override_settings(SITE_BASE_URL="https://ride.test", ORGANIZATION_SHORT_NAME="UBT")
    @mock.patch("trainer.strava.requests.request")
    def test_a_group_ride_or_race_takes_its_host_s_wind_whatever_the_member_s_page_sent(self, call):
        _connect(self.user)
        User.objects.filter(pk=self.user.pk).update(preferred_language="en")
        call.return_value = _answer(201, {"id_str": "991", "status": "Your activity is still being processed."})
        host = _user("host")
        wind = _wind("en", 6, 22, "from the east")
        with translation_override("en"):
            words = gettext("Ride with %(club)s!") % {"club": "UBT"}
        page = "https://ride.test/en/virtual-ride/"
        for kind in GroupRide.Kind:
            for host_wind, page_wind, said in ((6, 0, f"{words}\n{page}\n{wind}"), (0, 5, f"{words}\n{page}")):
                group = GroupRide.objects.create(
                    route="center", kind=kind, host=host, start_at=timezone.now(), wind_ms=host_wind, wind_from_deg=90
                )
                GroupRideMember.objects.create(group=group, user=self.user)
                self.save(group_id=group.pk, wind_ms=page_wind, wind_from_deg=0)
                description = call.call_args.kwargs["data"]["description"]
                self.assertEqual(description, said, (kind, host_wind, page_wind))

    @mock.patch("trainer.strava.requests.request")
    def test_demo_rides_and_members_without_strava_send_nothing(self, call):
        self.assertIsNone(self.save().json()["strava"])  # not connected: the track is kept for later
        self.assertEqual(RideTrack.objects.count(), 1)
        _connect(self.user)
        self.assertIsNone(self.save(power_source="demo").json()["strava"])
        call.assert_not_called()

    def test_a_track_point_out_of_its_bounds_or_shape_is_refused(self):
        for bad in (
            [[0, 95, 76.9, 800, 0, 8, 200, 88, 140]],
            [[0, 43.2, 76.9, 800]],
            [[0, 43.2, 76.9, 800, 0, 8, 5000, 88, 140]],
        ):
            self.assertEqual(self.post(self.client_m, "/rides", _ride(track=bad)).status_code, 422, bad)
        too_long = [[0, 43.2, 76.9, 800, 0, 8, 200, 88, 140]] * (6 * 3600 + 1)
        self.assertEqual(self.post(self.client_m, "/rides", _ride(track=too_long)).status_code, 422)

    @mock.patch("trainer.strava.requests.post")
    @mock.patch("trainer.strava.requests.request")
    def test_an_expired_token_is_refreshed_before_the_upload(self, call, post):
        connection = _connect(self.user, expires_in=-timedelta(minutes=5))
        later = int((timezone.now() + timedelta(hours=6)).timestamp())
        post.return_value = _answer(200, {"access_token": "new", "refresh_token": "next", "expires_at": later})
        call.return_value = _answer(201, {"id_str": "5"})
        self.save()
        self.assertEqual(post.call_args.kwargs["data"]["grant_type"], "refresh_token")
        self.assertEqual(call.call_args.kwargs["headers"]["Authorization"], "Bearer new")
        self.assertEqual(_tokens(connection), ("new", "next"))
        self.assertNotIn("new", connection.access_token)  # kept sealed after a refresh too

    @mock.patch("trainer.strava.requests.post")
    @mock.patch("trainer.strava.requests.request")
    def test_a_grant_the_site_s_key_cannot_open_is_forgotten_and_strava_is_not_called(self, call, post):
        connection = _connect(self.user)
        with override_settings(INTEGRATIONS_ENCRYPTION_KEY=Fernet.generate_key().decode()):
            connection.access_token = secret_box.seal("access")  # sealed with a key the site no longer has
        connection.save(update_fields=["access_token"])
        self.assertEqual(self.save().json()["strava"]["status"], "failed")
        call.assert_not_called()
        post.assert_not_called()
        self.assertFalse(StravaConnection.objects.exists())

    @mock.patch("trainer.strava.requests.request")
    def test_a_grant_revoked_at_strava_is_forgotten_and_the_ride_says_why(self, call):
        _connect(self.user)
        call.return_value = _answer(401)
        self.assertEqual(self.save().json()["strava"]["status"], "failed")
        self.assertFalse(StravaConnection.objects.exists())

    @mock.patch("trainer.strava.requests.request")
    def test_the_status_turns_into_a_link_to_the_activity(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "991"})
        ride_id = self.save().json()["ride"]["id"]
        call.return_value = _answer(200, {"id_str": "991", "activity_id": 123456789012})
        status = self.client_m.get(f"{API}/rides/{ride_id}/strava").json()
        self.assertEqual(
            status,
            {
                "status": "done",
                "activity_url": "https://www.strava.com/activities/123456789012",
                "error": "",
                "resume_at": None,
            },
        )
        self.assertEqual(call.call_args.args, ("GET", f"{strava.UPLOADS_URL}/991"))

    @mock.patch("trainer.strava.requests.request")
    def test_strava_s_error_is_kept_without_its_markup(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "3", "error": "<b>Improperly formatted</b> data"})
        self.assertEqual(
            self.save().json()["strava"],
            {"status": "failed", "activity_url": "", "error": "Improperly formatted data", "resume_at": None},
        )

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_strava_already_has_is_linked_to_its_activity_not_failed(self, call):
        _connect(self.user)
        duplicate = "virtual-ride-1.fit duplicate of <a href='/activities/4242'>Central loop</a>"
        call.return_value = _answer(201, {"id_str": "3", "error": duplicate})
        sent = self.save().json()["strava"]
        self.assertEqual((sent["status"], sent["activity_url"]), ("done", "https://www.strava.com/activities/4242"))

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_is_sent_again_on_request_but_only_with_a_track_and_a_grant(self, call):
        ride_id = self.save().json()["ride"]["id"]
        self.assertEqual(self.post(self.client_m, f"/rides/{ride_id}/strava").status_code, 409)  # not connected
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "8"})
        self.assertEqual(self.post(self.client_m, f"/rides/{ride_id}/strava").json()["status"], "processing")
        bare = self.post(self.client_m, "/rides", _ride()).json()["ride"]["id"]
        self.assertEqual(self.post(self.client_m, f"/rides/{bare}/strava").status_code, 409)  # no track
        other = self.member(_user("boris"))
        self.assertEqual(self.post(other, f"/rides/{ride_id}/strava").status_code, 404)

    @mock.patch("trainer.strava.requests.request")
    def test_a_slow_strava_fails_the_upload_and_keeps_the_ride(self, call):
        _connect(self.user)
        call.side_effect = requests.Timeout()
        saved = self.save()
        self.assertEqual((saved.status_code, saved.json()["strava"]["status"]), (201, "failed"))
        self.assertLessEqual(call.call_args.kwargs["timeout"], 10)  # a request thread is never held long

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_already_on_strava_keeps_its_activity_when_sent_again(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "8", "activity_id": 77})
        ride_id = self.save().json()["ride"]["id"]
        again = self.post(self.client_m, f"/rides/{ride_id}/strava").json()
        self.assertEqual(again["activity_url"], "https://www.strava.com/activities/77")
        self.assertEqual(call.call_count, 1)  # nothing sent twice

    @mock.patch("trainer.strava.requests.post")
    def test_deleting_an_account_revokes_its_strava_grant_too(self, post):
        _connect(self.user)
        self.user.delete()
        # this grant's own refresh token, the application's keys as Basic auth: not every grant the athlete gave the
        # application, as /oauth/deauthorize took (another program's on the same application too)
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))
        self.assertEqual(post.call_args.kwargs["data"], {"token": "refresh", "token_type_hint": "refresh_token"})
        self.assertEqual(post.call_args.kwargs["auth"], ("65938", "s3cret"))
        self.assertEqual(post.call_count, 1)  # no refresh first: a refresh token revokes as it is

    @mock.patch("trainer.strava.requests.post")
    def test_a_grant_the_site_can_no_longer_read_is_not_sent_to_strava(self, post):
        connection = _connect(self.user)
        StravaConnection.objects.filter(pk=connection.pk).update(refresh_token="not sealed by this site")
        self.user.delete()
        post.assert_not_called()

    @mock.patch("trainer.strava.requests.post")
    @mock.patch("trainer.strava.requests.request")
    def test_a_grant_strava_refused_is_not_revoked_again(self, call, post):
        _connect(self.user)
        call.return_value = _answer(401)
        self.save()
        post.assert_not_called()

    @mock.patch("trainer.strava.requests.post")
    def test_disconnecting_revokes_the_grant_and_signing_in_with_it_goes_too(self, post):
        _linked(self.user)
        _connect(self.user)
        self.assertEqual(self.client_m.delete(f"{API}/strava").status_code, 204)
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))
        self.assertFalse(StravaConnection.objects.exists())
        self.assertFalse(SocialAccount.objects.exists())

    @mock.patch("trainer.strava.requests.post")
    def test_strava_stays_while_it_is_the_member_s_only_way_in(self, post):
        _linked(self.user)
        _connect(self.user)
        User.objects.filter(pk=self.user.pk).update(email="")
        answer = self.client_m.delete(f"{API}/strava")
        self.assertEqual(answer.status_code, 409)
        self.assertTrue(SocialAccount.objects.exists() and StravaConnection.objects.exists())
        post.assert_not_called()

    def test_the_page_learns_whether_strava_is_on_and_where_to_turn_it_on(self):
        me = self.client_m.get(f"{API}/me").json()
        self.assertEqual((me["strava_available"], me["strava_connected"]), (True, False))
        self.assertEqual(me["strava_connect_url"], reverse("virtual_ride_strava_connect"))
        _connect(self.user)
        me = self.client_m.get(f"{API}/me").json()
        self.assertEqual((me["strava_connected"], me["strava_athlete"]), (True, "Anna R"))

    def test_without_a_strava_application_nothing_is_offered(self):
        with override_settings(SOCIALACCOUNT_PROVIDERS=settings.SOCIALACCOUNT_PROVIDERS | {"strava": {"APP": {}}}):
            me = self.client_m.get(f"{API}/me").json()
            self.assertEqual((me["strava_available"], me["strava_connect_url"]), (False, ""))
            self.assertEqual(self.client_m.get(reverse("virtual_ride_strava_connect")).status_code, 404)

    def test_without_the_key_to_seal_its_tokens_nothing_is_offered_and_startup_says_why(self):
        with override_settings(INTEGRATIONS_ENCRYPTION_KEY=""):
            me = self.client_m.get(f"{API}/me").json()
            self.assertEqual((me["strava_available"], me["strava_connect_url"]), (False, ""))
            self.assertEqual(self.client_m.get(reverse("virtual_ride_strava_connect")).status_code, 404)
            self.assertIn("trainer.W002", [message.id for message in checks.run_checks()])
        self.assertNotIn("trainer.W002", [message.id for message in checks.run_checks()])


class StravaFileTests(TestCase):
    def test_the_file_carries_the_route_s_places_power_and_pulse_from_the_ride_s_start(self):
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=2, distance_m=16, max_speed_kmh=30
        )
        messages = _messages(fit.activity(ride, _track(), []))
        points = [values for number, values in messages if number == fit.RECORD]
        self.assertEqual(len(points), 3)
        self.assertEqual(points[0][253], [fit._stamp(ride.finished_at - timedelta(seconds=2))])
        self.assertAlmostEqual(points[0][0][0] * 180 / 2**31, 43.2402, places=6)
        self.assertEqual(points[0][3], [140])
        self.assertNotIn(3, points[1])  # no pulse, no field
        self.assertEqual(points[2][7], [202])
        lap, session = ({n: v for n, v in messages}[kind] for kind in (fit.LAP, fit.SESSION))
        # the work's 0.6 kJ as a kilocalorie, and the top speed in mm/s
        self.assertEqual((lap[11], lap[14], session[11], session[15]), ([1], [8333], [1], [8333]))

    def test_a_race_s_cool_down_is_in_its_file_its_result_kept(self):
        """(the maintainer, 2026-12-05) A race is saved with the cool-down ridden after its line: its file runs as far
        as its track -- 5 s and 40 m here -- while the ride's own time and distance, 2 s and 16 m, stay its result."""
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=2, distance_m=16, max_speed_kmh=30
        )
        track = _track(6)  # the race's 2 s, then its cool-down
        laps = [fields for number, fields in _messages(fit.activity(ride, track, [])) if number == fit.LAP]
        self.assertEqual((laps[0][7], laps[0][9]), ([5000], [4000]))  # ms and cm
        self.assertEqual(laps[0][2], [fit._stamp(ride.finished_at - timedelta(seconds=5))])
        ride.refresh_from_db()
        self.assertEqual((ride.duration_s, ride.distance_m), (2, 16))

    def test_a_stop_is_a_cadence_of_none_turned_in_a_ride_s_file_not_its_last_turn_held(self):
        """(the maintainer, 2026-12-12) A rider who stops reads 0 on the page, and the file left the 0 out: read back,
        the last turn -- 83 -- stood for the 88 s of a stop, where a bike computer wrote 0. A ride with no cadence
        sensor still writes none."""
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=4, distance_m=24, max_speed_kmh=30
        )
        turns = [83, 0, 0, 72]
        stopped = [[*point[:7], cadence, point[8]] for point, cadence in zip(_track(4), turns, strict=True)]
        without = [[*point[:7], 0, point[8]] for point in _track(4)]
        for track, expected in ((stopped, turns), (without, [0xFF] * 4)):
            records = [values for number, values in _messages(fit.activity(ride, track, [])) if number == fit.RECORD]
            # a record with no cadence leaves the field out, or holds its "none"
            self.assertEqual([record.get(4, [0xFF])[0] for record in records], expected)

    def test_each_point_has_a_second_of_its_own_in_the_ride_s_file_however_near_the_one_before(self):
        """(review, issue #827) What a frame runs over a second's end is the next second's, so two points may stand a
        hair under a second apart: where both fell in one, the file had two records in it and none in the next."""
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=5.96, distance_m=40, max_speed_kmh=30,
            finished_at=timezone.now().replace(microsecond=960000),
        )  # fmt: skip
        track = [[t, *rest] for t, (_t, *rest) in zip((1, 2, 2.97, 4, 5, 5.96), _track(6), strict=True)]
        messages = _messages(fit.activity(ride, track, []))
        stamps = [fields[253][0] for number, fields in messages if number == fit.RECORD]
        self.assertEqual([b - a for a, b in itertools.pairwise(stamps)], [1] * 5)
        ends = [fields[253][0] for number, fields in messages if number in (fit.LAP, fit.SESSION, fit.ACTIVITY)]
        self.assertEqual(ends, [stamps[-1]] * 3)  # no point past the file's own end

    def test_a_pause_in_a_ride_s_track_is_a_stop_at_its_real_time_in_its_file(self):
        """(the maintainer, 2026-12-05) A ride's track keeps the real time, its pauses in (js/ride.js trackPoint), and
        ends as it is saved: its file places every point when it was ridden -- a pause a stop between two points, the
        ride's start where it really began -- where a pause left out moved everything before it."""
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=4, distance_m=24, max_speed_kmh=30
        )
        track = _track(3)
        track += [[t + 20, *rest] for t, *rest in _track(5)[3:]]  # twenty seconds paused after the third
        stamps = [fields[253][0] for number, fields in _messages(fit.activity(ride, track, [])) if number == fit.RECORD]
        self.assertEqual([b - a for a, b in itertools.pairwise(stamps)], [1, 1, 21, 1])
        self.assertEqual(stamps[-1], fit._stamp(ride.finished_at))  # ends as it was saved


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaGrantTests(TestCase):
    """One Strava connection for everything the site does with Strava (the maintainer, 2026-12-05): signing in and
    connecting are one round trip through allauth, asking for all of it, and the grant it brings is kept."""

    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)

    def test_connecting_asks_strava_for_everything_at_once_and_shows_its_page(self):
        started = self.client.get(reverse("virtual_ride_strava_connect"))
        self.assertTrue(started["Location"].startswith("https://www.strava.com/oauth/authorize?"))
        query = parse_qs(urlsplit(started["Location"]).query)
        self.assertEqual(query["scope"], [EVERYTHING])
        self.assertEqual(query["approval_prompt"], ["force"], "a member who allowed the site before sees the boxes")
        self.assertEqual(query["client_id"], ["65938"])
        self.assertTrue(query["redirect_uri"][0].endswith("/accounts/strava/login/callback/"))

    def test_signing_in_asks_for_everything_too(self):
        self.client.logout()
        started = self.client.post(in_language("/accounts/strava/login/", "en"), {"process": "login"})
        self.assertEqual(parse_qs(urlsplit(started["Location"]).query)["scope"], [EVERYTHING])

    def test_a_newcomer_is_asked_for_an_address_in_the_language_of_the_page(self):
        """(#770 review) Strava's way back names no language: the form, then the letter, came in the browser's."""
        self.client.logout()
        for way in ("/accounts/strava/login/?next=/kk/calendar/", "/kk/accounts/strava/login/"):
            with self.subTest(way):
                started = self.client.post(way, {"process": "login"})
                athlete = {"id": 8, "firstname": "New", "lastname": "Rider"}
                back = _way_back(self.client, started, EVERYTHING, athlete=athlete)
                self.assertRedirects(back, "/kk/accounts/3rdparty/signup/", fetch_redirect_response=False)

    @mock.patch("trainer.strava.requests.post")
    def test_coming_back_connects_signing_in_and_the_rides_at_once(self, post):
        with translation_override("kk"):
            trainer = reverse("virtual_ride")
        back = _connecting(self.client, EVERYTHING, next=trainer)
        self.assertRedirects(back, trainer, fetch_redirect_response=False)
        self.assertTrue(SocialAccount.objects.filter(user=self.user, provider="strava", uid="7").exists())
        connection = StravaConnection.objects.get(user=self.user)
        self.assertEqual((connection.athlete_id, connection.athlete_name, connection.scope), (7, "Anna R", EVERYTHING))
        self.assertEqual(_tokens(connection), (ACCESS, REFRESH))
        self.assertNotIn(ACCESS, connection.access_token + connection.refresh_token)  # nothing in plain text
        said = [str(message) for message in get_messages(back.wsgi_request)]
        self.assertTrue(said and "Anna R" in said[-1], said)  # whose account it is, said at once
        post.assert_not_called()  # nothing revoked

    def test_signing_in_with_strava_keeps_its_grant_for_the_rides(self):
        _linked(self.user)  # a sign-in from before the one connection: no grant kept
        self.client.logout()
        back = _signing_in(self.client, EVERYTHING)
        self.assertEqual(back.wsgi_request.user, self.user)
        self.assertEqual(_tokens(StravaConnection.objects.get(user=self.user)), (ACCESS, REFRESH))

    @mock.patch("trainer.strava.requests.post")
    def test_the_athlete_signed_in_as_takes_the_place_of_another_s_grant(self, post):
        # the maintainer, 2026-12-05: signing in matters more; the other athlete's grant is dropped
        _linked(self.user)
        other = _connect(self.user)
        StravaConnection.objects.filter(pk=other.pk).update(athlete_id=8, athlete_name="Other Rider")
        self.client.logout()
        _signing_in(self.client, EVERYTHING)
        connection = StravaConnection.objects.get(user=self.user)
        self.assertEqual((connection.athlete_id, _tokens(connection)), (7, (ACCESS, REFRESH)))
        self.assertEqual(post.call_args.kwargs["data"]["token"], "refresh")  # the other athlete's, revoked

    def test_a_second_athlete_beside_the_linked_one_is_refused(self):
        _linked(self.user)
        back = _connecting(self.client, EVERYTHING, athlete={"id": 8, "firstname": "Other", "lastname": "Rider"})
        self.assertFalse(SocialAccount.objects.filter(uid="8").exists())
        self.assertFalse(StravaConnection.objects.exists())
        said = [str(message) for message in get_messages(back.wsgi_request)]
        self.assertTrue(said and "Anna R" in said[-1], said)  # the athlete to disconnect first, named

    @mock.patch("trainer.strava.requests.post")
    def test_an_athlete_another_member_s_rides_go_to_is_not_kept_again(self, post):
        # a grant from before the one connection: the two would refresh it from under each other
        theirs = _connect(_user("owner"))  # athlete 7
        back = _connecting(self.client, EVERYTHING)
        self.assertFalse(StravaConnection.objects.filter(user=self.user).exists())
        self.assertEqual(list(StravaConnection.objects.all()), [theirs])
        post.assert_not_called()  # nothing revoked: that would end theirs
        said = [message for message in get_messages(back.wsgi_request)]
        self.assertIn("error", [m.level_tag for m in said])

    def test_without_the_upload_permission_no_grant_is_kept_and_connecting_says_why(self):
        back = _connecting(self.client, "read,activity:read_all")
        self.assertTrue(SocialAccount.objects.filter(user=self.user, uid="7").exists())  # it signs in all the same
        self.assertFalse(StravaConnection.objects.exists())
        said = gettext(
            "Strava did not allow uploading activities: the segments come with the Strava connection "
            "for your rides, which needs it. Connect again and keep both permissions on."
        )
        self.assertIn(said, [str(message) for message in get_messages(back.wsgi_request)])

    def test_what_connecting_says_comes_in_the_language_of_the_page_it_returns_to(self):
        # the way back's own address has no language (the review of #592: Kazakh page, Russian words)
        with translation_override("kk"):
            trainer = reverse("virtual_ride")
            said = gettext(
                "Strava did not allow uploading activities: the segments come with the Strava connection "
                "for your rides, which needs it. Connect again and keep both permissions on."
            )
        back = _connecting(self.client, "read,activity:read_all", next=trainer)
        self.assertIn(said, [str(message) for message in get_messages(back.wsgi_request)])

    @mock.patch("trainer.strava.requests.post")
    def test_a_way_back_naming_no_scope_keeps_what_was_allowed_before(self, post):
        # Strava names the scope it granted; were it ever to name none, a sign-in must not take the grant away
        _linked(self.user)
        _connect(self.user)
        StravaConnection.objects.update(scope=EVERYTHING)
        self.client.logout()
        _signing_in(self.client, "")
        connection = StravaConnection.objects.get(user=self.user)
        self.assertEqual((connection.scope, _tokens(connection)), (EVERYTHING, (ACCESS, REFRESH)))
        post.assert_not_called()

    @mock.patch("trainer.strava.requests.post")
    def test_uploading_turned_off_on_strava_s_page_drops_the_grant(self, post):
        _linked(self.user)
        _connect(self.user)
        self.client.logout()
        _signing_in(self.client, "read")
        self.assertFalse(StravaConnection.objects.exists())
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))

    def test_a_signed_out_visitor_s_connection_is_refused_not_a_server_error(self):
        # allauth's own form takes process=connect from anybody (the review of #592: a 500 and a mail each time)
        self.client.logout()
        started = self.client.post(in_language("/accounts/strava/login/", "en"), {"process": "connect"})
        back = _way_back(self.client, started, EVERYTHING)
        self.assertEqual(back.status_code, 302)
        self.assertFalse(SocialAccount.objects.exists() or StravaConnection.objects.exists())

    @override_settings(INTEGRATIONS_ENCRYPTION_KEY="")
    def test_where_the_site_keeps_no_grant_connecting_says_nothing_of_the_rides(self):
        # allauth's own connect, Strava signing in alone (the review of #592: "another member's rides" said here)
        started = self.client.post(in_language("/accounts/strava/login/", "en"), {"process": "connect"})
        back = _way_back(self.client, started, EVERYTHING)
        self.assertTrue(SocialAccount.objects.filter(user=self.user, uid="7").exists())
        self.assertFalse(StravaConnection.objects.exists())
        self.assertNotIn("error", [m.level_tag for m in get_messages(back.wsgi_request)])

    def _back_from(self, **answer):
        """Started on a Kazakh ride's page; Strava sends the browser back with ``answer``."""
        with translation_override("kk"):
            trainer = reverse("virtual_ride") + "?group=5"
        started = self.client.get(reverse("virtual_ride_strava_connect"), {"next": trainer})
        state = parse_qs(urlsplit(started["Location"]).query)["state"][0]
        return trainer, self.client.get("/accounts/strava/login/callback/", {"state": state, **answer})

    def _said(self, back, text):
        with translation_override("kk"):
            words = gettext(text)
        self.assertIn(words, [str(message) for message in get_messages(back.wsgi_request)])

    def test_cancelled_on_strava_s_page_the_member_is_back_on_their_page_told_so(self):
        # not allauth's own page, in the default language (the review of #592)
        trainer, back = self._back_from(error="access_denied")
        self.assertRedirects(back, trainer, fetch_redirect_response=False)
        self._said(back, "Strava was not connected: your rides stay on this site.")
        self.assertFalse(SocialAccount.objects.exists())

    def test_strava_unreachable_the_member_is_back_on_their_page_told_so(self):
        failing = _StravaAnswers(ATHLETE)
        failing.request = lambda method, url, **kwargs: mock.Mock(status_code=503, headers={}, text="", content=b"")
        with mock.patch.object(SocialAccountAdapter, "get_requests_session", return_value=failing):
            trainer, back = self._back_from(code="c", scope=EVERYTHING)
        self.assertRedirects(back, trainer, fetch_redirect_response=False)
        self._said(back, "Strava could not be reached. Try connecting again later.")
        self.assertFalse(StravaConnection.objects.exists())

    def test_a_stranger_s_answer_connects_nothing(self):
        self.client.get(reverse("virtual_ride_strava_connect"))
        with mock.patch.object(SocialAccountAdapter, "get_requests_session", return_value=_StravaAnswers(ATHLETE)):
            self.client.get("/accounts/strava/login/callback/", {"state": "forged", "code": "c", "scope": EVERYTHING})
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(StravaConnection.objects.exists())

    def test_a_return_address_off_the_site_is_ignored(self):
        back = _connecting(self.client, EVERYTHING, next="https://evil.example/")
        self.assertEqual(back["Location"], reverse("account_profile") + "#service-strava")

    def test_a_guest_connects_strava_too_it_signs_them_in(self):
        self.client.force_login(_user("guest", role=User.Role.GUEST))
        self.assertEqual(self.client.get(reverse("virtual_ride_strava_connect")).status_code, 302)

    def test_a_new_member_s_tokens_wait_for_the_sign_up_form_sealed(self):
        # allauth keeps the whole sign-in in the session until the form is sent (the review of #592)
        later = timezone.now() + timedelta(hours=6)
        account = SocialAccount(provider="strava", uid="7", extra_data=ATHLETE)
        token = SocialToken(account=account, token=ACCESS, token_secret=REFRESH, expires_at=later)
        request = RequestFactory().get("/accounts/strava/login/callback/", {"scope": EVERYTHING})
        request.session = self.client.session
        provider = SocialAccountAdapter().get_provider(request, "strava")
        login = SocialLogin(user=User(username="newcomer"), account=account, token=token, provider=provider)
        login.state = {"process": "login"}
        SocialAccountAdapter().pre_social_login(request, login)
        waiting = json.dumps(login.serialize(), default=str)
        self.assertNotIn(ACCESS, waiting)
        self.assertNotIn(REFRESH, waiting)
        user = SocialAccountAdapter().save_user(request, SocialLogin.deserialize(login.serialize()))
        self.assertEqual(_tokens(StravaConnection.objects.get(user=user)), (ACCESS, REFRESH))

    def test_a_new_member_s_strava_sign_up_keeps_the_grant(self):
        later = timezone.now() + timedelta(hours=6)
        account = SocialAccount(provider="strava", uid="7", extra_data=ATHLETE)
        token = SocialToken(account=account, token=ACCESS, token_secret=REFRESH, expires_at=later)
        login = SocialLogin(user=User(username="newcomer"), account=account, token=token)
        login.state = {"process": "login", "strava_scope": EVERYTHING}
        request = RequestFactory().get("/")
        request.session = self.client.session
        user = SocialAccountAdapter().save_user(request, login)
        self.assertEqual(_tokens(StravaConnection.objects.get(user=user)), (ACCESS, REFRESH))


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaProfileTests(TestCase):
    """Strava's row on the profile's card of connected services."""

    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)

    def page(self):
        return self.client.get(reverse("account_profile"))

    def test_the_profile_offers_strava_with_its_own_button(self):
        page = self.page()
        self.assertContains(page, 'class="social-btn social-btn--strava"')
        self.assertContains(page, f'href="{reverse("virtual_ride_strava_connect")}?next=')
        # which Strava account it will be: the one signed in on strava.com in this browser (2026-12-03)
        self.assertContains(
            page,
            gettext(
                "Connecting a service links the account signed in on its site in this browser: if that is someone "
                "else's, sign out of it there first."
            ),
        )

    def test_a_connected_member_is_named_and_opens_their_rides_on_strava(self):
        account = _linked(self.user)
        _connect(self.user)
        ride = VirtualRide.objects.create(user=self.user, route="center", duration_s=60, distance_m=400)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.DONE, activity_id="77")
        page = self.page()
        self.assertContains(page, f'<input type="hidden" name="account" value="{account.pk}">', html=True)
        self.assertContains(
            page, '<a href="https://www.strava.com/athletes/7" target="_blank" rel="noopener">Anna R</a>', html=True
        )
        self.assertNotContains(page, gettext("Your rides are not sent there: connect it again."))
        self.assertNotContains(page, "social-btn--strava")
        self.assertContains(
            page,
            '<a href="https://www.strava.com/activities/77" class="fw-semibold text-nowrap" target="_blank" '
            'rel="noopener">View on Strava</a>',
            html=True,
        )

    def test_a_sign_in_from_before_says_the_rides_are_not_sent_and_offers_connecting_again(self):
        _linked(self.user)
        page = self.page()
        self.assertContains(page, gettext("Your rides are not sent there: connect it again."))
        self.assertContains(page, "social-btn--strava")

    @mock.patch("trainer.strava.requests.post")
    def test_disconnecting_on_the_card_forgets_strava_altogether(self, post):
        account = _linked(self.user)
        _connect(self.user)
        self.client.post(reverse("account_signin_disconnect"), {"account": account.pk})
        self.assertFalse(SocialAccount.objects.exists())
        self.assertFalse(StravaConnection.objects.exists())
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))


class PrivacyTests(TestCase):
    def test_the_privacy_policy_says_what_the_virtual_ride_keeps_and_sends_to_strava(self):
        body = Client().get(in_language(reverse("privacy_policy"), "en")).content.decode()
        self.assertIn("upload each ride you finish as a virtual ride", body)
        self.assertIn("your starred segments and your own times on them while you ride", body)
        self.assertIn("we keep none of it and read nothing else of your Strava activities", body)


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaErrorReportTests(TestCase):
    """A server error mails its report, with every frame's variables, to the admins: never a token or the secret."""

    def setUp(self):
        self.user = _user("anna")

    def report_of(self, act):
        try:
            act()
        except RuntimeError:
            return ExceptionReporter(RequestFactory().post("/"), *sys.exc_info()).get_traceback_html()
        self.fail("nothing went wrong")

    def assert_nothing_secret_in(self, report):
        for secret in (ACCESS, REFRESH, STRAVA_ON["strava"]["APP"]["secret"]):
            self.assertNotIn(secret, report)

    def connection(self, expires_in):
        return StravaConnection.objects.create(
            user=self.user,
            athlete_id=7,
            access_token=secret_box.seal(ACCESS),
            refresh_token=secret_box.seal(REFRESH),
            expires_at=timezone.now() + expires_in,
        )

    @mock.patch("trainer.strava.requests.post", side_effect=RuntimeError("the library broke"))
    def test_a_failure_while_refreshing_or_revoking_leaves_them_out(self, post):
        connection = self.connection(-timedelta(minutes=5))
        self.assert_nothing_secret_in(self.report_of(lambda: strava._access_token(connection)))
        connection.expires_at = timezone.now() + timedelta(hours=5)
        self.assert_nothing_secret_in(self.report_of(lambda: strava.revoke_at_strava(None, connection)))

    @mock.patch("trainer.strava.requests.request", side_effect=RuntimeError("the library broke"))
    def test_a_failure_while_sending_leaves_them_out(self, call):
        connection = self.connection(timedelta(hours=5))
        self.assert_nothing_secret_in(self.report_of(lambda: strava._call(connection, "GET", strava.UPLOADS_URL)))

    def test_a_failure_on_strava_s_way_back_leaves_them_out(self):
        # allauth's callback holds both tokens of the grant in plain text (the review of #592, 2026-12-05)
        self.client.force_login(self.user)
        with mock.patch.object(StravaConnection.objects, "update_or_create", side_effect=RuntimeError("db gone")):
            report = self.report_of(lambda: _connecting(self.client, EVERYTHING))
        self.assertIn("db gone", report)
        self.assert_nothing_secret_in(report)

    def test_a_failure_while_keeping_a_grant_leaves_them_out(self):
        later = timezone.now() + timedelta(hours=6)
        with mock.patch.object(StravaConnection.objects, "update_or_create", side_effect=RuntimeError("db gone")):
            report = self.report_of(lambda: strava.keep(self.user, ATHLETE, ACCESS, REFRESH, later, EVERYTHING))
        self.assert_nothing_secret_in(report)


BEFORE_SEALING = [("trainer", "0005_intervals_icu")]
SEALING = [("trainer", "0006_sealed_strava_tokens")]


class SealingMigrationTests(TransactionTestCase):
    """The grants kept before tokens were sealed: sealed by the migration, opened again by its reverse."""

    def migrate(self, target):
        executor = MigrationExecutor(db)
        executor.migrate(target)
        return executor.loader.project_state(target).apps.get_model("trainer", "StravaConnection")

    def migrate_to_latest(self):
        """Every app at its latest migration again: a later test on this worker meets the whole schema."""
        executor = MigrationExecutor(db)
        executor.migrate(executor.loader.graph.leaf_nodes())

    def keep_a_grant_in_plain_text(self):
        connections = self.migrate(BEFORE_SEALING)
        user = _user("anna")
        connections.objects.create(
            user_id=user.pk, athlete_id=7, access_token="access", refresh_token="refresh", expires_at=timezone.now()
        )

    def test_a_grant_kept_in_plain_text_is_sealed_and_its_reverse_opens_it(self):
        try:
            self.keep_a_grant_in_plain_text()
            row = self.migrate(SEALING).objects.get()
            self.assertNotIn("access", row.access_token + row.refresh_token)
            self.assertEqual(
                (secret_box.open_sealed(row.access_token), secret_box.open_sealed(row.refresh_token)),
                ("access", "refresh"),
            )
            row = self.migrate(BEFORE_SEALING).objects.get()
            self.assertEqual((row.access_token, row.refresh_token), ("access", "refresh"))
        finally:
            self.migrate_to_latest()

    def test_without_the_key_the_migration_stops_and_keeps_the_grant(self):
        try:
            self.keep_a_grant_in_plain_text()
            with override_settings(INTEGRATIONS_ENCRYPTION_KEY=""), self.assertRaises(RuntimeError):
                self.migrate(SEALING)
            row = self.migrate(BEFORE_SEALING).objects.get()
            self.assertEqual((row.access_token, row.refresh_token), ("access", "refresh"))
        finally:
            self.migrate_to_latest()


BEFORE_ONE_CONNECTION = [("trainer", "0024_intervals_send_box_gone")]
ONE_CONNECTION = [("trainer", "0025_strava_one_connection")]


class OneConnectionMigrationTests(TransactionTestCase):
    """The grants kept before Strava became one connection (the maintainer, 2026-12-05): the athlete a member signs
    in as counts, a member whose rides went to Strava without signing in with it signs in as that athlete."""

    def migrate(self, target):
        executor = MigrationExecutor(db)
        executor.migrate(target)
        return executor.loader.project_state(target).apps.get_model("trainer", "StravaConnection")

    def test_signing_in_and_the_rides_become_one_connection(self):
        try:
            connections = self.migrate(BEFORE_ONE_CONNECTION)
            synced, signed, other, crossed, owner = (_user(name) for name in ("synced", "signed", "other", "x", "o"))

            def grant(user, athlete, name=""):
                connections.objects.create(
                    user_id=user.pk,
                    athlete_id=athlete,
                    athlete_name=name,
                    access_token="a",
                    refresh_token="r",
                    expires_at=timezone.now(),
                )

            grant(synced, 1, "Anna Maria R")  # rides sent, never signed in with Strava
            grant(signed, 2)  # signs in as the same athlete
            SocialAccount.objects.create(user=signed, provider="strava", uid="2")
            grant(other, 3)  # signs in as another athlete: the sign-in counts
            SocialAccount.objects.create(user=other, provider="strava", uid="4")
            grant(crossed, 5)  # another member signs in as this athlete
            SocialAccount.objects.create(user=owner, provider="strava", uid="5")
            later, earlier = _user("later"), _user("earlier")  # two members on one athlete, from before the guard
            grant(later, 6)
            grant(earlier, 6)
            connections.objects.filter(user_id=earlier.pk).update(connected_at=timezone.now() - timedelta(days=9))
            rows = self.migrate(ONE_CONNECTION).objects
            self.assertEqual(sorted(rows.values_list("athlete_id", flat=True)), [1, 2, 6])
            # the first to connect keeps the athlete, whatever order the rows came in
            self.assertEqual(rows.get(athlete_id=6).user_id, earlier.pk)
            self.assertTrue(SocialAccount.objects.filter(user=earlier, uid="6").exists())
            self.assertFalse(SocialAccount.objects.filter(user=later).exists())
            linked = SocialAccount.objects.get(user=synced, provider="strava")
            self.assertEqual(
                (linked.uid, linked.extra_data), ("1", {"id": 1, "firstname": "Anna", "lastname": "Maria R"})
            )
            self.assertEqual(SocialAccount.objects.filter(user=signed).count(), 1)
            self.assertFalse(SocialAccount.objects.filter(user=crossed).exists())
        finally:
            executor = MigrationExecutor(db)
            executor.migrate(executor.loader.graph.leaf_nodes())
