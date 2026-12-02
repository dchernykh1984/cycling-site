"""A news article's hero image given up -- replaced or cleared -- leaves the disk once the save is committed
(news.NewsArticle.save; the maintainer, 2026-12-02). Deleting a file cannot be undone, so every way a save can go
is pinned here: the ones that must let the old file go, and the ones that must keep it."""

import io
import shutil
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from news.models import NewsArticle

MEDIA = tempfile.mkdtemp()


def _png(name: str = "hero.png", color: str = "orange") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA)
class NewsHeroTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.article = NewsArticle.objects.create(title_ru="Race report")
        self.article.hero_image.save("old.png", ContentFile(_png().read()))
        self.old = Path(self.article.hero_image.path)
        self.assertTrue(self.old.exists())

    def _edit(self, files=None, **fields):
        admin = User.objects.create_user(username="news-admin", email="na@example.com", password="pw", role="admin")
        self.client.force_login(admin)
        payload = {"title_ru": "Race report", "published_at": "2026-12-01T10:00", **fields, **(files or {})}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("news_article_edit", args=[self.article.pk]), payload)


class GivenUpTests(NewsHeroTestCase):
    def test_a_hero_replaced_on_the_site_leaves_the_disk(self):
        self._edit({"hero_image": _png("new.png", "blue")})
        self.article.refresh_from_db()
        self.assertFalse(self.old.exists())
        self.assertTrue(Path(self.article.hero_image.path).exists())

    def test_a_hero_cleared_on_the_site_leaves_the_disk(self):
        self._edit(**{"hero_image-clear": "on"})
        self.article.refresh_from_db()
        self.assertFalse(self.article.hero_image)
        self.assertFalse(self.old.exists())

    def test_a_hero_replaced_anywhere_else_leaves_it_too(self):
        # Django's admin, a shell: the model lets it go, not the site's form
        with self.captureOnCommitCallbacks(execute=True):
            self.article.hero_image.save("other.png", ContentFile(_png().read()))
        self.assertFalse(self.old.exists())


class KeptTests(NewsHeroTestCase):
    def test_an_edit_that_leaves_the_hero_alone_keeps_it(self):
        self._edit(title_en="Race report, in English")
        self.article.refresh_from_db()
        self.assertEqual(self.article.title_en, "Race report, in English")
        self.assertTrue(self.old.exists())

    def test_a_form_that_does_not_save_keeps_it(self):
        response = self._edit({"hero_image": _png("new.png")}, title_ru="")
        self.assertEqual(response.status_code, 200)
        self.article.refresh_from_db()
        self.assertEqual(Path(self.article.hero_image.path), self.old)
        self.assertTrue(self.old.exists())

    def test_a_save_rolled_back_keeps_it(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            try:
                with transaction.atomic():
                    self.article.hero_image.save("new.png", ContentFile(_png().read()))
                    raise RuntimeError("something after it failed")
            except RuntimeError:
                pass
        self.assertEqual(callbacks, [])
        self.assertTrue(self.old.exists())
        self.article.refresh_from_db()
        self.assertEqual(Path(self.article.hero_image.path), self.old)

    def test_a_save_of_other_columns_keeps_it_whatever_the_object_holds(self):
        self.article.hero_image = "news/hero/elsewhere.png"
        self.article.title_ru = "Race report, renamed"
        with self.captureOnCommitCallbacks(execute=True):
            self.article.save(update_fields=["title_ru"])
        self.assertTrue(self.old.exists())
        self.assertEqual(
            NewsArticle.objects.values_list("hero_image", flat=True).get(pk=self.article.pk), self.article_old_name()
        )

    def test_a_file_another_article_names_is_kept(self):
        NewsArticle.objects.create(title_ru="Its twin", hero_image=self.article_old_name())
        self._edit({"hero_image": _png("new.png")})
        self.assertTrue(self.old.exists())

    def test_a_new_article_lets_nothing_go(self):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            NewsArticle.objects.create(title_ru="Fresh", hero_image=self.article_old_name())
        self.assertEqual(callbacks, [])
        self.assertTrue(self.old.exists())

    def test_a_hero_already_gone_from_the_disk_is_no_error(self):
        self.old.unlink()
        response = self._edit({"hero_image": _png("new.png")})
        self.assertEqual(response.status_code, 302)

    def article_old_name(self) -> str:
        return str(self.old.relative_to(MEDIA))
