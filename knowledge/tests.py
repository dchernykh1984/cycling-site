import importlib
import json
import re
import time

from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from wagtail.models import Locale, Page, Site

from accounts.models import User
from knowledge.models import DraftSubmission, KnowledgeArticle, KnowledgeArticleComment, KnowledgeIndexPage
from tests.language_urls import in_language

_MIG_0008 = "knowledge.migrations.0008_populate_knowledgearticle"


def _get_site_root():
    site = Site.objects.filter(is_default_site=True).first()
    return site.root_page if site else Page.objects.filter(depth=1).first()


def _ru_index():
    ru = Locale.objects.get(language_code="ru")
    return KnowledgeIndexPage.objects.live().filter(locale=ru).first()


def _make_user(email, role, **kwargs):
    return User.objects.create_user(username=email, email=email, password="password123", role=role, **kwargs)


# ---------------------------------------------------------------------------
# Model
# ---------------------------------------------------------------------------


class KnowledgeArticleModelTests(TestCase):
    def test_save_sanitizes_body(self):
        art = KnowledgeArticle.objects.create(
            title="Sanitize me",
            locale="ru",
            body='<p>Hi <strong>x</strong></p><a href="https://x.com">l</a><script>alert(1)</script>',
        )
        art.refresh_from_db()
        self.assertIn("<strong>x</strong>", art.body)
        self.assertIn('href="https://x.com"', art.body)
        self.assertNotIn("<script", art.body)

    def test_save_keeps_inline_image(self):
        art = KnowledgeArticle.objects.create(
            title="Img", locale="ru", body='<p><img src="https://x.com/i.png" alt="a"></p>'
        )
        art.refresh_from_db()
        self.assertIn("<img", art.body)

    def test_partial_save_keeps_body(self):
        # The shared sanitize helper skips a body not listed in update_fields, so a partial save
        # (e.g. toggling is_hidden) leaves the stored body untouched.
        art = KnowledgeArticle.objects.create(title="Partial", locale="ru", body="<p>keep</p>")
        art.is_hidden = True
        art.save(update_fields=["is_hidden"])
        art.refresh_from_db()
        self.assertEqual(art.body, "<p>keep</p>")
        self.assertTrue(art.is_hidden)

    def test_autoslug_from_title_is_ascii_and_unique(self):
        a1 = KnowledgeArticle.objects.create(title="Hello World", locale="en")
        a2 = KnowledgeArticle.objects.create(title="Hello World", locale="en")
        self.assertEqual(a1.slug, "hello-world")
        self.assertEqual(a2.slug, "hello-world-1")

    def test_cyrillic_title_falls_back_to_ascii_slug(self):
        # Cyrillic small 'a' x5 -> slugify(allow_unicode=False) == "" -> "article" base.
        art = KnowledgeArticle.objects.create(title=chr(0x0430) * 5, locale="ru")
        self.assertTrue(art.slug)
        self.assertRegex(art.slug, r"^[a-z0-9-]+$")

    def test_colliding_max_length_titles_stay_within_slug_max_length(self):
        # Two identical max-length ASCII titles must not produce a 256+ char slug for the second
        # article (the "-1" suffix would otherwise overflow max_length and raise DataError on PG).
        max_len = KnowledgeArticle._meta.get_field("slug").max_length
        title = "a" * max_len
        a1 = KnowledgeArticle.objects.create(title=title, locale="en")
        a2 = KnowledgeArticle.objects.create(title=title, locale="en")
        self.assertEqual(len(a1.slug), max_len)
        self.assertLessEqual(len(a2.slug), max_len)
        self.assertNotEqual(a1.slug, a2.slug)

    def test_get_absolute_url_uses_index_and_slug(self):
        art = KnowledgeArticle.objects.create(title="Url Article", locale="en")
        self.assertTrue(art.get_absolute_url().endswith(f"{art.slug}/"))

    def test_get_absolute_url_does_not_query_per_article(self):
        # The per-locale index URL is cached, so listing/search/sitemap don't run queries for
        # every article (regression against the N+1 in the index/search/sitemap).
        from knowledge.models import _index_url_cache

        articles = [KnowledgeArticle.objects.create(title=f"Q{i}", locale="ru", body="<p>x</p>") for i in range(4)]
        _index_url_cache.clear()
        articles[0].get_absolute_url()  # warms the cache (does the lookups once)
        with self.assertNumQueries(0):
            for art in articles[1:]:
                art.get_absolute_url()

    def test_fresh_index_url_entry_is_served_from_cache(self):
        # A non-expired entry is returned without re-resolving (the N+1 guard relies on this).
        from knowledge import models as kmodels

        self.addCleanup(kmodels._index_url_cache.clear)
        art = KnowledgeArticle.objects.create(title="Cached", locale="ru", body="<p>x</p>")
        kmodels._index_url_cache["ru"] = ("/CACHED/", time.monotonic() + 1000)
        self.assertTrue(art.get_absolute_url().startswith("/CACHED/"))

    def test_expired_index_url_entry_is_refetched(self):
        # Bounded cross-worker staleness: once the TTL passes, a worker that never saw the edit
        # signal re-resolves the index URL instead of serving the stale one until it restarts.
        from knowledge import models as kmodels

        self.addCleanup(kmodels._index_url_cache.clear)
        art = KnowledgeArticle.objects.create(title="Stale", locale="ru", body="<p>x</p>")
        kmodels._index_url_cache["ru"] = ("/STALE/", time.monotonic() - 1)  # already expired
        self.assertFalse(art.get_absolute_url().startswith("/STALE/"))


