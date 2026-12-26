"""An event's additional materials as files: uploaded on the edit page, opened from the event's page, let go."""

import datetime
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext

from accounts.models import User
from calendar_app.models import Competition, CompetitionMaterial

MEDIA = tempfile.mkdtemp(prefix="material-files-")


def _pdf(name="results.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 results", content_type="application/pdf")


@override_settings(MEDIA_ROOT=MEDIA)
class MaterialFileTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        # the least-privileged person who may edit the event: its author, a participant
        self.author = User.objects.create_user(
            username="mat-author", email="mat-author@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        self.comp = Competition.objects.create(
            title_ru="Race with files",
            date_start=datetime.date(2026, 7, 1),
            status=Competition.Status.APPROVED,
            submitted_by=self.author,
        )
        self.client.force_login(self.author)

    def _post(self, row, *, saved=None):
        payload = {
            "title_ru": "Race with files",
            "date_start": "2026-07-01",
            "materials-TOTAL_FORMS": "1",
            "materials-INITIAL_FORMS": "1" if saved else "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
        }
        if saved:
            payload["materials-0-id"] = str(saved.pk)
        payload.update({f"materials-0-{field}": value for field, value in row.items()})
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("competition_edit", args=[self.comp.pk]), payload)

    def _saved_with_file(self):
        self._post({"title": "Results", "url": "", "file": _pdf()})
        return self.comp.materials.get()

    def test_a_file_uploaded_with_a_name_is_a_button_on_the_event_s_page(self):
        material = self._saved_with_file()
        self.assertEqual(material.url, "")
        self.assertTrue(Path(material.file.path).is_file())
        page = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertContains(page, f'href="{material.file.url}"')
        self.assertTrue(material.file.url.startswith("/media/competitions/materials/"))

    def test_a_file_past_the_old_ten_mb_is_kept(self):
        # each file an event keeps may be up to EVENT_FILE_MAX_MB, 100 MB (the maintainer, 2026-12-02)
        content = b"%PDF-1.4 " + b"0" * (11 * 1024 * 1024)
        upload = SimpleUploadedFile("film.pdf", content, content_type="application/pdf")
        self._post({"title": "Briefing", "url": "", "file": upload})
        self.assertTrue(self.comp.materials.get().file.name.endswith(".pdf"))

    @override_settings(EVENT_FILE_MAX_MB=1)
    def test_a_file_past_the_limit_is_refused_naming_it(self):
        upload = SimpleUploadedFile("big.pdf", b"%PDF-1.4 " + b"0" * (1024 * 1024), content_type="application/pdf")
        response = self._post({"title": "Big", "url": "", "file": upload})
        self.assertFalse(self.comp.materials.exists())
        self.assertEqual(
            response.context["material_formset"].errors[0]["file"],
            [gettext("File size must not exceed %(size)s MB.") % {"size": 1}],
        )

    @override_settings(EVENT_FILE_MAX_MB=1)
    def test_the_files_of_one_save_past_the_limit_together_are_refused(self):
        # each fits alone; one request carries them all, and Cloudflare refuses one over 100 MB
        payload = {
            "title_ru": "Race with files",
            "date_start": "2026-07-01",
            "materials-TOTAL_FORMS": "2",
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
        }
        for row in range(2):
            payload |= {
                f"materials-{row}-title": f"Part {row}",
                f"materials-{row}-url": "",
                f"materials-{row}-file": SimpleUploadedFile(
                    f"part{row}.pdf", b"%PDF-1.4 " + b"0" * 600_000, content_type="application/pdf"
                ),
            }
        response = self.client.post(reverse("competition_edit", args=[self.comp.pk]), payload)
        self.assertFalse(self.comp.materials.exists())
        message = gettext(
            "The files of one save may take at most %(size)s MB together. Save the larger ones in a few goes."
        ) % {"size": 1}
        self.assertEqual(response.context["form"].non_field_errors(), [message])

    def test_the_materials_say_how_large_a_file_may_be(self):
        page = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        self.assertContains(page, gettext("A name and a link or a file up to %(size)s MB.") % {"size": 100})

    def test_a_presentation_is_a_material_too(self):
        upload = SimpleUploadedFile("talk.pptx", b"PK\x03\x04 slides", content_type="application/octet-stream")
        self._post({"title": "Briefing", "url": "", "file": upload})
        self.assertTrue(self.comp.materials.get().file.name.endswith(".pptx"))

    def test_a_file_of_a_kind_the_site_does_not_keep_is_refused(self):
        upload = SimpleUploadedFile("tool.exe", b"MZ", content_type="application/octet-stream")
        response = self._post({"title": "Tool", "url": "", "file": upload})
        self.assertFalse(self.comp.materials.exists())
        self.assertTrue(response.context["material_formset"].errors[0]["file"])

    def test_a_file_that_would_take_the_disk_s_last_reserve_is_refused(self):
        reserve = 200 * 1024 * 1024
        with (
            override_settings(MEDIA_DISK_RESERVE_MB=200),
            mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=reserve + 10)),
        ):
            response = self._post({"title": "Results", "url": "", "file": _pdf()})
        self.assertFalse(self.comp.materials.exists())
        self.assertEqual(
            response.context["material_formset"].errors[0]["file"],
            [gettext("The site's disk is nearly full: the file cannot be kept now.")],
        )

    def test_a_name_without_a_link_or_a_file_is_refused(self):
        response = self._post({"title": "Nothing", "url": ""})
        self.assertFalse(self.comp.materials.exists())
        self.assertEqual(
            response.context["material_formset"].errors[0]["url"], [gettext("Add a link or a file to this material.")]
        )

    def test_a_file_uploaded_on_a_link_s_row_takes_its_place(self):
        link = CompetitionMaterial.objects.create(competition=self.comp, title="Photos", url="https://photos.example/a")
        self._post({"title": "Photos", "url": "https://photos.example/a", "file": _pdf("photos.pdf")}, saved=link)
        link.refresh_from_db()
        self.assertEqual(link.url, "")
        self.assertEqual(link.href, link.file.url)

    def test_a_row_saved_again_without_a_new_file_keeps_its_file(self):
        material = self._saved_with_file()
        self._post({"title": "Final results", "url": ""}, saved=material)
        renamed = self.comp.materials.get()
        self.assertEqual((renamed.title, renamed.file.name), ("Final results", material.file.name))
        self.assertTrue(Path(renamed.file.path).is_file())

    def test_a_link_given_on_a_file_s_row_lets_the_file_go_from_the_disk(self):
        material = self._saved_with_file()
        path = Path(material.file.path)
        self._post({"title": "Results", "url": "https://results.example/1"}, saved=material)
        material.refresh_from_db()
        self.assertEqual((material.url, material.file.name), ("https://results.example/1", ""))
        self.assertFalse(path.exists())

    def test_a_new_file_on_a_file_s_row_lets_the_old_one_go(self):
        material = self._saved_with_file()
        old = Path(material.file.path)
        self._post({"title": "Results", "url": "", "file": _pdf("final.pdf")}, saved=material)
        material.refresh_from_db()
        self.assertTrue(Path(material.file.path).is_file())
        self.assertFalse(old.exists())

    def test_removing_a_file_s_row_deletes_its_file(self):
        material = self._saved_with_file()
        path = Path(material.file.path)
        self._post({"title": "Results", "url": "", "DELETE": "on"}, saved=material)
        self.assertFalse(self.comp.materials.exists())
        self.assertFalse(path.exists())


