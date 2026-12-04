"""Saving the calendar filter into the member's preferences (issue #322).

A button in the filter saves it on request; a tick in the profile saves it on every change instead,
and then the button is not shown. Event types are kept like the rest of the filter now, so a fresh
visit opens with them too. Dates and "only favourites" are not preferences and are not saved.
"""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from calendar_app.models import Discipline, DisciplineCategory, EventType
from calendar_app.place_filter import MAX_FILTER_PLACES
from locations.models import add_location_child
from tests.language_urls import in_language

SAVE = reverse("account_save_filters")


class _Member(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(
            username="rider", email="rider@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        cls.race = EventType.objects.get(name_en="Race")
        cls.training = EventType.objects.get(name_en="Kids Race")
        cls.road = DisciplineCategory.objects.create(name_ru="Road", order=1)
        cls.crit = Discipline.objects.create(name_ru="Criterium", category=cls.road, order=1)
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        cls.almaty = add_location_child(country, name="Almaty", name_ru="Almaty")

    def setUp(self):
        self.client.force_login(self.user)

    def save(self, scope, **lists):
        data = {"scope": ",".join(scope)}
        data.update({name: ",".join(str(v) for v in values) for name, values in lists.items()})
        return self.client.post(SAVE, data)


class SaveEndpointTests(_Member):
    def test_everything_the_page_has_is_saved(self):
        response = self.save(
            ["event_type", "direction", "location"],
            event_type=[self.race.pk, self.training.pk],
            discipline_category=[self.road.pk],
            discipline=[self.crit.pk],
            location=[self.almaty.pk],
        )
        self.assertEqual(response.json(), {"saved": True})
        self.assertEqual(set(self.user.preferred_event_types.all()), {self.race, self.training})
        self.assertEqual(list(self.user.preferred_directions.all()), [self.road])
        self.assertEqual(list(self.user.preferred_disciplines.all()), [self.crit])
        self.assertEqual(list(self.user.preferred_locations.all()), [self.almaty])

    def test_a_filter_the_page_does_not_have_is_left_alone(self):
        """The map has no location filter: saving from it must not wipe the saved places."""
        self.user.preferred_locations.add(self.almaty)
        self.save(["event_type", "direction"], event_type=[self.race.pk])
        self.assertEqual(list(self.user.preferred_locations.all()), [self.almaty])

    def test_an_emptied_filter_is_saved_empty(self):
        self.user.preferred_event_types.add(self.race)
        self.save(["event_type"])
        self.assertFalse(self.user.preferred_event_types.exists())

    def test_junk_and_unknown_ids_are_dropped(self):
        self.save(["event_type"], event_type=["abc", 999999, self.race.pk])
        self.assertEqual(list(self.user.preferred_event_types.all()), [self.race])

    def test_only_a_signed_in_member_can_save(self):
        self.client.logout()
        response = self.save(["event_type"], event_type=[self.race.pk])
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("account_login"), response["Location"])

    def test_one_save_costs_a_handful_of_queries(self):
        """The issue asks whether saving on every change loads the site: it is one small write each."""
        with CaptureQueriesContext(connection) as ctx:
            self.save(
                ["event_type", "direction", "location"],
                event_type=[self.race.pk],
                discipline_category=[self.road.pk],
                discipline=[self.crit.pk],
                location=[self.almaty.pk],
            )
        self.assertLessEqual(len(ctx.captured_queries), 15, [q["sql"] for q in ctx.captured_queries])


class FreshVisitTests(_Member):
    def test_saved_event_types_open_with_the_calendar(self):
        self.user.preferred_event_types.add(self.race)
        response = self.client.get(reverse("calendar_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(f"event_type={self.race.pk}", response["Location"])

    def test_event_types_alone_count_as_preferences_for_the_setup_hint(self):
        self.user.preferred_event_types.add(self.race)
        response = self.client.get(reverse("calendar_list"), follow=True)
        hint = response.context.get("setup_hint") or {}
        self.assertNotEqual(hint.get("key"), "preferences")


class ProfileTests(_Member):
    def test_the_profile_saves_event_types_and_the_autosave_tick(self):
        self.client.post(
            reverse("account_profile_edit"),
            {"preferred_event_types": [self.race.pk], "autosave_filters": "on"},
        )
        self.user.refresh_from_db()
        self.assertEqual(list(self.user.preferred_event_types.all()), [self.race])
        self.assertTrue(self.user.autosave_filters)


class ManyPlacesTests(_Member):
    """(the maintainer, 2026-12-04) a member who ticked every city of a few regions kept them all: the profile listed a
    few hundred places one after another, and the calendar opened on an address too long to be served."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.country = cls.almaty.get_parent()
        cls.towns = [add_location_child(cls.almaty, name=f"Town {k}", name_ru=f"Town {k}") for k in range(30)]

    def every_level(self):
        return [self.country.pk, self.almaty.pk, *(town.pk for town in self.towns)]

    def test_the_filter_s_button_saves_a_level_whole_under_the_one_above_as_that_one(self):
        self.save(["location"], location=self.every_level())
        self.assertEqual(list(self.user.preferred_locations.all()), [self.country])

    def test_the_profile_saves_them_so_too(self):
        self.client.post(reverse("account_profile_edit"), {"preferred_locations": self.every_level()})
        self.assertEqual(list(self.user.preferred_locations.all()), [self.country])

    def test_the_profile_names_five_of_the_places_and_counts_the_rest(self):
        self.user.preferred_locations.set(self.towns[1:])  # all but one: the towns are the filter
        page = self.client.get(in_language(reverse("account_profile"), "en"))
        self.assertContains(page, "Town 1, Town 2, Town 3, Town 4, Town 5 and 24 more")
        self.assertNotContains(page, "Town 6")

    def test_the_profile_names_a_discipline_of_several_directions_once(self):
        # (review, 2026-12-04) the filter keeps "Relay" under every direction it is in: it was named once for each
        track = DisciplineCategory.objects.create(name_ru="Track", order=2)
        twin = Discipline.objects.create(name_ru="Criterium", category=track, order=1)
        self.user.preferred_disciplines.set([self.crit, twin])
        page = self.client.get(in_language(reverse("account_profile"), "en"))
        self.assertContains(page, "Criterium", count=1)


class PlacesLimitTests(_Member):
    """(the maintainer, 2026-12-04) "limit how many boxes can be ticked, and say so plainly": a filter shows events for
    at most MAX_FILTER_PLACES places below the countries, a whole region or country counting as one."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.towns = [add_location_child(cls.almaty, name=f"Town {k}", name_ru=f"Town {k}") for k in range(102)]

    def ids(self, n):
        return [town.pk for town in self.towns[:n]]

    def test_places_past_the_limit_are_not_saved_and_the_other_filters_are(self):
        self.assertEqual(self.save(["location"], location=self.ids(MAX_FILTER_PLACES)).json(), {"saved": True})
        past = self.save(
            ["location", "event_type"], location=self.ids(MAX_FILTER_PLACES + 1), event_type=[self.race.pk]
        )
        self.assertEqual(past.status_code, 400)
        self.assertEqual(past.json()["saved"], False)
        self.assertEqual(self.user.preferred_locations.count(), MAX_FILTER_PLACES)
        # (review, 2026-12-05) with "always save" on they went with every change, held back by an old link's places
        self.assertEqual(list(self.user.preferred_event_types.all()), [self.race])

    def test_the_profile_says_so_and_keeps_what_was_saved(self):
        self.user.preferred_locations.set(self.towns[:3])
        page = self.client.post(
            in_language(reverse("account_profile_edit"), "en"),
            {"preferred_locations": self.ids(MAX_FILTER_PLACES + 1)},
        )
        self.assertContains(page, f"At most {MAX_FILTER_PLACES} places: pick their region or country instead.")
        self.assertEqual(self.user.preferred_locations.count(), 3)

    def test_every_town_of_a_region_counts_as_the_region(self):
        self.save(["location"], location=[self.almaty.pk, *self.ids(102)])
        self.assertEqual(list(self.user.preferred_locations.all()), [self.almaty])

    def test_the_countries_never_count(self):
        countries = [
            add_location_child(None, name=f"Land {k}", name_ru=f"Land {k}") for k in range(MAX_FILTER_PLACES + 1)
        ]
        self.assertEqual(self.save(["location"], location=[c.pk for c in countries]).json(), {"saved": True})

    def test_a_filter_saved_past_the_limit_can_be_narrowed_and_holds_no_other_change_back(self):
        # (review, 2026-12-04) refused whole, a filter saved past the limit before it came in could not be narrowed,
        # and every profile save -- a name, a team -- failed with it
        self.user.preferred_locations.set(self.towns)
        edit = in_language(reverse("account_profile_edit"), "en")
        self.client.post(edit, {"first_name": "Anna", "preferred_locations": self.ids(102)})
        self.user.refresh_from_db()
        self.assertEqual((self.user.first_name, self.user.preferred_locations.count()), ("Anna", 102))
        self.client.post(edit, {"first_name": "Anna", "preferred_locations": self.ids(101)})
        self.assertEqual(self.user.preferred_locations.count(), 101)  # narrowed, still past the limit
        self.assertEqual(self.save(["location"], location=self.ids(MAX_FILTER_PLACES + 1)).json(), {"saved": True})
        refused = self.save(["location"], location=self.ids(102))  # past it, and more than saved
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(self.user.preferred_locations.count(), MAX_FILTER_PLACES + 1)

    def test_a_filter_saved_past_the_limit_before_it_came_in_opens_on_every_place_and_says_so(self):
        self.user.preferred_locations.set(self.towns)
        self.user.preferred_event_types.set([self.race])
        visit = self.client.get(in_language(reverse("calendar_list"), "en"))
        self.assertEqual(visit.status_code, 302)
        self.assertNotIn("location=", visit.url)  # its places left out, its event types kept
        self.assertIn(f"event_type={self.race.pk}", visit.url)
        page = self.client.get(visit.url)
        self.assertContains(page, f"Your saved filter has more than {MAX_FILTER_PLACES} places")

    def test_a_page_opened_on_every_place_in_their_stead_leaves_them_saved_until_its_places_change(self):
        # (review, 2026-12-04) with "always save" on, the first change of any filter there saved its places -- none
        self.user.preferred_locations.set(self.towns)
        held = "var placesHeld = true;"
        self.assertContains(self.client.get(reverse("calendar_list"), {"event_type": self.race.pk}), held)
        self.assertNotContains(self.client.get(reverse("calendar_list"), {"location": self.towns[0].pk}), held)
        # reset by the reader, it saves them cleared, as "always save" does (review, 2026-12-05)
        self.assertNotContains(self.client.get(reverse("calendar_list"), {"reset": "1"}), held)
        self.user.preferred_locations.set(self.towns[:MAX_FILTER_PLACES])
        self.assertNotContains(self.client.get(reverse("calendar_list"), {"event_type": self.race.pk}), held)

    def test_the_map_with_no_place_filter_asks_nothing_of_the_saved_places(self):
        # (review, 2026-12-05) every map page read them, a page with no place filter to hold them for
        self.user.preferred_locations.set(self.towns)
        page = self.client.get(reverse("calendar_map"), {"event_type": self.race.pk})
        self.assertContains(page, "var placesHeld = false;")


class FilterButtonTests(_Member):
    PAGES = ("calendar", "calendar_list", "calendar_map")

    def _page(self, name):
        return self.client.get(reverse(name), {"reset": "1"})

    def test_the_button_is_on_every_calendar_page(self):
        for name in self.PAGES:
            with self.subTest(page=name):
                self.assertContains(self._page(name), 'id="save-filter-btn"')

    def test_no_button_and_saving_on_change_when_always_save_is_on(self):
        self.user.autosave_filters = True
        self.user.save(update_fields=["autosave_filters"])
        for name in self.PAGES:
            with self.subTest(page=name):
                response = self._page(name)
                self.assertNotContains(response, 'id="save-filter-btn"')
                self.assertContains(response, "window.saveFilterToPreferences();")

    def test_nothing_for_a_visitor(self):
        self.client.logout()
        for name in self.PAGES:
            with self.subTest(page=name):
                self.assertNotContains(self._page(name), "saveFilterToPreferences")


class TranslationTests(TestCase):
    MSGIDS = (
        "Preferred event types",
        "Always save the calendar filter into these preferences",
        "Every change you make to the filter on the calendar, list or map is kept here, and the calendar opens "
        "with it next time.",
        "Save filter to my preferences",
        "Saved to your preferences",
        "The calendar, list and map open with these filters. A field left at 'All' narrows nothing.",
    )

    def test_every_new_string_is_translated(self):
        from django.utils.translation import gettext, override

        for msgid in self.MSGIDS:
            for lang in ("ru", "kk"):
                with self.subTest(msgid=msgid[:30], lang=lang), override(lang):
                    self.assertNotEqual(gettext(msgid), msgid)
