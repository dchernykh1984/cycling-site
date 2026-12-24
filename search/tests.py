import datetime

from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from wagtail.models import Site

from accounts.models import User
from calendar_app.models import Competition
from cycling_site.search_backend import YE, spellings
from knowledge.models import KnowledgeArticle
from locations.models import Location, LocationProposal, LocationsMapPage
from locations.templatetags.locations_tags import get_locations_map_url
from tests.language_urls import in_language


class SearchViewTests(TestCase):
    """Search view: query handling, pagination edge cases, and knowledge-article results."""

    def test_search_without_query(self):
        self.assertEqual(self.client.get("/ru/search/").status_code, 200)

    def test_search_with_query(self):
        self.assertEqual(self.client.get("/ru/search/", {"query": "Home"}).status_code, 200)

    def test_search_with_non_integer_page(self):
        self.assertEqual(self.client.get("/ru/search/", {"query": "Home", "page": "not-a-number"}).status_code, 200)

    def test_search_with_out_of_range_page(self):
        self.assertEqual(self.client.get("/ru/search/", {"query": "Home", "page": 9999}).status_code, 200)

    def test_an_event_s_days_are_in_words(self):
        """As its page and the calendar name them (FR-CAL-006), never as 30.05.2030."""
        from wagtail.search.backends import get_search_backend

        event = Competition.objects.create(
            title_ru="WordyRace",
            date_start=datetime.date(2030, 5, 30),
            date_end=datetime.date(2030, 6, 2),
            status=Competition.Status.APPROVED,
        )
        get_search_backend().add(event)
        page = self.client.get(in_language("/ru/search/", "en"), {"query": "WordyRace"})
        self.assertContains(page, "30 May \N{EN DASH} 2 June 2030")

    def test_visible_article_found(self):
        from wagtail.search.backends import get_search_backend

        art = KnowledgeArticle.objects.create(title="VisibleGuide", locale="ru", body="<p>guide</p>")
        get_search_backend().add(art)
        resp = self.client.get(in_language("/ru/search/", "ru"), {"query": "VisibleGuide"}, HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 200)
        titles = [a.title for a in resp.context["knowledge_results"]]
        self.assertIn("VisibleGuide", titles)

    def test_hidden_article_excluded_from_search(self):
        from wagtail.search.backends import get_search_backend

        art = KnowledgeArticle.objects.create(title="HiddenSecret", locale="ru", is_hidden=True)
        get_search_backend().add(art)
        resp = self.client.get(in_language("/ru/search/", "ru"), {"query": "HiddenSecret"}, HTTP_ACCEPT_LANGUAGE="ru")
        titles = [a.title for a in resp.context["knowledge_results"]]
        self.assertNotIn("HiddenSecret", titles)

    def test_deleted_article_excluded_from_search(self):
        from wagtail.search.backends import get_search_backend

        art = KnowledgeArticle.objects.create(title="DeletedSecret", locale="ru", is_deleted=True)
        get_search_backend().add(art)
        resp = self.client.get(in_language("/ru/search/", "ru"), {"query": "DeletedSecret"}, HTTP_ACCEPT_LANGUAGE="ru")
        titles = [a.title for a in resp.context["knowledge_results"]]
        self.assertNotIn("DeletedSecret", titles)


# a picture kept in an article's text: a data: address, base64 a megabyte long on the site
_PICTURE = '<img src="data:image/webp;base64,' + "UklGRiQAAABXRUJQVlA4" * 50 + '" width="10" height="10">'


class IndexedTextTests(TestCase):
    """The search indexes an article's and a news item's words, not their markup and pictures: indexed whole, the
    knowledge base's pictures took the database down on the night deploy's update_index (2026-12-03)."""

    def test_an_article_s_words_are_indexed_without_its_pictures_and_it_is_found_by_them(self):
        from wagtail.search.backends import get_search_backend

        art = KnowledgeArticle.objects.create(
            title="Seminar", locale="ru", body=f"<h2>Supercompensation</h2><p>Rest &amp; ride</p>{_PICTURE}"
        )
        self.assertEqual(art.search_body(), "Supercompensation Rest & ride")
        get_search_backend().add(art)
        found = get_search_backend().search("supercompensation", KnowledgeArticle.objects.all())
        self.assertEqual(list(found), [art])

    def test_the_deploy_s_update_index_keeps_an_article_s_words_and_leaves_its_megabyte_picture_out(self):
        # Render's pre-deploy runs update_index over every article: a megabyte of picture in each one's text dropped
        # the database's connection (2026-12-03). What it stores of one is its words, a few bytes
        from django.contrib.contenttypes.models import ContentType
        from django.core.management import call_command
        from wagtail.search.models import IndexEntry

        picture = '<img src="data:image/webp;base64,' + "A" * 1_000_000 + '" width="10" height="10">'
        art = KnowledgeArticle.objects.create(title="Seminar", locale="ru", body=f"<p>Supercompensation</p>{picture}")
        call_command("update_index", verbosity=0)
        entry = IndexEntry.objects.get(
            content_type=ContentType.objects.get_for_model(KnowledgeArticle), object_id=str(art.pk)
        )
        self.assertEqual(entry.body_text, "Supercompensation")

    def test_a_news_item_s_words_in_its_three_languages_are_indexed_without_its_pictures(self):
        from news.models import NewsArticle

        item = NewsArticle(
            title_ru="News", body_ru=f"<p>Odin</p>{_PICTURE}", body_kk="<p>Bir</p>", body_en="<p>One</p>"
        )
        self.assertEqual(item.search_body(), "Odin Bir One")


