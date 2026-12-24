"""Registering oneself and the members one manages at once (issue #315, decisions 10, 16, 20, 22-26)."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from accounts import managing, virtual_members
from accounts.models import User, VirtualMember
from calendar_app.models import CompetitionInvite
from calendar_app.visibility import can_see
from registrations import registering
from registrations.models import CompetitionRegistration
from registrations.tests import (
    make_category,
    make_open_competition,
    make_registration,
    make_relay_competition,
    make_user,
)


def _manage(manager, member):
    managing.ask(member, managing.issue_invite(manager).key)
    managing.accept(manager, member.pk)


def _fields(person, **over):
    """What the browser sends for one ticked person: their form under its prefix."""
    data = {
        "first_name": person.first_name,
        "last_name": person.last_name,
        "gender": person.gender,
        "birth_year": person.birth_date.year if person.birth_date else "",
    }
    data.update(over)
    return {f"p{person.pk}-{name}": value for name, value in data.items()}


class RegisterManyTests(TestCase):
    def setUp(self):
        self.organizer = make_user("org", role=User.Role.ORGANIZER)
        self.coach = make_user(
            "coach", first_name="Ivan", last_name="Petrov", gender="M", birth_date=datetime.date(1985, 5, 5)
        )
        self.anna = make_user(
            "anna",
            first_name="Anna",
            last_name="Ivanova",
            gender="F",
            birth_date=datetime.date(2009, 4, 17),
            city="Taraz",
        )
        self.boris = make_user(
            "boris", first_name="Boris", last_name="Sokolov", gender="M", birth_date=datetime.date(2010, 1, 2)
        )
        _manage(self.coach, self.anna)
        _manage(self.coach, self.boris)
        self.comp = make_open_competition(submitted_by=self.organizer, registration_mode="self_only")
        self.cat = make_category(self.comp)
        self.client.force_login(self.coach)

    def _url(self, comp=None):
        with translation.override("en"):
            return reverse("registrations:register", args=[(comp or self.comp).pk])

    def _rows(self, response):
        return [(row.key, row.label) for row in response.context["rows"]]

    def test_without_members_or_in_a_relay_it_is_the_page_for_one(self):
        self.client.force_login(make_user("loner", gender="M", birth_date=datetime.date(1990, 1, 1)))
        self.assertTemplateUsed(self.client.get(self._url()), "registrations/register.html")
        self.client.force_login(self.coach)
        relay = make_relay_competition(submitted_by=self.organizer)
        self.assertTemplateUsed(self.client.get(self._url(relay)), "registrations/register.html")

    def test_the_reader_comes_first_then_the_members_by_last_name_each_filled_in_from_their_profile(self):
        response = self.client.get(self._url())
        self.assertTemplateUsed(response, "registrations/register_many.html")
        self.assertEqual(
            self._rows(response),
            [
                (str(self.coach.pk), "Ivan Petrov (you)"),
                (str(self.anna.pk), "Ivanova Anna"),
                (str(self.boris.pk), "Sokolov Boris"),
            ],
        )
        self.assertContains(
            response, f'name="p{self.anna.pk}-last_name" id="p{self.anna.pk}-last_name" value="Ivanova"'
        )
        self.assertContains(response, f'name="p{self.anna.pk}-city" value="Taraz"')

    def test_each_persons_fields_are_named_after_them_and_tied_to_their_labels(self):
        response = self.client.get(self._url())
        self.assertContains(response, '<legend class="visually-hidden">Ivanova Anna</legend>', html=True)
        self.assertContains(response, f'for="p{self.anna.pk}-last_name"')
        self.assertContains(response, f'id="p{self.anna.pk}-last_name"')

    def test_a_waiting_request_offers_nobody(self):
        carl = make_user("carl", gender="M", birth_date=datetime.date(2011, 1, 1))
        managing.ask(carl, managing.invite_of(self.coach).key)
        self.assertNotIn(str(carl.pk), [key for key, _ in self._rows(self.client.get(self._url()))])

    def test_whoever_is_registered_already_is_left_out_unless_the_event_takes_several(self):
        make_registration(self.comp, user=self.anna)
        self.assertNotIn(str(self.anna.pk), [key for key, _ in self._rows(self.client.get(self._url()))])
        several = make_open_competition(submitted_by=self.organizer, allow_multiple_registrations=True)
        make_category(several)
        make_registration(
            several, user=self.anna, first_name="Anna", last_name="Ivanova", birth_date=self.anna.birth_date
        )
        keys = [key for key, _ in self._rows(self.client.get(self._url(several)))]
        self.assertIn(str(self.anna.pk), keys)

    def test_a_profile_that_cannot_fill_a_self_only_form_is_listed_without_a_checkbox(self):
        self.boris.birth_date = None
        self.boris.save()
        response = self.client.get(self._url())
        self.assertContains(response, "Their profile lacks a name, gender or date of birth: ask them to complete it.")
        self.assertNotContains(response, f'name="person" value="{self.boris.pk}"')
        self.assertContains(response, f'name="person" value="{self.anna.pk}"')

    def test_a_profile_without_a_name_cannot_fill_a_self_only_form_either(self):
        """The form takes the names from the profile and nobody may type them: ticked, it could only fail."""
        self.boris.last_name = ""
        self.boris.save()
        response = self.client.get(self._url())
        self.assertNotContains(response, f'name="person" value="{self.boris.pk}"')
        free = make_open_competition(submitted_by=self.organizer)
        make_category(free)
        self.assertContains(self.client.get(self._url(free)), f'name="person" value="{self.boris.pk}"')

    def test_an_event_that_lets_anyone_be_registered_offers_another_person_too(self):
        free = make_open_competition(submitted_by=self.organizer)
        make_category(free)
        response = self.client.get(self._url(free))
        self.assertEqual(self._rows(response)[-1], ("other", "Another person"))
        self.assertContains(response, 'name="pother-first_name" id="pother-first_name" value=""')

    def test_the_ticked_are_registered_as_their_own_with_their_profile_data(self):
        data = {
            "person": [str(self.coach.pk), str(self.anna.pk)],
            **_fields(self.coach, category=self.cat.pk),
            **_fields(self.anna, category=self.cat.pk, first_name="Somebody", gender="M"),
        }
        response = self.client.post(self._url(), data)
        self.assertEqual(response.status_code, 302)
        own = CompetitionRegistration.objects.get(competition=self.comp, user=self.coach)
        hers = CompetitionRegistration.objects.get(competition=self.comp, user=self.anna)
        self.assertEqual(own.registered_by, self.coach)
        self.assertEqual(hers.registered_by, self.coach)
        self.assertEqual((hers.first_name, hers.gender), ("Anna", "F"))
        self.assertFalse(CompetitionRegistration.objects.filter(user=self.boris).exists())

    def test_one_who_cannot_be_registered_keeps_the_reason_and_the_others_are_registered(self):
        men = make_category(self.comp, name="Men", female=False)
        data = {
            "person": [str(self.coach.pk), str(self.anna.pk), str(self.boris.pk)],
            **_fields(self.coach, category=self.cat.pk),
            **_fields(self.anna, category=men.pk),
            **_fields(self.boris, category=self.cat.pk),
        }
        response = self.client.post(self._url(), data)
        self.assertEqual(response.status_code, 200)
        rows = {row.key: row for row in response.context["rows"]}
        self.assertTrue(rows[str(self.coach.pk)].entered and rows[str(self.boris.pk)].entered)
        refused = rows[str(self.anna.pk)]
        self.assertFalse(refused.entered)
        self.assertTrue(refused.checked)
        self.assertIn("category", refused.form.errors)
        self.assertEqual(
            set(CompetitionRegistration.objects.values_list("user", flat=True)), {self.coach.pk, self.boris.pk}
        )
        self.assertContains(response, "Registration submitted", count=2)
        self.assertNotContains(response, f'name="person" value="{self.coach.pk}"')

    def test_details_stay_folded_and_a_person_a_send_refused_comes_back_with_them_open(self):
        """Issue #439: the tick chooses, a button of the person's own opens their details; after a send
        the details of whoever it could not register stand open with the reason."""
        page = self.client.get(self._url())
        for person in (self.coach, self.anna, self.boris):
            self.assertContains(page, f'id="p{person.pk}-form" hidden>')
            self.assertContains(page, f'aria-controls="p{person.pk}-form" aria-expanded="false"')
        men = make_category(self.comp, name="Men", female=False)
        response = self.client.post(self._url(), {"person": [str(self.anna.pk)], **_fields(self.anna, category=men.pk)})
        self.assertContains(response, f'id="p{self.anna.pk}-form">')
        self.assertContains(response, f'aria-controls="p{self.anna.pk}-form" aria-expanded="true"')
        self.assertContains(response, f'id="p{self.boris.pk}-form" hidden>')

    def test_an_event_with_categories_enters_nobody_without_one_and_says_when_none_takes_them(self):
        """Issue #439: details folded, nothing in the page stops a send with no category; the server
        does, and the person comes back open with the reason. An event with no categories takes nobody (the maintainer,
        2026-12-24), and says so."""
        response = self.client.post(self._url(), {"person": [str(self.anna.pk)], **_fields(self.anna, category="")})
        self.assertIn("category", response.context["rows"][1].form.errors)
        self.assertContains(response, f'id="p{self.anna.pk}-form">')
        self.cat.male = True
        self.cat.female = False
        self.cat.save(update_fields=["male", "female"])
        response = self.client.post(self._url(), {"person": [str(self.anna.pk)], **_fields(self.anna, category="")})
        with translation.override("en"):
            self.assertEqual(
                response.context["rows"][1].form.errors["category"],
                ["No open category of this event takes this gender and year of birth."],
            )
        self.assertFalse(CompetitionRegistration.objects.exists())
        bare = make_open_competition(submitted_by=self.organizer, registration_mode="self_only")
        sent = {"person": [str(self.anna.pk)], **_fields(self.anna, category="")}
        for page, status in ((self.client.get(self._url(bare)), 200), (self.client.post(self._url(bare), sent), 403)):
            self.assertContains(page, "Registration is closed: the event has no categories.", status_code=status)
        self.assertFalse(CompetitionRegistration.objects.exists())

    def test_a_box_for_everyone_heads_the_page_while_two_people_or_more_may_be_ticked(self):
        page = self.client.get(self._url())
        self.assertContains(page, 'id="register-all"')
        # only a script ticks the others: without one the box is not shown
        self.assertContains(page, ".register-many .register-person-all { display: none !important; }")
        make_registration(self.comp, user=self.anna)
        make_registration(self.comp, user=self.boris)
        page = self.client.get(self._url())
        self.assertEqual([row.key for row in page.context["rows"]], [str(self.coach.pk)])
        self.assertNotContains(page, 'id="register-all"')

    def test_a_long_page_offers_filters_by_the_peoples_teams_and_the_events_open_categories(self):
        """Issue #440: from FILTERED_FROM people on, each with the categories they fit."""
        men = make_category(self.comp, name="Men", female=False)
        make_category(self.comp, name="Gone", is_deleted=True)
        self.assertIsNone(self.client.get(self._url()).context["filters"])
        virtual_members.consent(self.coach)
        for last_name, team in (("Kim", "eagles"), ("Li", "Snow Leopards"), ("Pak", "")):
            VirtualMember.objects.create(
                owner=self.coach,
                last_name=last_name,
                first_name="A",
                gender="F",
                birth_date=datetime.date(2012, 1, 1),
                team=team,
            )
        page = self.client.get(self._url())
        self.assertEqual(len(page.context["rows"]), registering.FILTERED_FROM)
        filters = page.context["filters"]
        self.assertEqual(filters["teams"], ["eagles", "Snow Leopards"])
        self.assertEqual(filters["categories"], [{"pk": self.cat.pk, "name": "Elite"}, {"pk": men.pk, "name": "Men"}])
        fits = {row.key: row.fits for row in page.context["rows"]}
        self.assertEqual(fits[str(self.coach.pk)], (self.cat.pk, men.pk))
        self.assertEqual(fits[str(self.anna.pk)], (self.cat.pk,))
        self.assertContains(page, 'id="rf-categories-data"')

    def test_what_the_manager_adds_goes_into_the_registration_only(self):
        free = make_open_competition(submitted_by=self.organizer)
        free_cat = make_category(free)
        data = {"person": [str(self.anna.pk)], **_fields(self.anna, category=free_cat.pk, city="Shymkent")}
        self.assertEqual(self.client.post(self._url(free), data).status_code, 302)
        self.assertEqual(CompetitionRegistration.objects.get(user=self.anna).city, "Shymkent")
        self.anna.refresh_from_db()
        self.assertEqual(self.anna.city, "Taraz")

    def test_another_person_is_typed_in_and_belongs_to_the_reader(self):
        free = make_open_competition(submitted_by=self.organizer)
        free_cat = make_category(free)
        data = {
            "person": ["other"],
            "pother-first_name": "Kid",
            "pother-last_name": "Petrov",
            "pother-gender": "M",
            "pother-birth_year": 2016,
            "pother-category": free_cat.pk,
        }
        self.assertEqual(self.client.post(self._url(free), data).status_code, 302)
        reg = CompetitionRegistration.objects.get(competition=free)
        self.assertEqual((reg.first_name, reg.user, reg.registered_by), ("Kid", self.coach, self.coach))

    def test_another_person_already_entered_is_told_apart_from_oneself(self):
        free = make_open_competition(submitted_by=self.organizer)
        free_cat = make_category(free)
        make_registration(free, first_name="Kid", last_name="Petrov", birth_date=datetime.date(2016, 3, 3))
        data = {
            "person": ["other"],
            "pother-first_name": "Kid",
            "pother-last_name": "Petrov",
            "pother-gender": "M",
            "pother-birth_year": 2016,
            "pother-category": free_cat.pk,
        }
        response = self.client.post(self._url(free), data)
        other = response.context["rows"][-1]
        self.assertEqual(
            other.form.non_field_errors(), ["A participant with this name and birth year is already registered."]
        )

    def test_a_forged_tick_is_refused_whole(self):
        stranger = make_user("stranger", gender="F", birth_date=datetime.date(2000, 1, 1))
        data = {"person": [str(self.anna.pk), str(stranger.pk)], **_fields(self.anna), **_fields(stranger)}
        self.assertEqual(self.client.post(self._url(), data).status_code, 403)
        self.assertEqual(self.client.post(self._url(), {"person": ["other"]}).status_code, 403)
        self.assertFalse(CompetitionRegistration.objects.exists())

    def test_nothing_ticked_says_so(self):
        response = self.client.post(self._url(), {})
        self.assertContains(response, "Tick at least one person.")
        self.assertFalse(CompetitionRegistration.objects.exists())

    def test_everyone_registered_already_says_so(self):
        for person in (self.coach, self.anna, self.boris):
            make_registration(self.comp, user=person)
        response = self.client.get(self._url())
        self.assertContains(response, "Everyone you could register here is registered already.")
        self.assertNotContains(response, 'id="registration-form"')

    def test_an_invite_only_event_lets_the_member_in_as_though_they_had_opened_its_link(self):
        closed = make_open_competition(submitted_by=self.organizer, registration_mode="self_only", invite_only=True)
        cat = make_category(closed)
        CompetitionInvite.objects.create(competition=closed, user=self.coach)
        self.assertFalse(can_see(self.anna, closed))
        data = {"person": [str(self.anna.pk)], **_fields(self.anna, category=cat.pk)}
        self.assertEqual(self.client.post(self._url(closed), data).status_code, 302)
        self.assertTrue(CompetitionInvite.objects.filter(competition=closed, user=self.anna).exists())
        CompetitionRegistration.objects.filter(user=self.anna).delete()
        self.assertTrue(can_see(self.anna, closed))

    def test_the_page_speaks_each_language(self):
        for lang in ("ru", "kk"):
            with self.subTest(lang), translation.override(lang):
                response = self.client.get(reverse("registrations:register", args=[self.comp.pk]))
                said = translation.gettext("%(name)s (you)") % {"name": "Ivan Petrov"}
                self.assertContains(response, said)
                self.assertNotEqual(said, "Ivan Petrov (you)")


