"""What a page that will not open says and where signing in leads (audit, 2026-12-24)."""

import datetime

from django.test import TestCase
from django.urls import reverse

from calendar_app.models import Competition
from knowledge.models import KnowledgeArticle
from news.models import NewsArticle

DAY = datetime.date.today() + datetime.timedelta(days=40)


class SignInLinksTests(TestCase):
    def test_signing_in_to_comment_brings_the_reader_back(self):
        event = Competition.objects.create(title_ru="Ride", date_start=DAY, status=Competition.Status.APPROVED)
        news = NewsArticle.objects.create(title_ru="News", body_ru="<p>Text</p>")
        article = KnowledgeArticle.objects.create(locale="ru", title="Article", body="<p>Text</p>", slug="article")
        bare = f'href="{reverse("account_login")}"'
        for address in (
            reverse("competition_detail", args=[event.pk]),
            news.get_absolute_url(),
            article.get_absolute_url(),
        ):
            with self.subTest(address=address):
                page = self.client.get(address)
                self.assertContains(page, f"?next={address.replace('/', '%2F')}")
                self.assertNotContains(page, bare)
