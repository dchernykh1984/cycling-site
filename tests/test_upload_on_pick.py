"""Files uploaded as they are picked on an event's form (calendar_app.uploads, POST /api/v1/uploads/; the maintainer,
2026-12-02): the upload meets the form's checks at once, the save names it in place of the file, and a form sent back
with a mistake keeps it."""

import datetime
import io
import json
import re
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext
from PIL import Image

from accounts.models import User
from calendar_app import uploads
from calendar_app.models import Competition, CompetitionMaterial, EventUpload, PendingUpload

MEDIA = tempfile.mkdtemp()
PART = 600_000
URL = "/api/v1/uploads/"


def _pdf(name: str = "rules.pdf", size: int = PART) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b"%PDF-1.4 " + b"0" * (size - 9), content_type="application/pdf")


def _member(name: str, role: str = User.Role.PARTICIPANT) -> User:
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)


@override_settings(MEDIA_ROOT=MEDIA)
class UploadTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.member = _member("picker")
        self.client.force_login(self.member)

    def _upload(self, file=None, **extra):
        return self.client.post(URL, {"file": file or _pdf(), "language": "en", **extra})

    def _kept(self, file=None) -> PendingUpload:
        response = self._upload(file)
        self.assertEqual(response.status_code, 201, response.content)
        return PendingUpload.objects.get(pk=response.json()["id"])


class UploadApiTests(UploadTestCase):
    def test_a_picked_file_is_kept_where_nobody_can_open_it(self):
        response = self._upload()
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual((body["name"], body["size"]), ("rules.pdf", PART))
        kept = PendingUpload.objects.get(pk=body["id"])
        self.assertEqual(kept.user, self.member)
        self.assertTrue(kept.file.name.startswith("private/uploads/"))
        self.assertTrue(Path(kept.file.path).exists())
        self.assertEqual(self.client.get(f"/media/{kept.file.name}").status_code, 404)

    def test_a_track_s_file_with_no_track_in_it_is_taken_and_said_so(self):
        # a broken export: the form said "Uploaded" and the event's map drew nothing (audit, 2026-12-24)
        said = "No track was found in this file: the map will draw none."
        ride = b'<gpx><trk><trkseg><trkpt lat="43.1" lon="76.9"/><trkpt lat="43.2" lon="76.9"/></trkseg></trk></gpx>'
        for name, data, note in (
            ("ride.gpx", b"<gpx></gpx>", said),
            ("RIDE.FIT", b"no track", said),
            ("ride.gpx", ride, ""),
            ("route.pdf", b"%PDF-1.4", ""),  # no track by design
        ):
            with self.subTest(name=name, note=note):
                response = self._upload(SimpleUploadedFile(name, data))
                self.assertEqual((response.status_code, response.json()["note"]), (201, note))
        with mock.patch("calendar_app.tracks.MAX_BYTES", 5):  # too large for the map: not read, so nothing is said
            self.assertEqual(self._upload(SimpleUploadedFile("ride.gpx", b"<gpx></gpx>")).json()["note"], "")

    def test_a_file_of_a_kind_an_event_keeps_not_is_refused_at_once(self):
        response = self._upload(SimpleUploadedFile("tool.exe", b"MZ"))
        self.assertEqual(response.status_code, 422)
        self.assertTrue(response.json()["detail"].startswith("Unsupported file type."))
        self.assertFalse(PendingUpload.objects.exists())

    @override_settings(LANGUAGE_CODE="kk")
    def test_a_refusal_comes_in_the_site_s_own_language_when_none_is_asked_for(self):
        response = self.client.post(URL, {"file": SimpleUploadedFile("tool.exe", b"MZ")})
        with translation.override("kk"):
            expected = gettext("Unsupported file type. Allowed: %(allowed)s.").split("%")[0]
        self.assertTrue(response.json()["detail"].startswith(expected))

    @override_settings(EVENT_FILE_MAX_MB=1)
    def test_a_file_past_the_limit_is_refused_at_once(self):
        response = self._upload(_pdf(size=1024 * 1024 + 1))
        self.assertEqual((response.status_code, response.json()["detail"]), (422, "File size must not exceed 1 MB."))

    @override_settings(EVENT_FILES_PARTICIPANT_DAILY_MB=1)
    def test_a_participant_s_day_is_counted_when_the_file_is_picked(self):
        self._kept()
        self.assertEqual(list(EventUpload.objects.values_list("bytes", flat=True)), [PART])
        response = self._upload()
        self.assertEqual(response.status_code, 422)
        self.assertTrue(response.json()["detail"].startswith("You can upload at most 1 MB of files in a day"))

    def test_a_disk_with_no_room_refuses_at_once(self):
        with mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=0)):
            response = self._upload()
        self.assertEqual(response.status_code, 507)
        self.assertFalse(PendingUpload.objects.exists())

    def test_nobody_signed_out_uploads(self):
        self.client.logout()
        self.assertEqual(self._upload().status_code, 401)

    def test_one_s_own_upload_is_taken_back_and_another_s_is_not_found(self):
        mine = self._kept()
        path = Path(mine.file.path)
        self.assertEqual(self.client.delete(f"{URL}{mine.pk}").status_code, 204)
        self.assertFalse(path.exists())
        self.assertFalse(PendingUpload.objects.exists())
        theirs = self._kept()
        self.client.force_login(_member("another"))
        self.assertEqual(self.client.delete(f"{URL}{theirs.pk}").status_code, 404)
        self.assertTrue(PendingUpload.objects.filter(pk=theirs.pk).exists())

    def test_a_deleted_account_s_uploads_leave_the_disk(self):
        kept = self._kept()
        path = Path(kept.file.path)
        self.member.delete()
        self.assertFalse(path.exists())
        self.assertFalse(PendingUpload.objects.exists())

    def test_uploads_no_form_took_in_a_day_leave_the_disk(self):
        old, fresh = self._kept(), self._kept()
        PendingUpload.objects.filter(pk=old.pk).update(created_at=timezone.now() - datetime.timedelta(hours=25))
        self.assertEqual(uploads.prune(), 1)
        self.assertFalse(Path(old.file.path).exists())
        self.assertTrue(Path(fresh.file.path).exists())
        self.assertEqual(list(PendingUpload.objects.values_list("pk", flat=True)), [fresh.pk])


