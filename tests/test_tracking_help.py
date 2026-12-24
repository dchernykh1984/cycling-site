"""A rider's call for help (issue #447, research R12, FR-041): taken once for its own id whenever the key is good,
with the place the same exchange tells, called off by its rider, given back in the phone's state."""

import json
import uuid
from unittest import mock

from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext, override

from accounts.models import User
from api.tests import _competition, _location, _user
from calendar_app.models import Competition
from locations.maps import point_links
from tests.test_tracking_crossings import LINE_LAT, LON, PHONE, TrackedRiderCase, _piece
from tracking import help as help_calls
from tracking.models import EventTracking, HelpCall


class _Calls:
    """The exchange of a call, for both sets of tests."""

    def _exchange(self, body):
        return self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, **body}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )

    def _call(self, called_off=False):
        now_ms = int(timezone.now().timestamp() * 1000)
        return {
            "help": {"id": "c0ffee01", "t": now_ms, "called_off": called_off},
            "now": {"t": now_ms, "lat": LINE_LAT, "lon": LON},
        }

    def _call_placed(self, place_age_s, lat=LINE_LAT, pressed_s_ago=0):
        """The same call, its press ``pressed_s_ago`` seconds ago, with a place ``place_age_s`` seconds old -- or none
        for ``None``."""
        now_ms = int(timezone.now().timestamp() * 1000)
        body = {"help": {"id": "c0ffee01", "t": now_ms - pressed_s_ago * 1000, "called_off": False}}
        if place_age_s is not None:
            body["now"] = {"t": now_ms - place_age_s * 1000, "lat": lat, "lon": LON}
        return body


class HelpTest(_Calls, TrackedRiderCase):
    def test_a_call_is_taken_once_with_the_place_its_exchange_tells(self):
        first = self._exchange(self._call()).json()
        self.assertEqual(first["help"], {"id": "c0ffee01", "received": True, "called_off": False, "answered": False})
        self._exchange(self._call())
        call = HelpCall.objects.get()
        self.assertEqual((round(call.lat * 1e6), round(call.lon * 1e6)), (LINE_LAT, LON))
        self.assertTrue(call.open)

    def test_a_later_request_puts_a_newer_place_with_its_time_never_an_older_one(self):
        """A call pressed with an old place, or none, is put right by the fresh fix that follows (tracker R7)."""
        self._exchange(self._call_placed(None))
        self.assertIsNone(HelpCall.objects.get().lat)
        self._exchange(self._call_placed(600, lat=LINE_LAT - 1000))  # ten minutes old
        call = HelpCall.objects.get()
        self.assertEqual(round(call.lat * 1e6), LINE_LAT - 1000)
        old_at = call.place_at
        self._exchange(self._call_placed(1))
        call = HelpCall.objects.get()
        self.assertEqual(round(call.lat * 1e6), LINE_LAT)
        self.assertGreater(call.place_at, old_at)
        self._exchange(self._call_placed(1200, lat=LINE_LAT - 2000))  # an older one from the other sender
        self.assertEqual(round(HelpCall.objects.get().lat * 1e6), LINE_LAT)

    def test_a_call_with_no_place_of_its_own_gets_the_newest_the_site_holds(self):
        """A held piece takes the positions it covers from those ahead of the track; the place is still the rider's
        newest, by its own time, whichever request brought it."""
        piece = _piece(1, [(-60 + s, LINE_LAT - 500 + s, 0) for s in range(61)])
        last_t = piece["t"][0] + sum(piece["t"][1:])
        self._exchange({"now": {"t": last_t, "lat": LINE_LAT - 440, "lon": LON}, "piece": piece})
        self._exchange(self._call_placed(None))
        call = HelpCall.objects.get()
        self.assertEqual(round(call.lat * 1e6), LINE_LAT - 440)
        self.assertEqual(int(call.place_at.timestamp() * 1000), last_t)

    def test_a_call_with_no_place_of_its_own_skips_an_older_position_that_came_last(self):
        now_ms = int(timezone.now().timestamp() * 1000)
        self._exchange({"now": {"t": now_ms - 5000, "lat": LINE_LAT, "lon": LON}})
        self._exchange({"now": {"t": now_ms - 125_000, "lat": LINE_LAT - 9000, "lon": LON}})  # a late, older one
        self._exchange(self._call_placed(None))
        self.assertEqual(round(HelpCall.objects.get().lat * 1e6), LINE_LAT)

    def test_a_held_piece_from_a_phones_clock_ahead_is_not_the_calls_place(self):
        """Positions half an hour ahead of the site's clock, held in a piece: no newest place of the rider's, so the
        call's true position stands."""
        self._exchange({"piece": _piece(1, [(1800, LINE_LAT + 50_000, 0), (1810, LINE_LAT + 50_100, 0)])})
        self._exchange(self._call_placed(1))
        self.assertEqual(round(HelpCall.objects.get().lat * 1e6), LINE_LAT)

    def test_its_rider_calls_it_off_and_it_stays(self):
        self._exchange(self._call())
        answer = self._exchange(self._call(called_off=True)).json()
        self.assertTrue(answer["help"]["called_off"])
        self.assertFalse(HelpCall.objects.get().open)

    def test_a_call_is_heard_with_timing_by_tracks_off_and_from_a_deleted_event(self):
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        answer = self._exchange(self._call() | {"piece": _piece(1, [(0, LINE_LAT, 0)])}).json()
        self.assertEqual(answer["piece"]["code"], "tracking_off")
        self.assertTrue(answer["help"]["received"])
        self.tracking.enabled = True
        self.tracking.save(update_fields=["enabled"])
        type(self.comp).objects.filter(pk=self.comp.pk).update(is_deleted=True)
        later = self._exchange(
            {"help": {"id": "second", "t": 1_797_000_000_000}, "piece": _piece(1, [(0, LINE_LAT, 0)])}
        )
        self.assertEqual(later.status_code, 200)
        self.assertEqual(later.json()["piece"]["code"], "event_closed")
        self.assertEqual(HelpCall.objects.count(), 2)

    def test_the_phones_state_gives_its_calls(self):
        self._exchange(self._call())
        state = self.client.get("/api/v1/tracker/state", HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}").json()
        self.assertEqual([c["id"] for c in state["help"]], ["c0ffee01"])

    def test_a_call_that_cannot_be_read_is_not_taken(self):
        self.assertIsNone(self._exchange({"help": {"id": "", "t": 1}}).json()["help"])
        self.assertFalse(HelpCall.objects.exists())


