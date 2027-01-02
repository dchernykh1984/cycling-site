"""The desktop app's sign-in through the site (issue #618, FR-DSK-010, FR-DSK-011): the allow page, the code's
exchange, the token on the virtual ride's API alone with a member's powers, its list and its revocation."""

import base64
import hashlib
import re
import secrets
import uuid
from datetime import timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

from allauth.account.models import EmailAddress
from django.conf import settings
from django.core import mail
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape
from django.utils.translation import gettext

from accounts import roles
from accounts.models import User
from tests.language_urls import in_language
from trainer import app_tokens
from trainer.models import AppCode, AppToken, GroupRide

API = "/api/v1/virtual-ride"
BACK = "http://127.0.0.1:52811/callback"
INSTALLATION = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit"
SAFARI = f"{MAC}/605.1.15 (KHTML, like Gecko) Version/27.2 Safari/605.1.15"
CHROME = f"{MAC}/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
ANDROID_TABLET = (
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
)
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 27_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
    "Version/27.2 Mobile/15E148 Safari/604.1"
)


def _member(name, role=User.Role.PARTICIPANT, **extra):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="Pass1234!", role=role, **extra
    )


def _pkce():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _asked(challenge, back=BACK, **changed):
    asked = {
        "redirect_uri": back,
        "state": "s-1",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "installation": INSTALLATION,
        "name": "Virtual Ride, macOS",
    }
    asked.update(changed)
    return asked


