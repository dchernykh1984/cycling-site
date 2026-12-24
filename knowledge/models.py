import time
from typing import ClassVar

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.translation import gettext, pgettext_lazy
from django.utils.translation import gettext_lazy as _
from taggit.managers import TaggableManager
from wagtail.admin.panels import FieldPanel
from wagtail.contrib.routable_page.models import RoutablePageMixin, path
from wagtail.fields import RichTextField
from wagtail.models import Page
from wagtail.search import index
from wagtail_localize.fields import SynchronizedField

from cycling_site.articles import for_a_list, visible
from cycling_site.page_mixins import AsciiSlugMixin, OwnLanguageUrlMixin, live_page_in
from cycling_site.sanitize import sanitize_rich_text_columns
from cycling_site.slugs import unique_slug
from cycling_site.text_search import indexed_text

# Backwards-compatible alias for the shared, site-wide rich-text size cap.

# Top-level path segments served by knowledge/urls.py under /knowledge/. An article slug must
# never equal one of these, or its /knowledge/<slug>/ detail would resolve to the service view
# (e.g. the add/submit form) before Wagtail's catch-all route.
_RESERVED_SLUGS = frozenset({"add", "submit", "submissions", "articles"})

# The languages an article or a submission is written in; one article belongs to one of them.
_LOCALE_CHOICES = [("ru", _("Russian")), ("kk", _("Kazakh")), ("en", _("English"))]

# Single source of truth for the slug column width, reused by save() to bound generated slugs.
_SLUG_MAX_LENGTH = 255

# How many articles a listing page shows, here and in the news.
ARTICLES_PER_PAGE = 12


class KnowledgeArticle(index.Indexed, models.Model):
    """Frontend-managed knowledge article: a plain Django model with an HTML body edited
    on-site via Quill (mirrors calendar_app.Competition / news.NewsArticle).

    Single-language per article (the `locale` field), no per-locale translation columns:
    users write in one language; we may add the same article in another language as a
    separate row. Sanitized centrally in save(); searchable via index.Indexed.
    """

    LOCALE_CHOICES: ClassVar[list] = _LOCALE_CHOICES

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=_SLUG_MAX_LENGTH, unique=True, blank=True)
    locale = models.CharField(max_length=10, choices=LOCALE_CHOICES, default=settings.LANGUAGE_CODE, db_index=True)
    body = models.TextField(blank=True)
    category = models.CharField(max_length=100, blank=True)
    tags = TaggableManager(blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    published_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)  # real last-edit time for the sitemap
    is_hidden = models.BooleanField(default=False, db_index=True)
    is_deleted = models.BooleanField(default=False, db_index=True)

    search_fields: ClassVar[list] = [
        index.SearchField("title"),
        index.SearchField("search_body"),
        index.FilterField("category"),
        index.FilterField("locale"),
        index.FilterField("is_hidden"),
        index.FilterField("is_deleted"),
        index.FilterField("published_at"),
    ]

    class Meta:
        ordering: ClassVar[list] = ["-published_at"]
        verbose_name = "Knowledge article"
        verbose_name_plural = "Knowledge articles"

    def __str__(self) -> str:
        return self.title or ""

    def save(self, *args, **kwargs) -> None:
        # Body is rendered with |safe, so sanitize on every write (single choke point for the
        # organizer form, participant submission approval and Django admin). The shared helper
        # uses the same allowlist as news/competitions and skips the work on a partial save that
        # doesn't touch the body.
        sanitize_rich_text_columns(self, ("body",), update_fields=kwargs.get("update_fields"))
        if not self.slug:
            self.slug = unique_slug(self.title, _SLUG_MAX_LENGTH, self._slug_unavailable)
        super().save(*args, **kwargs)

    def get_absolute_url(self) -> str:
        return f"{knowledge_index_url(self.locale)}{self.slug}/"

    def search_body(self) -> str:
        """The body's words for the search index: its markup and pictures left out (indexed_text)."""
        return indexed_text(self.body)

    def _slug_unavailable(self, slug: str) -> bool:
        # Reserved slugs would otherwise resolve to the service views under /knowledge/
        # (knowledge/urls.py) before the Wagtail catch-all, hiding the article's detail page.
        return slug in _RESERVED_SLUGS or KnowledgeArticle.objects.filter(slug=slug).exclude(pk=self.pk).exists()


