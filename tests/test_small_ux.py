"""Small things of the pages a person meets: what a page names, marks and says once (audit, 2026-12-24)."""

import datetime

from bs4 import BeautifulSoup
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from registrations.tests import make_open_competition, make_user


class SmallThingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("small_organizer", role=User.Role.ORGANIZER)
        cls.rider = make_user("small_rider")
        cls.event = make_open_competition(
            submitted_by=cls.organizer, registration_mode=Competition.RegistrationMode.FREE
        )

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
                ["Last name *", "First name *", "Gender *", "Date of birth *", "Team"],
            )
