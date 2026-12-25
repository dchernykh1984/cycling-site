"""What was done to an entry is said on the page that opens after it, and what an entry waits for in its own row."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import User, VirtualMember
from registrations.models import CompetitionRegistration
from registrations.tests import make_category, make_open_competition, make_registration, make_user

SENT, CHANGED, CANCELLED = "Registration submitted", "Saved.", "Registration cancelled."


class EntryAnswerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("answers_org", role=User.Role.ORGANIZER)
        cls.rider = make_user("answers_rider", first_name="Anna", last_name="Li")
        cls.event = make_open_competition(submitted_by=cls.organizer)
        cls.everyone = make_category(cls.event).pk
        with translation.override("en"):
            cls.list = reverse("registrations:participant_list", args=[cls.event.pk])
            cls.form = reverse("registrations:register", args=[cls.event.pk])
            cls.by_hand = reverse("registrations:manual_add", args=[cls.event.pk])

    def _said(self, by, address, data=None):
        self.client.force_login(by)
        page = self.client.post(address, data or {}, follow=True)
        self.assertRedirects(page, self.list)
        return [str(message) for message in page.context["messages"]]

    def test_an_entry_sent_changed_and_cancelled_is_said(self):
        person = {"first_name": "Anna", "last_name": "Li", "gender": "F", "birth_year": 1990}
        person["category"] = self.everyone
        self.assertEqual(self._said(self.rider, self.form, person), [SENT])
        entry = CompetitionRegistration.objects.get(competition=self.event)
        form = self.client.get(f"{self.list}{entry.pk}/edit/").context["form"]
        same = {name: form[name].value() or "" for name in form.fields}
        self.assertEqual(self._said(self.rider, f"{self.list}{entry.pk}/edit/", same), [CHANGED])
        self.assertEqual(self._said(self.rider, f"{self.list}{entry.pk}/delete/"), [CANCELLED])

    def test_one_added_by_the_organizer_is_said(self):
        person = {"first_name": "Ivan", "last_name": "Kim", "gender": "M", "birth_year": 1990}
        self.assertEqual(self._said(self.organizer, self.by_hand, person), [SENT])

    def test_several_entered_at_once_are_said(self):
        kid = VirtualMember.objects.create(
            owner=self.rider, first_name="Dana", last_name="Kim", gender="F", birth_date=datetime.date(2012, 3, 4)
        )
        person = {"first_name": "Dana", "last_name": "Kim", "gender": "F", "birth_year": 2012}
        person["category"] = self.everyone
        sent = {"person": [f"v{kid.pk}"]} | {f"pv{kid.pk}-{name}": value for name, value in person.items()}
        self.assertEqual(self._said(self.rider, self.form, sent), [SENT])


class WhatAnEntryWaitsForTests(TestCase):
    """The list an entry leads to shows no number for one that waits: its own row says why, to its rider alone."""

    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("waits_org", role=User.Role.ORGANIZER)
        cls.rider, cls.other = make_user("waits_rider"), make_user("waits_other")
        cls.event = make_open_competition(submitted_by=cls.organizer, require_approval=True, require_payment=True)
        make_category(cls.event)
        make_registration(cls.event, user=cls.rider, is_approved=False, is_paid=False)
        with translation.override("en"):
            cls.list = reverse("registrations:participant_list", args=[cls.event.pk])

    def _list(self, reader):
        self.client.force_login(reader)
        return self.client.get(self.list)

    def test_its_own_row_says_what_an_entry_waits_for(self):
        self.assertContains(self._list(self.rider), "Pending</span>")
        self.assertContains(self._list(self.rider), "Not paid</span>")
        CompetitionRegistration.objects.update(is_approved=True, is_paid=True)
        for word in ("Pending</span>", "Not paid</span>"):
            self.assertNotContains(self._list(self.rider), word)

    def test_one_that_waited_when_approval_is_asked_no_more_waits_for_nothing(self):
        """(review, 2026-12-25) It counts and has its number, and "Pending" stood beside it, in the cabinet too."""
        self.event.require_approval = False
        self.event.save(update_fields=["require_approval"])
        self.client.force_login(self.rider)
        for page in (self._list(self.rider), self.client.get(reverse("account_profile"))):
            self.assertContains(page, "Not paid</span>")
            self.assertNotContains(page, "Pending</span>")

    def test_it_is_told_before_the_entry_is_made(self):
        # nothing said so till the entry was sent (the maintainer, 2026-12-24)
        asks = "Approval required", "Payment required"
        with translation.override("en"):
            pages = [reverse(page, args=[self.event.pk]) for page in ("competition_detail", "registrations:register")]
        self.client.force_login(self.other)
        for approval, payment in ((True, True), (True, False), (False, False)):
            self.event.require_approval, self.event.require_payment = approval, payment
            self.event.save()
            for page in pages:
                with self.subTest(page=page, approval=approval, payment=payment):
                    html = self.client.get(page).content.decode()
                    self.assertEqual([word in html for word in asks], [approval, payment])

    def test_nobody_else_reads_it(self):
        for reader in (self.other, self.organizer):
            for word in ("Pending</span>", "Not paid</span>"):
                self.assertNotContains(self._list(reader), word)


class ProfileAskedForTests(TestCase):
    """What a profile without a gender and a birth lacks is named with a comma between: needed where the event takes
    the member alone, only asked for in one open to anyone -- filled in, it fills in the next entry (the maintainer,
    2026-12-24)."""

    def _page(self, **event):
        competition = make_open_competition(**event)
        make_category(competition)
        self.client.force_login(self.rider)
        with translation.override("en"):
            return self.client.get(reverse("registrations:register", args=[competition.pk]))

    def setUp(self):
        self.rider = make_user("profile_rider", first_name="Pavel", last_name="Orlov")

    def test_an_event_open_to_anyone_asks_for_it_and_takes_the_entry_without(self):
        page = self._page()
        self.assertContains(page, "Please complete your profile to register: gender, date of birth.")
        self.assertNotContains(page, "disabled>")

    def test_one_that_takes_the_member_alone_names_what_is_missing(self):
        page = self._page(registration_mode="self_only")
        self.assertContains(page, "Missing: gender, date of birth.")
        self.assertContains(page, "disabled>")
