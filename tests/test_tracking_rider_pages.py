"""The rider's way into the tracker app (issue #447, FR-011, research R2): the event page's button, the app's own
sign-in, the link's landing and the app's assetlinks.json."""

import datetime
import html
import json
import re
from urllib.parse import unquote

import segno
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from accounts.models import User
from api.tests import _competition, _registration, _user
from calendar_app.models import Competition
from registrations.models import RegistrationCategory
from tests.language_urls import in_language
from tracking.models import EventTracking, TrackerAccount, TrackerCode, TrackerKey
from trainer.app_tokens import s256

PHONE = "0123456789abcdef0123456789abcdef"
VERIFIER = "v" * 43
STATE = "s" * 22
CODE_IN_LINK = re.compile(r"/tracker/open/\?code=([A-Za-z0-9_\-]+)")


class RiderPagesTest(TestCase):
    def setUp(self):
        self.rider = _user("rider")
        self.comp = _competition(submitted_by=_user("org", role=User.Role.ORGANIZER), date_start=timezone.localdate())
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.entry = _registration(self.comp, user=self.rider)
        with override("en"):
            self.detail = reverse("competition_detail", args=[self.comp.pk])
            self.ride = reverse("tracking_ride", args=[self.comp.pk])
            self.sign_in = reverse("tracker_sign_in")
            self.landing = reverse("tracker_open")

    def test_the_event_page_offers_the_tracker_to_a_rider_whose_entry_may_send(self):
        self.client.force_login(self.rider)
        self.assertContains(self.client.get(self.detail), self.ride)
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        self.assertNotContains(self.client.get(self.detail), self.ride)

    def test_two_entries_of_one_rider_are_told_apart_by_their_groups(self):
        long_group = RegistrationCategory.objects.create(competition=self.comp, name="Long")
        short_group = RegistrationCategory.objects.create(competition=self.comp, name="Short")
        self.entry.category = long_group
        self.entry.save(update_fields=["category"])
        _registration(self.comp, user=self.rider, category=short_group)
        self.client.force_login(self.rider)
        page = self.client.get(self.detail).content.decode()
        self.assertIn("&middot; Long</option>", page)
        self.assertIn("&middot; Short</option>", page)

    def test_a_rider_is_told_of_the_app_before_the_entry_after_it_and_by_the_button(self):
        """(audit, 2026-12-24) A rider learned that the race needs an Android phone only after entering it."""
        self.comp.registration_enabled = True
        self.comp.registration_mode = Competition.RegistrationMode.FREE
        self.comp.save(update_fields=["registration_enabled", "registration_mode"])
        category = self.comp.registration_categories.create(name="Open", male=True, female=True)
        event = in_language(reverse("competition_detail", args=[self.comp.pk]), "en")
        form = in_language(reverse("registrations:register", args=[self.comp.pk]), "en")
        needed = "you need an Android phone with the tracker app"
        self.assertContains(self.client.get(event), needed)  # a visitor, by the button
        newcomer = _user("newcomer", role=User.Role.PARTICIPANT)
        self.client.force_login(newcomer)
        self.assertContains(self.client.get(form), needed)
        given = {"first_name": "Ann", "last_name": "Lee", "birth_year": 1990, "gender": "F"}
        page = self.client.post(form, given | {"category": category.pk}, follow=True)
        told = "put the tracker app on an Android phone and sign in to it once"
        self.assertContains(page, told)
        self.assertContains(page, f'<a href="{event}#tracker" class="alert-link">')
        page = self.client.get(event)
        self.assertContains(page, 'id="tracker"')
        self.assertContains(page, "No Android phone? Borrow one")
        self.tracking.enabled = False  # an event timed otherwise says nothing of it
        self.tracking.save(update_fields=["enabled"])
        for address in (event, form):
            self.assertNotContains(self.client.get(address), needed)

    def test_whoever_enters_others_alone_is_told_nothing_of_the_app(self):
        """(review) It shows a member their own entries: the event never came up there for the organizer or a parent."""
        Competition.objects.filter(pk=self.comp.pk).update(registration_enabled=True, registration_mode="free")
        category = self.comp.registration_categories.create(name="Open", male=True, female=True)
        self.client.force_login(self.comp.submitted_by)
        page = self.client.post(
            in_language(reverse("registrations:manual_add", args=[self.comp.pk]), "en"),
            {"first_name": "Ann", "last_name": "Lee", "birth_year": 1990, "gender": "F", "category": category.pk},
            follow=True,
        )
        self.assertContains(page, "Registration submitted")
        self.assertNotContains(page, "put the tracker app")

    def test_nobody_else_sees_the_button(self):
        self.client.force_login(_user("reader"))
        self.assertNotContains(self.client.get(self.detail), self.ride)
        self.entry.is_rejected = True
        self.entry.save(update_fields=["is_rejected"])
        self.client.force_login(self.rider)
        self.assertNotContains(self.client.get(self.detail), self.ride)

    def test_another_phones_address_is_a_field_with_a_name(self):
        """A screen reader names the read-only address by its heading, as the settings page's secret link."""
        self.client.force_login(self.rider)
        page = self.client.post(self.ride, {"entry": self.entry.pk}).content.decode()
        self.assertIn('id="tracker-link-title"', page)
        self.assertIn('readonly value="http://testserver/en/tracker/open/?code=', page)
        self.assertIn('aria-labelledby="tracker-link-title"', page)

    @override_settings(TRACKER_APP_DOWNLOAD_URL="https://example.test/tracker/releases")
    def test_the_block_the_hand_over_and_the_landing_say_where_the_android_app_is_downloaded(self):
        download = 'href="https://example.test/tracker/releases"'
        self.client.force_login(self.rider)
        block = self.client.get(self.detail).content.decode()
        self.assertIn("The app is for Android phones for now.", block)
        self.assertIn(download, block)
        self.assertIn(download, self.client.post(self.ride, {"entry": self.entry.pk}).content.decode())
        self.assertIn(download, self.client.get(self.landing + "?code=abc").content.decode())
        self.assertIn(download, self.client.get(self.landing).content.decode())  # a link that lost its code

    @override_settings(TRACKER_APP_DOWNLOAD_URL="")
    def test_no_download_address_no_link(self):
        self.client.force_login(self.rider)
        self.assertNotIn("Download the tracker app", self.client.get(self.detail).content.decode())
        self.assertNotIn("Download the tracker app", self.client.get(self.landing + "?code=abc").content.decode())

    def test_another_phone_gets_the_address_as_a_qr_code_too(self):
        """The phone that will ride opens the address by its camera: the code is the address the field shows."""
        self.client.force_login(self.rider)
        page = self.client.post(self.ride, {"entry": self.entry.pk}).content.decode()
        link = html.unescape(re.search(r'readonly value="([^"]+)"', page).group(1))
        qr = segno.make_qr(link).svg_inline(scale=1, border=4, dark="#000", light="#fff", omitsize=True)
        self.assertIn(
            f'<div class="tracker-qr mb-4" role="img" aria-label="The same address as a QR code">{qr}</div>', page
        )

    def test_the_button_hands_a_code_over_privately(self):
        self.client.force_login(self.rider)
        resp = self.client.post(self.ride, {"entry": self.entry.pk})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("no-store", resp["Cache-Control"])
        self.assertEqual((resp["Referrer-Policy"], resp["X-Robots-Tag"]), ("same-origin", "noindex"))
        code = CODE_IN_LINK.search(resp.content.decode()).group(1)
        self.assertEqual(TrackerCode.objects.get().challenge, "")
        resp = self.client.post("/api/v1/tracker/keys", {"code": code, "installation": PHONE}, "application/json")
        self.assertEqual(resp.status_code, 200)

    def test_the_button_opens_the_app_of_the_download_link_with_nothing_set(self):
        """Its package was a setting nobody gave: the button led back to the page it stood on."""
        self.client.force_login(self.rider)
        page = self.client.post(self.ride, {"entry": self.entry.pk}).content.decode()
        self.assertIn('href="intent://testserver/en/tracker/open/?code=', page)
        self.assertIn("package=com.dchernykh.racegpstracker;", page)

    @override_settings(TRACKER_APP_PACKAGE="team.example.tracker")
    def test_with_the_apps_package_set_the_button_opens_it_by_an_intent(self):
        self.client.force_login(self.rider)
        page = self.client.post(self.ride, {"entry": self.entry.pk}).content.decode()
        self.assertIn('href="intent://testserver/en/tracker/open/?code=', page)
        self.assertIn("package=team.example.tracker;S.browser_fallback_url=http%3A%2F%2Ftestserver", page)

    def test_an_entry_that_may_not_send_gets_no_code(self):
        other = _registration(self.comp, user=_user("other"))
        self.client.force_login(self.rider)
        self.assertEqual(self.client.post(self.ride, {"entry": other.pk}).status_code, 403)
        self.assertFalse(TrackerCode.objects.exists())

    def test_the_apps_sign_in_gives_a_code_its_verifier_opens(self):
        query = f"?challenge={s256(VERIFIER)}&installation={PHONE}&state={STATE}"
        self.assertEqual(self.client.get(self.sign_in + query).status_code, 302)  # to sign in first
        self.client.force_login(self.rider)
        self.assertEqual(self.client.get(self.sign_in + "?challenge=x&installation=" + PHONE).status_code, 400)
        self.assertContains(self.client.get(self.sign_in + query), f'value="{self.entry.pk}"')
        page = self.client.post(self.sign_in + query, {"entry": self.entry.pk}).content.decode()
        code = CODE_IN_LINK.search(page).group(1)
        self.assertIn(
            f"/tracker/open/?code={code}&amp;state={STATE}", page
        )  # the app knows the code wants its verifier
        self.assertNotIn("tracker-qr", page)  # the app's own sign-in is on the phone itself: no code for another
        self.assertNotIn("No tracker app on this phone yet?", page)  # nor a download: the app is what asked
        body = {"code": code, "installation": PHONE, "verifier": VERIFIER}
        self.assertEqual(self.client.post("/api/v1/tracker/keys", body, "application/json").status_code, 200)
        self.assertEqual(TrackerKey.objects.get().registration, self.entry)

    def test_the_apps_account_sign_in_asks_the_members_word_then_hands_over_a_code_for_the_account(self):
        """The maintainer, 2026-12-20: the app signs in to the account whatever entries there are -- a member with
        none is let in too --; its code comes on "Allow" alone, never on opening the page."""
        query = f"?account=1&challenge={s256(VERIFIER)}&installation={PHONE}&state={STATE}"
        nobody = _user("nobody")  # no entry anywhere
        self.client.force_login(nobody)
        with override("en"):
            page = self.client.get(self.sign_in + query)
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        self.assertContains(page, "Let the tracker app record your tracks")
        self.assertNotContains(page, "You have no entries")
        self.assertFalse(TrackerCode.objects.exists())  # nothing given for opening the page
        with override("en"):
            handed = self.client.post(self.sign_in + query).content.decode()
        code = CODE_IN_LINK.search(handed).group(1)
        self.assertIn(f"/tracker/open/?code={code}&amp;state={STATE}", handed)
        self.assertIn("signed in to your account", handed)
        self.assertIn('<h1 class="h3 mb-2">The tracker app</h1>', handed)  # its page's own title, no entry's words
        self.assertNotIn("tracker-qr", handed)
        made = TrackerCode.objects.get()
        self.assertEqual((made.user, made.registration, made.challenge), (nobody, None, s256(VERIFIER)))
        body = {"code": code, "installation": PHONE, "verifier": VERIFIER}
        self.assertEqual(self.client.post("/api/v1/tracker/accounts", body, "application/json").status_code, 200)

    def test_another_member_signs_in_and_comes_back_to_the_apps_request(self):
        """(audit, 2026-12-24) "Not you?" signed out and ended on the home page: the app's request was lost."""
        query = f"?account=1&challenge={s256(VERIFIER)}&installation={PHONE}&state={STATE}"
        self.client.force_login(_user("nobody"))
        with override("en"):
            page, login = self.client.get(self.sign_in + query).content.decode(), reverse("account_login")
        link = html.unescape(re.search(r'href="([^"]*)">Not you\?', page).group(1))
        sign_out, _, after = link.partition("?next=")
        signed_out = self.client.post(sign_out, {"next": unquote(after)})
        self.assertEqual(signed_out["Location"].partition("?")[0], login)
        other = _user("other")
        back = self.client.post(signed_out["Location"], {"login": other.email, "password": "Pass1234!"})
        self.assertRedirects(back, self.sign_in + query, fetch_redirect_response=False)

    def test_the_account_sign_in_sends_a_member_whose_address_is_unconfirmed_to_confirm_it(self):
        """As the desktop app's sign-in does: no consent page, no code, till the address is confirmed (review)."""
        query = f"?account=1&challenge={s256(VERIFIER)}&installation={PHONE}&state={STATE}"
        self.client.force_login(_user("guest", role=User.Role.GUEST))
        with override("en"):
            resp = self.client.get(self.sign_in + query)
            self.assertRedirects(resp, reverse("account_profile"), fetch_redirect_response=False)
            self.client.post(self.sign_in + query)
        self.assertFalse(TrackerCode.objects.exists())

    def test_an_older_app_with_no_account_word_still_chooses_an_entry(self):
        query = f"?challenge={s256(VERIFIER)}&installation={PHONE}&state={STATE}"
        self.client.force_login(self.rider)
        page = self.client.get(self.sign_in + query)
        self.assertContains(page, f'value="{self.entry.pk}"')
        self.assertNotContains(page, "Let the tracker app record your tracks")

    def test_the_apps_sign_in_without_its_state_is_not_the_apps(self):
        """The state is what tells the app a code wants its verifier: a sign-in without one is refused (R2)."""
        self.client.force_login(self.rider)
        base = f"?challenge={s256(VERIFIER)}&installation={PHONE}"
        self.assertEqual(self.client.get(self.sign_in + base).status_code, 400)
        self.assertEqual(self.client.get(self.sign_in + base + "&state=short").status_code, 400)

    @override_settings(TRACKER_APP_PACKAGE="team.example.tracker")
    def test_the_landing_hands_the_app_its_state_and_drops_one_it_cannot_have_made(self):
        page = self.client.get(self.landing + f"?code=abc&state={STATE}").content.decode()
        self.assertIn(f"/tracker/open/?code=abc&amp;state={STATE}#Intent", page)
        page = self.client.get(self.landing + '?code=abc&state="><script>').content.decode()
        self.assertIn('href="intent://testserver/en/tracker/open/?code=abc#Intent', page)

    def test_a_sign_ins_landing_says_to_sign_in_again_a_buttons_to_tap_it_again(self):
        """A return of the app's own sign-in that landed in the browser has no entry's button to tap (review)."""
        with override("en"):
            from_app = self.client.get(self.landing + f"?code=abc&state={STATE}").content.decode()
            from_button = self.client.get(self.landing + "?code=abc").content.decode()
        self.assertIn("sign in from the app again", from_app)
        self.assertNotIn("Link the phone to the entry", from_app)
        self.assertIn("Link the phone to the entry", from_button)

    def test_the_links_landing_says_what_to_do_and_keeps_the_code_private(self):
        resp = self.client.get(self.landing + "?code=abc")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Referrer-Policy"], "same-origin")
        self.assertContains(resp, "/tracker/open/?code=abc")


