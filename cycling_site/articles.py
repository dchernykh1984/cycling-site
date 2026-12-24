"""Which knowledge and news articles a reader may see: one rule for the pages, the feeds and the API."""

from django.db.models import Q
from django.utils import timezone


def visible(articles, *, can_manage: bool, reader=None):
    """``articles`` without the deleted ones and, unless the reader manages them, without the hidden ones and the ones
    whose publication time is still ahead: those their author, ``reader``, sees too (the maintainer, 2026-12-24)."""
    articles = articles.filter(is_deleted=False)
    if can_manage:
        return articles
    out = Q(published_at__lte=timezone.now())
    if getattr(reader, "pk", None):
        out |= Q(published_by=reader)
    return articles.filter(out, is_hidden=False)


def public(articles):
    """``articles`` as anyone may see them: the sitemap, the feeds and the search read these."""
    return visible(articles, can_manage=False)


def for_a_list(articles):
    """``articles`` without their texts, which a list has no use for: with the pictures written into them, the
    knowledge base's alone are some 12 MB (the maintainer, 2026-12-24)."""
    return articles.defer("body")


def is_public(article) -> bool:
    return not article.is_hidden and not article.is_deleted and article.published_at <= timezone.now()
