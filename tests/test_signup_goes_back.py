"""Whoever signs up on the way to a race comes back to it from the letter: a guest may not enter it before the address
is confirmed, and the letter's link opened the home page (audit, 2026-12-24)."""

import html
import re
from datetime import timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount, SocialLogin
from django.conf import settings
from django.core import mail
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.adapters import SocialAccountAdapter
from accounts.models import User
from tests.language_urls import in_language

RACE = "/en/calendar/12/register/"
APP = {"client_id": "1", "secret": "x"}
SERVICES = {name: {**settings.SOCIALACCOUNT_PROVIDERS[name], "APP": APP} for name in ("google", "strava", "github")}


def _link() -> str:
    found = re.findall(r"https?://[^/\s]+(/\S+/confirm-email/\S+)", str(mail.outbox[-1].body))
    return found[0]


class SignUpGoesBackTests(TestCase):
    def _sign_up(self, **more) -> User:
        password = "Strong-pass-2026"
        form = {"email": "new@example.com", "password1": password, "password2": password, "privacy": "on"}
        response = self.client.post(in_language(reverse("account_signup"), "en"), form | more)
        self.assertEqual(response.status_code, 302)
        return User.objects.get(email="new@example.com")

    def test_the_letter_leads_back_to_the_race_on_any_device(self):
        user = self._sign_up(next=RACE)
        link = _link()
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
        self.assertEqual(parse_qs(urlsplit(_link()).query), {"next": [RACE]})

    def test_another_site_is_not_led_to(self):
        self._sign_up(next="https://example.net/ride/")
        self.assertEqual(urlsplit(_link()).query, "")

    def test_a_member_s_new_address_has_nothing_to_go_back_to(self):
        user = self._sign_up(next=RACE)
        EmailAddress.objects.filter(user=user).update(verified=True)
        User.objects.filter(pk=user.pk).update(role=User.Role.PARTICIPANT)
        self.client.post(reverse("account_email"), {"action_add": "", "email": "newer@example.com"})
        self.assertEqual(mail.outbox[-1].to, ["newer@example.com"])
        self.assertEqual(urlsplit(_link()).query, "")


@override_settings(SOCIALACCOUNT_PROVIDERS=SERVICES)
class SignUpThroughAServiceTests(TestCase):
    def _sign_up(self, service: str, *addresses: EmailAddress) -> None:
        """Back from the service on the way to the race, the form asking for what the service did not give."""
        login = SocialLogin(
            user=User(),
            account=SocialAccount(provider=service, uid="42"),
            email_addresses=list(addresses),
            provider=SocialAccountAdapter().get_provider(RequestFactory().get("/"), service),
        )
        login.state = {"process": "login", "next": RACE}
        session = self.client.session
        session["socialaccount_sociallogin"] = login.serialize()
        session.save()
        form = {"email": "new@example.com", "privacy": "on"}
        response = self.client.post(in_language(reverse("socialaccount_signup"), "en"), form)
        self.assertRedirects(response, RACE, fetch_redirect_response=False)

    def test_an_address_typed_after_strava_gets_the_letter_and_it_leads_back(self):
        """(#766 review) Strava gives no address: every page sent such a guest to a letter that had never been sent."""
        self._sign_up("strava")
        self.assertEqual([letter.to for letter in mail.outbox], [["new@example.com"]])
        self.assertEqual(parse_qs(urlsplit(_link()).query), {"next": [RACE]})
        phone = Client()
        self.assertRedirects(phone.post(urlsplit(_link()).path, {"next": RACE}), RACE, fetch_redirect_response=False)
        self.assertEqual(User.objects.get(email="new@example.com").role, User.Role.PARTICIPANT)

    def test_a_letter_that_cannot_be_sent_does_not_stop_the_sign_up(self):
        """(#770 review) The account was made, and its member met an error page, not signed in."""
        down = patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=OSError("no mail"))
        with down, self.assertLogs("accounts.adapters", "ERROR"):
            self._sign_up("strava")
        user = User.objects.get(email="new@example.com")
        page = self.client.get(in_language(reverse("account_profile"), "en"))
        self.assertEqual(page.wsgi_request.user, user)
        self.assertNotContains(page, "Confirmation email sent to")
        self.assertContains(page, "Sorry, we could not send the confirmation email right now. Please try again later.")
        self.assertIsNone(user.last_mail_action_at)  # the profile's button sends it at once
        self.client.post(reverse("account_resend_confirmation"))
        self.assertEqual(parse_qs(urlsplit(_link()).query), {"next": [RACE]})

    def test_of_two_addresses_waiting_the_letter_asked_for_again_goes_to_the_one_the_profile_shows(self):
        """(#770 review) GitHub gave a second one, neither confirmed: the button answered with an error page."""
        self._sign_up("github", EmailAddress(email="other@example.com", verified=False))
        self.assertEqual(EmailAddress.objects.count(), 2)
        User.objects.update(last_mail_action_at=None)
        mail.outbox.clear()
        self.client.post(reverse("account_resend_confirmation"))
        self.assertEqual([letter.to for letter in mail.outbox], [["new@example.com"]])

    def test_an_address_the_service_vouches_for_gets_none(self):
        self._sign_up("google", EmailAddress(email="new@example.com", verified=True, primary=True))
        self.assertEqual(mail.outbox, [])
        self.assertEqual(User.objects.get(email="new@example.com").role, User.Role.PARTICIPANT)


