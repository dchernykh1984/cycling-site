"""What the event form keeps (audit, 2026-12-24): an author's edit leaves an organizer's registration settings alone, a
refused save gives back what was entered, and a place named on the form is never dropped without a word."""

import datetime
import json
import uuid
from typing import ClassVar

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import User
from calendar_app.models import Competition, Discipline, DisciplineCategory
from locations.models import Location, LocationProposal, add_location_child
from registrations.models import RegistrationCategory
from registrations.tests import make_user

DAY = datetime.date.today() + datetime.timedelta(days=40)


class EventFormTestCase(TestCase):
    def setUp(self):
        self.organizer = make_user("form_organizer", User.Role.ORGANIZER)
        self.rider = make_user("form_rider", User.Role.PARTICIPANT)

    def event(self, author, **fields):
        return Competition.objects.create(
            title_ru="Ride", date_start=DAY, status=Competition.Status.APPROVED, submitted_by=author, **fields
        )

    def send(self, address, categories=None, **fields):
        data = {
            "title_ru": "Ride",
            "date_start": DAY.isoformat(),
            "registration_mode": "free",
            "birth_date_mode": "year",
            "registration_enabled": "on",
            **fields,
        }
        if categories is not None:
            data["categories_json"] = json.dumps(categories)
        return self.client.post(address, data)


class AuthorsEditTests(EventFormTestCase):
    def test_an_authors_edit_leaves_the_registration_an_organizer_opened(self):
        event = self.event(self.rider, registration_enabled=True, registration_mode="free", max_participants=7)
        RegistrationCategory.objects.create(competition=event, name="Men")
        self.client.force_login(self.rider)
        address = reverse("competition_edit", args=[event.pk])
        self.assertNotContains(self.client.get(address), 'id="reg_enabled"')  # not theirs to set, so not offered
        better = {"title_ru": event.title_ru, "date_start": DAY.isoformat(), "description_ru": "Better"}
        self.assertEqual(self.client.post(address, better).status_code, 302)
        event.refresh_from_db()
        self.assertIn("Better", event.description_ru)
        self.assertEqual((event.registration_enabled, event.max_participants), (True, 7))
        self.assertEqual(event.registration_categories.filter(is_deleted=False).count(), 1)

    def test_an_organizer_is_offered_the_registration_settings(self):
        event = self.event(self.organizer)
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(reverse("competition_edit", args=[event.pk])), 'id="reg_enabled"')


class RefusedEditTests(EventFormTestCase):
    def setUp(self):
        super().setUp()
        country = add_location_child(None, name="Country")
        self.city = add_location_child(add_location_child(country, name="Region"), name="City")
        self.here = add_location_child(self.city, name="Here")
        self.there = add_location_child(self.city, name="There")
        self.comp = self.event(self.organizer, location=self.here)
        self.address = reverse("competition_edit", args=[self.comp.pk])
        self.client.force_login(self.organizer)

    #: an end before the start; a registration deadline past the event
    REFUSALS: ClassVar[tuple] = (
        {"date_end": (DAY - datetime.timedelta(days=3)).isoformat()},
        {"registration_deadline": (DAY + datetime.timedelta(days=9)).isoformat() + "T10:00"},
    )

    def test_a_refused_edit_gives_its_categories_back_as_they_were_changed(self):
        men = RegistrationCategory.objects.create(competition=self.comp, name="Men")
        women = RegistrationCategory.objects.create(competition=self.comp, name="Women")
        rows = [
            {"id": men.pk, "name": "Men renamed"},
            {"id": women.pk, "name": "Women", "is_deleted": True},
            {"name": "New one"},
        ]
        for refusal in self.REFUSALS:
            with self.subTest(refusal=refusal):
                response = self.send(self.address, rows, **refusal)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(json.loads(response.context["categories_json"]), rows)

    def test_a_refused_edit_keeps_the_place_picked_on_it(self):
        for refusal in self.REFUSALS:
            with self.subTest(refusal=refusal):
                response = self.send(self.address, location=self.there.pk, **refusal)
                self.assertEqual(str(response.context["initial_location_id"]), str(self.there.pk))

    def test_a_place_that_is_itself_refused_leaves_the_events_own_on_the_form(self):
        LocationProposal.objects.create(location=self.there, submitted_by=self.rider)  # somebody else's, in review
        response = self.send(self.address, location=self.there.pk)
        self.assertIn("location", response.context["form"].errors)
        self.assertEqual(response.context["initial_location_id"], self.here.pk)