class HelpForEditorsTest(_Calls, TrackedRiderCase):
    """The calls as the event's editor gets them: the list, the answer, the banner (R12)."""

    def setUp(self):
        super().setUp()
        self.author = self.comp.submitted_by
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        self._exchange(self._call())
        self.base = f"/api/v1/competitions/{self.comp.pk}/tracking/help"

    def _get(self, url, user):
        return self.client.get(url, HTTP_AUTHORIZATION=f"Bearer {user.api_token}")

    def test_its_editor_lists_the_calls_and_marks_one_answered(self):
        calls = self._get(self.base, self.author).json()
        self.assertEqual([c["name"] for c in calls], ["Petrov Ivan"])
        resp = self.client.post(
            f"{self.base}/{calls[0]['id']}/answer", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}"
        )
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(HelpCall.objects.get().answered_by, self.author)
        stranger = _user("stranger")
        self.assertEqual(self._get(self.base, stranger).status_code, 404)

    def test_the_banner_asks_for_the_open_calls_of_the_events_one_may_edit(self):
        self.assertEqual(len(self._get("/api/v1/tracking/help/open", self.author).json()), 1)
        self.assertEqual(self._get("/api/v1/tracking/help/open", self.rider_with_token()).json(), [])
        with override("en"):
            page = reverse("calendar")
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), 'id="tracking-help-banner"')
        self.client.force_login(self.rider)
        self.assertNotContains(self.client.get(page), 'id="tracking-help-banner"')
        HelpCall.objects.update(answered_at=timezone.now())
        self.assertEqual(self._get("/api/v1/tracking/help/open", self.author).json(), [])

    def test_the_banner_is_drawn_with_the_page_so_nothing_below_moves(self):
        with override("en"):
            page = reverse("calendar")
        self.client.force_login(self.author)
        html = self.client.get(page).content.decode()
        banner = html[html.index('id="tracking-help-banner"') - 80 :]
        banner = banner[: banner.index("</div>\n<script")]
        self.assertNotIn(" hidden", banner.split(">")[0])
        self.assertIn("Petrov Ivan", banner)
        self.assertIn(f'data-ids="{HelpCall.objects.get().pk}"', banner)
        HelpCall.objects.update(answered_at=timezone.now())
        html = self.client.get(page).content.decode()
        self.assertIn('role="alert" hidden', html)

    def test_a_call_stands_over_every_other_box_of_the_page(self):
        admin = _user("banner-admin", role=User.Role.ADMIN)
        _competition(location=self.comp.location, status=Competition.Status.PENDING_APPROVAL)
        self.client.force_login(admin)
        with override("en"):
            html = self.client.get(reverse("calendar")).content.decode()
        self.assertLess(html.index('id="tracking-help-banner"'), html.index("Awaiting your moderation"))

    def test_the_settings_page_shows_the_call_and_marks_it_answered(self):
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
            answer = reverse("tracking_help_answer", args=[self.comp.pk, HelpCall.objects.get().pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), 'id="tracking-help"')
        self.client.post(answer)
        self.assertFalse(HelpCall.objects.get().open)

    def test_a_calls_place_is_written_with_a_point_in_every_language_as_a_map_reads_it(self):
        call = HelpCall.objects.get()
        with override("ru"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), f"{call.lat:.5f}, {call.lon:.5f}")
        self.author.preferred_language = "ru"
        self.author.save(update_fields=["preferred_language"])
        help_calls.mail_calls()
        self.assertIn(f"{call.lat}, {call.lon}", mail.outbox[0].body)

    def test_the_settings_page_and_the_api_tell_the_places_time(self):
        call = HelpCall.objects.get()
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        moment = timezone.localtime(call.place_at, self.comp.timezone).strftime(help_calls.PAGE_MOMENT)
        self.assertContains(self.client.get(page), f"as of {moment}")
        called = timezone.localtime(call.at, self.comp.timezone).strftime(help_calls.PAGE_MOMENT)
        self.assertContains(self.client.get(page), f"called at {called}")  # when, the first question
        listed = self._get(self.base, self.author).json()[0]
        self.assertEqual(listed["place_at"], int(call.place_at.timestamp() * 1000))

    @override_settings(MAP_LINK_SERVICES=["osm"])
    def test_a_calls_place_opens_in_the_map_services_the_site_offers(self):
        with override("en"):
            page = reverse("tracking_settings", args=[self.comp.pk])
        self.client.force_login(self.author)
        self.assertContains(self.client.get(page), "openstreetmap.org")

    def rider_with_token(self):
        self.rider.api_token = uuid.uuid4()
        self.rider.save(update_fields=["api_token"])
        return self.rider


