from django.test import TestCase

from accounts.models import User
from audit.middleware import set_current_user
from audit.models import AuditLog
from knowledge.models import DraftSubmission
from news.models import NewsArticle


class NewsArticleAuditTests(TestCase):
    """NewsArticle is the live news model, so create/update/soft-delete must be audited."""

    def _entries(self, article, **filters):
        return AuditLog.objects.filter(object_type="news.NewsArticle", object_id=str(article.pk), **filters)

    def test_create_is_audited(self):
        article = NewsArticle.objects.create(title_ru="Audited", body_ru="<p>x</p>")
        self.assertTrue(self._entries(article, action=AuditLog.ACTION_CREATED).exists())

    def test_update_is_audited(self):
        article = NewsArticle.objects.create(title_ru="Audited", body_ru="<p>x</p>")
        article.title_ru = "Audited 2"
        article.save()
        self.assertTrue(self._entries(article, action=AuditLog.ACTION_UPDATED).exists())

    def test_soft_delete_is_audited(self):
        article = NewsArticle.objects.create(title_ru="Audited", body_ru="<p>x</p>")
        article.is_deleted = True
        article.save(update_fields=["is_deleted"])
        self.assertTrue(self._entries(article, action=AuditLog.ACTION_UPDATED, changes="is_deleted").exists())


class DeletingOneselfTests(TestCase):
    def test_what_goes_with_the_account_of_whoever_deletes_it_names_nobody(self):
        """It named the one who was going, and the database refused the whole deletion: the entry pointed at no row."""
        member = User.objects.create_user("goes", "goes@example.com", "x")
        kind = DraftSubmission.SubmissionType.KNOWLEDGE_ARTICLE
        DraftSubmission.objects.create(author=member, submission_type=kind, locale="en", title="T", body="B")
        set_current_user(member)
        self.addCleanup(set_current_user, None)
        member.delete()
        logged = AuditLog.objects.get(object_type="knowledge.DraftSubmission", action=AuditLog.ACTION_DELETED)
        self.assertIsNone(logged.user_id)