class AllowPageTests(TestCase):
    def setUp(self):
        self.member = _member("anna")
        self.client.force_login(self.member)
        self.verifier, self.challenge = _pkce()
        self.url = reverse("virtual_ride_app_allow")

    def test_it_names_the_member_and_what_the_token_allows(self):
        page = self.client.get(self.url, _asked(self.challenge))
        self.assertContains(page, self.member.public_display_name)
        self.assertContains(page, "intervals.icu")
        # the token reads the member's workouts and FTP and sets the account's language (FR-DSK-010)
        training = gettext(
            "read your workouts and your FTP in Training, keep an FTP you type, and set your account's language;"
        )
        self.assertContains(page, training)
        self.assertContains(page, 'name="allow"')

    def test_only_the_app_s_own_loopback_address_and_an_s256_challenge_are_taken(self):
        for back in (
            "http://127.0.0.1:1@evil.example/callback",
            "http://evil.example:52811/callback",
            "https://127.0.0.1:52811/callback",
            "http://127.0.0.1:52811/other",
            "http://127.0.0.1:52811/callback?next=x",
            "http://localhost:52811/callback",
            "http://127.0.0.1/callback",
            "http://127.0.0.1:0/callback",
            "http://127.0.0.1:70000/callback",
            "//127.0.0.1:52811/callback",
            "http://127.0.0.1:52811/callback#x",
            " http://127.0.0.1:52811/callback",
        ):
            self.assertEqual(self.client.get(self.url, _asked(self.challenge, back)).status_code, 400, back)
        self.assertEqual(
            self.client.get(self.url, _asked(self.challenge, code_challenge_method="plain")).status_code, 400
        )
        self.assertEqual(self.client.get(self.url, _asked("short")).status_code, 400)
        self.assertEqual(
            self.client.get(self.url, _asked(self.challenge, "http://[::1]:52811/callback")).status_code, 200
        )

    def test_allowing_is_a_post_with_csrf(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.member)
        self.assertEqual(strict.post(self.url, {**_asked(self.challenge), "allow": "1"}).status_code, 403)
        self.assertFalse(AppCode.objects.exists())

    def test_allow_sends_a_one_time_code_home_and_cancel_says_no(self):
        answer = self.client.post(self.url, {**_asked(self.challenge), "allow": "1"})
        self.assertEqual(answer.status_code, 302)
        home = urlsplit(answer["Location"])
        self.assertEqual(f"{home.scheme}://{home.netloc}{home.path}", BACK)
        got = parse_qs(home.query)
        self.assertEqual(got["state"], ["s-1"])
        self.assertEqual(got["lang"], ["ru"])  # the app's own page after this one speaks its language (#822)
        # only the code's hash is kept
        self.assertEqual(AppCode.objects.get().code_hash, hashlib.sha256(got["code"][0].encode()).hexdigest())
        refused = parse_qs(
            urlsplit(self.client.post(self.url, {**_asked(self.challenge), "deny": "1"})["Location"]).query
        )
        self.assertEqual((refused["error"], refused["lang"]), (["access_denied"], ["ru"]))

    def test_in_safari_allow_opens_the_app_by_its_own_address_from_a_page_that_stays(self):
        # told to warn before a website over HTTP, Safari stopped at the loopback address: the app's member stayed a
        # Guest in it (the maintainer, 2027-01-02)
        asked = _asked(self.challenge, link="1")
        page = self.client.post(self.url, {**asked, "allow": "1"}, headers={"user-agent": SAFARI})
        self.assertEqual(page.status_code, 200)
        self.assertIn("no-store", page.headers["Cache-Control"])  # it holds the code
        links = re.findall(r'href="([^"]*/callback[^"]*)"', page.content.decode())
        own, loopback = (link.replace("&amp;", "&") for link in links)
        self.assertTrue(own.startswith("team.universalbicycle.virtualride:/callback?"), own)
        self.assertTrue(loopback.startswith(f"{BACK}?"), loopback)
        self.assertEqual(urlsplit(own).query, urlsplit(loopback).query)
        answer = parse_qs(urlsplit(own).query)
        self.assertEqual(answer["state"], ["s-1"])
        # the code is the loopback address's whichever way it comes back
        self.assertIsNotNone(app_tokens.exchange(answer["code"][0], self.verifier, BACK, INSTALLATION))
        # cancelled: nothing is left to do in the app
        said_no = self.client.post(self.url, {**asked, "deny": "1"}, headers={"user-agent": SAFARI})
        self.assertRedirects(said_no, f"{BACK}?error=access_denied&state=s-1&lang=ru", fetch_redirect_response=False)

    def test_other_browsers_and_the_apps_without_an_address_of_their_own_come_back_by_the_loopback_one(self):
        for agent, link in ((CHROME, "1"), (SAFARI, "")):
            with self.subTest(agent=agent, link=link):
                asked = _asked(self.challenge, link=link)
                sent = self.client.post(self.url, {**asked, "allow": "1"}, headers={"user-agent": agent})
                self.assertEqual(sent.status_code, 302)
                self.assertTrue(sent.url.startswith(f"{BACK}?code="), sent.url)
        # such an app's member is told beforehand of what Safari may show
        for agent, link, told in ((SAFARI, "", 1), (SAFARI, "1", 0), (CHROME, "", 0)):
            with self.subTest(agent=agent, link=link, told=told):
                page = self.client.get(self.url, _asked(self.challenge, link=link), headers={"user-agent": agent})
                self.assertContains(page, "Chrome", count=told)

    def test_a_phone_or_a_tablet_is_told_the_app_is_on_the_computer(self):
        # the confirmation letter, read there, leads to this page too
        said = gettext(
            "This device cannot hand the sign-in over: the app is on the computer. Open this page there, or start the "
            "sign-in in the app again."
        )
        for agent in (IPHONE, ANDROID_TABLET):
            with self.subTest(agent=agent):
                page = self.client.get(self.url, _asked(self.challenge), headers={"user-agent": agent})
                self.assertNotContains(page, 'name="allow"')
                self.assertContains(page, said)

    def test_it_opens_in_the_reader_s_language_not_in_the_app_s(self):
        """An app on an English computer opened it in English for a member who reads the site in Russian (#822)."""
        asked = _asked(self.challenge)
        english = in_language(self.url, "en")
        # from the one that counts least: the app's, the browser's own, the one picked in it, the one the member keeps
        self.assertEqual(self.client.get(english, asked).status_code, 200)
        self.assertEqual(
            self.client.get(english, asked, headers={"accept-language": "de-DE,de;q=0.9"}).status_code, 200
        )
        browsers = {"accept-language": "de, ru-RU;q=0.9, en;q=0.8"}
        sent = self.client.get(english, asked, headers=browsers)
        self.assertRedirects(sent, f"{in_language(self.url, 'ru')}?{urlencode(asked)}")
        self.assertIn(
            "no-store", sent["Cache-Control"]
        )  # Safari kept such a redirect and sent its reader back for ever
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "kk"
        sent = self.client.get(english, asked, headers=browsers)
        self.assertRedirects(sent, f"{in_language(self.url, 'kk')}?{urlencode(asked)}")
        self.member.preferred_language = "ru"
        self.member.save()
        # the account's wins over the browser's, and the address is kept whole: what the app waits for is in it
        sent = self.client.get(english, asked)
        self.assertRedirects(sent, f"{in_language(self.url, 'ru')}?{urlencode(asked)}")
        for form in ({"allow": "1"}, {"deny": "1"}):  # a press is never lost to it
            self.assertIn(BACK, self.client.post(english, {**asked, **form})["Location"])

    def test_a_guest_meets_the_sign_in_in_the_language_picked_in_this_browser(self):
        # none picked, or none of the site's: the browser's own
        for language, lands in ((None, "ru"), ("kk", "kk"), ("xx", "ru"), ("", "ru")):
            guest = Client(headers={"accept-language": "ru,en;q=0.8"})
            if language is not None:
                guest.cookies[settings.LANGUAGE_COOKIE_NAME] = language
            answer = guest.get(in_language(self.url, "en"), _asked(self.challenge), follow=True)
            sign_in = in_language(reverse("account_login"), lands)
            self.assertTrue(answer.redirect_chain[-1][0].startswith(sign_in), (language, answer.redirect_chain))

    def test_a_guest_signs_in_first(self):
        self.assertIn(reverse("account_login"), Client().get(self.url, _asked(self.challenge))["Location"])

    def _letter_leads_to(self) -> tuple[str, str]:
        """The last letter's link and the page it goes on to."""
        link = re.findall(r"https?://[^/\s]+(/\S+/confirm-email/\S+)", str(mail.outbox[-1].body))[0]
        return urlsplit(link).path, parse_qs(urlsplit(link).query)["next"][0]

    def test_an_unconfirmed_member_confirms_the_address_from_here_and_comes_back(self):
        """They were sent to the profile, where nothing spoke of the app, and it stayed a Guest's (2027-01-02)."""
        member = _member("new", role=User.Role.GUEST)
        EmailAddress.objects.create(user=member, email=member.email, primary=True)
        self.client.force_login(member)
        here, again = f"{self.url}?{urlencode(_asked(self.challenge))}", reverse("account_resend_confirmation")
        page = self.client.get(here)
        self.assertNotContains(page, 'name="allow"')
        self.assertContains(page, member.email)
        self.assertContains(page, f'<input type="hidden" name="next" value="{escape(here)}">', html=True)
        self.client.post(here, {**_asked(self.challenge), "allow": "1"})
        self.assertFalse(AppCode.objects.exists())  # nor does a form from before give a code
        sent = self.client.post(again, {"next": here}, follow=True)
        self.assertRedirects(sent, here)
        self.assertGreater(sent.context["resend_cooldown_seconds"], 0)  # the button counts down: the letter has gone
        link, leads_to = self._letter_leads_to()
        self.assertEqual(leads_to, here)
        self.assertContains(self.client.post(link, {"next": here}, follow=True), 'name="allow"')

    def test_an_address_mistyped_at_the_sign_up_is_changed_from_here_and_its_letter_leads_back(self):
        """The letter went to the mistyped one alone, over and over; the profile had the button (#861 review)."""
        member = _member("typo", role=User.Role.GUEST)
        EmailAddress.objects.create(user=member, email=member.email, primary=True)
        self.client.force_login(member)
        here = f"{self.url}?{urlencode(_asked(self.challenge))}"
        change = f"{reverse('account_email')}?{urlencode({'next': here}, safe='/')}"
        self.assertContains(self.client.get(here), f'href="{change}"')
        self.client.get(change)
        self.client.post(reverse("account_email"), {"email": "right@example.com", "action_add": ""})
        self.assertEqual(mail.outbox[-1].to, ["right@example.com"])
        self.assertEqual(self._letter_leads_to()[1], here)

    def test_a_look_at_it_does_not_take_the_page_a_sign_up_was_begun_from(self):
        """A letter asked for days later in the profile led to an app that waited no more (#861 review)."""
        member = _member("racer", role=User.Role.GUEST)
        EmailAddress.objects.create(user=member, email=member.email, primary=True)
        self.client.force_login(member)
        race, again = reverse("calendar_list"), reverse("account_resend_confirmation")
        self.client.post(again, {"next": race})
        self.client.get(self.url, _asked(self.challenge))
        User.objects.filter(pk=member.pk).update(last_mail_action_at=None)  # the minute between two letters is over
        self.client.post(again)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(self._letter_leads_to()[1], race)

    def test_a_member_without_an_address_adds_one_and_its_letter_leads_back(self):
        member = User.objects.create_user(username="strava", email="", role=User.Role.GUEST)
        self.client.force_login(member)
        here = f"{self.url}?{urlencode(_asked(self.challenge))}"
        add = f"{reverse('account_email')}?{urlencode({'next': here}, safe='/')}"
        page = self.client.get(here)
        self.assertContains(page, f'href="{add}"')
        self.assertNotContains(page, "</strong> (")  # no brackets round an address there is none of (#861 review)
        self.client.get(add)
        self.client.post(reverse("account_email"), {"email": "later@example.com", "action_add": ""})
        self.assertEqual(self._letter_leads_to()[1], here)

    def test_a_guest_whose_address_is_confirmed_is_told_so_in_the_profile(self):
        member = _member("demoted", role=User.Role.GUEST)
        EmailAddress.objects.create(user=member, email=member.email, primary=True, verified=True)
        self.client.force_login(member)
        self.assertRedirects(self.client.get(self.url, _asked(self.challenge)), reverse("account_profile"))