class KnowledgeReservedSlugTests(TestCase):
    def test_titles_matching_service_urls_get_non_colliding_slug(self):
        from django.urls import resolve

        for title, reserved in (("Add", "add"), ("Submit", "submit")):
            art = KnowledgeArticle.objects.create(title=title, locale="ru", body="<p>x</p>")
            self.assertNotIn(art.slug, {"add", "submit", "submissions", "articles"})
            # The service URL still resolves to its own view (not shadowed by the article)...
            self.assertEqual(resolve(f"/ru/knowledge/{reserved}/").url_name, f"knowledge_{reserved}")
            # ...and the article's own detail page is reachable.
            self.assertEqual(self.client.get(art.get_absolute_url()).status_code, 200)


class KnowledgeMigrationHelperTests(TestCase):
    """The 0008 data migration's pure helpers (body extraction + tag re-link)."""

    def test_body_from_blocks_concatenates_only_text_blocks(self):
        mig = importlib.import_module(_MIG_0008)
        raw = json.dumps(
            [
                {"type": "text", "value": "<p>a</p>"},
                {"type": "image", "value": 1},
                {"type": "text", "value": "<p>b</p>"},
            ]
        )
        self.assertEqual(mig._body_from_blocks(raw), "<p>a</p><p>b</p>")

    def test_body_from_blocks_expands_wagtail_internal_links(self):
        # Wagtail DB richtext stores internal links as <a linktype="page" id="N"> (no href);
        # the converter must turn them into real frontend HTML, not copy the DB markup.
        mig = importlib.import_module(_MIG_0008)
        index = KnowledgeIndexPage.objects.live().first()
        raw = json.dumps([{"type": "text", "value": f'<p><a linktype="page" id="{index.pk}">link</a></p>'}])
        out = mig._body_from_blocks(raw)
        self.assertNotIn("linktype", out)
        self.assertIn("href=", out)

    def test_attach_tags_recreates_taggit_links(self):
        from django.contrib.contenttypes.models import ContentType
        from taggit.models import Tag, TaggedItem

        mig = importlib.import_module(_MIG_0008)
        art = KnowledgeArticle.objects.create(title="Tagged Migrate", locale="ru")
        t1 = Tag.objects.create(name="alpha", slug="alpha")
        t2 = Tag.objects.create(name="beta", slug="beta")
        ct = ContentType.objects.get_for_model(KnowledgeArticle)
        mig._attach_tags(TaggedItem, ct, art.pk, [t1.pk, t2.pk])
        self.assertEqual(set(art.tags.names()), {"alpha", "beta"})

    def test_data_migrations_are_irreversible(self):
        # Reversing would silently lose data, so the destructive data migrations must refuse
        # to roll back rather than recreate empty tables.
        for name in (_MIG_0008, "knowledge.migrations.0009_delete_knowledge_pages_data"):
            mig = importlib.import_module(name)
            self.assertFalse(mig.Migration.operations[0].reversible, name)


# ---------------------------------------------------------------------------
# Public views (index listing + slug detail routed via KnowledgeIndexPage)
# ---------------------------------------------------------------------------


class KnowledgeArticleViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("kv_admin@example.com", User.Role.ADMIN)
        self.article = KnowledgeArticle.objects.create(
            title="Cycling Routes in Almaty",
            locale="ru",
            body="<p>Great <strong>routes</strong> here</p>",
            category="Routes",
        )

    def test_index_lists_article(self):
        resp = self.client.get(_ru_index().url)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Cycling Routes in Almaty")
        self.assertContains(resp, self.article.get_absolute_url())

    def test_detail_renders_body_as_html(self):
        resp = self.client.get(self.article.get_absolute_url())
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "<strong>routes</strong>", html=False)
        self.assertNotContains(resp, "&lt;strong&gt;")

    def test_unknown_slug_returns_404(self):
        resp = self.client.get(_ru_index().url + "no-such-article-xyz/")
        self.assertEqual(resp.status_code, 404)

    def test_hidden_article_404_for_anon_but_200_for_admin(self):
        self.article.is_hidden = True
        self.article.save(update_fields=["is_hidden"])
        self.assertEqual(self.client.get(self.article.get_absolute_url()).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.article.get_absolute_url()).status_code, 200)

    def test_deleted_article_404(self):
        self.article.is_deleted = True
        self.article.save(update_fields=["is_deleted"])
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.article.get_absolute_url()).status_code, 404)

    def test_edit_link_is_on_site_not_wagtail(self):
        self.client.force_login(self.admin)
        resp = self.client.get(self.article.get_absolute_url())
        self.assertContains(resp, reverse("knowledge_article_edit", args=[self.article.pk]))
        self.assertNotContains(resp, "/admin/pages/")


