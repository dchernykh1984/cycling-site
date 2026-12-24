"""What a page that will not open says and where signing in leads (audit, 2026-12-24)."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext, override

from accounts.models import User
from calendar_app.models import Competition
from knowledge.models import KnowledgeArticle
from news.models import NewsArticle
from registrations.tests import make_user

DAY = datetime.date.today() + datetime.timedelta(days=40)


class RefusalTests(TestCase):
    def test_a_page_not_open_to_a_member_says_so_in_the_language_of_the_page(self):
        self.client.force_login(make_user("refused_member", User.Role.PARTICIPANT))
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language), override(language):
                page = self.client.get(reverse("calendar_moderate"))
                self.assertContains(page, gettext("This page is not open to you"), status_code=403)
                self.assertContains(page, "<nav", status_code=403)  # the site's menu, a way on

    def test_a_guest_is_asked_to_sign_in_and_brought_back(self):
        event = Competition.objects.create(title_ru="Ride", date_start=DAY, status=Competition.Status.APPROVED)
        news = NewsArticle.objects.create(title_ru="News", body_ru="<p>Text</p>")
        for address in (
            reverse("competition_edit", args=[event.pk]),
            reverse("tracking_settings", args=[event.pk]),
            reverse("news_article_create"),
            reverse("news_article_edit", args=[news.pk]),
        ):
            with self.subTest(address=address):
                self.assertRedirects(
                    self.client.get(address),
                    f"{reverse('account_login')}?next={address}",
                    fetch_redirect_response=False,
                )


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
