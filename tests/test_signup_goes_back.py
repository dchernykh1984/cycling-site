"""Whoever signs up on the way to a race comes back to it from the letter: a guest may not enter it before the address
is confirmed, and the letter's link opened the home page (audit, 2026-12-24)."""

import html
import re
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

from allauth.account.models import EmailAddress
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from tests.language_urls import in_language

RACE = "/en/calendar/12/register/"


class SignUpGoesBackTests(TestCase):
    def _sign_up(self, **more) -> User:
        password = "Strong-pass-2026"
        form = {"email": "new@example.com", "password1": password, "password2": password, "privacy": "on"}
        response = self.client.post(in_language(reverse("account_signup"), "en"), form | more)
        self.assertEqual(response.status_code, 302)
        return User.objects.get(email="new@example.com")

    def _link(self) -> str:
        found = re.findall(r"https?://[^/\s]+(/\S+/confirm-email/\S+)", str(mail.outbox[-1].body))
        return found[0]

    def test_the_letter_leads_back_to_the_race_on_any_device(self):
        user = self._sign_up(next=RACE)
        link = self._link()
        self.assertEqual(parse_qs(urlsplit(link).query), {"next": [RACE]})
        phone = Client()  # the letter is read elsewhere, where nobody is signed in
        page = phone.get(link)
        self.assertContains(page, f'<input type="hidden" name="next" value="{RACE}">', html=True)
        self.assertRedirects(phone.post(urlsplit(link).path, {"next": RACE}), RACE, fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.PARTICIPANT)

    def test_every_button_that_creates_an_account_keeps_the_page(self):
        """(review) The menu's and the hint's lost it: the letter led home after all."""
        kept = in_language(f"{reverse('account_signup')}?{urlencode({'next': '/en/news/?page=1'})}", "en")
        page = self.client.get("/en/news/?page=1").content.decode()
        self.assertEqual(page.count(f'href="{kept}"'), 2)
        # the sign-in page the race's "Register" opens: its menu's button leads on to the race
        page = self.client.get(f"/en/accounts/login/?{urlencode({'next': RACE})}").content.decode()
        self.assertEqual(self._ways(page), {RACE})
        # and still does once the form came back with a mistake: no account under the address typed
        for form, sent in (("login", {"login": "nobody@example.com", "password": "x"}), ("signup", {"email": "no"})):
            page = self.client.post(f"/en/accounts/{form}/", {**sent, "next": RACE}).content.decode()
            self.assertEqual(self._ways(page), {RACE}, form)

    def _ways(self, page: str) -> set[str]:
        """Where each link of the page that creates an account leads on to."""
        ways = re.findall(r'href="(/en/accounts/signup/[^"]*)"', page)
        return {parse_qs(urlsplit(html.unescape(way)).query).get("next", [""])[0] for way in ways}

    def test_so_does_a_letter_asked_for_again(self):
        user = self._sign_up(next=RACE)
        User.objects.filter(pk=user.pk).update(last_mail_action_at=timezone.now() - timedelta(hours=1))
        self.client.post(reverse("account_resend_confirmation"))
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(parse_qs(urlsplit(self._link()).query), {"next": [RACE]})

    def test_another_site_is_not_led_to(self):
        self._sign_up(next="https://example.net/ride/")
        self.assertEqual(urlsplit(self._link()).query, "")

    def test_a_member_s_new_address_has_nothing_to_go_back_to(self):
        user = self._sign_up(next=RACE)
        EmailAddress.objects.filter(user=user).update(verified=True)
        User.objects.filter(pk=user.pk).update(role=User.Role.PARTICIPANT)
        self.client.post(reverse("account_email"), {"action_add": "", "email": "newer@example.com"})
        self.assertEqual(mail.outbox[-1].to, ["newer@example.com"])
        self.assertEqual(urlsplit(self._link()).query, "")
