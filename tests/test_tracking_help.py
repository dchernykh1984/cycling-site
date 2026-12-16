"""A rider's call for help (issue #447, research R12, FR-041): taken once for its own id whenever the key is good,
with the place the same exchange tells, called off by its rider, given back in the phone's state."""

import json
import uuid
from unittest import mock

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from api.tests import _user
from locations.maps import point_links
from tests.test_tracking_crossings import LINE_LAT, LON, PHONE, TrackedRiderCase, _piece
from tracking import help as help_calls
from tracking.models import HelpCall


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


class HelpTest(_Calls, TrackedRiderCase):
    def test_a_call_is_taken_once_with_the_place_its_exchange_tells(self):
        first = self._exchange(self._call()).json()
        self.assertEqual(first["help"], {"id": "c0ffee01", "received": True, "called_off": False, "answered": False})
        self._exchange(self._call())
        call = HelpCall.objects.get()
        self.assertEqual((round(call.lat * 1e6), round(call.lon * 1e6)), (LINE_LAT, LON))
        self.assertTrue(call.open)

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

    def test_with_no_author_nothing_is_sent_and_nothing_tried_again(self):
        type(self.comp).objects.filter(pk=self.comp.pk).update(submitted_by=None)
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
