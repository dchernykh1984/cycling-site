"""schema.org markup on a competition page.

Without it a search engine sees prose and cannot tell the start date from a phone number, so the
event never qualifies for the rich result that shows a date and a place under the link.
"""

import datetime
import html
import json
import re

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override

from accounts.models import User
from calendar_app.models import Competition, Discipline, DisciplineCategory
from locations.models import Location, add_location_child
from trainer.models import GroupRide


def _competition(title="Race", **kwargs):
    defaults = {
        "title_ru": title,
        "date_start": datetime.date.today() + datetime.timedelta(days=10),
        "status": Competition.Status.APPROVED,
    }
    defaults.update(kwargs)
    comp = Competition.objects.create(**defaults)
    if comp.registration_enabled:
        comp.registration_categories.create(name="All")
    return comp


def _payload(client, comp):
    html = client.get(comp.get_absolute_url()).content.decode()
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert block is not None, "no JSON-LD on the page"
    # Parsed as it stands: a browser does not decode character references inside a script element,
    # so a block that only parses after unescaping is a block no search engine can read.
    return json.loads(block.group(1))


class SportsEventMarkupTests(TestCase):
    def test_the_page_declares_a_sports_event(self):
        comp = _competition("Marked up race")
        data = _payload(self.client, comp)
        self.assertEqual(data["@type"], "SportsEvent")
        self.assertEqual(data["name"], "Marked up race")

    def test_an_event_in_the_virtual_ride_is_online_at_its_ride(self):
        host = User.objects.create_user(username="host", email="host@example.com", password="pw")
        start = timezone.now() + datetime.timedelta(days=10)
        ride = GroupRide.objects.create(route="medeu", host=host, start_at=start)
        country = Location.add_root(name="Kazakhstan")
        comp = _competition("Ridden at home", location=country, virtual_ride=ride.pk)
        online = "https://schema.org/OnlineEventAttendanceMode"
        for cancelled, at in ((False, f"{reverse('virtual_ride')}?group={ride.pk}"), (True, comp.get_absolute_url())):
            GroupRide.objects.update(cancelled=cancelled)
            data = _payload(self.client, Competition.objects.get())
            self.assertEqual(data["eventAttendanceMode"], online)
            self.assertEqual(data["location"], {"@type": "VirtualLocation", "url": f"http://testserver{at}"})

    def test_the_dates_are_machine_readable(self):
        comp = _competition("Two day race", date_start=datetime.date(2026, 5, 1), date_end=datetime.date(2026, 5, 3))
        data = _payload(self.client, comp)
        self.assertEqual(data["startDate"], "2026-05-01")
        self.assertEqual(data["endDate"], "2026-05-03")

    def test_a_one_day_race_ends_the_day_it_starts(self):
        comp = _competition("One day race", date_start=datetime.date(2026, 5, 1))
        self.assertEqual(_payload(self.client, comp)["endDate"], "2026-05-01")

    def test_an_event_with_its_own_preview_picture_carries_it_as_its_image(self):
        import io
        import tempfile

        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (600, 400), "red").save(buffer, format="PNG")
        with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
            comp = _competition("Pictured race")
            self.assertNotIn("image", _payload(self.client, comp))  # the site's mark is not the event's
            comp.preview_image = SimpleUploadedFile("poster.png", buffer.getvalue(), content_type="image/png")
            comp.save(update_fields=["preview_image"])
            image = _payload(self.client, comp)["image"]
            self.assertEqual(len(image), 1)
            self.assertRegex(image[0], r"^https?://[^/]+/media/competitions/preview/")
            comp.preview_image.storage.delete(comp.preview_image.name)
            self.assertNotIn("image", _payload(self.client, comp))  # a file gone is no picture

    def test_the_url_is_absolute(self):
        comp = _competition("Addressed race")
        self.assertTrue(_payload(self.client, comp)["url"].startswith("http"))

    def test_the_venue_travels_with_its_coordinates(self):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty")
        venue = add_location_child(city, name="Medeu", name_ru="Medeu", lat="43.157800", lng="77.057000")
        comp = _competition("Placed race", location=venue)
        place = _payload(self.client, comp)["location"]
        self.assertEqual(place["name"], "Medeu")
        self.assertAlmostEqual(place["geo"]["latitude"], 43.1578, places=4)
        self.assertEqual(place["address"]["addressCountry"], "Kazakhstan")

    def test_the_sport_comes_from_the_disciplines(self):
        category = DisciplineCategory.objects.create(name_ru="Road", order=1)
        discipline = Discipline.objects.create(name_ru="Criterium", category=category, order=1)
        comp = _competition("Sporting race")
        comp.disciplines.set([discipline])
        self.assertEqual(_payload(self.client, comp)["sport"], "Criterium")

    def test_a_registration_link_becomes_an_offer(self):
        comp = _competition("Open race", url_registration="https://example.com/signup")
        self.assertEqual(_payload(self.client, comp)["offers"]["url"], "https://example.com/signup")

    def test_registration_open_on_this_site_becomes_an_offer(self):
        comp = _competition("Signs up here", registration_enabled=True)
        url = _payload(self.client, comp)["offers"]["url"]
        self.assertTrue(url.startswith("http"), url)
        self.assertTrue(url.endswith(reverse("registrations:register", args=[comp.pk])), url)

    def test_closed_registration_on_this_site_is_no_offer(self):
        comp = _competition(
            "Closed here",
            registration_enabled=True,
            registration_deadline=timezone.now() - datetime.timedelta(days=1),
            url_registration="https://example.com/signup",  # its page offers no link either (2026-12-24)
        )
        self.assertNotIn("offers", _payload(self.client, comp))

    def test_registration_on_this_site_wins_over_an_external_link(self):
        comp = _competition("Both", registration_enabled=True, url_registration="https://example.com/signup")
        url = _payload(self.client, comp)["offers"]["url"]
        self.assertTrue(url.endswith(reverse("registrations:register", args=[comp.pk])), url)

    def test_a_title_carrying_markup_cannot_break_out_of_the_block(self):
        comp = _competition("Race </script><b>x")
        html = self.client.get(comp.get_absolute_url()).content.decode()
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertNotIn("<b>", block.group(1))
        self.assertEqual(json.loads(block.group(1))["name"], "Race </script><b>x")