class DisciplinesWithoutTheScriptTests(EventFormTestCase):
    def test_the_events_own_go_with_a_form_saved_before_its_script_has_run(self):
        direction = DisciplineCategory.objects.create(name_ru="Road")
        chosen = [Discipline.objects.create(name_ru=name, category=direction) for name in ("Race", "Time trial")]
        event = self.event(self.organizer)
        event.disciplines.set(chosen)
        self.client.force_login(self.organizer)
        page = self.client.get(reverse("competition_edit", args=[event.pk]))
        for discipline in chosen:
            self.assertContains(page, f'<input type="hidden" name="disciplines" value="{discipline.pk}">', html=True)


class CorrectedSubmissionTests(EventFormTestCase):
    """An admin corrects a submission before approving the place proposed with it."""

    def test_the_form_knows_the_events_own_place_and_what_it_stands_in(self):
        country = Location.add_root(name_ru="Country")
        region = country.add_child(name_ru="Region")
        city = Location.objects.get(pk=region.add_child(name_ru="New city").pk)
        LocationProposal.objects.create(location=city, submitted_by=self.rider)
        venue = Location.propose_venue(city, "New park", submitted_by=self.rider)
        elsewhere = Location.propose_venue(city, "Not theirs", submitted_by=self.rider)
        event = self.event(self.rider, location=venue)
        self.client.force_login(make_user("form_admin", User.Role.ADMIN))
        address = reverse("competition_edit", args=[event.pk])
        for answer in (self.client.get(address), self.client.post(address, {"title_ru": ""})):
            offered = {row["pk"] for row in answer.context["locations_data"]}
            self.assertLessEqual({country.pk, region.pk, city.pk, venue.pk}, offered)
            self.assertNotIn(elsewhere.pk, offered)

    def test_an_organizers_event_keeps_its_place_another_member_proposed_and_no_other_such_place_is_taken(self):
        # put there by an admin, it could not be saved again, and the page did not say why
        country = Location.add_root(name_ru="Country")
        city = add_location_child(add_location_child(country, name_ru="Region"), name_ru="City")
        venue, elsewhere = (Location.propose_venue(city, name, submitted_by=self.rider) for name in ("Park", "Lake"))
        event = self.event(self.organizer, location=venue)
        self.client.force_login(self.organizer)
        address = reverse("competition_edit", args=[event.pk])
        self.assertEqual(self.send(address, title_ru="Better", location=venue.pk).status_code, 302)
        refused = self.send(address, location=elsewhere.pk)
        self.assertContains(refused, gettext("This location is not available."))
        event.refresh_from_db()
        self.assertEqual((event.title_ru, event.location), ("Better", venue))

        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        for place, answer in ((venue, 200), (elsewhere, 403)):
            patched = self.client.patch(
                f"/api/v1/competitions/{event.pk}",
                {"location_id": place.pk},
                content_type="application/json",
                HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}",
            )
            self.assertEqual(patched.status_code, answer)