class EventPageTests(TestCase):
    """The event page leads to the page for several even once the reader is registered (issue #315)."""

    def setUp(self):
        self.coach = make_user("coach", gender="M", birth_date=datetime.date(1985, 5, 5))
        self.anna = make_user("anna", gender="F", birth_date=datetime.date(2009, 4, 17))
        self.comp = make_open_competition(registration_mode="self_only")
        make_category(self.comp)
        make_registration(self.comp, user=self.coach)
        self.client.force_login(self.coach)
        with translation.override("en"):
            self.page = reverse("competition_detail", args=[self.comp.pk])
            self.register = reverse("registrations:register", args=[self.comp.pk])

    def test_registered_oneself_one_may_still_register_the_members_one_manages(self):
        self.assertNotContains(self.client.get(self.page), f'href="{self.register}"')
        _manage(self.coach, self.anna)
        page = self.client.get(self.page)
        self.assertContains(page, "You are registered")
        self.assertContains(page, f'href="{self.register}"')
        self.assertContains(page, "Register others")

    def test_registered_oneself_one_may_still_register_the_people_without_an_account_one_added(self):
        VirtualMember.objects.create(
            owner=self.coach, last_name="Ivanova", first_name="Dana", gender="F", birth_date=datetime.date(2012, 3, 4)
        )
        page = self.client.get(self.page)
        self.assertContains(page, "You are registered")
        self.assertContains(page, f'href="{self.register}"')
        self.assertContains(page, "Register others")

    def test_an_entry_that_does_not_count_is_not_called_registered(self):
        # turned down, or waiting to be approved or paid, it read "You are registered" in green (audit, 2026-12-24)
        comp = make_open_competition(registration_mode="self_only", require_approval=True, require_payment=True)
        make_category(comp)
        entry = make_registration(comp, user=self.coach)
        with translation.override("en"):
            url = reverse("competition_detail", args=[comp.pk])
        for state, said, unsaid in (
            ({}, ["Pending", "Not paid"], ["You are registered", "Rejected"]),
            ({"is_approved": True}, ["Not paid"], ["You are registered", "Pending"]),
            ({"is_paid": True}, ["You are registered"], ["Not paid", "Pending"]),
            ({"is_rejected": True, "rejection_note": "No licence"}, ["Rejected", "No licence"], ["You are registered"]),
        ):
            for field, value in state.items():
                setattr(entry, field, value)
            entry.save()
            page = self.client.get(url)
            for words in said:
                self.assertContains(page, words)
            for words in unsaid:
                self.assertNotContains(page, words)
        # of several entries the best one speaks
        make_registration(comp, user=self.coach, is_approved=True, is_paid=True)
        self.assertContains(self.client.get(url), "You are registered")

    def test_where_anyone_may_be_entered_one_entry_does_not_take_the_button_away(self):
        # a parent who had entered one child found no way to enter the next (audit, 2026-12-24)
        comp = make_open_competition(registration_mode="free")
        make_category(comp)
        make_registration(comp, user=self.coach)
        with translation.override("en"):
            page = self.client.get(reverse("competition_detail", args=[comp.pk]))
            self.assertContains(page, f'href="{reverse("registrations:register", args=[comp.pk])}"')
        self.assertContains(page, "Register others")

    def test_a_relay_offers_no_page_for_several(self):
        _manage(self.coach, self.anna)
        relay = make_relay_competition()
        make_registration(relay, user=self.coach)
        with translation.override("en"):
            self.assertNotContains(self.client.get(reverse("competition_detail", args=[relay.pk])), "Register others")