def _article_payload(client, url):
    html = client.get(url).content.decode()
    block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert block is not None, "no JSON-LD on the page"
    return json.loads(block.group(1))


class KnowledgeArticleMarkupTests(TestCase):
    def test_the_page_declares_an_article(self):
        from knowledge.models import KnowledgeArticle

        article = KnowledgeArticle.objects.create(
            title="Chain wear", slug="chain-wear", body="<p>When to replace a chain.</p>"
        )
        data = _article_payload(self.client, article.get_absolute_url())
        self.assertEqual(data["@type"], "Article")
        self.assertEqual(data["headline"], "Chain wear")
        self.assertIn("replace a chain", data["description"])
        self.assertTrue(data["url"].startswith("http"))

    def test_the_language_is_stated(self):
        from knowledge.models import KnowledgeArticle

        article = KnowledgeArticle.objects.create(
            title="Kazakh guide", slug="kazakh-guide", locale="kk", body="<p>Text.</p>"
        )
        self.assertEqual(_article_payload(self.client, article.get_absolute_url())["inLanguage"], "kk")


class NewsArticleMarkupTests(TestCase):
    def test_the_page_declares_a_news_article_with_its_date(self):
        from news.models import NewsArticle

        article = NewsArticle.objects.create(
            title_ru="Season opens", slug="season-opens", intro="The season opens in April."
        )
        data = _article_payload(self.client, article.get_absolute_url())
        self.assertEqual(data["@type"], "NewsArticle")
        self.assertIn("datePublished", data)


class EventRegionTests(TestCase):
    """The region in an event's address.

    A start in a village carries a name nobody outside the district recognises, and the address
    named only that village and the country. The region is the word that ties such an event to the
    city its riders come from -- and the one a search engine matches on.
    """

    @classmethod
    def setUpTestData(cls):
        from locations.models import add_location_child

        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan", name_en="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region", name_en="Almaty region")
        village = add_location_child(region, name="Kyrbaltabay", name_ru="Kyrbaltabay", name_en="Kyrbaltabay")
        cls.venue = add_location_child(village, name="UBT TT", name_ru="UBT TT", name_en="UBT TT")
        cls.comp = Competition.objects.create(
            title_ru="Time trial",
            title_en="Time trial",
            date_start=datetime.date.today() + datetime.timedelta(days=20),
            status=Competition.Status.APPROVED,
            location=cls.venue,
        )

    def _address(self, competition):
        from calendar_app.seo import sports_event

        raw = html.unescape(sports_event(competition, "https://example.org"))
        return json.loads(raw)["location"]["address"]

    def test_the_region_travels_with_the_address(self):
        address = self._address(self.comp)
        self.assertEqual(address["addressRegion"], "Almaty region")
        self.assertEqual(address["addressLocality"], "Kyrbaltabay")
        self.assertEqual(address["addressCountry"], "Kazakhstan")

    def test_every_level_of_the_chain_lands_in_its_own_field(self):
        """The tree is four levels deep by construction: country, region, city, venue."""
        address = self._address(self.comp)
        self.assertEqual(
            address,
            {
                "@type": "PostalAddress",
                "addressCountry": "Kazakhstan",
                "addressRegion": "Almaty region",
                "addressLocality": "Kyrbaltabay",
            },
        )