class KnowledgeArticleComment(models.Model):
    """A reader comment on a KnowledgeArticle (mirrors calendar_app.CompetitionComment)."""

    article = models.ForeignKey(KnowledgeArticle, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="knowledge_article_comments",
    )
    body = models.CharField(max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering: ClassVar[list] = ["created_at"]

    def __str__(self) -> str:
        return f"Comment by {self.author} on {self.article}"


class KnowledgeIndexPage(RoutablePageMixin, OwnLanguageUrlMixin, AsciiSlugMixin, Page):
    intro = RichTextField(blank=True)

    content_panels: ClassVar[list] = [*Page.content_panels, FieldPanel("intro")]

    # Articles are now a plain KnowledgeArticle model, not child pages.
    subpage_types: ClassVar[list] = []

    override_translatable_fields: ClassVar[list] = [
        SynchronizedField("slug", overridable=False),
    ]

    def get_context(self, request):
        from django.core.paginator import Paginator
        from django.urls import reverse

        from accounts import roles

        context = super().get_context(request)
        can_manage = roles.at_least(request.user, roles.MANAGE_KNOWLEDGE)
        articles = visible(KnowledgeArticle.objects.filter(locale=self.locale.language_code), can_manage=can_manage)
        articles = for_a_list(articles).order_by("-published_at")
        paginator = Paginator(articles, ARTICLES_PER_PAGE)
        context["articles"] = paginator.get_page(request.GET.get("page", 1))

        can_add = roles.role_at_least(request.user, roles.SUBMIT_KNOWLEDGE)
        if can_manage:
            context["add_article_url"] = reverse("knowledge_add")
            context["pending_submissions"] = (
                DraftSubmission.pending(DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE)
                .select_related("author")
                .order_by("submitted_at")
            )
        context["can_add"] = can_add
        context["can_manage"] = can_manage
        return context

    @path("")
    def index_route(self, request):
        return self.render(request)

    @path("<slug:slug>/")
    def article_route(self, request, slug):
        from django.http import Http404
        from django.shortcuts import render
        from django.urls import reverse
        from django.utils.translation import get_language, gettext
        from django.utils.translation import override as translation_override

        from accounts import roles
        from cycling_site.summaries import article_markup, summarize
        from knowledge.forms import AddKnowledgeArticleCommentForm

        can_manage = roles.at_least(request.user, roles.MANAGE_KNOWLEDGE)
        article = KnowledgeArticle.objects.filter(slug=slug, is_deleted=False).first()
        if article is None or (article.is_hidden and not can_manage):
            raise Http404
        can_comment = roles.at_least(request.user, roles.COMMENT)
        description = summarize(article.body)
        context = {
            "page": self,
            "article": article,
            "can_edit": can_manage,
            "comments": article.comments.select_related("author"),
            "can_comment": can_comment,
            "comment_form": AddKnowledgeArticleCommentForm() if can_comment else None,
            "user_can_delete_comment": can_manage,
            # The article's own name and first prose, instead of the one site-wide sentence every
            # knowledge page used to carry. "page" here is the index page, so it cannot supply them.
            "meta_title": article.title,
            "meta_description": description,
            "og_type": "article",
            "structured_data": article_markup(
                kind="Article",
                headline=article.title,
                url=request.build_absolute_uri(article.get_absolute_url()),
                description=description,
                published=article.published_at,
                modified=article.updated_at,
                # none for an author without a name: a label, or the login, is nobody's name to a search engine
                author=article.published_by.get_full_name() if article.published_by else "",
                language=article.locale,
            ),
            # Written in one language, shown under every prefix: the other two are copies of it, so
            # each names the article's own address and has no other language to point to.
            "canonical_path": article.get_absolute_url(),
            "canonical_url": request.build_absolute_uri(article.get_absolute_url()),
            "own_language": article.locale,
        }

        user_lang = (getattr(request, "LANGUAGE_CODE", None) or get_language() or "").split("-")[0]
        if user_lang and user_lang != article.locale:
            with translation_override(user_lang):
                context["locale_mismatch_message"] = gettext(
                    "This article isn't available in your selected language, so it's shown in its original language."
                )
                context["locale_mismatch_search_cta"] = gettext("Search for a similar article in your language")
            context["locale_mismatch"] = True
            context["search_url"] = reverse("search")
        return render(request, "knowledge/knowledge_article_detail.html", context)

    class Meta:
        verbose_name = "Knowledge index page"


class DraftSubmission(models.Model):
    class SubmissionType(models.TextChoices):
        NEWS = "news", _("News")
        KNOWLEDGE_ARTICLE = "knowledge_article", pgettext_lazy("a submission's type", "Knowledge article")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        APPROVED = "approved", _("Approved")
        REJECTED = "rejected", _("Rejected")

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="draft_submissions",
    )
    LOCALE_CHOICES: ClassVar[list] = _LOCALE_CHOICES

    submission_type = models.CharField(max_length=30, choices=SubmissionType.choices)
    locale = models.CharField(max_length=10, choices=LOCALE_CHOICES, verbose_name=_("Locale"))
    title = models.CharField(max_length=255, verbose_name=_("Title"))
    body = models.TextField(verbose_name=_("Body"))
    category = models.CharField(max_length=100, blank=True, verbose_name=_("Category"))
    submitted_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_submissions",
    )
    reviewer_note = models.TextField(blank=True)

    class Meta:
        ordering: ClassVar[list] = ["-submitted_at"]
        verbose_name = "Draft submission"

    def __str__(self) -> str:
        return f"{self.get_submission_type_display()} - {self.title}"

    @classmethod
    def pending(cls, submission_type):
        """The submissions of ``submission_type`` waiting for a reviewer."""
        return cls.objects.filter(status=cls.Status.PENDING, submission_type=submission_type)

    def already_reviewed(self) -> str:
        """What a reviewer reads when another was faster: the pages show it as it is, in their language."""
        return gettext("Already reviewed: %(status)s.") % {"status": self.get_status_display()}

    def approve(self, reviewer) -> None:
        with transaction.atomic():
            locked = DraftSubmission.objects.select_for_update().get(pk=self.pk)
            if locked.status != DraftSubmission.Status.PENDING:
                raise ValueError(locked.already_reviewed())

            if self.submission_type == DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE:
                self._create_knowledge_article()
            elif self.submission_type == DraftSubmission.SubmissionType.NEWS:
                self._create_news_article()
            else:
                raise ValueError(f"Unknown submission type: '{self.submission_type}'.")

            self.status = DraftSubmission.Status.APPROVED
            self.reviewed_by = reviewer
            self.save(update_fields=["status", "reviewed_by"])

    def _create_knowledge_article(self) -> None:
        # KnowledgeArticle.save() sanitizes the body and assigns a unique ASCII slug.
        KnowledgeArticle.objects.create(
            title=self.title,
            locale=self.locale,
            body=self.body,
            category=self.category,
            published_by=self.author,
            published_at=timezone.now(),
        )

    def _create_news_article(self) -> None:
        from news.models import NewsArticle

        # The submission is single-locale; populate that locale's columns plus the canonical ones
        # (canonical via __dict__ so modeltranslation's active-language descriptor isn't tripped).
        # NewsArticle.save() sanitizes the body and assigns a unique slug, so an approved
        # submission appears on /news/ and the news API like any other article.
        article = NewsArticle(published_by=self.author, published_at=timezone.now())
        setattr(article, f"title_{self.locale}", self.title)
        setattr(article, f"body_{self.locale}", self.body)
        article.__dict__["title"] = self.title
        article.__dict__["body"] = self.body
        article.save()

    def reject(self, reviewer, note: str = "") -> None:
        with transaction.atomic():
            locked = DraftSubmission.objects.select_for_update().get(pk=self.pk)
            if locked.status != DraftSubmission.Status.PENDING:
                raise ValueError(locked.already_reviewed())
            self.status = DraftSubmission.Status.REJECTED
            self.reviewed_by = reviewer
            self.reviewer_note = note
            self.save(update_fields=["status", "reviewed_by", "reviewer_note"])


