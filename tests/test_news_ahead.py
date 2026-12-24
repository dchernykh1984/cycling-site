"""A news item dated ahead is its author's and the admins' alone until then (the maintainer, 2026-12-24)."""

import datetime
import uuid

from django.test import TestCase
from django.utils import timezone, translation

from accounts.models import User
from cycling_site.articles import is_public
from news.models import NewsArticle, NewsArticleComment

TITLE = "The tracker is out"
PLATE = "Will be published: "


def _user(name, role=User.Role.PARTICIPANT):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", role=role, api_token=uuid.uuid4()
    )


class NewsAheadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author, cls.reader = _user("author"), _user("reader")  # an author's submission, dated ahead by an admin
        cls.admin = _user("admin", User.Role.ADMIN)
        cls.at = timezone.now() + datetime.timedelta(days=1)
        with translation.override("ru"):
            cls.item = NewsArticle.objects.create(
                title_ru=TITLE, title_en=TITLE, body_ru="<p>Words</p>", published_by=cls.author, published_at=cls.at
            )
        cls.page = f"/en/news/articles/{cls.item.pk}/"

    def _get(self, address, by=None):
        self.client.logout()
        if by is not None:
            self.client.force_login(by)
        return self.client.get(address)

    def _api(self, method, address, by, data=None):
        token = {"HTTP_AUTHORIZATION": f"Bearer {by.api_token}"} if by else {}
        self.client.logout()
        return getattr(self.client, method)(address, data, content_type="application/json", **token)

    def test_nobody_else_meets_it_anywhere(self):
        everywhere = ("/en/news/", "/en/news/rss.xml", "/en/search/?query=tracker", "/sitemap-news.xml")
        for by in (None, self.reader):
            self.assertEqual(self._get(self.page, by).status_code, 404)
            for address in everywhere:
                with self.subTest(address=address, by=by):
                    answer = self._get(address, by)
                    self.assertEqual(answer.status_code, 200)
                    self.assertNotContains(answer, self.page if "sitemap" in address else TITLE)
            self.assertEqual(self._api("get", f"/api/v1/news/{self.item.pk}", by).status_code, 404)
            self.assertEqual(self._api("get", "/api/v1/news/", by).json(), [])
        self.client.force_login(self.reader)
        self.assertEqual(self.client.post(f"{self.page}comment/", {"body": "First"}).status_code, 404)
        self.assertFalse(NewsArticleComment.objects.exists())
        self.assertFalse(is_public(self.item))

    def test_its_author_and_the_admins_read_when_it_will_be_published(self):
        when = f"{timezone.localtime(self.at):%d.%m.%Y %H:%M}"
        for by in (self.author, self.admin):
            for address in (self.page, "/en/news/"):
                with self.subTest(by=by.username, address=address):
                    self.assertContains(self._get(address, by), PLATE + when)
            self.assertNotContains(self._get(self.page, by), "share-btn")  # a link nobody else could open
            self.assertEqual(self._api("get", f"/api/v1/news/{self.item.pk}", by).status_code, 200)

    def test_it_is_everybody_s_once_its_time_comes(self):
        NewsArticle.objects.update(published_at=timezone.now() - datetime.timedelta(minutes=1))
        for address in (self.page, "/en/news/", "/en/news/rss.xml", "/en/search/?query=tracker"):
            with self.subTest(address=address):
                self.assertContains(self._get(address), TITLE)
                self.assertNotContains(self._get(address), PLATE)

    def test_the_api_sets_the_time_with_its_offset(self):
        sent = {"title": {"ru": "Tomorrow"}, "published_at": self.at.isoformat()}
        made = self._api("post", "/api/v1/news/", self.admin, sent)
        self.assertEqual(made.status_code, 201, made.content)
        address = f"/api/v1/news/{made.json()['id']}"
        self.assertEqual(self._api("get", address, None).status_code, 404)
        naive = self._api("patch", address, self.admin, {"published_at": "2026-12-25T09:00:00"})
        self.assertEqual(naive.status_code, 422)  # whose clock?
        now = self._api("patch", address, self.admin, {"published_at": "2026-12-01T09:00:00+05:00"})
        self.assertEqual(now.status_code, 200, now.content)
        self.assertEqual(self._api("get", address, None).status_code, 200)
        left_out = self._api("post", "/api/v1/news/", self.admin, {"title": {"ru": "At once"}}).json()
        self.assertEqual(self._api("get", f"/api/v1/news/{left_out['id']}", None).status_code, 200)
