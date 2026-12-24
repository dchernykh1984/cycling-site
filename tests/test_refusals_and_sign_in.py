"""What a page that will not open says and where signing in leads (audit, 2026-12-24)."""

import datetime
import uuid

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext, override

from accounts.models import User
from calendar_app.models import Competition
from event_photos.models import ExternalAlbum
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


class ClosedEventTests(TestCase):
    """Under an event a member may neither open nor edit everything answers as under one that is not there: a refusal
    would say that it exists (constitution, X)."""

    PAGES = (
        "competition_edit",
        "competition_fpg_config",
        "tracking_settings",
        "protocol_sections",
        "registrations:manual_add",
        "registrations:export_csv",
        "registrations:export_excel",
        "ratings:summary",
    )
    ACTIONS = (
        "competition_delete",
        "competition_resubmit",
        "competition_regenerate_token",
        "competition_delete_token",
        "tracking_new_link",
        "tracking_ride",
    )

    def setUp(self):
        self.author = make_user("closed_author", User.Role.ORGANIZER)
        self.stranger = make_user("closed_stranger")
        self.client.force_login(self.stranger)

    def _event(self, **fields):
        event = {"title_ru": "Ride", "date_start": DAY, "status": Competition.Status.APPROVED} | fields
        return Competition.objects.create(submitted_by=self.author, **event)

    def _answers(self, pk):
        pages = {name: self.client.get(reverse(name, args=[pk])).status_code for name in self.PAGES}
        return pages | {name: self.client.post(reverse(name, args=[pk])).status_code for name in self.ACTIONS}

    def test_it_answers_as_a_missing_one(self):
        missing = self._answers(999_999)
        self.assertEqual(set(missing.values()), {404})
        for kind in ({"is_hidden": True}, {"invite_only": True}, {"status": Competition.Status.PENDING_APPROVAL}):
            with self.subTest(kind=kind):
                event = self._event(**kind)
                self.assertEqual(self._answers(event.pk), missing)
                self.assertTrue(Competition.objects.filter(pk=event.pk, is_deleted=False).exists())
                link = reverse("competition_invite", args=[event.pk, uuid.uuid4()])
                self.assertEqual(self.client.get(link).status_code, 404)

    def test_an_open_one_still_refuses_what_is_not_theirs(self):
        answers = self._answers(self._event().pk)
        self.assertEqual(answers.pop("ratings:summary"), 404)
        self.assertEqual(set(answers.values()), {403})

    def test_a_deleted_one_is_seen_by_nobody_its_author_included(self):
        gone = self._event(is_deleted=True, date_start=datetime.date.today() - datetime.timedelta(days=2))
        album = ExternalAlbum.objects.create(competition=gone, folder_url="https://example.com/album", title="Album")
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(reverse("ratings:summary", args=[gone.pk])).status_code, 404)
        token = {"HTTP_AUTHORIZATION": f"Bearer {self.author.api_token}"}
        self.assertEqual(self.client.get(f"/api/v1/ratings/events/{gone.pk}/summary", **token).status_code, 404)
        self.assertNotEqual(self.client.delete(f"/api/v1/event-photos/albums/{album.pk}", **token).status_code, 204)
        self.assertTrue(ExternalAlbum.objects.filter(pk=album.pk).exists())

    def test_an_author_reads_what_participants_think_of_their_event_though_it_is_closed_to_them(self):
        # a participant's own event, hidden by an admin: the page let them in, the API said there was none (review)
        for person in (self.author, self.stranger):
            person.role, person.api_token = User.Role.PARTICIPANT, uuid.uuid4()
            person.save(update_fields=["role", "api_token"])
        for kind in ({"is_hidden": True}, {"invite_only": True}):
            address = f"/api/v1/ratings/events/{self._event(**kind).pk}/summary"
            for person, answer in ((self.author, 200), (self.stranger, 404)):
                with self.subTest(kind=kind, person=person.username):
                    token = {"HTTP_AUTHORIZATION": f"Bearer {person.api_token}"}
                    self.assertEqual(self.client.get(address, **token).status_code, answer)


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