class WhyNoCategoryTests(TestCase):
    """A reader who cannot pick a category is told why: their profile lacks a gender or a date of birth, none of the
    event's categories takes them, the ones that do are full, or every place is taken -- never an empty menu alone."""

    def setUp(self):
        self.comp = make_open_competition(registration_mode="self_only")

    def page(self, user, comp=None):
        self.client.force_login(user)
        with translation.override("en"):
            return self.client.get(reverse("registrations:register", args=[(comp or self.comp).pk]))

    def test_a_profile_without_a_gender_or_a_date_of_birth_is_asked_for_them_in_the_profile(self):
        make_category(self.comp, "Open")
        page = self.page(make_user("pavel", first_name="Pavel", last_name="Orlov", gender="M"))
        self.assertContains(page, 'id="register-missing"')
        self.assertContains(page, "Missing: date of birth.")
        with translation.override("en"):
            self.assertContains(page, reverse("account_profile_edit"))
        # an event open to anyone picks the category by what is typed
        anyone = make_open_competition()
        make_category(anyone)
        self.assertNotContains(self.page(make_user("nobody"), anyone), 'id="register-missing"')

    def test_a_profile_without_a_name_is_asked_for_it_with_the_rest_and_not_entered(self):
        # (audit, 2026-12-24) a newcomer was told of the gender and the date of birth alone, filled them in, and met
        # "This field is required" under the two names: empty, and locked to the profile
        make_category(self.comp, "Open")
        said = "Please complete your profile to register: last name, first name"
        self.assertContains(self.page(make_user("nobody")), f"{said}, gender, date of birth.")
        newcomer = make_user("newcomer", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.assertContains(self.page(newcomer), f"{said}.")
        typed = {"first_name": "Ivan", "last_name": "Petrov", "gender": "M", "birth_year": "1990"}
        answer = self.client.post(reverse("registrations:register", args=[self.comp.pk]), typed)
        self.assertEqual(answer.status_code, 403)
        self.assertFalse(CompetitionRegistration.objects.exists())
        # a relay's names are its members'
        relay = make_open_competition(registration_mode="self_only", relay_enabled=True)
        self.assertNotContains(self.page(newcomer, relay), "Please complete your profile")

    def test_no_category_for_their_gender_or_age_and_full_ones_are_said_in_words(self):
        make_category(self.comp, "Women", male=False)
        man = make_user("man", gender="M", birth_date=datetime.date(1990, 1, 1))
        self.assertContains(self.page(man), "None of this event&#x27;s categories takes your gender and year of birth.")
        men = make_category(self.comp, "Men", female=False, max_participants=1)
        make_registration(self.comp, category=men)
        self.assertContains(self.page(man), "The categories for you are full: Men.")

    def test_an_event_open_to_anyone_or_a_relay_says_nothing_of_the_reader_s_own_profile(self):
        # a mother entering her son into a boys' race was told no category takes her gender and year of birth
        woman = make_user("mother", gender="F", birth_date=datetime.date(1985, 5, 5))
        free = make_open_competition(registration_mode="free")
        make_category(free, "Boys", female=False)
        relay = make_open_competition(registration_mode="self_only", relay_enabled=True)
        make_category(relay, "Men", female=False)
        for comp in (free, relay):
            page = self.page(woman, comp)
            self.assertNotContains(page, 'id="register-refusal"')
            self.assertNotContains(page, 'id="register-missing"')

    def test_an_event_with_every_place_taken_says_so(self):
        full = make_open_competition(registration_mode="self_only", max_participants=1)
        make_registration(full, category=make_category(full))
        page = self.page(make_user("late", gender="F", birth_date=datetime.date(1995, 3, 3)), full)
        self.assertContains(page, "Registration is closed: all places are taken (1).")

    def test_the_page_for_several_lists_who_lacks_what_and_why_a_category_is_not_theirs(self):
        make_category(self.comp, "Women", female=True, male=False)
        coach = make_user(
            "coach2", first_name="Ivan", last_name="Petrov", gender="M", birth_date=datetime.date(1985, 5, 5)
        )
        gleb = make_user("gleb", first_name="Gleb", last_name="Orlov")
        _manage(coach, gleb)
        page = self.page(coach)
        self.assertContains(page, 'id="register-missing"')
        self.assertContains(page, "<li>Orlov Gleb: gender, date of birth</li>", html=True)
        # the coach knows their own details: what keeps them out is the event's categories
        self.assertContains(page, "None of this event&#x27;s categories takes your gender and year of birth.")

    def test_an_event_taking_anyone_s_data_lists_nobody_s_missing_details(self):
        # each row's form there asks the gender and the date of birth: the coach was told to complete profiles
        free = make_open_competition(registration_mode="free")
        make_category(free, "Women", female=True, male=False)
        coach = make_user("coach3", gender="M", birth_date=datetime.date(1985, 5, 5))
        _manage(coach, make_user("gleb3", first_name="Gleb", last_name="Orlov"))
        self.assertNotContains(self.page(coach, free), 'id="register-missing"')