class KnowledgeAddressedInItsLanguageTests(TestCase):
    """Every language's knowledge base under its own prefix; until 2026-10-30 all three came out as /ru/."""

    def setUp(self):
        from knowledge.models import _index_url_cache

        # Built once per process, so a URL from another test would hide the fault.
        _index_url_cache.clear()
        self.addCleanup(_index_url_cache.clear)

    def test_each_language_index_is_addressed_under_its_own_prefix(self):
        for code in ("ru", "kk", "en"):
            page = KnowledgeIndexPage.objects.live().get(locale__language_code=code)
            self.assertEqual(page.url, f"/{code}/knowledge/")

    def test_the_menu_sends_an_english_reader_to_the_english_knowledge_base_and_map(self):
        body = self.client.get("/en/news/").content.decode()
        for section in ("knowledge", "map"):
            self.assertIn(f'href="/en/{section}/"', body)
            self.assertNotIn(f'href="/ru/{section}/"', body)

    def test_a_kazakh_article_opens_in_kazakh_from_the_kazakh_index(self):
        article = KnowledgeArticle.objects.create(title="Qazaq maqala", locale="kk", body="<p>Matin</p>")
        self.assertEqual(article.get_absolute_url(), f"/kk/knowledge/{article.slug}/")
        self.assertContains(self.client.get("/kk/knowledge/"), f'href="/kk/knowledge/{article.slug}/"')

    def test_the_kazakh_knowledge_base_is_named_in_kazakh(self):
        """The page tree keeps an English title for the kk index; the catalogue has the Kazakh name."""
        article = KnowledgeArticle.objects.create(title="Qazaq maqala", locale="kk", body="<p>Matin</p>")
        with translation.override("kk"):
            name = _("Knowledge Base")
        self.assertNotEqual(name, "Knowledge Base")
        index = self.client.get("/kk/knowledge/")
        self.assertContains(index, f'<h1 class="mb-0">{name}</h1>', html=False)
        self.assertContains(index, f"<title>{name}", html=False)
        self.assertContains(
            self.client.get(f"/kk/knowledge/{article.slug}/"), f'<a href="/kk/knowledge/">{name}</a>', html=False
        )


class KnowledgeForeignLocaleBannerTests(TestCase):
    def setUp(self):
        self.article = KnowledgeArticle.objects.create(
            title="Foreign Locale Banner Article", locale="ru", body="<p>Original body content</p>"
        )

    def test_same_locale_serves_without_banner(self):
        resp = self.client.get(in_language(self.article.get_absolute_url(), "ru"), HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Original body content")
        with translation.override("ru"):
            self.assertNotContains(resp, _("Search for a similar article in your language"))

    def test_foreign_locale_serves_original_with_banner(self):
        resp = self.client.get(in_language(self.article.get_absolute_url(), "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Original body content")
        self.assertContains(resp, "shown in its original language")
        self.assertContains(resp, reverse("search"))

    def test_every_language_names_the_articles_own_address_and_no_translation(self):
        article = KnowledgeArticle.objects.create(title="Kazakh article", locale="kk", body="<p>Kazakh body</p>")
        own = "http://testserver" + in_language(article.get_absolute_url(), "kk")
        for language in ("ru", "kk", "en"):
            with self.subTest(language):
                html = self.client.get(in_language(article.get_absolute_url(), language)).content.decode()
                self.assertEqual(re.findall(r'<link rel="canonical" href="([^"]*)"', html), [own])
                self.assertEqual(
                    re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]*)"', html), [("kk", own)]
                )


# ---------------------------------------------------------------------------
# DraftSubmission model + participant submit
# ---------------------------------------------------------------------------


class DraftSubmissionModelTests(TestCase):
    def setUp(self):
        self.user = _make_user("dsm_participant@example.com", User.Role.PARTICIPANT)

    def test_create_submission_defaults_to_pending(self):
        sub = DraftSubmission.objects.create(
            author=self.user,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="My Article",
            body="Article body text",
        )
        self.assertEqual(sub.status, DraftSubmission.Status.PENDING)

    def test_str_representation(self):
        sub = DraftSubmission(
            author=self.user,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            title="My Article",
        )
        self.assertIn("My Article", str(sub))