class CategoryRowsTests(EventFormTestCase):
    BLANK: ClassVar[dict] = {
        "name": "",
        "male": True,
        "female": True,
        **dict.fromkeys(("birth_from", "birth_to", "laps", "bib_from", "bib_to", "max_participants")),
    }

    def setUp(self):
        super().setUp()
        self.client.force_login(self.organizer)
        self.address = reverse("calendar_submit")

    def test_a_number_its_column_does_not_hold_is_refused_with_words(self):
        for key in ("laps", "bib_from", "bib_to", "max_participants"):
            for bad in (-5, 0, 2147483648, "abc", [1], True, 1.5):
                with self.subTest(key=key, bad=bad):
                    response = self.send(self.address, [{"name": "Men", key: bad}])
                    self.assertEqual(response.status_code, 200)
                    self.assertTrue(response.context["reg_form"].errors["categories_json"])
                    self.assertEqual(json.loads(response.context["categories_json"]), [{"name": "Men", key: bad}])
        for key in ("max_participants", "relay_max_members"):
            response = self.send(self.address, [], **{key: "99999999999"})
            self.assertEqual(response.status_code, 200)
            self.assertIn(key, response.context["reg_form"].errors)
        response = self.send(self.address, [{"name": "Men", "laps": 3, "bib_from": "", "bib_to": None}])
        self.assertEqual(response.status_code, 302)

    def test_a_category_without_a_name_is_refused_and_a_row_left_as_it_came_is_none(self):
        for row in ({"name": "", "laps": 3}, {"name": "  "}, {"name": None, "birth_from": "1990"}, {"name": 7}):
            with self.subTest(row=row):
                response = self.send(self.address, [row])
                self.assertContains(response, gettext("Give every category a name."))
        self.assertFalse(Competition.objects.exists())
        self.assertEqual(self.send(self.address, [self.BLANK]).status_code, 302)
        self.assertFalse(RegistrationCategory.objects.exists())

    def test_a_category_that_would_take_nobody_is_refused_by_its_name(self):
        # (audit, 2026-12-24) it was saved without a word, and every rider was told that no category takes them
        date = {"birth_date_mode": "date"}
        for row, extra in (
            ({"male": False, "female": False}, {}),
            ({"birth_from": "2010", "birth_to": "1990"}, {}),
            ({"birth_from": "2010-01-02", "birth_to": "2010-01-01"}, date),
            ({"bib_from": 50, "bib_to": 10}, {}),
        ):
            with self.subTest(row=row):
                response = self.send(self.address, [{"name": "Juniors", **row}], **extra)
                self.assertEqual(response.status_code, 200)
                self.assertIn("Juniors", response.context["reg_form"].errors["categories_json"][0])
        self.assertFalse(Competition.objects.exists())
        taken = [
            {"name": "One year", "birth_from": "2010", "birth_to": "2010", "bib_from": 7, "bib_to": 7},
            {"name": "Women over", "male": False, "birth_to": "1990", "bib_from": 50},
        ]
        self.assertEqual(self.send(self.address, taken).status_code, 302)

    def test_a_saved_category_keeps_its_name(self):
        event = self.event(self.organizer)
        category = RegistrationCategory.objects.create(competition=event, name="Men")
        address = reverse("competition_edit", args=[event.pk])
        self.assertEqual(self.send(address, [{**self.BLANK, "id": category.pk}]).status_code, 200)
        self.assertEqual(self.send(address, [{**self.BLANK, "id": category.pk, "is_deleted": True}]).status_code, 302)
        category.refresh_from_db()
        self.assertEqual((category.name, category.is_deleted), ("Men", True))


class CityWithoutCatchAllTests(EventFormTestCase):
    """A city added on the site has no catch-all venue until one is asked for: the page can name none, and an event put
    in that city was saved with no place at all."""

    def setUp(self):
        super().setUp()
        region = add_location_child(add_location_child(None, name="Country"), name="Region")
        self.city = add_location_child(region, name="City")
        self.client.force_login(self.organizer)

    def test_an_event_in_it_gets_its_catch_all(self):
        response = self.send(reverse("calendar_submit"), new_venue_city=self.city.pk)
        self.assertEqual(response.status_code, 302)
        place = Competition.objects.get().location
        self.assertTrue(place.is_hidden)
        self.assertEqual(place.get_parent(), self.city)

    def test_the_catch_all_of_a_city_in_review_waits_with_it(self):
        LocationProposal.objects.create(location=self.city, submitted_by=self.organizer)
        self.send(reverse("calendar_submit"), new_venue_city=self.city.pk)
        place = Competition.objects.get().location
        self.assertTrue(place.is_pending)
        self.assertEqual(place.proposal.submitted_by, self.organizer)

    def test_a_point_without_a_name_is_refused_with_words(self):
        response = self.send(
            reverse("calendar_submit"), new_venue_city=self.city.pk, new_venue_lat="43.2", new_venue_lng="76.9"
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, gettext("The new venue needs its name in Russian."))
        self.assertFalse(Competition.objects.exists())
