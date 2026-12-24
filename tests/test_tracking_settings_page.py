"""The event's timing-by-tracks settings page (issue #447, FR-001, FR-002)."""

from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext, override

from accounts.models import User
from api.tests import _competition, _user
from knowledge.models import KnowledgeArticle
from tracking.models import EventTracking, Gate, GateKind


class TrackingSettingsPageTest(TestCase):
    def setUp(self):
        self.author = _user("author", role=User.Role.ORGANIZER)
        self.comp = _competition(submitted_by=self.author)
        with override("en"):
            self.url = reverse("tracking_settings", args=[self.comp.pk])
            self.detail = reverse("competition_detail", args=[self.comp.pk])

    def test_only_one_who_may_edit_the_event_opens_it(self):
        self.client.force_login(_user("stranger"))
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.author)
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'name="enabled"')
        self.assertFalse(EventTracking.objects.exists())

    def test_the_page_carries_the_events_gates_for_its_map(self):
        tracking = EventTracking.objects.create(competition=self.comp)
        Gate.objects.create(tracking=tracking, kind=GateKind.CIRCLE, lat=43, lon=76, radius_m=30, point=0)
        self.client.force_login(self.author)
        resp = self.client.get(self.url)
        self.assertContains(resp, 'id="tracking-gates-data"')
        self.assertContains(resp, f"/api/v1/competitions/{self.comp.pk}/tracking/gates")
        self.assertContains(resp, '"radius_m": 30')

    def test_a_gates_fields_are_explained_and_the_sites_own_guide_linked(self):
        """(audit, 2026-12-24) Nine fields in the program's own words, none explained, and the guide not named."""
        self.client.force_login(self.author)
        page = self.client.get(self.url).content.decode()
        fields = ("point", "point-back", "radius", "pause", "is-start", "starts-groups", "burst-s", "burst-percent")
        for field in fields:
            self.assertRegex(page, rf'<input[^>]* id="gate-{field}" aria-describedby="gate-{field}-hint"')
            self.assertRegex(page, rf'id="gate-{field}-hint">[^<]')
        self.assertEqual(page.count('aria-describedby="gate-name-hint"'), 3)
        self.assertNotIn("step by step", page)  # nothing published, nothing linked
        guide = KnowledgeArticle.objects.create(
            title="Timing by tracks", locale="en", slug=settings.TRACKING_GUIDES["en"], published_by=self.author
        )
        self.assertContains(
            self.client.get(self.url), f'<a href="{guide.get_absolute_url()}">How to referee a race by tracks'
        )

    def test_who_sees_the_riders_says_those_who_may_edit_see_them_always_with_no_delay(self):
        self.client.force_login(self.author)
        hint_id = "id_audience_helptext"
        with override("ru"):
            resp = self.client.get(reverse("tracking_settings", args=[self.comp.pk]))
            hint = gettext("Those who may edit the event always see the riders, with no delay.")
        self.assertNotEqual(hint, "Those who may edit the event always see the riders, with no delay.")
        self.assertContains(resp, f'<fieldset class="mb-3" aria-describedby="{hint_id}">')
        self.assertContains(resp, f'id="{hint_id}">{hint}</div>')

    def test_saving_switches_it_on_and_keeps_the_settings(self):
        self.client.force_login(self.author)
        data = {
            "enabled": "on",
            "priority": "70",
            "audience": "riders",
            "mark_fields": ["name", "bib"],
            "delay_s": "600",
            "delay_moving_only": "on",
            "silent_after_s": "900",
            "margin_h": "12",
        }
        self.assertRedirects(self.client.post(self.url, data), self.url)
        tracking = EventTracking.objects.get(competition=self.comp)
        self.assertTrue(tracking.enabled)
        self.assertEqual((tracking.priority, tracking.audience, tracking.mark_fields), (70, "riders", ["name", "bib"]))
        self.assertEqual((tracking.delay_s, tracking.silent_after_s, tracking.margin_h), (600, 900, 12))

    def test_a_setting_out_of_bounds_is_said_and_nothing_saved(self):
        self.client.force_login(self.author)
        resp = self.client.post(
            self.url,
            {"priority": "100", "audience": "editors", "delay_s": "0", "silent_after_s": "1800", "margin_h": "24"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "text-danger")
        self.assertFalse(EventTracking.objects.exists())

    def test_the_event_page_says_whether_it_is_on_to_its_editor(self):
        self.client.force_login(self.author)
        self.assertContains(self.client.get(self.detail), self.url)
        stranger = _user("reader")
        self.client.force_login(stranger)
        self.assertNotContains(self.client.get(self.detail), self.url)