class SubmissionFormViewTests(TestCase):
    def setUp(self):
        self.participant = _make_user("sf_participant@example.com", User.Role.PARTICIPANT)
        self.guest = _make_user("sf_guest@example.com", User.Role.GUEST)

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse("knowledge_submit"))
        self.assertRedirects(resp, f"/ru/accounts/login/?next={reverse('knowledge_submit')}")

    def test_guest_redirected_to_profile(self):
        self.client.force_login(self.guest)
        self.assertRedirects(self.client.get(reverse("knowledge_submit")), reverse("account_profile"))

    def test_participant_can_view_form_with_quill_editor(self):
        self.client.force_login(self.participant)
        resp = self.client.get(reverse("knowledge_submit"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="quill-body"')
        self.assertContains(resp, "vendor/quill/quill.min.js")

    def test_participant_can_submit(self):
        self.client.force_login(self.participant)
        resp = self.client.post(
            reverse("knowledge_submit"),
            {"locale": "ru", "title": "New Article", "body": "<p>Article content</p>", "category": "Routes"},
        )
        self.assertRedirects(resp, reverse("account_profile"))
        sub = DraftSubmission.objects.get(title="New Article")
        self.assertEqual(sub.author, self.participant)
        self.assertEqual(sub.status, DraftSubmission.Status.PENDING)

    def test_guest_post_does_not_create_submission(self):
        self.client.force_login(self.guest)
        resp = self.client.post(
            reverse("knowledge_submit"),
            {"locale": "ru", "title": "Sneaky", "body": "<p>x</p>", "category": ""},
        )
        self.assertRedirects(resp, reverse("account_profile"))
        self.assertEqual(DraftSubmission.objects.count(), 0)

    def test_submit_rejects_oversized_body(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        self.client.force_login(self.participant)
        resp = self.client.post(
            reverse("knowledge_submit"),
            {"locale": "ru", "title": "Big Sub", "body": "a" * (MAX_RICH_TEXT_LENGTH + 1), "category": ""},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(DraftSubmission.objects.filter(title="Big Sub").exists())


# ---------------------------------------------------------------------------
# DraftSubmission.approve / reject
# ---------------------------------------------------------------------------


class DraftSubmissionApproveRejectTests(TestCase):
    def setUp(self):
        self.staff = _make_user("ar_staff@example.com", User.Role.ADMIN, is_staff=True)
        self.participant = _make_user("ar_participant@example.com", User.Role.PARTICIPANT)
        self.submission = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="Approved Article",
            body="<p>Article body content</p>",
            category="Routes",
        )

    def test_approve_creates_knowledge_article(self):
        self.submission.approve(reviewer=self.staff)
        art = KnowledgeArticle.objects.get(title="Approved Article")
        self.assertEqual(art.locale, "ru")
        self.assertEqual(art.category, "Routes")
        self.assertEqual(art.published_by, self.participant)

    def test_approve_sets_status_and_reviewed_by(self):
        self.submission.approve(reviewer=self.staff)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.APPROVED)
        self.assertEqual(self.submission.reviewed_by, self.staff)

    def test_reject_sets_status_note_and_reviewed_by(self):
        self.submission.reject(reviewer=self.staff, note="Not relevant content")
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.REJECTED)
        self.assertEqual(self.submission.reviewer_note, "Not relevant content")
        self.assertEqual(self.submission.reviewed_by, self.staff)

    def test_approve_strips_dangerous_html(self):
        sub = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="XSS Test Article",
            body='<p onclick="evil()">hi</p><script>alert(\'xss\')</script><a href="javascript:evil()">l</a>',
        )
        sub.approve(reviewer=self.staff)
        art = KnowledgeArticle.objects.get(title="XSS Test Article")
        self.assertNotIn("<script", art.body)
        self.assertNotIn("onclick", art.body)
        self.assertNotIn("javascript:", art.body)
        self.assertIn("hi", art.body)
        self.assertEqual(self.client.get(art.get_absolute_url()).status_code, 200)

    def test_approve_keeps_rich_html_body(self):
        body = "<h2>Section</h2><p>Intro with <strong>bold</strong>.</p><ul><li>first</li></ul>"
        sub = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="Rich Body Article",
            body=body,
        )
        sub.approve(reviewer=self.staff)
        art = KnowledgeArticle.objects.get(title="Rich Body Article")
        self.assertIn("<h2>Section</h2>", art.body)
        self.assertIn("<li>first</li>", art.body)
        self.assertNotIn("&lt;h2&gt;", art.body)

    def test_double_approve_raises_error(self):
        self.submission.approve(reviewer=self.staff)
        with self.assertRaises(ValueError):
            self.submission.approve(reviewer=self.staff)
        self.assertEqual(KnowledgeArticle.objects.filter(title=self.submission.title).count(), 1)

    def test_approve_reads_db_status_not_memory_status(self):
        DraftSubmission.objects.filter(pk=self.submission.pk).update(status=DraftSubmission.Status.APPROVED)
        stale = DraftSubmission.objects.get(pk=self.submission.pk)
        stale.status = DraftSubmission.Status.PENDING
        with self.assertRaises(ValueError):
            stale.approve(reviewer=self.staff)
        self.assertEqual(KnowledgeArticle.objects.filter(title=self.submission.title).count(), 0)

    def test_reject_after_approve_raises_error(self):
        self.submission.approve(reviewer=self.staff)
        with self.assertRaises(ValueError):
            self.submission.reject(reviewer=self.staff, note="oops")
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.APPROVED)

    def test_news_submission_creates_news_article(self):
        from news.models import NewsArticle, NewsPage

        sub = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.NEWS,
            locale="ru",
            title="Breaking News",
            body="<p>News body</p>",
        )
        sub.approve(reviewer=self.staff)
        # Approval now creates a NewsArticle (shown on /news/ + the API), not a legacy NewsPage.
        article = NewsArticle.objects.get(title_ru="Breaking News")
        self.assertIn("News body", article.body_ru)
        self.assertFalse(article.is_deleted)
        self.assertEqual(NewsPage.objects.filter(title="Breaking News").count(), 0)
        self.assertEqual(KnowledgeArticle.objects.filter(title="Breaking News").count(), 0)


