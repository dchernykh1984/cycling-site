"""The location tree is fetched, not shipped inside the page.

Inlined, it was 1 021 380 bytes on `/calendar/` and `/calendar/list/` -- the two addresses that
get loaded and crawled most, and where that megabyte dominated the page weight. The forms that choose a
place carried it until the audit of 2026-12-24.
"""

import re

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from locations.models import Location, add_location_child, own_places, public_places_version


class LocationPayloadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty")
        add_location_child(cls.city, name="Republic Square", name_ru="Republic Square")

    def test_the_calendar_pages_do_not_carry_the_tree(self):
        for name in ("calendar", "calendar_list"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertNotIn('id="locations-data"', html, name)
            self.assertIn(reverse("calendar_locations_json"), html, name)

    def test_the_endpoint_returns_the_nodes_the_cascade_needs(self):
        response = self.client.get(reverse("calendar_locations_json"))
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        self.assertTrue(rows)
        first = rows[0]
        for field in ("pk", "depth", "path", "name_ru", "name_kk", "name_en", "is_hidden", "lat", "lng"):
            self.assertIn(field, first)
        self.assertIn(self.city.pk, [row["pk"] for row in rows])

    def test_it_may_be_cached(self):
        """It is the same tree for everyone, and a few minutes stale costs nothing."""
        response = self.client.get(reverse("calendar_locations_json"))
        self.assertIn("max-age", response["Cache-Control"])


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class LocationPayloadCacheTests(TestCase):
    """The tree is the same megabyte for everyone; building it per visitor is waste.

    The suite runs on a dummy cache -- nothing is ever stored -- so this one class asks for a
    real one, which is what production has.
    """

    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty")
        add_location_child(city, name="Republic Square", name_ru="Republic Square")

    def setUp(self):
        from django.core.cache import cache

        cache.clear()
        self.addCleanup(cache.clear)

    def test_a_second_request_does_not_query_for_the_tree_again(self):
        first = self.client.get(reverse("calendar_locations_json"))
        with self.assertNumQueries(0):
            second = self.client.get(reverse("calendar_locations_json"))
        self.assertEqual(first.content, second.content)

    def test_the_cached_copy_is_still_json_the_cascade_can_read(self):
        self.client.get(reverse("calendar_locations_json"))
        rows = self.client.get(reverse("calendar_locations_json")).json()
        self.assertTrue(all("path" in row for row in rows))


class FormPlacesTests(TestCase):
    """The forms that choose a place load the tree as a script their browser keeps, under an address that names it."""

    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty")
        cls.square = add_location_child(cls.city, name="Republic Square", name_ru="Republic Square")
        cls.admin = User.objects.create_user("places_admin", "places@example.com", "x", role=User.Role.ADMIN)
        cls.member = User.objects.create_user("places_member", "member@example.com", "x", role=User.Role.PARTICIPANT)

    def _script(self, page: str) -> str:
        return re.findall(r'<script src="([^"]*places\.js\?v=[^"]+)"', page)[0]

    def test_no_form_carries_the_tree_and_each_loads_it(self):
        self.client.force_login(self.admin)
        for name in ("calendar_submit", "account_profile_edit", "location_add"):
            page = self.client.get(reverse(name)).content.decode()
            self.assertNotIn("Republic Square", page, name)
            script = self.client.get(self._script(page))
            self.assertContains(script, "Republic Square", msg_prefix=name)
            self.assertEqual(script["Cache-Control"], "public, max-age=31536000, immutable")
            self.assertEqual(script["Content-Type"], "text/javascript")

    def test_a_place_added_or_renamed_a_moment_ago_is_in_the_next_form(self):
        self.client.force_login(self.admin)
        before = self._script(self.client.get(reverse("calendar_submit")).content.decode())
        add_location_child(self.city, name="New park", name_ru="New park")
        added = self._script(self.client.get(reverse("calendar_submit")).content.decode())
        self.assertNotEqual(added, before)
        self.assertContains(self.client.get(added), "New park")
        Location.objects.filter(pk=self.square.pk).update(name_en="The Square")
        self.assertNotEqual(self._script(self.client.get(reverse("calendar_submit")).content.decode()), added)
        # an address of a tree that is no more is answered with today's, and not to be kept
        self.assertEqual(self.client.get(before)["Cache-Control"], "no-cache")

    def test_a_proposal_is_in_its_members_page_alone(self):
        version = public_places_version()
        venue = Location.propose_venue(self.city, "Their park", submitted_by=self.member)
        self.assertEqual(public_places_version(), version)
        self.assertEqual([row["pk"] for row in own_places(self.member)], [venue.pk])
        self.assertEqual(own_places(self.admin), [])
        self.assertNotContains(self.client.get(reverse("calendar_places_script")), "Their park")
        self.client.force_login(self.member)
        self.assertContains(self.client.get(reverse("calendar_submit")), "Their park")

    def test_an_edited_events_place_is_in_the_page_whether_the_tree_comes_or_not(self):
        names = {row["name_ru"] for row in own_places(self.member, self.square)}
        self.assertEqual(names, {"Kazakhstan", "Almaty region", "Almaty", "Republic Square"})
