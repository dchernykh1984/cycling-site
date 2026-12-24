"""The page that changes an entry: what it asks a rider and a relay team, and what a save keeps."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts.models import User
from calendar_app.models import Competition
from registrations.models import UNKNOWN_BIRTH_DATE, CompetitionRegistration
from registrations.tests import make_category, make_open_competition, make_registration, make_user

BORN = datetime.date(1990, 1, 1)
RIDER = {"first_name": "Ann", "last_name": "Bell", "gender": "M"}
YEAR_WORDS = "Enter a year of birth between 1900 and this year."


class EntryPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = make_user("edit_organizer", role=User.Role.ORGANIZER)
        cls.rider = make_user("edit_rider")

    def _event(self, **fields):
        mode = Competition.RegistrationMode.FREE
        return make_open_competition(**{"submitted_by": self.organizer, "registration_mode": mode} | fields)

    def _page(self, entry, by):
        self.client.force_login(by)
        with translation.override("en"):
            return self.client.get(reverse("registrations:edit_registration", args=[entry.competition_id, entry.pk]))

    def _save(self, entry, by, **data):
        self.client.force_login(by)
        with translation.override("en"):
            url = reverse("registrations:edit_registration", args=[entry.competition_id, entry.pk])
            response = self.client.post(url, data)
        entry.refresh_from_db()
        return response

    def _as_shown(self, page):
        form = page.context["form"]
        shown = {name: form[name].value() for name in form.fields}
        return {name: value for name, value in shown.items() if value not in (None, False)}


class OneLookTests(EntryPageTests):
    def test_the_rider_reads_which_category_the_entry_is_in(self):
        event = self._event()
        entry = make_registration(event, user=self.rider, category=make_category(event, name="Elite"))
        self.assertContains(self._page(entry, self.rider), "Category: Elite")
        self.assertNotContains(self._page(entry, self.organizer), "Category: Elite")  # a menu of theirs says it

    def test_a_person_is_asked_in_one_order_wherever_they_are_typed(self):
        # entering, changing the entry and the cabinet each had an order of its own (the maintainer, 2026-12-24)
        event = self._event(additional_info_mode="free")
        make_category(event)
        entry = make_registration(event, user=self.rider)
        with translation.override("en"):
            register = reverse("registrations:register", args=[event.pk])
            by_hand = reverse("registrations:manual_add", args=[event.pk])
            profile = reverse("account_profile_edit")
        self.client.force_login(self.organizer)
        pages = {"by hand": self.client.get(by_hand), "changing": self._page(entry, self.rider)}
        pages |= {"entering": self.client.get(register), "cabinet": self.client.get(profile)}
        order = ["last_name", "first_name", "gender", "birth_", "city", "team", "additional_info"]
        for name, page in pages.items():
            with self.subTest(page=name):
                html = page.content.decode()
                asked = [html.find(f'name="{field}') for field in order]
                self.assertEqual(asked[:-1], sorted(asked[:-1]))
                self.assertNotIn(-1, asked[:-1])
                if name != "cabinet":
                    self.assertGreater(asked[-1], asked[-2])


class RiderEntryTests(EntryPageTests):
    def test_neither_name_can_be_emptied(self):
        entry = make_registration(self._event(), user=self.rider)
        for by in (self.rider, self.organizer):
            for name in ("first_name", "last_name"):
                with self.subTest(by=by.username, name=name):
                    response = self._save(entry, by, **RIDER | {"birth_date": "1990", name: "  "})
                    self.assertIn(name, response.context["form"].errors)
                    self.assertEqual(entry.display_name, "User Test")

    def test_an_event_that_asks_the_year_shows_and_takes_a_year(self):
        entry = make_registration(self._event(birth_date_mode="year"), user=self.rider, birth_date=BORN)
        for by in (self.rider, self.organizer):
            page = self._page(entry, by)
            self.assertContains(page, 'value="1990"')
            self.assertNotContains(page, "01.01.1990")
        self._save(entry, self.rider, **RIDER, birth_date="1985")
        self.assertEqual(entry.birth_date, datetime.date(1985, 1, 1))
        for wrong in ("1800", "2999", "0000", "85", "abc"):
            with self.subTest(year=wrong):
                response = self._save(entry, self.rider, **RIDER, birth_date=wrong)
                self.assertContains(response, YEAR_WORDS)
                self.assertEqual(entry.birth_date, datetime.date(1985, 1, 1))

    def test_the_year_left_as_it_is_changes_neither_the_date_nor_the_approval(self):
        event = self._event(birth_date_mode="year", require_approval=True)
        for born in (BORN, datetime.date(1990, 5, 4)):  # the event may have asked the full date before
            with self.subTest(born=born):
                entry = make_registration(event, user=self.rider, birth_date=born, is_approved=True)
                saved = self._save(entry, self.rider, **self._as_shown(self._page(entry, self.rider)))
                self.assertEqual(saved.status_code, 302)
                self.assertEqual((entry.birth_date, entry.is_approved), (born, True))

    def test_a_rider_s_change_their_category_does_not_take_is_refused(self):
        # (audit, 2026-12-24) the category is the organizer's to change: the entry stayed in "Men 1980-2008" unseen
        event = self._event()
        men = make_category(
            event, "Men", female=False, birth_from=datetime.date(1980, 1, 1), birth_to=datetime.date(2008, 12, 31)
        )
        entry = make_registration(event, user=self.rider, category=men, birth_date=BORN)
        said = 'Category "Men" does not take this gender and year of birth. Ask the organizer.'
        for change, field in (({"gender": "F"}, "gender"), ({"birth_date": "2015"}, "birth_date")):
            with self.subTest(change=change):
                response = self._save(entry, self.rider, **RIDER | {"birth_date": "1990"} | change)
                self.assertEqual(response.context["form"].errors, {field: [said]})
                self.assertEqual((entry.gender, entry.birth_date), ("M", BORN))
        self.assertEqual(self._save(entry, self.rider, **RIDER, birth_date="1985").status_code, 302)
        # the organizer gives the category itself, and an entry already in the wrong one still takes other changes
        CompetitionRegistration.objects.filter(pk=entry.pk).update(gender="F")
        kept = RIDER | {"gender": "F", "birth_date": "1985", "city": "Taraz"}
        self.assertEqual(self._save(entry, self.rider, **kept).status_code, 302)
        self.assertEqual(entry.city, "Taraz")
        self.assertEqual(self._save(entry, self.organizer, **kept, category=men.pk).status_code, 302)

    def test_a_rider_s_change_into_another_s_name_and_year_is_refused(self):
        event = self._event()
        make_registration(event, first_name="Ann", last_name="Bell", birth_date=BORN)
        entry = make_registration(event, user=self.rider, first_name="Dana", last_name="Bell", birth_date=BORN)
        response = self._save(entry, self.rider, **RIDER, birth_date="1990")
        self.assertContains(response, "A participant with this name and birth year is already registered.")
        self.assertEqual(entry.first_name, "Dana")
        self.assertEqual(self._save(entry, self.rider, **RIDER, birth_date="1991").status_code, 302)
        Competition.objects.filter(pk=event.pk).update(allow_multiple_registrations=True)
        self.assertEqual(self._save(entry, self.rider, **RIDER, birth_date="1990").status_code, 302)

    def test_an_event_that_asks_the_date_shows_and_takes_a_date(self):
        entry = make_registration(self._event(birth_date_mode="date"), user=self.rider, birth_date=BORN)
        self.assertContains(self._page(entry, self.rider), "01.01.1990")
        self._save(entry, self.rider, **RIDER, birth_date="04.03.1985")
        self.assertEqual(entry.birth_date, datetime.date(1985, 3, 4))

    def test_a_hidden_event_s_entry_leads_nowhere_its_rider_may_not_go(self):
        # (review) the event's name, "Participants" and "Cancel" each ended in "not found"
        entry = make_registration(self._event(is_hidden=True), user=self.rider)
        with translation.override("en"):
            pages = ("competition_detail", "registrations:participant_list")
            links = [reverse(page, args=[entry.competition_id]) for page in pages]
        page = self._page(entry, self.rider)
        self.assertContains(page, entry.competition.title)
        for link in links:
            self.assertNotContains(page, f'href="{link}"')
        Competition.objects.filter(pk=entry.competition_id).update(is_hidden=False)
        for link in links:
            self.assertContains(self._page(entry, self.rider), f'href="{link}"')

    def test_team_members_are_asked_only_where_the_event_takes_relays(self):
        for relays in (False, True):
            with self.subTest(relays=relays):
                entry = make_registration(self._event(relay_enabled=relays))
                asked = self._page(entry, self.organizer).context["form"].fields
                self.assertEqual("participant_names" in asked, relays)

    def test_an_entry_approved_here_is_rejected_no_more(self):
        for mode in Competition.RegistrationMode.values:
            with self.subTest(mode=mode):
                event = self._event(registration_mode=mode, require_approval=True)
                entry = make_registration(event, is_rejected=True, is_approved=False)
                kept = {**RIDER, "birth_date": "1990"}
                self._save(entry, self.organizer, **kept, is_paid="on")
                self.assertEqual((entry.is_approved, entry.is_rejected), (False, True))
                self._save(entry, self.organizer, **kept, is_approved="on")
                self.assertEqual((entry.is_approved, entry.is_rejected), (True, False))


class RelayEntryTests(EntryPageTests):
    STORED = (
        ("participant_names", "O&#x27;Neil &amp; Co<BR>Dana<BR>Ruth"),
        ("participant_birth_years", "<BR>1991<BR>"),
        ("participant_cities", "<BR>Astana<BR>"),
    )

    def setUp(self):
        event = self._event(relay_enabled=True)
        self.entry = make_registration(event, user=self.rider, first_name="", last_name="", **dict(self.STORED))

    def _stored(self):
        return tuple((name, getattr(self.entry, name)) for name, _value in self.STORED)

    def test_saving_it_as_it_is_changes_nothing(self):
        for _again in range(2):
            shown = self._as_shown(self._page(self.entry, self.organizer))
            self.assertEqual(shown["participant_names"], "O'Neil & Co<BR>Dana<BR>Ruth")
            self.assertEqual(self._save(self.entry, self.organizer, **shown).status_code, 302)
            self.assertEqual(self._stored(), self.STORED)

    def test_a_member_taken_out_takes_their_year_and_city_along(self):
        shown = self._as_shown(self._page(self.entry, self.organizer))
        self._save(self.entry, self.organizer, **shown | {"participant_names": "O'Neil & Co<BR><BR>Ruth"})
        self.assertEqual(self.entry.participant_names, "O&#x27;Neil &amp; Co<BR>Ruth")
        self.assertEqual((self.entry.participant_birth_years, self.entry.participant_cities), ("<BR>", "<BR>"))

    def test_its_birth_date_goes_with_its_first_member_s_year(self):
        # (review) the page does not ask it: a year put right left the old date in the export and the timing tools' feed
        names = {"participant_names": "Dana<BR>Ruth"}
        for years, born in (
            ("1980<BR>1991", datetime.date(1980, 1, 1)),
            ("<BR>1991", UNKNOWN_BIRTH_DATE),
            ("198019911992", UNKNOWN_BIRTH_DATE),  # typed without what parts them: past any date's numbers
        ):
            shown = self._as_shown(self._page(self.entry, self.organizer))
            self._save(self.entry, self.organizer, **shown | names | {"participant_birth_years": years})
            self.assertEqual(self.entry.birth_date, born)
        CompetitionRegistration.objects.update(birth_date=datetime.date(1991, 5, 4))
        self._save(self.entry, self.organizer, **self._as_shown(self._page(self.entry, self.organizer)))
        self.assertEqual(self.entry.birth_date, datetime.date(1991, 5, 4))  # nothing changed, nothing touched

    def test_a_members_name_or_city_too_long_for_a_single_person_is_refused(self):
        shown = self._as_shown(self._page(self.entry, self.organizer))
        for field in ("participant_names", "participant_cities"):
            with self.subTest(field=field):
                page = self._save(self.entry, self.organizer, **shown | {field: "Dana<BR>" + "x" * 101})
                self.assertIn(field, page.context["form"].errors)
                self.assertEqual(self._stored(), self.STORED)

    def test_a_team_with_nobody_in_it_is_refused(self):
        shown = self._as_shown(self._page(self.entry, self.organizer))
        for nobody in ("", " <BR> "):
            with self.subTest(names=nobody):
                response = self._save(self.entry, self.organizer, **shown | {"participant_names": nobody})
                self.assertIn("participant_names", response.context["form"].errors)
                self.assertEqual(self._stored(), self.STORED)

    def test_the_team_is_asked_nothing_of_one_rider(self):
        page = self._page(self.entry, self.rider)
        self.assertContains(page, "O&#x27;Neil &amp; Co, Dana, Ruth</h1>")
        one_rider = {"first_name", "last_name", "birth_date", "city"}
        for by in (self.rider, self.organizer):
            self.assertFalse(one_rider & set(self._page(self.entry, by).context["form"].fields))
        self.assertEqual(self._save(self.entry, self.rider, gender="F", team_name="Tulpar").status_code, 302)
        self.assertEqual((self.entry.gender, self._stored()), ("F", self.STORED))


class CategoryBadgeTests(EntryPageTests):
    def test_the_badge_of_a_category_with_nobody_in_it_leads_nowhere(self):
        event = self._event()
        taken, empty = make_category(event, "Taken"), make_category(event, "Empty")
        make_registration(event, category=taken)
        self.client.force_login(self.organizer)
        page = self.client.get(reverse("registrations:participant_list", args=[event.pk]))
        self.assertContains(page, f'href="#cat-{taken.pk}"')
        self.assertNotContains(page, f'href="#cat-{empty.pk}"')


class CategoryMenuTests(EntryPageTests):
    def test_the_organizer_s_menus_name_a_category_alone(self):
        """With the event's name in front of each, every category read the same on a phone (audit, 2026-12-24)."""
        event = self._event()
        entry = make_registration(event, category=make_category(event, "Juniors"))
        self.client.force_login(self.organizer)
        for address in (
            reverse("registrations:manual_add", args=[event.pk]),
            reverse("registrations:edit_registration", args=[event.pk, entry.pk]),
        ):
            menu = self.client.get(address).context["form"]["category"].field
            self.assertEqual([str(label) for value, label in menu.choices if value], ["Juniors"], address)