# ---------------------------------------------------------------------------
# Manager add / edit (on-site Quill)
# ---------------------------------------------------------------------------


class AddArticleViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("aa_admin@example.com", User.Role.ADMIN)
        self.participant = _make_user("aa_participant@example.com", User.Role.PARTICIPANT)

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse("knowledge_add"))
        self.assertRedirects(resp, f"/ru/accounts/login/?next={reverse('knowledge_add')}")

    def test_participant_gets_403(self):
        self.client.force_login(self.participant)
        self.assertEqual(self.client.get(reverse("knowledge_add")).status_code, 403)

    def test_admin_can_view_form_with_quill(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("knowledge_add"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="quill-body"')

    def test_admin_post_creates_article_directly(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("knowledge_add"),
            {"locale": "ru", "title": "Published Article", "body": "<p>Body</p>", "category": "Routes"},
        )
        self.assertEqual(resp.status_code, 302)
        art = KnowledgeArticle.objects.get(title="Published Article")
        self.assertEqual(art.published_by, self.admin)
        # No moderation draft is created for the manager add path.
        self.assertEqual(DraftSubmission.objects.count(), 0)

    def test_admin_post_sanitizes_body(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("knowledge_add"),
            {"locale": "ru", "title": "Add XSS", "body": "<p>ok</p><script>alert(1)</script>", "category": ""},
        )
        art = KnowledgeArticle.objects.get(title="Add XSS")
        self.assertNotIn("<script", art.body)

    def test_admin_post_saves_tags(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("knowledge_add"),
            {"locale": "ru", "title": "Tagged Add", "body": "<p>x</p>", "category": "", "tags": "alpha, beta"},
        )
        art = KnowledgeArticle.objects.get(title="Tagged Add")
        self.assertEqual(set(art.tags.names()), {"alpha", "beta"})

    def test_add_rejects_oversized_body(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("knowledge_add"),
            {"locale": "ru", "title": "Too Big", "body": "a" * (MAX_RICH_TEXT_LENGTH + 1), "category": "", "tags": ""},
        )
        self.assertEqual(resp.status_code, 200)  # re-rendered with error, not redirected
        self.assertFalse(KnowledgeArticle.objects.filter(title="Too Big").exists())

    def test_add_shows_category_error_when_too_long(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("knowledge_add"),
            {"locale": "ru", "title": "CatErr", "body": "<p>x</p>", "category": "c" * 101, "tags": ""},
        )
        self.assertEqual(resp.status_code, 200)
        # The category error must be rendered (locale-agnostic: assert the form's own message).
        form = resp.context["form"]
        self.assertIn("category", form.errors)
        self.assertContains(resp, form.errors["category"][0])
        self.assertFalse(KnowledgeArticle.objects.filter(title="CatErr").exists())

    def test_a_tag_too_long_for_its_column_is_refused_with_words(self):
        # a server error, with the article already saved and public (audit, 2026-12-24)
        self.client.force_login(self.admin)
        data = {"locale": "ru", "title": "TagErr", "body": "<p>x</p>", "category": "", "tags": f"alpha, {'t' * 101}"}
        resp = self.client.post(reverse("knowledge_add"), data)
        self.assertContains(resp, resp.context["form"].errors["tags"][0])
        self.assertFalse(KnowledgeArticle.objects.filter(title="TagErr").exists())
        self.assertEqual(self.client.post(reverse("knowledge_add"), {**data, "tags": "t" * 100}).status_code, 302)


class EditArticleViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("ea_admin@example.com", User.Role.ADMIN)
        self.participant = _make_user("ea_participant@example.com", User.Role.PARTICIPANT)
        self.article = KnowledgeArticle.objects.create(title="Editable", locale="ru", body="<p>old</p>")

    def test_participant_gets_403(self):
        self.client.force_login(self.participant)
        self.assertEqual(self.client.get(reverse("knowledge_article_edit", args=[self.article.pk])).status_code, 403)

    def test_admin_can_view_edit_form_prefilled(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("knowledge_article_edit", args=[self.article.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="quill-body"')
        self.assertContains(resp, "Editable")

    def test_admin_edit_updates_and_sanitizes(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("knowledge_article_edit", args=[self.article.pk]),
            {"locale": "ru", "title": "Editable", "body": "<p>new</p><script>x</script>", "category": ""},
        )
        self.assertEqual(resp.status_code, 302)
        self.article.refresh_from_db()
        self.assertIn("<p>new</p>", self.article.body)
        self.assertNotIn("<script", self.article.body)

    def test_admin_can_hide_and_unhide(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("knowledge_article_hide", args=[self.article.pk]))
        self.article.refresh_from_db()
        self.assertTrue(self.article.is_hidden)
        self.client.post(reverse("knowledge_article_hide", args=[self.article.pk]))
        self.article.refresh_from_db()
        self.assertFalse(self.article.is_hidden)

    def test_admin_can_delete(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("knowledge_article_delete", args=[self.article.pk]))
        self.assertEqual(resp.status_code, 302)
        self.article.refresh_from_db()
        self.assertTrue(self.article.is_deleted)

    def test_edit_form_prefills_tags(self):
        self.article.tags.add("existing")
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("knowledge_article_edit", args=[self.article.pk]))
        self.assertContains(resp, "existing")

    def test_admin_edit_updates_tags(self):
        self.article.tags.add("old")
        self.client.force_login(self.admin)
        self.client.post(
            reverse("knowledge_article_edit", args=[self.article.pk]),
            {"locale": "ru", "title": "Editable", "body": "<p>x</p>", "category": "", "tags": "new1, new2"},
        )
        self.article.refresh_from_db()
        self.assertEqual(set(self.article.tags.names()), {"new1", "new2"})


# ---------------------------------------------------------------------------
# Submission moderation views (DraftSubmission)
# ---------------------------------------------------------------------------


class SubmissionDetailViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("sd_admin@example.com", User.Role.ADMIN)
        self.participant = _make_user("sd_participant@example.com", User.Role.PARTICIPANT)
        self.submission = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="Pending Article Detail",
            body="<p>Body</p>",
        )

    def test_anonymous_redirected_to_login(self):
        resp = self.client.get(reverse("knowledge_submission_detail", args=[self.submission.pk]))
        self.assertEqual(resp.status_code, 302)

    def test_participant_gets_403(self):
        self.client.force_login(self.participant)
        self.assertEqual(
            self.client.get(reverse("knowledge_submission_detail", args=[self.submission.pk])).status_code, 403
        )

    def test_admin_can_view_detail(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("knowledge_submission_detail", args=[self.submission.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Pending Article Detail")

    def test_news_submission_returns_404_on_detail(self):
        news_sub = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.NEWS,
            locale="ru",
            title="News Detail 404",
            body="<p>Body</p>",
        )
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("knowledge_submission_detail", args=[news_sub.pk]))
        self.assertEqual(resp.status_code, 404)


class ApproveSubmissionViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("av_admin@example.com", User.Role.ADMIN)
        self.participant = _make_user("av_participant@example.com", User.Role.PARTICIPANT)
        self.submission = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="To Be Approved Via View",
            body="<p>Body</p>",
        )

    def test_admin_approve_creates_article(self):
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("knowledge_submission_approve", args=[self.submission.pk]))
        self.assertEqual(resp.status_code, 302)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.APPROVED)
        self.assertEqual(KnowledgeArticle.objects.filter(title="To Be Approved Via View").count(), 1)

    def test_participant_cannot_approve(self):
        self.client.force_login(self.participant)
        resp = self.client.post(reverse("knowledge_submission_approve", args=[self.submission.pk]))
        self.assertEqual(resp.status_code, 403)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.PENDING)

    def test_double_approve_redirects_to_detail(self):
        self.submission.approve(reviewer=self.admin)
        self.client.force_login(self.admin)
        resp = self.client.post(reverse("knowledge_submission_approve", args=[self.submission.pk]))
        self.assertRedirects(resp, reverse("knowledge_submission_detail", args=[self.submission.pk]))