class WordsInSearchTests(TestCase):
    """By whole words alone "novogod" found no new year's race, nor did "elochnyi" the "Yolochnyi" one: people type "e"
    without its dots (audit, 2026-12-24)."""

    def _found(self, title: str, query: str) -> bool:
        event = Competition.objects.create(
            title_ru=title, date_start=datetime.date(2030, 5, 30), status=Competition.Status.APPROVED
        )
        found = self.client.get("/ru/search/", {"query": query}).context["competition_results"]
        event.delete()
        return event.title_ru in [other.title_ru for other in found]

    def test_a_word_is_found_by_its_beginning_and_a_short_one_or_a_number_whole(self):
        title = "Zznovogodnii zabeg 1000 zm"
        for query, expected in (
            ("zznovogod", True),
            ("ZZNOVOGOD zab", True),  # every word of the query, each by its beginning
            ("zznovogod velo", False),
            ("godnii", False),
            ("zz", False),
            ("zm", True),
            ("100", False),
            ("1000", True),
        ):
            with self.subTest(query=query):
                self.assertEqual(self._found(title, query), expected)

    def test_the_letter_e_finds_yo_and_yo_finds_e(self):
        yolochnyi, elochnyi = "\u0401\u043b\u043e\u0447\u043d\u044b\u0439", "\u0435\u043b\u043e\u0447\u043d\u044b\u0439"
        self.assertTrue(self._found(f"{yolochnyi} zabeg", elochnyi))
        self.assertTrue(self._found(f"{yolochnyi} zabeg", elochnyi[:5].upper()))
        self.assertTrue(self._found(f"{elochnyi} zabeg", yolochnyi))
        self.assertTrue(self._found(f"{yolochnyi} zabeg", yolochnyi))

    def test_a_word_no_language_has_is_not_spelt_every_way(self):
        # two hundred letters in a row kept the database busy for half a minute
        self.assertEqual(len(spellings(YE * 30)), 31)
        self.assertEqual(len(spellings(YE * 200)), 1)


class PlacesInSearchTests(TestCase):
    """A place awaiting review is its proposer's and its moderators' until it is approved (FR-LOC-003)."""

    def setUp(self):
        self.proposer = User.objects.create_user("proposer", "p@example.com", "pw", role=User.Role.PARTICIPANT)
        region = Location.add_root(name_ru="Testland", name_en="Testland").add_child(name_ru="Region", name_en="Region")
        city = region.add_child(name_ru="Testville", name_en="Testville")
        city.add_child(name_ru="Zzpublicvenue", name_en="Zzpublicvenue")
        pending = city.add_child(name_ru="Zzpendingvenue", name_en="Zzpendingvenue")
        LocationProposal.objects.create(location=pending, submitted_by=self.proposer)

    def _found(self, name: str, user=None) -> bool:
        browser = Client()
        if user is not None:
            browser.force_login(user)
        page = browser.get("/en/search/", {"query": name})
        return name in [place.name_en for place in page.context["location_results"]]

    def test_a_place_awaiting_review_is_found_by_its_proposer_and_the_moderators_alone(self):
        other = User.objects.create_user("other", "o@example.com", "pw", role=User.Role.PARTICIPANT)
        admin = User.objects.create_user("admin", "a@example.com", "pw", role=User.Role.ADMIN)
        for who, user, expected in (
            ("visitor", None, False),
            ("another member", other, False),
            ("proposer", self.proposer, True),
            ("admin", admin, True),
        ):
            with self.subTest(who=who):
                self.assertEqual(self._found("Zzpendingvenue", user), expected)

    def test_an_approved_place_is_found_by_anybody(self):
        self.assertTrue(self._found("Zzpublicvenue"))

    def test_a_place_found_opens_on_the_map_unless_it_awaits_review(self):
        """It was a bare name, where everything else found opens (audit, 2026-12-24)."""
        home = Site.objects.get(is_default_site=True).root_page
        home.add_child(instance=LocationsMapPage(title="Map", slug="map-in-search", locale=home.locale))
        browser = Client()
        browser.force_login(self.proposer)
        venue, pending = Location.objects.get(name_en="Zzpublicvenue"), Location.objects.get(name_en="Zzpendingvenue")
        page = browser.get("/ru/search/", {"query": "zzpublic"})
        link = f'<a href="{get_locations_map_url()}?location={venue.pk}">Zzpublicvenue</a>'
        self.assertContains(page, link, html=True)
        page = browser.get("/ru/search/", {"query": "zzpending"})
        self.assertContains(page, '<h3 class="h5">Zzpendingvenue</h3>', html=True)
        self.assertNotContains(page, f"?location={pending.pk}")

    def test_finding_more_places_asks_the_database_no_more_often(self):
        city = Location.objects.get(name_en="Testville")
        Client().get("/en/search/", {"query": "Zzmanyvenue"})  # the first page of a test also fills caches
        counts = []
        for _ in range(2):
            for _ in range(3):
                venue = city.add_child(name_ru="Zzmanyvenue", name_en="Zzmanyvenue")
                LocationProposal.objects.create(location=venue, submitted_by=self.proposer)
            with CaptureQueriesContext(connection) as captured:
                Client().get("/en/search/", {"query": "Zzmanyvenue"})
            counts.append(len(captured.captured_queries))
        self.assertEqual(counts[0], counts[1])
