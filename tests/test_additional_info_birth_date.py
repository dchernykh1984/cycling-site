"""An event's additional field that collects the date of birth in full, from the person's account: a
member's, or a person's without one (issue #438) -- for an event that asks only the year of birth."""

import datetime
import re

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts import virtual_members
from accounts.models import User, VirtualMember
from calendar_app.models import Competition
from cycling_site.typed_date import FORMAT_ERROR
from registrations.forms import EditRegistrationForm, RegistrationForm
from registrations.models import CompetitionRegistration
from registrations.tests import make_category, make_open_competition, make_registration, make_user
from tests.test_virtual_members import _bearer

BORN = datetime.date(1990, 4, 17)


def _field(html: str) -> str:
    """The additional field's input as the page draws it."""
    found = re.search(r'<input[^>]*name="[^"]*additional_info"[^>]*>', html)
    return found.group(0) if found else ""


class BirthDateModeTests(TestCase):
    def setUp(self):
        self.member = make_user("rider", first_name="Ivan", last_name="Petrov", gender="M", birth_date=BORN)
        self.client.force_login(self.member)

    def _event(self, mode="self_only"):
        comp = make_open_competition(registration_mode=mode, additional_info_mode="birth_date")
        make_category(comp)
        return comp

    def _url(self, comp):
        with translation.override("en"):
            return reverse("registrations:register", args=[comp.pk])

    def test_the_organizer_offers_it_beside_the_strava_link(self):
        organizer = make_user("org", role=User.Role.ORGANIZER)
        self.client.force_login(organizer)
        with translation.override("en"):
            page = self.client.get(reverse("calendar_submit"))
        self.assertContains(page, '<option value="birth_date" >Date of birth</option>', html=True)

    def test_the_field_is_named_after_it_and_a_date_filled_in_from_the_account(self):
        comp = self._event()
        with translation.override("en"):
            self.assertEqual(str(RegistrationForm(competition=comp).fields["additional_info"].label), "Date of birth")
        page = self.client.get(self._url(comp)).content.decode()
        field = _field(page)
        # typed as DD.MM.YYYY (cycling_site/typed_date.py), the account's and so read-only, with no calendar to open
        self.assertIn('inputmode="numeric"', field)
        self.assertIn(f'value="{BORN:%d.%m.%Y}"', field)
        self.assertIn("readonly", field)
        self.assertNotIn("typed-date-pick", page)

    def test_the_form_says_that_everyone_will_see_the_date_where_the_list_shows_it(self):
        # the "Birth" column gives everyone the year alone, this one the whole date, a child's too (audit, 2026-12-24)
        comp = self._event()
        words = "Everyone will see this in the participant list."
        self.assertContains(self.client.get(self._url(comp)), words)
        Competition.objects.filter(pk=comp.pk).update(show_additional_info_in_list=False)
        self.assertNotContains(self.client.get(self._url(comp)), words)

    def test_the_participant_list_heads_its_column_with_the_date_of_birth_and_shows_it_as_dates_are(self):
        comp = self._event()
        make_registration(comp, user=self.member, additional_info=BORN.isoformat())
        make_registration(comp, first_name="Old", last_name="Entry", additional_info="road bike")
        with translation.override("en"):
            page = self.client.get(reverse("registrations:participant_list", args=[comp.pk]))
        self.assertContains(page, "<th>Date of birth</th>", html=True)
        self.assertContains(page, '<span class="text-nowrap">17.04.1990</span>', html=True)
        self.assertContains(page, "road bike")

    def test_an_event_taking_only_ones_own_data_keeps_the_accounts_date_whatever_the_form_says(self):
        comp = self._event()
        cat = comp.registration_categories.get()
        self.client.post(
            self._url(comp),
            {
                "first_name": "X",
                "last_name": "Y",
                "gender": "M",
                "birth_year": 1990,
                "category": cat.pk,
                "additional_info": "2001-01-01",
            },
        )
        self.assertEqual(CompetitionRegistration.objects.get().additional_info, BORN.isoformat())

    def test_where_anyone_may_be_entered_the_date_typed_is_kept_and_checked(self):
        comp = self._event(mode="free")
        cat = comp.registration_categories.get()
        data = {"first_name": "Oleg", "last_name": "Kim", "gender": "M", "birth_year": 1995, "category": cat.pk}
        refused = self.client.post(self._url(comp), {**data, "additional_info": "31.02.1995"})
        with translation.override("ru"):
            self.assertIn(str(FORMAT_ERROR), refused.context["form"].errors["additional_info"])
        future = self.client.post(self._url(comp), {**data, "additional_info": "01.01.2999"})
        self.assertIn("additional_info", future.context["form"].errors)
        # typed as DD.MM.YYYY, kept as YYYY-MM-DD as before
        self.client.post(self._url(comp), {**data, "additional_info": "02.06.1995"})
        self.assertEqual(CompetitionRegistration.objects.get().additional_info, "1995-06-02")

    def test_a_person_without_an_account_is_entered_with_their_own_date_on_the_page_and_through_the_api(self):
        virtual_members.consent(self.member)
        kid = VirtualMember.objects.create(
            owner=self.member, last_name="Sokolova", first_name="Dana", gender="F", birth_date=datetime.date(2012, 3, 4)
        )
        comp = self._event()
        cat = comp.registration_categories.get()
        rows = {row.key: row for row in self.client.get(self._url(comp)).context["rows"]}
        self.assertEqual(rows[f"v{kid.pk}"].form.initial["additional_info"], "2012-03-04")
        # what the folded form sends: the person's fields as filled in, and the date left empty
        sent = {"first_name": "Dana", "last_name": "Sokolova", "gender": "F", "birth_year": 2012, "category": cat.pk}
        self.client.post(
            self._url(comp),
            {
                "person": [f"v{kid.pk}"],
                **{f"pv{kid.pk}-{k}": v for k, v in sent.items()},
                f"pv{kid.pk}-additional_info": "",
            },
        )
        self.assertEqual(CompetitionRegistration.objects.get(virtual_member=kid).additional_info, "2012-03-04")
        CompetitionRegistration.objects.all().delete()
        answer = self.client.post(
            "/api/v1/registrations/",
            {"competition_id": comp.pk, "entries": [{"person": f"virtual:{kid.pk}"}]},
            content_type="application/json",
            **_bearer(self.member),
        )
        self.assertEqual(answer.json()[0]["errors"], {})
        self.assertEqual(CompetitionRegistration.objects.get().additional_info, "2012-03-04")

    def test_an_entry_from_before_the_field_asked_for_a_date_still_takes_its_participants_changes(self):
        """The organizer may turn the field into the date of birth once entries hold free text: the
        participant, who cannot change the field there, still changes the rest of their entry."""
        comp = self._event()
        entry = make_registration(comp, user=self.member, additional_info="road bike")
        form = EditRegistrationForm({"city": "Taraz"}, instance=entry, competition=comp, participant_fields_only=True)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["additional_info"], "road bike")

    def test_editing_ones_entry_leaves_the_accounts_date_where_the_event_takes_only_ones_own_data(self):
        comp = self._event()
        entry = make_registration(comp, user=self.member, additional_info=BORN.isoformat())
        form = EditRegistrationForm(
            {"city": "Taraz", "additional_info": "2001-01-01"},
            instance=entry,
            competition=comp,
            participant_fields_only=True,
        )
        self.assertTrue(form.fields["additional_info"].disabled)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["additional_info"], BORN.isoformat())


class OtherPagesTests(TestCase):
    """The organizer's page to add an entry and the page to edit one draw the form's own widgets: the
    date of birth is typed there too, as DD.MM.YYYY, with the calendar on a button beside it."""

    def setUp(self):
        self.organizer = make_user("org", role=User.Role.ORGANIZER)
        self.comp = make_open_competition(
            registration_mode="free", additional_info_mode="birth_date", submitted_by=self.organizer
        )
        make_category(self.comp)
        self.client.force_login(self.organizer)

    def test_the_organizer_adds_and_edits_the_date_in_a_date_field(self):
        with translation.override("en"):
            added = self.client.get(reverse("registrations:manual_add", args=[self.comp.pk]))
        self.assertIn('inputmode="numeric"', _field(added.content.decode()))
        entry = make_registration(self.comp, user=self.organizer, additional_info="1990-04-17")
        with translation.override("en"):
            edited = self.client.get(reverse("registrations:edit_registration", args=[self.comp.pk, entry.pk]))
        field = _field(edited.content.decode())
        self.assertIn('inputmode="numeric"', field)
        self.assertIn('value="17.04.1990"', field)