# Per-process cache of {locale_code: (url, monotonic_expiry)}. Building an article URL needs the
# per-locale index page's URL (a couple of queries plus Wagtail's page-URL resolution); caching it
# keeps listing/search/sitemap from scaling queries with the number of articles. No shared cache is
# configured, so each worker holds its own copy and the post_save/post_delete receiver below only
# clears the worker that handled the edit. The TTL therefore bounds staleness to _INDEX_URL_TTL
# seconds in *every* worker, so a moved/renamed/deleted index page can't keep returning a stale URL
# (in search results or the sitemap) indefinitely until the process restarts.
_INDEX_URL_TTL = 300.0
_index_url_cache: dict[str, tuple[str, float]] = {}


def knowledge_index_url(locale_code: str) -> str:
    cached = _index_url_cache.get(locale_code)
    if cached is not None and cached[1] > time.monotonic():
        return cached[0]

    from wagtail.models import Locale

    index_page = live_page_in(KnowledgeIndexPage, Locale.objects.filter(language_code=locale_code).first())
    url = index_page.url if index_page else "/knowledge/"
    _index_url_cache[locale_code] = (url, time.monotonic() + _INDEX_URL_TTL)
    return url


@receiver([post_save, post_delete], sender=KnowledgeIndexPage)
def _clear_knowledge_index_url_cache(**kwargs):
    _index_url_cache.clear()