class RejectSubmissionViewTests(TestCase):
    def setUp(self):
        self.admin = _make_user("rv_admin@example.com", User.Role.ADMIN)
        self.participant = _make_user("rv_participant@example.com", User.Role.PARTICIPANT)
        self.submission = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="To Be Rejected Via View",
            body="<p>Body</p>",
        )

    def test_admin_reject_with_note(self):
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("knowledge_submission_reject", args=[self.submission.pk]), {"note": "Not suitable content"}
        )
        self.assertEqual(resp.status_code, 302)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.REJECTED)
        self.assertEqual(self.submission.reviewer_note, "Not suitable content")

    def test_participant_cannot_reject(self):
        self.client.force_login(self.participant)
        resp = self.client.post(reverse("knowledge_submission_reject", args=[self.submission.pk]), {"note": "Sneaky"})
        self.assertEqual(resp.status_code, 403)
        self.submission.refresh_from_db()
        self.assertEqual(self.submission.status, DraftSubmission.Status.PENDING)


class WagtailModerationTextTests(TestCase):
    """The Wagtail snippet moderation path must describe the actual result (a plain article,
    not a Wagtail page in the tree)."""

    def setUp(self):
        self.admin = _make_user("wm_admin@example.com", User.Role.ADMIN, is_staff=True)
        self.participant = _make_user("wm_part@example.com", User.Role.PARTICIPANT)
        self.submission = DraftSubmission.objects.create(
            author=self.participant,
            submission_type=DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE,
            locale="ru",
            title="WM Article",
            body="<p>x</p>",
        )
        self.client.force_login(self.admin)
        self.url = reverse("wagtailsnippets_knowledge_draftsubmission:approve", args=[self.submission.pk])

    def test_approve_confirm_does_not_mention_wagtail_page_tree(self):
        resp = self.client.get(self.url)
        self.assertEqual(resp.status_code, 200)
        self.assertNotContains(resp, "Wagtail page tree")
        self.assertNotContains(resp, "page will be created")

    def test_confirm_text_has_no_stale_wagtail_phrase_in_any_locale(self):
        # A stale .po continuation line had concatenated the deleted "...Wagtail page tree"
        # sentence onto the ru translation; assert no locale leaks it.
        msgid = "A new knowledge article will be created and published on the site."
        for lang in ("ru", "kk", "en"):
            with translation.override(lang):
                self.assertNotIn("Wagtail", _(msgid), lang)

    def test_approve_success_message_does_not_say_page(self):
        from django.contrib.messages import get_messages

        resp = self.client.post(self.url)
        msgs = [str(m) for m in get_messages(resp.wsgi_request)]
        self.assertTrue(any("approved and published" in m for m in msgs), msgs)
        self.assertFalse(any("page published" in m for m in msgs), msgs)

    def test_a_pending_submission_is_listed_with_its_approve_and_reject_buttons(self):
        # Wagtail's own listing asks for its admin permission, which an owner's superuser account has.
        self.client.force_login(_make_user("wm_owner@example.com", User.Role.OWNER, is_staff=True, is_superuser=True))
        resp = self.client.get(reverse("wagtailsnippets_knowledge_draftsubmission:list"))
        self.assertContains(resp, self.url)
        self.assertContains(
            resp, reverse("wagtailsnippets_knowledge_draftsubmission:reject", args=[self.submission.pk])
        )

    def test_rejecting_a_submission_approved_meanwhile_says_so_instead_of_failing(self):
        from unittest import mock

        from django.contrib.messages import get_messages

        opened = DraftSubmission.objects.get(pk=self.submission.pk)  # still pending when the page opened
        self.submission.approve(reviewer=self.admin)
        url = reverse("wagtailsnippets_knowledge_draftsubmission:reject", args=[self.submission.pk])
        with mock.patch("knowledge.wagtail_hooks.get_object_or_404", return_value=opened):
            resp = self.client.post(url, {"reviewer_note": "late"})
        self.assertEqual(resp.status_code, 302)
        self.submission.refresh_from_db()
        self.assertIn(self.submission.already_reviewed(), [str(m) for m in get_messages(resp.wsgi_request)])
        self.assertEqual(self.submission.status, DraftSubmission.Status.APPROVED)