class AddressByDepthTests(TestCase):
    """The address is read off the tree by level, not by counting from the end of a list.

    A node whose name is blank drops out of that list, and counting positions then hands the
    region's name to the country -- an address that is wrong rather than merely short.
    """

    def _address(self, competition):
        from calendar_app.seo import sports_event

        return json.loads(html.unescape(sports_event(competition, "https://example.org")))["location"]["address"]

    def test_a_blank_region_leaves_the_country_alone(self):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan", name_en="Kazakhstan")
        region = add_location_child(country, name="", name_ru="", name_en="")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", name_en="Almaty")
        venue = add_location_child(city, name="Square", name_ru="Square", name_en="Square")
        comp = Competition.objects.create(
            title_ru="Race",
            date_start=datetime.date.today() + datetime.timedelta(days=7),
            status=Competition.Status.APPROVED,
            location=venue,
        )
        address = self._address(comp)
        self.assertEqual(address["addressCountry"], "Kazakhstan")
        self.assertEqual(address["addressLocality"], "Almaty")
        self.assertNotIn("addressRegion", address)


class StandInPlaceTests(TestCase):
    """A hidden stand-in -- "other location", "other city", "other region" -- names no place.

    An event whose start nobody told sits at its city's catch-all, or further up at a region's or a
    country's "other" places. Read as names, they gave search engines a town called "Other city".
    """

    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan", name_en="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region", name_en="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", name_en="Almaty", lat="43.2", lng="76.9")
        cls.city_catch_all = Location.get_or_create_other_location(city)
        other_region = add_location_child(country, name="Other region", name_ru="Other region", is_hidden=True)
        other_city = add_location_child(other_region, name="Other city", name_ru="Other city", is_hidden=True)
        cls.country_catch_all = Location.get_or_create_other_location(other_city)
        # A catch-all may carry its city's point for the page's pin; it is still no start.
        cls.country_catch_all.lat, cls.country_catch_all.lng = "43.2", "76.9"
        cls.country_catch_all.save()

    def test_an_event_nobody_placed_below_its_country_is_placed_in_the_country(self):
        comp = _competition("Steppe ultra", location=self.country_catch_all)
        self.assertEqual(
            _payload(self.client, comp)["location"],
            {
                "@type": "Place",
                "name": "Kazakhstan",
                "address": {"@type": "PostalAddress", "addressCountry": "Kazakhstan"},
            },
        )
        self.assertNotIn("Other", comp.search_summary())

    def test_its_days_are_named_as_its_page_names_them(self):
        # a Kazakh page's sentence had the month as it stands alone, with a capital, and the year last (audit)
        comp = _competition("Two days", location=self.city_catch_all)
        comp.date_start, comp.date_end = datetime.date(2027, 9, 4), datetime.date(2027, 9, 5)
        days = {
            "kk": "2027 4\u20135 \u049b\u044b\u0440\u043a\u04af\u0439\u0435\u043a",
            "ru": "4\u20135 \u0441\u0435\u043d\u0442\u044f\u0431\u0440\u044f 2027",
            "en": "4\u20135 September 2027",
        }
        for language, words in days.items():
            with self.subTest(language=language), override(language):
                self.assertIn(f": {words}, ", comp.search_summary())

    def test_an_event_in_a_city_with_no_start_is_placed_in_the_city(self):
        comp = _competition("City ride", location=self.city_catch_all)
        place = _payload(self.client, comp)["location"]
        self.assertEqual(place["name"], "Almaty")
        self.assertEqual(place["address"]["addressLocality"], "Almaty")
        self.assertNotIn("geo", place)
        self.assertIn("Almaty, Kazakhstan.", comp.search_summary())