class BannerCostTest(TestCase):
    """The banner's check runs on every page of every signed-in member: a member who may edit none of the events
    costs the same whatever their number (no event's place is read for them)."""

    def _queries(self, events):
        for _ in range(events):
            author = _user(f"a{uuid.uuid4().hex[:6]}")
            comp = _competition(location=_location(), date_start=timezone.localdate(), submitted_by=author)
            EventTracking.objects.create(competition=comp, enabled=True)
        member = _user(f"m{uuid.uuid4().hex[:6]}")
        with CaptureQueriesContext(connection) as ctx:
            self.assertEqual(help_calls.open_for(member), [])
        return len(ctx.captured_queries)

    def test_the_banners_check_costs_the_same_whatever_the_number_of_events(self):
        self.assertEqual(self._queries(1), self._queries(5))


class HelpMailTest(_Calls, TrackedRiderCase):
    """The call's e-mail to the event's author, in their language, once (FR-046)."""

    def test_the_author_is_mailed_once_in_their_language_with_the_rider_and_place(self):
        author = self.comp.submitted_by
        author.preferred_language = "en"
        author.save(update_fields=["preferred_language"])
        self._exchange(self._call())
        self.assertEqual(help_calls.mail_calls(), 1)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [author.email])
        self.assertIn("Petrov Ivan", message.subject)
        self.assertIn(f"{LINE_LAT / 1e6}", message.body)
        self.assertEqual(help_calls.mail_calls(), 0)  # once

    def test_the_mail_is_plain_text_its_map_links_whole(self):
        self.entry.last_name = "O'Brien & Sons"
        self.entry.save(update_fields=["last_name"])
        self._exchange(self._call())
        help_calls.mail_calls()
        message = mail.outbox[0]
        self.assertIn("O'Brien & Sons", message.subject)
        self.assertIn("O'Brien & Sons", message.body)
        call = HelpCall.objects.get()
        with override(self.comp.submitted_by.preferred_language or "ru"):
            links = point_links(call.lat, call.lon, self.entry.display_name)
        self.assertTrue(links)
        for link in links:
            self.assertIn(link.url, message.body)
        self.assertNotIn("&amp;", message.body)

    def test_the_mail_tells_how_old_the_place_is(self):
        self._exchange(self._call_placed(300))
        help_calls.mail_calls()
        call = HelpCall.objects.get()
        moment = timezone.localtime(call.place_at, self.comp.timezone).strftime(help_calls.MAIL_MOMENT)
        self.assertIn(moment, mail.outbox[0].body)
        clock = timezone.localtime(call.at, self.comp.timezone).strftime("%Z")  # the clock named, not left to guess
        self.assertTrue(clock and f"{call.at.astimezone(self.comp.timezone):%H:%M} {clock}" in mail.outbox[0].body)

    def test_a_mail_that_told_no_place_is_followed_by_one_with_the_newer_place_once(self):
        self._exchange(self._call_placed(None))
        self.assertEqual(help_calls.mail_calls(), 1)
        self.assertEqual(help_calls.mail_calls(), 0)  # nothing newer yet
        self._exchange(self._call_placed(2))
        self.assertEqual(help_calls.mail_calls(), 1)
        newer = mail.outbox[1]
        with override(self.comp.submitted_by.preferred_language or "ru"):
            self.assertIn(gettext("A newer place: %(name)s, %(event)s").split(":")[0], newer.subject)
        self.assertIn(f"{LINE_LAT / 1e6}", newer.body)
        self._exchange(self._call_placed(1, lat=LINE_LAT + 500))
        self.assertEqual(help_calls.mail_calls(), 0)  # once
        self.assertEqual(len(mail.outbox), 2)

    def test_a_mail_that_told_an_old_place_is_followed_by_the_newer_one(self):
        self._exchange(self._call_placed(3600, lat=LINE_LAT - 1000))  # an hour before the press
        help_calls.mail_calls()
        self._exchange(self._call_placed(2))
        self.assertEqual(help_calls.mail_calls(), 1)
        self.assertIn(f"{LINE_LAT / 1e6}", mail.outbox[1].body)

    def test_a_mail_that_told_a_fresh_place_is_not_followed(self):
        self._exchange(self._call_placed(10))
        help_calls.mail_calls()
        self._exchange(self._call_placed(1, lat=LINE_LAT + 500))
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_call_answered_or_called_off_sends_no_more_mail(self):
        self._exchange(self._call_placed(None))
        help_calls.mail_calls()
        HelpCall.objects.update(answered_at=timezone.now())
        self._exchange(self._call_placed(2))
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_call_called_off_before_its_mail_raises_no_alarm(self):
        """Pressed and called off while the phone had no signal: its first request carries the calling off."""
        self._exchange(self._call(called_off=True))
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(mail.outbox, [])
        self.assertIsNotNone(HelpCall.objects.get().mailed_at)

    def test_a_call_called_off_after_its_mail_sends_that_once(self):
        self._exchange(self._call())
        help_calls.mail_calls()
        self._exchange(self._call(called_off=True))
        self.assertEqual(help_calls.mail_calls(), 1)
        self.assertEqual(help_calls.mail_calls(), 0)
        off = mail.outbox[1]
        with override(self.comp.submitted_by.preferred_language or "ru"):
            self.assertIn(gettext("Called off: %(name)s, %(event)s").split(":")[0], off.subject)
        self.assertNotIn(f"{LINE_LAT / 1e6}", off.body)  # no place to go to

    def test_with_no_author_nothing_is_sent_and_nothing_tried_again(self):
        type(self.comp).objects.filter(pk=self.comp.pk).update(submitted_by=None)
        self._exchange(self._call())
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(mail.outbox, [])
        self.assertIsNotNone(HelpCall.objects.get().mailed_at)

    def test_an_author_whose_account_is_switched_off_is_mailed_nothing(self):
        """As an event with no author: the call stays on the administrators' banner."""
        type(self.comp.submitted_by).objects.filter(pk=self.comp.submitted_by_id).update(is_active=False)
        self._exchange(self._call())
        self.assertEqual(help_calls.mail_calls(), 0)
        self.assertEqual(mail.outbox, [])
        self.assertIsNotNone(HelpCall.objects.get().mailed_at)

    def test_a_mail_that_does_not_go_is_tried_again(self):
        self._exchange(self._call())
        with mock.patch("tracking.help.send_mail", side_effect=OSError("down")):
            self.assertEqual(help_calls.mail_calls(), 0)
        self.assertIsNone(HelpCall.objects.get().mailed_at)
        self.assertEqual(help_calls.mail_calls(), 1)