@override_settings(MEDIA_ROOT=MEDIA)
class MaterialsOfANewEventTests(TestCase):
    """(the maintainer, 2026-12-26) added on the edit page alone, and the new event's form did not say so."""

    def setUp(self):
        self.author = User.objects.create_user(
            username="mat-new", email="mat-new@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        self.client.force_login(self.author)

    def _post(self, *rows, **fields):
        payload = {
            "title_ru": "New race",
            "date_start": (datetime.date.today() + datetime.timedelta(days=30)).isoformat(),
            "materials-TOTAL_FORMS": str(len(rows)),
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
            **fields,
        }
        for index, row in enumerate(rows):
            payload |= {f"materials-{index}-{field}": value for field, value in row.items()}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("calendar_submit"), payload)

    def test_the_new_events_form_saves_them_in_their_order(self):
        link = {"title": "Photos", "url": "https://photos.example/album"}
        self._post(link, {"title": "", "url": ""}, {"title": "Results", "url": "", "file": _pdf()})
        event = Competition.objects.get(title_ru="New race")
        photos, results = event.materials.order_by("order")
        self.assertEqual((photos.title, photos.url, results.title), ("Photos", link["url"], "Results"))
        self.assertTrue(Path(results.file.path).exists())
        self.assertContains(self.client.get(event.get_absolute_url()), "https://photos.example/album")

    def test_a_form_sent_back_holds_its_rows_and_saves_nothing(self):
        photos = {"title": "Photos of the race", "url": "https://photos.example/album"}
        for rows, fields in (
            ((photos, {"title": "Nameless in part", "url": ""}), {}),  # a row half filled
            ((photos,), {"title_ru": ""}),  # another field's mistake
        ):
            response = self._post(*rows, **fields)
            self.assertContains(response, 'value="Photos of the race"')
            self.assertContains(response, 'value="https://photos.example/album"')
            self.assertFalse(Competition.objects.exists())

    def test_a_form_sent_back_names_no_upload_of_its_own_as_a_file_kept_from_before(self):
        """(#766 review) "Uploaded: results.pdf, 0.0 MB" came up as the upload was removed, its link leading nowhere."""
        results = {"title": "Results", "url": "", "file": _pdf()}
        late = (datetime.date.today() + datetime.timedelta(days=40)).isoformat()
        for fields in ({"title_ru": ""}, {"registration_enabled": "on", "registration_deadline": f"{late}T10:00"}):
            response = self._post(results, **fields)
            self.assertContains(response, 'value="Results"')
            self.assertNotContains(response, 'data-field="materials-0-file"')
            self.assertFalse(Competition.objects.exists())


class MaterialInAdminTests(TestCase):
    def test_the_admin_refuses_a_material_without_a_link_or_a_file(self):
        from calendar_app.admin import CompetitionMaterialInline

        form_class = CompetitionMaterialInline.form
        form = form_class(data={"title": "Nothing", "url": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("url", form.errors)


class PresentationsAndTextInEveryFileFieldTests(TestCase):
    def test_every_file_field_of_the_event_takes_presentations_and_plain_text(self):
        from calendar_app.forms import validate_document

        for ext in ("ppt", "pptx", "pps", "ppsx", "odp", "key", "txt", "md"):
            with self.subTest(ext=ext):
                upload = SimpleUploadedFile(f"talk.{ext}", b"slides", content_type="application/octet-stream")
                self.assertIs(validate_document(upload), upload)