class ExchangeTests(TestCase):
    def setUp(self):
        self.member = _member("anna")
        self.verifier, challenge = _pkce()
        self.code = app_tokens.issue_code(
            self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION
        )

    def _exchange(self, **changed):
        body = {"code": self.code, "code_verifier": self.verifier, "redirect_uri": BACK, "installation": INSTALLATION}
        body.update(changed)
        return self.client.post(f"{API}/app/token", body, content_type="application/json")

    def test_the_code_and_its_verifier_give_a_token_kept_only_as_its_hash(self):
        answer = self._exchange()
        self.assertEqual(answer.status_code, 200)
        token = answer.json()["token"]
        kept = AppToken.objects.get()
        self.assertEqual(kept.token_hash, hashlib.sha256(token.encode()).hexdigest())
        self.assertNotIn(token, str(AppToken.objects.values_list()))

    def test_codes_never_exchanged_leave_once_their_lifetime_is_past(self):
        AppCode.objects.update(created_at=timezone.now() - app_tokens.APP_CODE_LIFETIME - timedelta(seconds=1))
        _, challenge = _pkce()
        app_tokens.issue_code(self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        self.assertEqual(AppCode.objects.count(), 1)  # the new one alone

    def test_a_code_goes_once_a_wrong_verifier_spends_it_and_an_old_one_is_refused(self):
        self.assertEqual(self._exchange(code_verifier="x" * 50).status_code, 400)
        self.assertEqual(self._exchange().status_code, 400)  # spent by the wrong try
        _, challenge = _pkce()
        code = app_tokens.issue_code(self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        AppCode.objects.update(created_at=timezone.now() - app_tokens.APP_CODE_LIFETIME - timedelta(seconds=1))
        self.assertEqual(self._exchange(code=code).status_code, 400)

    def test_the_code_is_for_its_own_address_and_installation(self):
        self.assertEqual(self._exchange(redirect_uri="http://127.0.0.1:1/callback").status_code, 400)
        verifier, challenge = _pkce()
        code = app_tokens.issue_code(self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        self.assertEqual(
            self._exchange(code=code, code_verifier=verifier, installation="other-installation").status_code, 400
        )

    def test_a_new_token_of_the_same_installation_takes_the_earlier_one_s_place(self):
        first = self._exchange().json()["token"]
        verifier, challenge = _pkce()
        code = app_tokens.issue_code(self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        second = self._exchange(code=code, code_verifier=verifier).json()["token"]
        self.assertEqual(AppToken.objects.count(), 1)
        self.assertEqual(self.client.get(f"{API}/me", HTTP_AUTHORIZATION=f"Bearer {first}").status_code, 401)
        self.assertEqual(self.client.get(f"{API}/me", HTTP_AUTHORIZATION=f"Bearer {second}").status_code, 200)


def _token(member, installation=INSTALLATION):
    verifier, challenge = _pkce()
    code = app_tokens.issue_code(member, redirect_uri=BACK, challenge=challenge, installation=installation)
    return app_tokens.exchange(code, verifier, BACK, installation)


class TokenUseTests(TestCase):
    def setUp(self):
        self.member = _member("anna")
        self.token, self.row = _token(self.member)
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def test_it_rides_for_its_member_on_the_virtual_ride_s_api_alone(self):
        me = self.client.get(f"{API}/me", **self.auth).json()
        self.assertEqual((me["authenticated"], me["user_id"]), (True, self.member.pk))
        self.assertEqual(self.client.get(f"{API}/rides", **self.auth).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/registrations/", **self.auth).status_code, 401)

    def test_it_stops_for_an_inactive_or_unconfirmed_account(self):
        User.objects.filter(pk=self.member.pk).update(is_active=False)
        self.assertEqual(self.client.get(f"{API}/rides", **self.auth).status_code, 401)
        User.objects.filter(pk=self.member.pk).update(is_active=True, role=User.Role.GUEST)
        self.assertEqual(self.client.get(f"{API}/rides", **self.auth).status_code, 401)

    def test_its_last_use_is_written_at_most_every_fifteen_minutes(self):
        self.client.get(f"{API}/rides", **self.auth)
        first = AppToken.objects.get().last_used_at
        self.client.get(f"{API}/rides", **self.auth)
        self.assertEqual(AppToken.objects.get().last_used_at, first)
        AppToken.objects.update(last_used_at=first - app_tokens.APP_TOKEN_USE_EVERY)
        self.client.get(f"{API}/rides", **self.auth)
        self.assertGreater(AppToken.objects.get().last_used_at, first)

    def test_an_organizer_acts_through_it_with_a_member_s_powers(self):
        organizer = _member("olga", role=User.Role.ORGANIZER)
        token, _ = _token(organizer, installation="organizer-install")
        me = self.client.get(f"{API}/me", HTTP_AUTHORIZATION=f"Bearer {token}").json()
        # no Discord room through the app; "Add it to the calendar" is still offered, and opens the site
        self.assertEqual((me["discord_rooms"], me["organizes"]), (False, True))
        stand_in = roles.member_powers(organizer)
        self.assertFalse(roles.at_least(stand_in, roles.OPEN_DISCORD_ROOMS))
        with self.assertRaises(RuntimeError):
            stand_in.save()
        organizer.refresh_from_db()
        self.assertEqual(organizer.role, User.Role.ORGANIZER)

    def test_an_admin_or_an_organizer_acts_through_it_as_a_member_beyond_their_own_rides(self):
        # an admin cancels another host's ride with their own token, never through the app's
        admin = _member("adam", role=User.Role.ADMIN, api_token=uuid.uuid4())
        app_token, _ = _token(admin, installation="admin-install")
        host = _member("hana")
        group = GroupRide.objects.create(host=host, route="center", start_at=timezone.now() + timedelta(days=1))
        cancel = f"{API}/groups/{group.pk}/cancel"
        self.assertEqual(self.client.post(cancel, HTTP_AUTHORIZATION=f"Bearer {app_token}").status_code, 403)
        self.assertEqual(self.client.post(cancel, HTTP_AUTHORIZATION=f"Bearer {admin.api_token}").status_code, 200)
        # an organizer opens no Discord room through it
        organizer = _member("olga", role=User.Role.ORGANIZER)
        token, _ = _token(organizer, installation="organizer-install")
        body = {"route": "center", "route_name": "Loop", "kind": "race", "start_in_s": 120, "discord_room": True}
        gathered = self.client.post(
            f"{API}/groups", body, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {token}"
        )
        self.assertEqual(gathered.status_code, 403)

    def test_through_it_the_app_lists_and_revokes_only_itself(self):
        other, _ = _token(self.member, installation="another-computer")
        mine = self.client.get(f"{API}/app/tokens", **self.auth).json()
        self.assertEqual([(t["id"], t["this"]) for t in mine], [(self.row.pk, True)])
        another = AppToken.objects.exclude(pk=self.row.pk).get()
        self.assertEqual(self.client.delete(f"{API}/app/tokens/{another.pk}", **self.auth).status_code, 404)
        self.assertEqual(self.client.delete(f"{API}/app/tokens/{self.row.pk}", **self.auth).status_code, 204)
        self.assertEqual(self.client.get(f"{API}/rides", **self.auth).status_code, 401)
        # the member's session sees and revokes any of theirs
        self.client.force_login(self.member)
        self.assertEqual([t["id"] for t in self.client.get(f"{API}/app/tokens").json()], [another.pk])
        self.assertEqual(self.client.delete(f"{API}/app/tokens/{another.pk}").status_code, 204)
        self.assertEqual(Client().get(f"{API}/rides", HTTP_AUTHORIZATION=f"Bearer {other}").status_code, 401)


class LanguageTests(TestCase):
    """The app speaks its member's account's language, and its menu changes the account's (issue #618)."""

    def setUp(self):
        self.member = _member("anna", preferred_language="kk")
        self.token, self.row = _token(self.member)
        self.auth = {"HTTP_AUTHORIZATION": f"Bearer {self.token}"}

    def test_signing_in_and_me_name_the_account_s_language(self):
        self.assertEqual(self.client.get(f"{API}/me", **self.auth).json()["language"], "kk")
        # signing in again on the same installation (its earlier token goes) names it too
        verifier, challenge = _pkce()
        code = app_tokens.issue_code(self.member, redirect_uri=BACK, challenge=challenge, installation=INSTALLATION)
        body = {"code": code, "code_verifier": verifier, "redirect_uri": BACK, "installation": INSTALLATION}
        got = self.client.post(f"{API}/app/token", body, content_type="application/json").json()
        self.assertEqual(got["language"], "kk")
        # an account that follows the page's language names none, and a guest none
        User.objects.filter(pk=self.member.pk).update(preferred_language="")
        again = {"HTTP_AUTHORIZATION": f"Bearer {got['token']}"}
        self.assertFalse(self.client.get(f"{API}/me", **again).json().get("language"))
        self.assertFalse(Client().get(f"{API}/me").json().get("language"))

    def test_the_app_s_menu_sets_the_account_s_language_to_one_of_the_site_s(self):
        put = lambda language, **auth: self.client.put(  # noqa: E731
            f"{API}/me/language", {"language": language}, content_type="application/json", **auth
        )
        self.assertEqual(put("en", **self.auth).status_code, 204)
        self.member.refresh_from_db()
        self.assertEqual(self.member.preferred_language, "en")
        self.assertEqual(put("de", **self.auth).status_code, 422)
        self.assertEqual(
            Client().put(f"{API}/me/language", {"language": "ru"}, content_type="application/json").status_code, 401
        )
        self.member.refresh_from_db()
        self.assertEqual(self.member.preferred_language, "en")


class CabinetTests(TestCase):
    """The desktop apps in the cabinet's virtual rides card (issue #618, T052) and the page's line about the app."""

    def setUp(self):
        self.member = _member("anna")
        self.token, self.row = _token(self.member)
        self.client.force_login(self.member)

    def test_the_card_lists_the_member_s_apps_and_where_the_app_is_downloaded(self):
        AppToken.objects.filter(pk=self.row.pk).update(name="Virtual Ride, darwin")
        page = self.client.get(reverse("account_profile"))
        self.assertContains(page, "Virtual Ride, darwin")
        self.assertContains(page, reverse("virtual_ride_app_revoke", args=[self.row.pk]))
        self.assertContains(page, 'class="app-gives')  # and what it gives over the page (the maintainer, 2026-12-26)
        # in a tab of its own: the cabinet stays where it was; the reader's own system is named under it
        self.assertContains(page, 'href="https://github.com/dchernykh1984/cycling-site/releases" target="_blank"')
        self.assertContains(page, "trainer/app-platform.js")

    def test_revoke_stops_the_app_and_takes_only_the_member_s_own(self):
        other = _member("boris")
        _token(other, installation="boris-computer")
        theirs_row = AppToken.objects.get(user=other)
        self.assertEqual(self.client.get(reverse("virtual_ride_app_revoke", args=[self.row.pk])).status_code, 405)
        self.client.post(reverse("virtual_ride_app_revoke", args=[theirs_row.pk]))
        self.assertTrue(AppToken.objects.filter(pk=theirs_row.pk).exists())
        answer = self.client.post(reverse("virtual_ride_app_revoke", args=[self.row.pk]))
        self.assertRedirects(answer, reverse("account_profile") + "#virtual-rides", fetch_redirect_response=False)
        self.assertEqual(Client().get(f"{API}/rides", HTTP_AUTHORIZATION=f"Bearer {self.token}").status_code, 401)

    def test_the_virtual_ride_page_names_the_desktop_app(self):
        page = self.client.get(reverse("virtual_ride"))
        # the downloads open in a tab of their own: the ride's page, a ride under way on it, stays
        self.assertContains(
            page, 'id="virtual-ride-app" href="https://github.com/dchernykh1984/cycling-site/releases" target="_blank"'
        )
        self.assertContains(page, "trainer/app-platform.js")


class OpenAsMemberTests(TestCase):
    """A link the desktop app opens as its member (FR-DSK-008): on only when the browser's session is that member's."""

    def setUp(self):
        self.anna, self.boris = _member("anna"), _member("boris")
        self.url = reverse("virtual_ride_app_open")

    def test_the_app_s_member_goes_on_to_the_page(self):
        self.client.force_login(self.anna)
        answer = self.client.get(self.url, {"next": "/ru/accounts/profile/#services", "member": self.anna.pk})
        self.assertRedirects(answer, "/ru/accounts/profile/#services", fetch_redirect_response=False)

    def test_another_member_s_session_is_named_with_a_way_to_switch(self):
        self.client.force_login(self.boris)
        page = self.client.get(self.url, {"next": "/ru/accounts/profile/", "member": self.anna.pk})
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, self.boris.public_display_name)
        self.assertContains(page, reverse("account_logout"))

    def test_a_member_that_is_no_id_goes_on_to_the_page(self):
        self.client.force_login(self.boris)
        for member in ("\u00b2", "9" * 5000, "-1", ""):
            answer = self.client.get(self.url, {"next": "/ru/accounts/profile/", "member": member})
            self.assertEqual(answer.status_code, 302, member[:5])

    def test_next_is_a_path_of_this_site_alone(self):
        self.client.force_login(self.anna)
        for target in ("https://evil.example/", "//evil.example/", "/\\evil.example/", "javascript:alert(1)"):
            answer = self.client.get(self.url, {"next": target, "member": self.anna.pk})
            self.assertRedirects(answer, reverse("account_profile"), fetch_redirect_response=False, msg_prefix=target)

    def test_a_guest_signs_in_first(self):
        self.assertIn(reverse("account_login"), Client().get(self.url, {"next": "/ru/", "member": 1})["Location"])