class CabinetPhonesTest(TestCase):
    def test_the_member_takes_a_phone_back_in_the_cabinet(self):
        rider = _user("rider")
        comp = _competition(date_start=timezone.localdate())
        EventTracking.objects.create(competition=comp, enabled=True)
        key = TrackerKey.objects.create(
            user=rider, registration=_registration(comp, user=rider), digest="d" * 64, installation="a" * 32
        )
        with override("en"):
            profile, revoke = reverse("account_profile"), reverse("tracker_key_revoke", args=[key.pk])
        self.client.force_login(_user("thief"))
        self.client.post(revoke)
        key.refresh_from_db()
        self.assertIsNone(key.revoked_at)
        self.client.force_login(rider)
        self.assertContains(self.client.get(profile), revoke)
        self.assertRedirects(self.client.post(revoke), profile + "#tracker-phones", fetch_redirect_response=False)
        key.refresh_from_db()
        self.assertIsNotNone(key.revoked_at)
        self.assertNotContains(self.client.get(profile), 'id="tracker-phones"')

    def test_the_member_signs_a_phone_out_of_the_account_in_the_cabinet(self):
        """The maintainer, 2026-12-20: a phone signed in to the account is listed with the tracker phones and taken
        back there; only by its own member."""
        member = _user("member")
        account = TrackerAccount.objects.create(user=member, digest="e" * 64, installation="b" * 32)
        with override("en"):
            profile, revoke = reverse("account_profile"), reverse("tracker_account_revoke", args=[account.pk])
        self.client.force_login(_user("thief"))
        self.client.post(revoke)
        self.assertTrue(TrackerAccount.objects.filter(pk=account.pk).exists())
        self.client.force_login(member)
        page = self.client.get(profile)
        self.assertContains(page, revoke)
        self.assertContains(page, "Signed in to your account")
        self.assertContains(page, "phone bbbb")
        self.assertContains(page, '<span class="badge bg-secondary">1</span>')
        self.assertRedirects(self.client.post(revoke), profile + "#tracker-phones", fetch_redirect_response=False)
        self.assertFalse(TrackerAccount.objects.filter(pk=account.pk).exists())
        self.assertNotContains(self.client.get(profile), 'id="tracker-phones"')

    def test_the_cabinet_lists_phones_that_still_send_each_by_its_own_name(self):
        rider = _user("rider")
        today = _competition(date_start=timezone.localdate())
        EventTracking.objects.create(competition=today, enabled=True)
        entry = _registration(today, user=rider)
        for installation in ("a" * 32, "b" * 32):
            TrackerKey.objects.create(
                user=rider, registration=entry, digest=installation * 2, installation=installation
            )
        long_ago = _competition(date_start=timezone.localdate() - datetime.timedelta(days=60))
        EventTracking.objects.create(competition=long_ago, enabled=True)
        TrackerKey.objects.create(
            user=rider, registration=_registration(long_ago, user=rider), digest="c" * 64, installation="c" * 32
        )
        self.client.force_login(rider)
        with override("en"):
            page = self.client.get(reverse("account_profile")).content.decode()
        self.assertEqual(page.count('class="d-flex flex-wrap align-items-center gap-2 mb-2 tracker-phone"'), 2)
        self.assertIn("phone aaaa", page)
        self.assertIn("phone bbbb", page)
        self.assertNotIn("phone cccc", page)  # its event over two months ago: it sends nothing


class AssetLinksTest(TestCase):
    def test_nothing_is_claimed_without_the_apps_settings(self):
        self.assertEqual(self.client.get("/.well-known/assetlinks.json").status_code, 404)

    @override_settings(TRACKER_APP_PACKAGE="team.example.tracker", TRACKER_APP_CERT_SHA256=["AB:CD"])
    def test_the_site_names_its_tracker_app(self):
        data = json.loads(self.client.get("/.well-known/assetlinks.json").content)
        target = data[0]["target"]
        self.assertEqual(
            (target["package_name"], target["sha256_cert_fingerprints"]), ("team.example.tracker", ["AB:CD"])
        )