# ---------------------------------------------------------------------------
# Localization of the on-site forms
# ---------------------------------------------------------------------------


class AddArticleFormLocalizationTests(TestCase):
    def setUp(self):
        self.admin = _make_user("loc_admin@example.com", User.Role.ADMIN)
        self.client.force_login(self.admin)
        self.url = reverse("knowledge_add")

    def test_field_labels_in_russian(self):
        resp = self.client.get(self.url)
        with translation.override("ru"):
            for label in ("Locale", "Title", "Body", "Category"):
                self.assertContains(resp, _(label))

    def test_locale_choices_in_russian(self):
        resp = self.client.get(self.url)
        with translation.override("ru"):
            for label in ("Russian", "Kazakh", "English"):
                self.assertContains(resp, _(label))

    def test_max_length_errors_use_project_catalog_kk(self):
        """Regression: the shared mixin routes max_length errors through the project catalog so the
        KK tab shows Kazakh, not Django's Russian fallback (its bundled kk catalog lacks the string)."""
        from knowledge.forms import DraftSubmissionForm, KnowledgeArticleForm

        msg = "Ensure this value has at most %(limit_value)d characters."
        cases = (
            (
                DraftSubmissionForm,
                {"locale": "ru", "title": "x" * 256, "body": "<p>x</p>", "category": "c"},
                "title",
                255,
            ),
            (
                DraftSubmissionForm,
                {"locale": "ru", "title": "t", "body": "<p>x</p>", "category": "x" * 101},
                "category",
                100,
            ),
            (
                KnowledgeArticleForm,
                {"locale": "ru", "title": "x" * 256, "body": "<p>x</p>", "category": "c", "tags": ""},
                "title",
                255,
            ),
        )
        with translation.override("kk"):
            for form_cls, data, field, limit in cases:
                with self.subTest(form=form_cls.__name__, field=field):
                    form = form_cls(data=data)
                    self.assertFalse(form.is_valid())
                    self.assertIn(_(msg) % {"limit_value": limit}, str(form.errors[field]))


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