class ForgottenPasswordGoesBackTests(TestCase):
    """A password forgotten on the way to a page: after the letter, the new password and the sign-in the member comes
    back to it. The app waiting to be allowed was lost so, its member signed in on the home page (2027-01-02)."""

    NEW = "A-new-pass-2027"

    def setUp(self):
        member = User.objects.create_user(username="member", email="member@example.com", password="Strong-pass-2026")
        EmailAddress.objects.create(user=member, email=member.email, verified=True, primary=True)

    def _forgot(self, back: str) -> str:
        """Where "Forgot your password?" leads from the sign-in asked for by `back`."""
        sign_in = in_language(reverse("account_login"), "en")
        page = self.client.get(f"{sign_in}?{urlencode({'next': back})}").content.decode()
        return html.unescape(re.findall(r'href="([^"]+)">Forgot your password\?', page)[0])

    def test_the_way_leads_back_through_the_letter_on_any_device(self):
        forgot = self._forgot(RACE)
        self.assertContains(self.client.get(forgot), f'<input type="hidden" name="next" value="{RACE}">', html=True)
        asked = self.client.post(urlsplit(forgot).path, {"email": "member@example.com", "next": RACE})
        # the page that says the letter is sent, not the one to come back to: nobody is signed in yet
        self.assertRedirects(asked, in_language(reverse("account_reset_password_done"), "en"))
        links = re.findall(r"https?://[^/\s]+(/\S+/password/reset/key/\S+)", str(mail.outbox[-1].body))
        self.assertEqual(len(links), len(settings.LANGUAGES))  # asked for without signing in: in every language
        for link in links:
            phone = Client()  # the letter is read elsewhere
            form = phone.get(link, follow=True)
            page, sign_in = form.redirect_chain[-1][0], f"/en/accounts/login/?{urlencode({'next': RACE})}"
            self.assertContains(form, f'<input type="hidden" name="next" value="{sign_in}">', html=True)
        changed = phone.post(urlsplit(page).path, {"password1": self.NEW, "password2": self.NEW, "next": sign_in})
        self.assertRedirects(changed, sign_in)
        signed_in = phone.post(
            in_language(reverse("account_login"), "en"),
            {"login": "member@example.com", "password": self.NEW, "next": RACE},
        )
        self.assertRedirects(signed_in, RACE, fetch_redirect_response=False)

    def test_another_site_is_not_led_to_and_without_a_page_all_is_as_before(self):
        reset = in_language(reverse("account_reset_password"), "en")
        self.assertEqual(self._forgot("https://evil.example/"), reset)
        self.assertEqual(self._forgot(""), reset)
        self.client.post(reset, {"email": "member@example.com", "next": "https://evil.example/"})
        self.assertNotIn("next=", str(mail.outbox[-1].body))
