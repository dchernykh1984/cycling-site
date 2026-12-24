"""Filtered lists as pages people can find.

`/calendar/list/?location=2` returns the events for one city in plain HTML and always has. What it
never had was a way in: nothing linked it, and the sitemap did not know it existed, so it was a
page only someone who had already built the filter in the browser could reach.
"""

import datetime
import re

from django.test import TestCase
from django.urls import reverse

from calendar_app.listing_seo import direction_pages, landing_filters
from calendar_app.models import Competition, Discipline, DisciplineCategory
from locations.models import add_location_child

SOON = datetime.date.today() + datetime.timedelta(days=10)


class LandingFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty")
        venue = add_location_child(cls.city, name="Republic Square", name_ru="Republic Square")
        cls.empty_city = add_location_child(region, name="Talgar", name_ru="Talgar")
        add_location_child(cls.empty_city, name="Central square", name_ru="Central square")

        cls.direction = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", order=1)
        cls.idle = DisciplineCategory.objects.create(name_ru="Skiing", name_en="Skiing", order=2)
        cls.discipline = Discipline.objects.create(
            name_ru="Criterium", name_en="Criterium", category=cls.direction, order=1
        )
        cls.unused = Discipline.objects.create(
            name_ru="Bike polo", name_en="Bike polo", category=cls.direction, order=2
        )
        competition = Competition.objects.create(
            title_ru="City race",
            date_start=SOON,
            status=Competition.Status.APPROVED,
            location=venue,
        )
        competition.disciplines.set([cls.discipline])

    def test_only_places_that_hold_events_are_offered(self):
        _regions, places, _kinds = landing_filters()
        self.assertIn(self.city, places)
        self.assertNotIn(self.empty_city, places)

    def test_only_disciplines_that_hold_events_are_offered(self):
        _regions, _places, kinds = landing_filters()
        self.assertIn(self.discipline, kinds)
        self.assertNotIn(self.unused, kinds)

    def test_the_calendar_links_them(self):
        html = self.client.get(reverse("calendar")).content.decode()
        without_scripts = re.sub(r"<script.*?</script>", "", html, flags=re.S)
        self.assertIn(f"?location={self.city.pk}", without_scripts)
        self.assertIn(f"?discipline={self.discipline.pk}", without_scripts)

    def test_the_sitemap_lists_them(self):
        body = self.client.get("/sitemap-calendar-filters.xml").content.decode()
        self.assertIn(f"location={self.city.pk}", body)
        self.assertIn(f"discipline={self.discipline.pk}", body)

    def test_directions_and_the_places_holding_them_are_offered_only_where_events_are(self):
        directions, pairs = direction_pages()
        self.assertEqual(directions, [self.direction])
        self.assertEqual(pairs, [(self.city, self.direction)])
        body = self.client.get("/sitemap-calendar-filters.xml").content.decode()
        self.assertIn(f"?discipline_category={self.direction.pk}<", body)
        self.assertIn(f"?location={self.city.pk}&amp;discipline_category={self.direction.pk}<", body)
        self.assertNotIn(f"discipline_category={self.idle.pk}", body)

    def test_an_event_that_began_and_is_still_on_counts(self):
        """The list behind the link shows it, so its city and its sport are pages too."""
        days = datetime.timedelta(days=3)
        Competition.objects.update(date_start=datetime.date.today() - days, date_end=datetime.date.today() + days)
        regions, places, kinds = landing_filters()
        self.assertEqual((len(regions), places, kinds), (1, [self.city], [self.discipline]))
        self.assertEqual(direction_pages(), ([self.direction], [(self.city, self.direction)]))
        Competition.objects.update(date_end=datetime.date.today() - datetime.timedelta(days=1))
        self.assertEqual((landing_filters(), direction_pages()), (([], [], []), ([], [])))

    def test_the_index_names_the_section(self):
        self.assertIn("sitemap-calendar-filters.xml", self.client.get("/sitemap.xml").content.decode())
