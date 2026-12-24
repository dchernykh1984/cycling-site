"""A news article's hero image given up -- replaced or cleared -- leaves the disk once the save is committed
(news.NewsArticle.save; the maintainer, 2026-12-02). Deleting a file cannot be undone, so every way a save can go
is pinned here: the ones that must let the old file go, and the ones that must keep it."""

import io
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from news.models import NewsArticle

MEDIA = tempfile.mkdtemp()


def _png(name: str = "hero.png", color: str = "orange", kind: str = "PNG") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(buffer, kind)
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

    def test_a_camera_s_jpeg_with_its_preview_after_the_picture_is_a_cover_too(self):
        """Pillow names it MPO; browsers draw it as any JPEG (audit, 2026-12-24)."""
        shot, preview, file = Image.new("RGB", (40, 30)), Image.new("RGB", (8, 6)), io.BytesIO()
        shot.save(file, "MPO", save_all=True, append_images=[preview])
        self._edit({"hero_image": SimpleUploadedFile("DSC0001.JPG", file.getvalue(), content_type="image/jpeg")})
        self.article.refresh_from_db()
        self.assertEqual(self.article.hero_image.read(), file.getvalue())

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


class ThroughTheApiTests(NewsHeroTestCase):
    """POST and DELETE /api/v1/news/{id}/hero-image set and remove the cover as the site's form does; a request the
    API refuses keeps the cover there was."""

    def _token(self, role: str) -> dict:
        user = User.objects.create_user(username=f"api-{role}", email=f"{role}@example.com", password="pw", role=role)
        user.api_token = uuid.uuid4()
        user.save(update_fields=["api_token"])
        return {"HTTP_AUTHORIZATION": f"Bearer {user.api_token}"}

    def _send(self, image, token=None, pk=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/v1/news/{pk or self.article.pk}/hero-image", {"image": image}, **(token or {})
            )

    def _remove(self, token=None, pk=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.delete(f"/api/v1/news/{pk or self.article.pk}/hero-image", **(token or {}))

    def test_a_cover_sent_takes_the_old_ones_place_and_is_read_back(self):
        response = self._send(_png("new.png", "blue"), self._token("admin"))
        self.assertEqual(response.status_code, 200, response.content)
        self.article.refresh_from_db()
        url = f"http://testserver{self.article.hero_image.url}"
        self.assertEqual(response.json()["hero_image_url"], url)
        self.assertTrue(Path(self.article.hero_image.path).exists())
        self.assertFalse(self.old.exists())
        self.assertEqual(self.client.get(f"/api/v1/news/{self.article.pk}").json()["hero_image_url"], url)

    def test_a_cover_removed_leaves_the_disk_and_the_reads(self):
        self.assertEqual(self._remove(self._token("admin")).status_code, 204)
        self.article.refresh_from_db()
        self.assertFalse(self.article.hero_image)
        self.assertFalse(self.old.exists())
        self.assertIsNone(self.client.get(f"/api/v1/news/{self.article.pk}").json()["hero_image_url"])

    def test_a_patch_keeps_a_cover_sent_while_it_ran(self):
        admin = self._token("admin")
        loaded = NewsArticle.objects.get(pk=self.article.pk)  # the PATCH's copy, read before the new cover came
        self._send(_png("new.png", "blue"), admin)
        self.article.refresh_from_db()
        new = Path(self.article.hero_image.path)
        with (
            patch("api.endpoints.content._get_news_article_or_404", return_value=loaded),
            self.captureOnCommitCallbacks(execute=True),
        ):
            response = self.client.patch(
                f"/api/v1/news/{self.article.pk}", {"is_hidden": True}, content_type="application/json", **admin
            )
        self.assertEqual(response.status_code, 200)
        self.article.refresh_from_db()
        self.assertTrue(self.article.is_hidden)
        self.assertEqual(Path(self.article.hero_image.path), new)
        self.assertTrue(new.exists())

    def test_a_refused_request_keeps_the_cover(self):
        admin, participant, organizer = self._token("admin"), self._token("participant"), self._token("organizer")
        not_a_picture = SimpleUploadedFile("new.png", b"not an image", content_type="image/png")
        # the edit form's own checks: what the page refuses, the API refuses
        cases = {
            "sent without a token": (401, lambda: self._send(_png("new.png"))),
            "sent by a participant": (403, lambda: self._send(_png("new.png"), participant)),
            "sent by an organizer": (403, lambda: self._send(_png("new.png"), organizer)),
            "removed by an organizer": (403, lambda: self._remove(organizer)),
            "not a picture": (422, lambda: self._send(not_a_picture, admin)),
            "a picture named as a page": (422, lambda: self._send(_png("new.html"), admin)),
            "a picture no browser draws": (422, lambda: self._send(_png("new.tiff", kind="TIFF"), admin)),
            "a name over 100 characters": (422, lambda: self._send(_png("n" * 150 + ".png"), admin)),
        }
        for case, (status, request) in cases.items():
            with self.subTest(case):
                self.assertEqual(request().status_code, status)
                self.article.refresh_from_db()
                self.assertEqual(Path(self.article.hero_image.path), self.old)
                self.assertTrue(self.old.exists())
        with self.subTest("no room on the disk"), patch("api.endpoints.content.has_room", return_value=False):
            self.assertEqual(self._send(_png("new.png"), admin).status_code, 507)
            self.article.refresh_from_db()
            self.assertEqual(Path(self.article.hero_image.path), self.old)
        with self.subTest("a deleted article"):
            deleted = NewsArticle.objects.create(title_ru="Gone", is_deleted=True)
            deleted.hero_image.save("gone.png", ContentFile(_png().read()))
            gone = Path(deleted.hero_image.path)
            self.assertEqual(self._send(_png("new.png"), admin, deleted.pk).status_code, 404)
            self.assertEqual(self._remove(admin, deleted.pk).status_code, 404)
            deleted.refresh_from_db()
            self.assertEqual(Path(deleted.hero_image.path), gone)
            self.assertTrue(gone.exists())