class SearchReturnsKnowledgeArticleTests(TestCase):
    def setUp(self):
        self.article = KnowledgeArticle.objects.create(
            title="Cycling Routes in Almaty", locale="ru", body="<p>routes</p>"
        )

    def test_search_page_returns_200(self):
        self.assertEqual(self.client.get(reverse("search") + "?query=Almaty").status_code, 200)

    def test_search_finds_article_by_title(self):
        from wagtail.search.backends import get_search_backend

        get_search_backend().add(self.article)
        resp = self.client.get(in_language(reverse("search") + "?query=Almaty", "ru"), HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Almaty")


class KnowledgeArticleCommentTests(TestCase):
    """Reader comments on a KnowledgeArticle (mirrors calendar_app.CompetitionCommentTests)."""

    def setUp(self):
        self.participant = _make_user("kc_part@example.com", User.Role.PARTICIPANT)
        self.other = _make_user("kc_other@example.com", User.Role.PARTICIPANT)
        self.admin = _make_user("kc_admin@example.com", User.Role.ADMIN)
        self.article = KnowledgeArticle.objects.create(title="Comment KB", locale="ru", body="<p>x</p>")
        self.add_url = reverse("knowledge_article_add_comment", args=[self.article.pk])

    def _add(self, user, body="Helpful!"):
        self.client.force_login(user)
        return self.client.post(self.add_url, {"body": body})

    def _make_comment(self, author=None, body="A comment"):
        return KnowledgeArticleComment.objects.create(
            article=self.article, author=author or self.participant, body=body
        )

    def test_participant_can_post_comment(self):
        self._add(self.participant)
        self.assertEqual(KnowledgeArticleComment.objects.count(), 1)
        comment = KnowledgeArticleComment.objects.get()
        self.assertEqual(comment.author, self.participant)
        self.assertEqual(comment.article, self.article)

    def test_unauthenticated_user_redirected(self):
        response = self.client.post(self.add_url, {"body": "Hi"})
        self.assertIn(response.status_code, (302, 403))
        self.assertEqual(KnowledgeArticleComment.objects.count(), 0)

    def test_guest_role_redirected_to_profile(self):
        guest = _make_user("kc_guest@example.com", User.Role.GUEST)
        self.client.force_login(guest)
        response = self.client.post(self.add_url, {"body": "Hi"})
        self.assertRedirects(response, reverse("account_profile"))
        self.assertEqual(KnowledgeArticleComment.objects.count(), 0)

    def test_empty_body_is_rejected(self):
        response = self._add(self.participant, body="")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(KnowledgeArticleComment.objects.count(), 0)

    def test_add_to_hidden_article_returns_404(self):
        self.article.is_hidden = True
        self.article.save(update_fields=["is_hidden"])
        response = self._add(self.participant)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(KnowledgeArticleComment.objects.count(), 0)

    def test_detail_page_shows_comment(self):
        self._make_comment(body="Visible KB comment")
        response = self.client.get(self.article.get_absolute_url())
        self.assertContains(response, "Visible KB comment")

    def test_comment_newlines_preserved_on_detail_page(self):
        import re

        self._make_comment(body="line one\nline two")
        response = self.client.get(self.article.get_absolute_url())
        m = re.search(r'class="[^"]*comment-body[^"]*">(.*?)</p>', response.content.decode(), re.S)
        self.assertIsNotNone(m)
        self.assertIn("line one\nline two", m.group(1))

    def test_admin_can_delete_comment(self):
        comment = self._make_comment()
        self.client.force_login(self.admin)
        delete = reverse("knowledge_article_delete_comment", args=[comment.pk])
        page = self.client.get(self.article.get_absolute_url())
        self.assertContains(page, f'action="{delete}" onsubmit="return confirm(')  # asked first
        self.client.post(delete)
        self.assertEqual(KnowledgeArticleComment.objects.count(), 0)

    def test_non_manager_cannot_delete_comment(self):
        comment = self._make_comment(author=self.other)
        self.client.force_login(self.participant)
        response = self.client.post(reverse("knowledge_article_delete_comment", args=[comment.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(KnowledgeArticleComment.objects.count(), 1)

    def test_superuser_with_low_role_can_comment(self):
        # A superuser whose role is below participant must be able to post, not get a 403.
        su = _make_user("su_kb@example.com", User.Role.GUEST, is_superuser=True, is_staff=True)
        self.client.force_login(su)
        resp = self.client.post(self.add_url, {"body": "Admin note"})
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(KnowledgeArticleComment.objects.filter(body="Admin note").exists())

    def test_anonymous_detail_does_not_expose_author_email(self):
        self._make_comment(body="Hi")  # author has no name set
        response = self.client.get(self.article.get_absolute_url())
        self.assertNotContains(response, self.participant.email)

    def test_comment_placeholder_localized(self):
        from django.utils.translation import gettext, override

        from knowledge.forms import AddKnowledgeArticleCommentForm

        for loc in ("ru", "kk", "en"):
            with self.subTest(locale=loc), override(loc):
                self.assertIn(gettext("Write a comment..."), str(AddKnowledgeArticleCommentForm()))

    def test_detail_shows_full_name_when_set(self):
        self.participant.first_name = "Anna"
        self.participant.last_name = "Smith"
        self.participant.save()
        self._make_comment(body="Hi")
        response = self.client.get(self.article.get_absolute_url())
        self.assertContains(response, "Anna Smith")
        self.assertNotContains(response, self.participant.email)
