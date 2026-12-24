"""A sign-in lives two weeks from the member's last day on the site, not from the day they signed in: whoever came daily
was signed out every fortnight all the same, and lost the form they were filling (audit, 2026-12-24)."""

from datetime import datetime, timedelta
from unittest import mock

from django.conf import settings
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from accounts.models import User

START = timezone.make_aware(datetime(2026, 12, 1, 12))
PAGE = "/en/calendar/list/"


class KeptSignInTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("member", "member@example.com", "pw", role=User.Role.PARTICIPANT)

    def _visit(self, day: float, page: str = PAGE, **more):
        with mock.patch("django.utils.timezone.now", return_value=START + timedelta(days=day)):
            return self.client.get(page, **more)

    def _sign_in(self):
        with mock.patch("django.utils.timezone.now", return_value=START):
            self.client.force_login(self.member)

    def test_whoever_keeps_coming_stays_signed_in(self):
        self._sign_in()
        for day in (13, 26, 39):
            page = self._visit(day)
            self.assertEqual(page.context["user"], self.member)
            self.assertEqual(page.cookies[settings.SESSION_COOKIE_NAME]["max-age"], settings.SESSION_COOKIE_AGE)
        self.assertTrue(self._visit(54).context["user"].is_anonymous)

    def test_a_day_s_visits_write_the_session_once_and_a_script_s_request_never(self):
        self._sign_in()
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self._visit(1, "/en/calendar/events/").cookies)
        self.assertIn(settings.SESSION_COOKIE_NAME, self._visit(1).cookies)
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self._visit(1.1).cookies)

    def test_a_guest_and_a_token_get_no_session(self):
        self.assertNotIn(settings.SESSION_COOKIE_NAME, self._visit(1).cookies)
        self.member.api_token = "7d1c1d3e-2f1b-4c0e-9a55-0d5b8f0f2b11"
        self.member.save(update_fields=["api_token"])
        answer = self._visit(1, "/api/v1/cabinet/sections", HTTP_AUTHORIZATION=f"Bearer {self.member.api_token}")
        self.assertEqual(answer.status_code, 200)
        self.assertFalse(Session.objects.exists())
