"""The calendar as a subscription.

`/calendar/calendar.ics` is what a phone calendar polls, so the bytes have to satisfy a parser
rather than a reader: CRLF line endings, folded long lines, escaped separators, and an all-day
event whose DTEND is the day after the last one.
"""

import datetime
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from calendar_app.models import Competition, Discipline, DisciplineCategory
from locations.models import Location, add_location_child

TODAY = datetime.date.today()


def _events(body):
    """Unfold the continuation lines, then split into VEVENT blocks."""
    unfolded = body.replace("\r\n ", "")
    blocks = unfolded.split("BEGIN:VEVENT")[1:]
    return [block.split("END:VEVENT")[0].strip().splitlines() for block in blocks]


def _field(lines, name):
    """The value of one property, ignoring any parameters after a semicolon in its name."""
    for line in lines:
        prop, _, value = line.partition(":")
        if prop.split(";")[0] == name:
            return value
    return None


class ICSFeedTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty")
        cls.venue = add_location_child(cls.city, name="Republic Square", name_ru="Republic Square")
        other_country = add_location_child(None, name="Kyrgyzstan", name_ru="Kyrgyzstan")
        other_region = add_location_child(other_country, name="Chuy", name_ru="Chuy")
        other_city = add_location_child(other_region, name="Bishkek", name_ru="Bishkek")
        cls.other_venue = add_location_child(other_city, name="Ala-Too", name_ru="Ala-Too")

        category = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", order=1)
        cls.discipline = Discipline.objects.create(name_ru="Criterium", name_en="Criterium", category=category, order=1)
        cls.stage_race = Competition.objects.create(
            title_ru="Tour of Almaty; the long, hard one",
            date_start=TODAY + datetime.timedelta(days=10),
            date_end=TODAY + datetime.timedelta(days=12),
            status=Competition.Status.APPROVED,
            location=cls.venue,
        )
        cls.stage_race.disciplines.set([cls.discipline])
        cls.one_day = Competition.objects.create(
            title_ru="Bishkek criterium",
            date_start=TODAY + datetime.timedelta(days=11),
            status=Competition.Status.APPROVED,
            location=cls.other_venue,
        )
        Competition.objects.create(
            title_ru="Hidden race",
            date_start=TODAY + datetime.timedelta(days=13),
            status=Competition.Status.APPROVED,
            is_hidden=True,
            location=cls.venue,
        )
        Competition.objects.create(
            title_ru="Ancient race",
            date_start=TODAY - datetime.timedelta(days=400),
            status=Competition.Status.APPROVED,
            location=cls.venue,
        )

    def _body(self, **params):
        response = self.client.get(reverse("calendar_ics"), params)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response["Content-Type"].startswith("text/calendar"))
        return response.content.decode()

    def test_a_location_that_is_no_id_filters_nothing_as_on_the_list(self):
        def summaries(body):
            return sorted(line for line in body.split("\r\n") if line.startswith("SUMMARY"))

        self.assertEqual(summaries(self._body(location="abc")), summaries(self._body()))

    def test_it_is_a_calendar_a_client_will_accept(self):
        body = self._body()
        self.assertTrue(body.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(body.rstrip().endswith("END:VCALENDAR"))
        self.assertIn("VERSION:2.0", body)
        self.assertNotIn("\n\n", body)
        for line in body.split("\r\n"):
            self.assertLessEqual(len(line.encode()), 75, line)

    def test_more_events_ask_the_database_no_more_often(self):
        # every subscriber's calendar asks for the whole feed again and again (audit, 2026-12-24)
        def add(n):
            region = add_location_child(add_location_child(None, name=f"Country {n}"), name=f"Region {n}")
            city = add_location_child(region, name=f"City {n}")
            Competition.objects.create(
                title_ru=f"Race {n}",
                date_start=TODAY + datetime.timedelta(days=20 + n),
                status=Competition.Status.APPROVED,
                location=add_location_child(city, name=f"Other {n}", is_hidden=True),
            )

        add(1)
        with CaptureQueriesContext(connection) as few:
            self._body()
        for n in range(2, 6):
            add(n)
        with CaptureQueriesContext(connection) as many:
            body = self._body()
        self.assertIn("LOCATION:City 5", body)  # a hidden stand-in still reads as its city
        self.assertEqual(len(many), len(few))

    def test_a_multi_day_event_ends_the_day_after_its_last_one(self):
        """All-day DTEND is exclusive -- off by one and the last day drops out of the phone."""
        lines = next(e for e in _events(self._body()) if "Tour of Almaty" in _field(e, "SUMMARY"))
        self.assertEqual(_field(lines, "DTSTART"), f"{self.stage_race.date_start:%Y%m%d}")
        self.assertEqual(_field(lines, "DTEND"), f"{self.stage_race.date_end + datetime.timedelta(days=1):%Y%m%d}")

    def test_a_one_day_event_still_declares_an_end(self):
        lines = next(e for e in _events(self._body()) if "Bishkek" in _field(e, "SUMMARY"))
        self.assertEqual(_field(lines, "DTEND"), f"{self.one_day.date_start + datetime.timedelta(days=1):%Y%m%d}")

    def test_a_separator_in_a_title_is_escaped_not_dropped(self):
        lines = next(e for e in _events(self._body()) if "Tour of Almaty" in _field(e, "SUMMARY"))
        self.assertIn("\\;", _field(lines, "SUMMARY"))
        self.assertIn("\\,", _field(lines, "SUMMARY"))

    def test_every_event_links_back_to_its_page(self):
        for lines in _events(self._body()):
            self.assertIn(reverse("competition_detail", args=[1]).rsplit("/", 2)[0], _field(lines, "URL"))

    def test_it_carries_the_same_filters_as_the_list(self):
        filtered = self._body(location=self.city.pk)
        self.assertIn("Tour of Almaty", filtered)
        self.assertNotIn("Bishkek criterium", filtered)

    def test_a_venue_s_own_point_goes_with_its_events(self):
        Location.objects.filter(pk=self.venue.pk).update(lat=Decimal("43.238"), lng=Decimal("76.945"))
        events = _events(self._body())
        tour = next(e for e in events if "Tour of Almaty" in _field(e, "SUMMARY"))
        self.assertEqual(_field(tour, "GEO"), "43.238000;76.945000")
        # A venue with no point of its own sends none, rather than its city's
        bishkek = next(e for e in events if "Bishkek" in _field(e, "SUMMARY"))
        self.assertIsNone(_field(bishkek, "GEO"))

    def test_an_event_still_on_stays_however_long_ago_it_began(self):
        for title, ends in (("Winter challenge", 30), ("Autumn challenge", -31)):
            Competition.objects.create(
                title_ru=title,
                date_start=TODAY - datetime.timedelta(days=60),
                date_end=TODAY + datetime.timedelta(days=ends),
                status=Competition.Status.APPROVED,
            )
        body = self._body()
        self.assertIn("Winter challenge", body)
        self.assertNotIn("Autumn challenge", body)

    def test_nothing_hidden_or_long_finished_is_published(self):
        body = self._body()
        self.assertNotIn("Hidden race", body)
        self.assertNotIn("Ancient race", body)
