"""Every upload leaves the media disk MEDIA_DISK_RESERVE_MB free (cycling_site.storage): one number for them all.

The site's own forms and the gallery say so on the form (their tests are with them); these are what holds for every
write: the media storage itself, the API's answer, and Wagtail's admin, which has no form of the site's.
"""

import shutil
import tempfile
from http import HTTPStatus
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from wagtail.documents import get_document_model

from calendar_app.models import Competition
from cycling_site.storage import NO_ROOM, RENDITIONS_DIR, NoRoomOnDiskError, has_room
from protocols.models import Protocol, ProtocolVersion

MB = 1024 * 1024


def _free(free_bytes: int):
    """The media disk with ``free_bytes`` left on it."""
    return mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=free_bytes))


class MediaDiskTestCase(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self._settings = override_settings(MEDIA_ROOT=self.media_root, MEDIA_DISK_RESERVE_MB=200)
        self._settings.enable()

    def tearDown(self):
        self._settings.disable()
        shutil.rmtree(self.media_root, ignore_errors=True)

    def _files(self) -> list[str]:
        return [path.name for path in Path(self.media_root).rglob("*") if path.is_file()]


class MediaStorageTests(MediaDiskTestCase):
    def test_a_file_that_would_cut_into_the_reserve_is_not_written(self):
        with _free(200 * MB + 100), self.assertRaises(NoRoomOnDiskError):
            default_storage.save("competitions/results/big.pdf", ContentFile(b"x" * 101))
        self.assertEqual(self._files(), [])

    def test_a_file_that_leaves_the_reserve_is_written(self):
        with _free(200 * MB + 100):
            default_storage.save("competitions/results/small.pdf", ContentFile(b"x" * 100))
        self.assertEqual(self._files(), ["small.pdf"])

    def test_the_reserve_is_the_one_setting(self):
        with _free(10 * MB):
            self.assertFalse(has_room(1))
            with override_settings(MEDIA_DISK_RESERVE_MB=5):
                self.assertTrue(has_room(5 * MB))
                self.assertFalse(has_room(5 * MB + 1))

    def test_a_rendition_a_page_makes_as_it_is_shown_never_fails_the_page(self):
        # Wagtail's smaller copy of a picture already kept: refusing it would fail a reader's page
        with _free(0):
            default_storage.save(f"{RENDITIONS_DIR}hero.max-800x600.jpg", ContentFile(b"x" * 100))
        self.assertEqual(self._files(), ["hero.max-800x600.jpg"])


class ProtocolUploadTests(MediaDiskTestCase):
    def test_a_protocol_the_disk_has_no_room_for_is_refused_and_nothing_of_it_kept(self):
        competition = Competition.objects.create(title_ru="Race", date_start="2026-01-01", status="approved")
        html = SimpleUploadedFile("protocol.html", b"<html><body>1. Rider</body></html>", content_type="text/html")
        with _free(200 * MB):
            response = self.client.post(
                "/api/v1/protocols/upload/",
                {"competition_token": str(competition.upload_token), "protocol_type": "absolute", "html_file": html},
            )
        self.assertEqual(response.status_code, HTTPStatus.INSUFFICIENT_STORAGE)
        self.assertEqual(response.json(), {"detail": NO_ROOM})
        self.assertFalse(Protocol.objects.exists())
        self.assertFalse(ProtocolVersion.objects.exists())
        self.assertEqual(self._files(), [])

    def test_its_second_copy_refused_takes_the_first_away_too(self):
        # the protocol and its version are two files: room for one is no room for the upload
        competition = Competition.objects.create(title_ru="Race", date_start="2026-01-01", status="approved")
        content = b"<html><body>" + b"x" * 1000 + b"</body></html>"
        html = SimpleUploadedFile("protocol.html", content, content_type="text/html")
        left = [mock.Mock(free=200 * MB + len(content) + 10), mock.Mock(free=200 * MB + 10)]  # before, after the 1st
        with mock.patch("cycling_site.system.media_disk", side_effect=left):
            response = self.client.post(
                "/api/v1/protocols/upload/",
                {"competition_token": str(competition.upload_token), "protocol_type": "absolute", "html_file": html},
            )
        self.assertEqual(response.status_code, HTTPStatus.INSUFFICIENT_STORAGE)
        self.assertFalse(Protocol.objects.exists())
        self.assertEqual(self._files(), [])


class WagtailAdminUploadTests(MediaDiskTestCase):
    def test_a_document_the_disk_has_no_room_for_gets_a_page_that_says_so(self):
        admin = get_user_model().objects.create_superuser("owner@example.com", "owner@example.com", "password123")
        self.client.force_login(admin)
        document = SimpleUploadedFile("rules.pdf", b"%PDF-1.4 " + b"x" * 500, content_type="application/pdf")
        with _free(200 * MB), translation_override("ru"):
            response = self.client.post(
                reverse("wagtaildocs:add"), {"title": "Rules", "file": document, "collection": 1}, HTTP_HOST="localhost"
            )
            refusal = gettext(NO_ROOM)
        self.assertEqual(response.status_code, HTTPStatus.INSUFFICIENT_STORAGE)
        self.assertContains(response, refusal.replace("'", "&#x27;"), status_code=HTTPStatus.INSUFFICIENT_STORAGE)
        self.assertFalse(get_document_model().objects.exists())
        self.assertEqual(self._files(), [])
