"""An organizer refuses an entry: its rider reads of it over the next page they open, until "Got it" (the maintainer,
2026-12-24). Before, a refused rider learnt of it only from the cabinet, or at the start."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from registrations.models import CompetitionRegistration

NEWS = "/en/news/"


class RefusedEntryTests(TestCase):
    def setUp(self):
        self.organizer = self._user("organizer", User.Role.ORGANIZER)
        self.rider = self._user("rider")
        self.race = Competition.objects.create(
            title_ru="Race",
            title_en="Race",
            title_kk="Race",
            date_start=timezone.localdate() + datetime.timedelta(days=5),
            status=Competition.Status.APPROVED,
            registration_enabled=True,
            submitted_by=self.organizer,
        )
        self.race.registration_categories.create(name="All")

    def _user(self, name, role=User.Role.PARTICIPANT):
        return User.objects.create_user(
            username=name, email=f"{name}@example.com", password="pw", role=role, first_name="Anna", last_name="Kim"
        )

    def _entry(self, **whose):
        who = {"first_name": "Anna", "last_name": "Kim", "gender": "F", "birth_date": "1990-01-01"}
        return CompetitionRegistration.objects.create(competition=self.race, **(who | whose))

    def _refuse(self, entry, note="no licence"):
        self.client.force_login(self.organizer)
        self.client.post(reverse("registrations:reject", args=[self.race.pk, entry.pk]), {"rejection_note": note})

    def _line(self, user):
        """The hint over a page of the site as ``user`` opens it, and the page."""
        self.client.force_login(user)
        page = self.client.get(NEWS)
        return page.context["setup_hint"], page

    def _got_it(self, entry, nxt=NEWS):
        return self.client.post(reverse("registrations:rejection_read", args=[self.race.pk, entry.pk]), {"next": nxt})

    def test_the_rider_reads_of_it_and_why_until_got_it(self):
        entry = self._entry(user=self.rider)
        self._refuse(entry)
        _, page = self._line(self.rider)
        self.assertContains(page, 'id="refused-entry"')
        with translation.override("en"):
            address = reverse("competition_detail", args=[self.race.pk])
        self.assertContains(
            page, f'Your entry for <a href="{address}" class="alert-link">Race</a> was refused.', html=False
        )
        self.assertContains(page, "Reason: no licence")
        self.assertRedirects(self._got_it(entry), NEWS, fetch_redirect_response=False)
        self.assertEqual(self._line(self.rider)[0]["key"], "registration_data")  # the reminders go on as before

    def test_refused_again_it_is_told_again_and_taken_after_all_it_is_not(self):
        entry = self._entry(user=self.rider)
        self._refuse(entry)
        self._line(self.rider)
        self._got_it(entry)
        self._refuse(entry, note="")
        hint, page = self._line(self.rider)
        self.assertEqual(hint["key"], "refused_entry")
        self.assertNotContains(page, "Reason")
        self.client.force_login(self.organizer)
        self.client.post(reverse("registrations:approve", args=[self.race.pk, entry.pk]))
        self.assertEqual(self._line(self.rider)[0]["key"], "registration_data")

    def test_who_added_a_person_without_an_account_reads_of_theirs_and_nobody_else(self):
        kid = VirtualMember.objects.create(
            owner=self.rider, first_name="Anna", last_name="Kim", gender="F", birth_date="2015-01-01"
        )
        entry = self._entry(virtual_member=kid)
        self._refuse(entry)
        self.assertContains(self._line(self.rider)[1], "The entry of Kim Anna for ")
        stranger = self._user("stranger")
        self.assertEqual(self._line(stranger)[0]["key"], "registration_data")
        self._got_it(entry)  # the stranger's word marks nothing read
        self.assertEqual(self._line(self.rider)[0]["key"], "refused_entry")

    def test_another_person_typed_in_and_a_relay_team_go_by_their_names(self):
        """(review) An event may take entries for anyone: "Your entry" left it unsaid who was refused."""
        for whose, said in (
            ({"first_name": "Ivan", "last_name": "Pak"}, "The entry of Pak Ivan for "),
            ({"participant_names": "Kim Anna<BR>Pak Ivan"}, "The entry of Kim Anna, Pak Ivan for "),
        ):
            with self.subTest(said):
                entry = self._entry(user=self.rider, **whose)
                self._refuse(entry)
                self.assertContains(self._line(self.rider)[1], said)
                self._got_it(entry)

    def test_an_event_that_no_longer_opens_to_them_is_named_without_a_link(self):
        entry = self._entry(user=self.rider)
        Competition.objects.filter(pk=self.race.pk).update(invite_only=True)
        self._refuse(entry)
        self.assertContains(self._line(self.rider)[1], "Your entry for Race was refused.")

    def test_got_it_leads_nowhere_off_the_site(self):
        entry = self._entry(user=self.rider)
        self._refuse(entry)
        self.client.force_login(self.rider)
        self.assertRedirects(self._got_it(entry, "https://example.com/"), "/", fetch_redirect_response=False)

    def test_the_api_says_why_too(self):
        entry = self._entry(user=self.rider)
        self.client.force_login(self.rider)
        self.assertEqual(self.client.get("/api/v1/registrations/").json()[0]["rejection_note"], "")
        self._refuse(entry)
        self.client.force_login(self.rider)
        mine = self.client.get("/api/v1/registrations/").json()[0]
        self.assertEqual((mine["is_rejected"], mine["rejection_note"]), (True, "no licence"))
