"""Virtual rides sent to Strava as Virtual Ride activities: the grant, the track, the upload, the profile."""

import gzip
import json
import sys
from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

import requests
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

from accounts.models import User
from calendar_app.models import Competition
from tests.language_urls import in_language
from tests.test_ride_invitation import _wind
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer import fit, secret_box, strava
from trainer.models import GroupRide, GroupRideMember, RideTrack, StravaConnection, StravaUpload, VirtualRide

STRAVA_ON = {
    **settings.SOCIALACCOUNT_PROVIDERS,
    "strava": {**settings.SOCIALACCOUNT_PROVIDERS["strava"], "APP": {"client_id": "65938", "secret": "s3cret"}},
}
# What an error report must never show; up here, apart from the source lines a report quotes around a frame
ACCESS, REFRESH = "tok-acc-5e1f", "tok-ref-9a2b"
TCX = "{http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2}"
TPX = "{http://www.garmin.com/xmlschemas/ActivityExtension/v2}"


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
        self.assertEqual(sent["data"]["data_type"], "tcx.gz")
        self.assertEqual(sent["headers"]["Authorization"], "Bearer access")
        ride = VirtualRide.objects.get()
        self.assertEqual(sent["data"]["external_id"], f"universalbicycle-virtual-ride-{ride.pk}")
        self.assertEqual(ride.track.points, _track())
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
            status, {"status": "done", "activity_url": "https://www.strava.com/activities/123456789012", "error": ""}
        )
        self.assertEqual(call.call_args.args, ("GET", f"{strava.UPLOADS_URL}/991"))

    @mock.patch("trainer.strava.requests.request")
    def test_strava_s_error_is_kept_without_its_markup(self, call):
        _connect(self.user)
        call.return_value = _answer(201, {"id_str": "3", "error": "<b>Improperly formatted</b> data"})
        self.assertEqual(
            self.save().json()["strava"], {"status": "failed", "activity_url": "", "error": "Improperly formatted data"}
        )

    @mock.patch("trainer.strava.requests.request")
    def test_a_ride_strava_already_has_is_linked_to_its_activity_not_failed(self, call):
        _connect(self.user)
        duplicate = "virtual-ride-1.tcx.gz duplicate of <a href='/activities/4242'>Central loop</a>"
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
    def test_turning_it_off_revokes_the_grant_and_forgets_the_tokens(self, post):
        _connect(self.user)
        self.assertEqual(self.client_m.delete(f"{API}/strava").status_code, 204)
        self.assertEqual(post.call_args.args, (strava.REVOKE_URL,))
        self.assertFalse(StravaConnection.objects.exists())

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
        user = _user("anna")
        ride = VirtualRide.objects.create(user=user, route="center", duration_s=2, distance_m=16, max_speed_kmh=30)
        root = ET.fromstring(gzip.decompress(strava.tcx(ride, _track())))  # noqa: S314 -- the site's own file
        activity = root.find(f"{TCX}Activities/{TCX}Activity")
        self.assertEqual(activity.get("Sport"), "Biking")
        points = activity.findall(f"{TCX}Lap/{TCX}Track/{TCX}Trackpoint")
        self.assertEqual(len(points), 3)
        start = (ride.finished_at - timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(points[0].findtext(f"{TCX}Time"), start)
        self.assertEqual(points[0].findtext(f"{TCX}Position/{TCX}LatitudeDegrees"), "43.240200")
        self.assertEqual(points[0].findtext(f"{TCX}HeartRateBpm/{TCX}Value"), "140")
        self.assertIsNone(points[1].find(f"{TCX}HeartRateBpm"))  # no pulse, no element
        self.assertEqual(points[2].findtext(f"{TCX}Extensions/{TPX}TPX/{TPX}Watts"), "202")

    def test_a_race_s_cool_down_is_in_its_files_its_result_kept(self):
        """(the maintainer, 2026-12-05) A race is saved with the cool-down ridden after its line: its files run as far
        as its track -- 5 s and 40 m here -- while the ride's own time and distance, 2 s and 16 m, stay its result."""
        ride = VirtualRide.objects.create(
            user=_user("anna"), route="center", duration_s=2, distance_m=16, max_speed_kmh=30
        )
        track = _track(6)  # the race's 2 s, then its cool-down
        lap = ET.fromstring(gzip.decompress(strava.tcx(ride, track))).find(f"{TCX}Activities/{TCX}Activity/{TCX}Lap")  # noqa: S314
        self.assertEqual((lap.findtext(f"{TCX}TotalTimeSeconds"), lap.findtext(f"{TCX}DistanceMeters")), ("5", "40.0"))
        self.assertEqual(lap.get("StartTime"), (ride.finished_at - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        from tests.test_virtual_ride_hrv import _messages  # here: that file reads FIT and imports this one

        laps = [fields for number, fields in _messages(fit.activity(ride, track, [])) if number == fit.LAP]
        self.assertEqual((laps[0][7], laps[0][9]), ([5000], [4000]))  # ms and cm
        ride.refresh_from_db()
        self.assertEqual((ride.duration_s, ride.distance_m), (2, 16))


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaGrantTests(TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)

    def start(self, **query):
        response = self.client.get(reverse("virtual_ride_strava_connect"), query)
        self.assertEqual(response.status_code, 302)
        return parse_qs(urlsplit(response["Location"]).query)

    def test_connecting_asks_strava_for_uploads_and_the_live_segments_reading_at_once(self):
        # everything the site does with Strava, so connecting again gives a permission added since (2026-11-29)
        query = self.start()
        self.assertEqual(query["scope"], ["read,activity:write,activity:read_all"])
        self.assertEqual(query["approval_prompt"], ["force"], "a member who allowed the site before sees the boxes")
        self.assertEqual(query["client_id"], ["65938"])
        self.assertTrue(query["redirect_uri"][0].endswith(reverse("virtual_ride_strava_callback")))

    @mock.patch("trainer.strava.requests.post")
    def test_coming_back_with_the_upload_permission_connects_strava(self, post):
        later = int((timezone.now() + timedelta(hours=6)).timestamp())
        post.return_value = _answer(
            200,
            {
                "access_token": "a",
                "refresh_token": "r",
                "expires_at": later,
                "athlete": {"id": 42, "firstname": "Anna", "lastname": "R"},
            },
        )
        with translation_override("kk"):
            trainer = reverse("virtual_ride")
        state = self.start(next=trainer)["state"][0]
        back = self.client.get(
            reverse("virtual_ride_strava_callback"), {"state": state, "code": "c", "scope": "read,activity:write"}
        )
        self.assertRedirects(back, trainer, fetch_redirect_response=False)
        connection = StravaConnection.objects.get(user=self.user)
        self.assertEqual((connection.athlete_id, connection.athlete_name), (42, "Anna R"))
        self.assertEqual(post.call_args.kwargs["data"]["grant_type"], "authorization_code")
        self.assertEqual(_tokens(connection), ("a", "r"))
        self.assertNotEqual((connection.access_token, connection.refresh_token), ("a", "r"))  # nothing in plain text
        said = [str(message) for message in get_messages(back.wsgi_request)]
        self.assertTrue(said and "(Anna R)" in said[-1], said)  # whose account it is, said at once

    @mock.patch("trainer.strava.requests.post")
    def test_an_athlete_another_member_s_rides_go_to_is_not_connected_again(self, post):
        # the maintainer, 2026-12-03: a member connected someone else's Strava, signed in on strava.com in their browser
        _connect(_user("owner"))  # athlete 7
        later = int((timezone.now() + timedelta(hours=6)).timestamp())
        post.return_value = _answer(
            200, {"access_token": "a", "refresh_token": "r", "expires_at": later, "athlete": {"id": 7}}
        )
        state = self.start()["state"][0]
        back = self.client.get(
            reverse("virtual_ride_strava_callback"), {"state": state, "code": "c", "scope": "read,activity:write"}
        )
        self.assertFalse(StravaConnection.objects.filter(user=self.user).exists())
        self.assertEqual(StravaConnection.objects.count(), 1)  # the other member's grant untouched
        self.assertEqual(post.call_count, 1)  # the code traded, nothing revoked: that would end theirs
        said = [message for message in get_messages(back.wsgi_request)]
        self.assertEqual([m.level_tag for m in said], ["error"])

    @mock.patch("trainer.strava.requests.post")
    def test_no_connection_from_a_stranger_s_answer_or_without_the_upload_permission(self, post):
        self.start()
        self.client.get(
            reverse("virtual_ride_strava_callback"), {"state": "forged", "code": "c", "scope": "read,activity:write"}
        )
        state = self.start()["state"][0]
        self.client.get(reverse("virtual_ride_strava_callback"), {"state": state, "code": "c", "scope": "read"})
        post.assert_not_called()
        self.assertFalse(StravaConnection.objects.exists())

    def test_a_return_address_off_the_site_is_ignored(self):
        self.start(next="https://evil.example/")
        self.assertTrue(self.client.session["virtual_ride_strava"]["next"].startswith(reverse("account_profile")))

    def test_an_unconfirmed_account_cannot_connect(self):
        self.client.force_login(_user("guest", role=User.Role.GUEST))
        self.assertEqual(self.client.get(reverse("virtual_ride_strava_connect")).status_code, 404)


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class StravaProfileTests(TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)

    def test_the_profile_offers_strava_with_its_own_button(self):
        page = self.client.get(reverse("account_profile"))
        self.assertContains(page, 'class="social-btn social-btn--strava"')
        self.assertContains(page, f'href="{reverse("virtual_ride_strava_connect")}"')
        # which Strava account it will be: the one signed in on strava.com in this browser (2026-12-03)
        self.assertContains(
            page,
            gettext(
                "Connecting a service links the account signed in on its site in this browser: if that is someone "
                "else's, sign out of it there first."
            ),
        )

    def test_a_connected_member_can_turn_it_off_and_open_their_rides_on_strava(self):
        _connect(self.user)
        ride = VirtualRide.objects.create(user=self.user, route="center", duration_s=60, distance_m=400)
        StravaUpload.objects.create(ride=ride, status=StravaUpload.Status.DONE, activity_id="77")
        page = self.client.get(reverse("account_profile"))
        self.assertContains(page, f'action="{reverse("virtual_ride_strava_disconnect")}"')
        # whose account the rides go to
        self.assertContains(
            page, '<a href="https://www.strava.com/athletes/7" target="_blank" rel="noopener">Anna R</a>', html=True
        )
        self.assertContains(
            page,
            '<a href="https://www.strava.com/activities/77" class="fw-semibold text-nowrap" target="_blank" '
            'rel="noopener">View on Strava</a>',
            html=True,
        )

    @mock.patch("trainer.strava.requests.post")
    def test_disconnecting_from_the_profile_forgets_strava(self, post):
        _connect(self.user)
        self.client.post(reverse("virtual_ride_strava_disconnect"))
        self.assertFalse(StravaConnection.objects.exists())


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

    @mock.patch("trainer.strava.requests.post")
    def test_a_failure_while_connecting_leaves_them_out(self, post):
        post.side_effect = RuntimeError("the library broke")
        self.assert_nothing_secret_in(self.report_of(lambda: strava.connect(self.user, "code")))
        later = int((timezone.now() + timedelta(hours=6)).timestamp())
        post.side_effect = None
        post.return_value = _answer(200, {"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": later})
        with mock.patch.object(StravaConnection.objects, "update_or_create", side_effect=RuntimeError("db gone")):
            self.assert_nothing_secret_in(self.report_of(lambda: strava.connect(self.user, "code")))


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
