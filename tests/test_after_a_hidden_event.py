"""A save or a cancel that went through ends on a page its reader may open, where the event itself no longer does."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User
from calendar_app.models import Competition, CompetitionInvite
from registrations.models import CompetitionRegistration
from registrations.tests import make_category, make_open_competition, make_registration, make_user


class HiddenEventTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author, cls.rider = make_user("hidden_author"), make_user("hidden_rider")
        cls.admin = make_user("hidden_admin", role=User.Role.ADMIN)
        cls.event = make_open_competition(
            submitted_by=cls.author, date_start=timezone.localdate() + datetime.timedelta(days=60)
        )
        cls.category = make_category(cls.event)
        cls.entry = make_registration(cls.event, user=cls.rider, registered_by=cls.rider, is_approved=True)
        with translation.override("en"):
            cls.page = reverse("competition_detail", args=[cls.event.pk])
            cls.list = reverse("registrations:participant_list", args=[cls.event.pk])
            cls.cabinet = reverse("account_profile")

    def _event_is(self, **state):
        Competition.objects.filter(pk=self.event.pk).update(**{"is_hidden": False, "invite_only": False} | state)

    def _lands(self, by, address, data):
        self.client.force_login(by)
        response = self.client.post(address, data, follow=True)
        self.assertEqual(response.status_code, 200)
        return response.request["PATH_INFO"]

    def test_a_cancelled_entry_leads_to_a_page_its_rider_may_open(self):
        for state, lands in (
            ({}, self.list),
            ({"is_hidden": True}, self.cabinet),
            ({"invite_only": True}, self.cabinet),
        ):
            with self.subTest(state=state):
                self._event_is(**state)
                self.entry.save()  # back for the next of them
                self.assertEqual(self._lands(self.rider, f"{self.list}{self.entry.pk}/delete/", {}), lands)
                self.assertFalse(CompetitionRegistration.objects.filter(pk=self.entry.pk).exists())

    def test_whoever_was_invited_themselves_stays_on_the_list(self):
        self._event_is(invite_only=True)
        CompetitionInvite.objects.create(competition=self.event, user=self.rider)
        self.assertEqual(self._lands(self.rider, f"{self.list}{self.entry.pk}/delete/", {}), self.list)

    def test_a_changed_entry_leads_to_the_cabinet(self):
        self._event_is(is_hidden=True)
        self.client.force_login(self.rider)
        form = self.client.get(f"{self.list}{self.entry.pk}/edit/").context["form"]
        data = {name: form[name].value() or "" for name in form.fields} | {"team_name": "Tulpar"}
        self.assertEqual(self._lands(self.rider, f"{self.list}{self.entry.pk}/edit/", data), self.cabinet)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.team.name, "Tulpar")

    def test_the_author_of_an_event_an_admin_hid_opens_its_page_and_reads_who_hid_it(self):
        # their cabinet led to a "not found", and the form that saved it too (the maintainer, 2026-12-24)
        self._event_is(is_hidden=True)
        said = "An administrator has hidden this event"
        self.client.force_login(self.author)
        self.assertContains(self.client.get(self.page), said)
        self.assertContains(self.client.get(self.cabinet), f'href="{self.page}"')
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(self.page), said)  # an admin reads that it is hidden, as before
        self.client.force_login(self.rider)
        self.assertEqual(self.client.get(self.page).status_code, 404)

    def test_an_author_lands_on_the_page_of_their_event_or_in_the_cabinet_where_it_is_shut_to_them(self):
        for state, lands in (({}, self.page), ({"is_hidden": True}, self.page), ({"invite_only": True}, self.cabinet)):
            with self.subTest(state=state):
                self._event_is(**state)
                self.client.force_login(self.author)
                page = self.client.get(f"{self.page}edit/")
                data = {
                    "title_ru": self.event.title_ru,
                    "date_start": self.event.date_start.isoformat(),
                    "description_ru": f"Race {lands}",
                }
                for formset in ("material_formset", "schedule_formset"):
                    management = page.context[formset].management_form
                    data |= {management.add_prefix(name): value for name, value in management.initial.items()}
                self.assertEqual(self._lands(self.author, f"{self.page}edit/", data), lands)
                self.event.refresh_from_db()
                self.assertIn(f"Race {lands}", self.event.description_ru)

    def test_the_cabinet_links_an_event_only_where_it_opens(self):
        # and does not say it is hidden (the maintainer, 2026-12-24): to its riders its page is one that never was
        make_registration(self.event, user=self.admin, registered_by=self.admin)
        for by, opens in ((self.author, True), (self.rider, False), (self.admin, True)):
            for hidden in (False, True):
                with self.subTest(by=by.username, hidden=hidden):
                    self._event_is(is_hidden=hidden)
                    self.client.force_login(by)
                    page = self.client.get(self.cabinet).content.decode()
                    self.assertEqual(f'href="{self.page}"' in page, opens or not hidden)
                    self.assertNotIn(">Hidden<", page)

    def test_an_entry_refused_by_an_invite_only_event_does_not_open_it(self):
        self._event_is(invite_only=True)
        self.client.force_login(self.rider)
        for refused, invited, opens in ((False, False, True), (True, False, False), (True, True, True)):
            with self.subTest(refused=refused, invited=invited):
                CompetitionRegistration.objects.filter(pk=self.entry.pk).update(is_rejected=refused)
                if invited:
                    CompetitionInvite.objects.create(competition=self.event, user=self.rider)
                self.assertEqual(self.client.get(self.page).status_code, 200 if opens else 404)
                self.assertEqual(f'href="{self.page}"' in self.client.get(self.cabinet).content.decode(), opens)
