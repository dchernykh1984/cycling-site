"""A list of articles reads none of their texts (the maintainer, 2026-12-24)."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from knowledge.models import KnowledgeArticle, KnowledgeIndexPage
from news.models import NewsArticle


class ListsReadNoTextsTests(TestCase):
    """With its pictures written into it a text is megabytes: the sitemap alone read 12 MB of the knowledge base."""

    def setUp(self):
        KnowledgeArticle.objects.create(title="Pacing a brevet", locale="ru", body="<p>Slowly</p>")
        NewsArticle.objects.create(title_ru="A new season", intro_ru="It begins", body_ru="<p>In May</p>")

    def _shown(self, address: str) -> str:
        with CaptureQueriesContext(connection) as asked:
            page = self.client.get(address)
        self.assertEqual(page.status_code, 200)
        texts = [q["sql"] for q in asked if 'article"."body' in q["sql"]]
        self.assertEqual(texts, [], address)
        return page.content.decode()

    def test_the_sitemap(self):
        self.assertIn("/pacing-a-brevet/", self._shown("/sitemap-knowledge.xml"))
        self.assertIn("/ru/news/articles/", self._shown("/sitemap-news.xml"))

    def test_the_index_pages(self):
        self.assertIn("A new season", self._shown("/ru/news/"))
        index = KnowledgeIndexPage.objects.live().get(locale__language_code="ru")
        self.assertIn("Pacing a brevet", self._shown(index.url))

    def test_the_feeds(self):
        for address in ("/ru/news/rss.xml", "/ru/news/atom.xml"):
            self.assertIn("It begins", self._shown(address))