class SaveTests(UploadTestCase):
    def setUp(self):
        super().setUp()
        self.comp = Competition.objects.create(
            title_ru="Race", date_start=datetime.date(2026, 12, 20), submitted_by=self.member
        )

    def _edit(self, **fields):
        payload = {
            "title_ru": "Race",
            "date_start": "2026-12-20",
            "materials-TOTAL_FORMS": "0",
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
            **fields,
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("competition_edit", args=[self.comp.pk]), payload)

    def test_a_save_takes_the_upload_it_names_as_the_event_s_file(self):
        kept = self._kept()
        temporary = Path(kept.file.path)
        self._edit(file_regulations__upload=str(kept.pk))
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.file_regulations.name.startswith("competitions/regulations/"))
        self.assertEqual(self.comp.file_regulations.size, PART)
        self.assertFalse(temporary.exists())
        self.assertFalse(PendingUpload.objects.exists())

    def test_a_material_takes_its_upload_too(self):
        kept = self._kept()
        self._edit(
            **{
                "materials-TOTAL_FORMS": "1",
                "materials-0-title": "Results",
                "materials-0-url": "",
                "materials-0-file__upload": str(kept.pk),
            }
        )
        self.assertTrue(self.comp.materials.get().file.name.startswith("competitions/materials/"))

    def test_a_poster_uploaded_as_picked_is_rewritten_as_any_poster(self):
        buffer = io.BytesIO()
        Image.new("RGB", (400, 300), "orange").save(buffer, "PNG")  # a poster is 200 px at least
        kept = self._kept(SimpleUploadedFile("poster.png", buffer.getvalue(), content_type="image/png"))
        self._edit(preview_image__upload=str(kept.pk))
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.preview_image.name.startswith("competitions/preview/"))

    def test_another_member_s_upload_refuses_the_save(self):
        self.client.force_login(_member("stranger"))
        theirs = self._kept()
        self.client.force_login(self.member)
        response = self._edit(file_regulations__upload=str(theirs.pk))
        missing = gettext("A file you picked is no longer kept on the site: pick it again.")
        self.assertEqual(response.context["form"].non_field_errors(), [missing])
        self.comp.refresh_from_db()
        self.assertFalse(self.comp.file_regulations)
        self.assertTrue(PendingUpload.objects.filter(pk=theirs.pk).exists())

    def test_an_upload_too_old_refuses_the_save(self):
        kept = self._kept()
        PendingUpload.objects.filter(pk=kept.pk).update(created_at=timezone.now() - datetime.timedelta(hours=25))
        response = self._edit(file_regulations__upload=str(kept.pk))
        self.assertEqual(
            response.context["form"].non_field_errors(),
            [gettext("A file you picked is no longer kept on the site: pick it again.")],
        )

    def test_a_material_s_upload_that_is_gone_is_called_gone(self):
        """(#766 review) Its row asked for "a link or a file", as though none had been picked."""
        gone, kept = self._kept(), self._kept()
        PendingUpload.objects.filter(pk=gone.pk).update(created_at=timezone.now() - datetime.timedelta(hours=25))
        response = self._edit(
            **{
                "materials-TOTAL_FORMS": "2",
                "materials-0-title": "Results",
                "materials-0-file__upload": str(gone.pk),
                "materials-1-title": "Photos",
                "materials-1-file__upload": str(kept.pk),
            }
        )
        missing = gettext("A file you picked is no longer kept on the site: pick it again.")
        self.assertEqual(response.context["form"].non_field_errors(), [missing])
        # said in its own row, and the row after it, whose file is there, is asked for nothing
        rows = response.context["material_formset"].forms
        self.assertEqual([dict(row.errors) for row in rows], [{"file": [missing]}, {}])

    def test_a_material_taken_out_is_not_asked_for_its_file_that_is_gone(self):
        """(#770 review) The save was refused for a file nobody wanted any more."""
        row = CompetitionMaterial.objects.create(competition=self.comp, title="Results", url="https://example.com/")
        response = self._edit(
            **{
                "materials-TOTAL_FORMS": "1",
                "materials-INITIAL_FORMS": "1",
                "materials-0-id": str(row.pk),
                "materials-0-title": "Results",
                "materials-0-DELETE": "1",
                "materials-0-file__upload": "0",
            }
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.comp.materials.exists())

    def test_a_file_that_is_gone_is_said_beside_the_form_s_other_mistakes(self):
        # unsaid, it left the page with them: the next save, the mistakes put right, went without the file
        gone = self._kept()
        PendingUpload.objects.filter(pk=gone.pk).update(created_at=timezone.now() - datetime.timedelta(hours=25))
        form = self._edit(title_ru="", file_regulations__upload=str(gone.pk)).context["form"]
        self.assertIn("title_ru", form.errors)
        self.assertEqual(
            form.non_field_errors(), [gettext("A file you picked is no longer kept on the site: pick it again.")]
        )

    def test_the_mistakes_at_the_top_of_the_form_do_not_run_together(self):
        """(#770 review) A file that is gone is said right after another mistake, and no space parted the two."""
        wrong = {"title_ru": "Race", "date_start": "2026-12-20", "date_end": "2026-12-19"}
        wrong["file_regulations__upload"] = "0"
        gone = gettext("A file you picked is no longer kept on the site: pick it again.")
        for page in (reverse("competition_edit", args=[self.comp.pk]), reverse("calendar_submit")):
            with self.subTest(page):
                self.assertContains(
                    self.client.post(page, wrong), f"{gettext('End date cannot be before start date.')} {gone}"
                )

    def test_a_form_sent_back_with_a_mistake_keeps_the_upload_for_the_page(self):
        kept = self._kept()
        response = self._edit(title_ru="", file_regulations__upload=str(kept.pk))
        self.assertEqual(response.status_code, 200)
        found = re.search(r'<script id="upload-config" type="application/json">(.*?)</script>', response.text, re.S)
        config = json.loads(found.group(1))
        self.assertEqual(
            config["kept"],
            [{"field": "file_regulations", "id": str(kept.pk), "name": "rules.pdf", "size": PART, "note": ""}],
        )
        self.assertTrue(Path(kept.file.path).exists())

    @override_settings(EVENT_FILE_MAX_MB=1)
    def test_files_uploaded_as_picked_are_no_request_s_100_mb(self):
        # each came in a request of its own: together they are past one request's limit, and that is fine
        first, second = self._kept(), self._kept()
        self._edit(file_regulations__upload=str(first.pk), file_results__upload=str(second.pk))
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.file_regulations and self.comp.file_results)

    def test_the_day_counts_an_upload_once(self):
        kept = self._kept()
        self._edit(file_regulations__upload=str(kept.pk))
        self.assertEqual(list(EventUpload.objects.values_list("bytes", flat=True)), [PART])

    def test_a_file_sent_with_the_form_still_goes_as_before(self):
        # no script on the page: the field carries its file
        self._edit(file_regulations=_pdf("direct.pdf"))
        self.comp.refresh_from_db()
        self.assertIn("direct", self.comp.file_regulations.name)

    def test_a_new_event_takes_its_uploads_too(self):
        kept = self._kept()
        payload = {"title_ru": "Fresh race", "date_start": "2026-12-21", "file_announcement__upload": str(kept.pk)}
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("calendar_submit"), payload)
        fresh = Competition.objects.get(title_ru="Fresh race")
        self.assertTrue(fresh.file_announcement.name.startswith("competitions/announcements/"))
        self.assertFalse(PendingUpload.objects.exists())

    def test_an_upload_already_gone_from_the_disk_refuses_the_save(self):
        kept = self._kept()
        Path(kept.file.path).unlink()
        response = self._edit(file_regulations__upload=str(kept.pk))
        self.assertEqual(
            response.context["form"].non_field_errors(),
            [gettext("A file you picked is no longer kept on the site: pick it again.")],
        )
