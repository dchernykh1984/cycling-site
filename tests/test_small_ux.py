"""Small things of the pages a person meets: what a page names, marks and says once (audit, 2026-12-24)."""

import datetime

from allauth.account.forms import default_token_generator
from allauth.account.models import EmailAddress, EmailConfirmationHMAC
from allauth.account.utils import user_pk_to_url_str
from bs4 import BeautifulSoup
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.access import EMAIL_CONFIRMATION_REQUIRED_MESSAGE
from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from registrations.tests import make_category, make_open_competition, make_user


class SmallThingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("small_organizer", role=User.Role.ORGANIZER)
        cls.rider = make_user("small_rider")
        cls.event = make_open_competition(
            submitted_by=cls.organizer, registration_mode=Competition.RegistrationMode.FREE
        )
        make_category(cls.event)

    def _page(self, name, *args, by=None, lang="en"):
        if by:
            self.client.force_login(by)
        with translation.override(lang):
            return BeautifulSoup(self.client.get(reverse(name, args=args), follow=True).content, "html.parser")

    def test_what_is_required_of_a_person_added_in_the_cabinet_has_an_asterisk(self):
        """Its form asked for them like for the team, the other forms mark them."""
        self.client.force_login(self.rider)
        self.client.post(reverse("account_virtual_consent"))
        person = VirtualMember.objects.create(
            owner=self.rider, last_name="One", first_name="Two", gender="F", birth_date=datetime.date(2012, 3, 4)
        )
        for page, labels in (
            (self._page("account_profile"), "#virtual-members .virtual-add label.form-label"),
            (self._page("account_virtual_edit", person.pk), "main label.form-label"),
        ):
            self.assertEqual(
                [label.get_text(strip=True) for label in page.select(labels)][:5],
                ["Last name *", "First name *", "Gender *", "Date of birth *", "City"],
            )

    def test_a_guest_sent_to_the_profile_reads_why_once(self):
        """The page's own box says it: the message over it said the same words again."""
        guest = make_user("small_guest", role=User.Role.GUEST)
        page = self._page("registrations:register", self.event.pk, by=guest)
        with translation.override("en"):
            self.assertEqual(page.get_text().count(str(EMAIL_CONFIRMATION_REQUIRED_MESSAGE)), 1)

    def test_a_browser_may_fill_in_the_members_own_names(self):
        """Of several people's fields none: the browser would offer the reader's own name for each."""
        page = self._page("account_profile_edit", by=self.rider)
        self.assertEqual(
            [page.select_one(f"#id_{name}").get("autocomplete") for name in ("first_name", "last_name", "city")],
            ["given-name", "family-name", "address-level2"],
        )
        page = self._page("registrations:register", self.event.pk, by=self.rider)
        self.assertEqual(
            [page.select_one(f"#{name}").get("autocomplete") for name in ("first_name", "last_name")],
            ["given-name", "family-name"],
        )

    def test_the_event_form_calls_its_dates_as_its_errors_do(self):
        """The English form said "Date start" over a field its refusal calls "Start date"."""
        self.client.force_login(self.organizer)
        with translation.override("en"):
            page = BeautifulSoup(self.client.get(reverse("calendar_submit"), {"new": 1}).content, "html.parser")
        for field, words in (("date_start", "Start date"), ("date_end", "End date")):
            self.assertIn(words, page.select_one(f'label[for="id_{field}"]').get_text())

    def test_the_event_forms_place_and_its_last_menu_have_names_of_their_own(self):
        """The whole section and its fourth menu were both called one word in Russian and in Kazakh."""
        for lang in ("ru", "kk", "en"):
            self.client.force_login(self.organizer)
            with translation.override(lang):
                answer = self.client.get(reverse("calendar_submit"), {"new": 1})
            venue = BeautifulSoup(answer.content, "html.parser").select_one("#loc-venue-label")
            section = venue.find_parent(class_="row").find_previous_sibling("label")
            self.assertNotEqual(section.get_text(strip=True), venue.get_text(strip=True), lang)

    def test_a_new_password_has_one_main_button(self):
        """Cancel was filled as the button that saves the password beside it."""
        key = f"{user_pk_to_url_str(self.rider)}-{default_token_generator.make_token(self.rider)}"
        page = self._page("account_reset_password_from_key", *key.split("-", 1))
        self.assertEqual(len(page.select("main .btn-primary")), 1)
        self.assertEqual(len(page.select("main .btn-outline-secondary")), 1)

    def test_a_password_changed_leads_to_signing_in(self):
        page = self._page("account_reset_password_from_key_done")
        self.assertTrue(page.select_one("main .btn-primary")["href"].endswith("/en/accounts/login/"))

    def test_an_address_to_confirm_is_named_once(self):
        """It was asked for the user of the same address: "confirm that X is an email address for user X"."""
        address = EmailAddress.objects.create(user=self.rider, email="to-confirm@example.com", primary=True)
        page = self._page("account_confirm_email", EmailConfirmationHMAC(address).key)
        self.assertEqual(page.select_one("main").get_text().count(address.email), 1)
