"""An event's files kept from before are said and removed as a file uploaded on the page is (the maintainer,
2026-12-03): "Uploaded: its name, its size" with "Remove" under its field, which the save carries out
(``<field>-clear``, calendar_app.forms.RemovableFileInput); a saved material goes by its own "x", like a new row."""

from pathlib import Path

from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils.translation import gettext

from calendar_app.models import CompetitionMaterial
from tests.test_event_files_cleanup import PART, EventFilesTestCase, _pdf

CLEAR = "file_announcement-clear"


class KeptEventFileTests(EventFilesTestCase):
    def test_the_edit_page_says_a_kept_file_as_one_uploaded_with_its_own_remove(self):
        page = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        name = Path(self.comp.file_announcement.name).name
        link = f'<a href="{self.comp.file_announcement.url}" target="_blank" rel="noopener">{name}</a>'
        self.assertContains(page, link, html=True)
        self.assertContains(page, f'<input type="hidden" name="{CLEAR}" value="">', html=True)
        self.assertContains(page, 'class="btn btn-link btn-sm p-0 kept-remove"')
        self.assertNotContains(page, gettext("Current file"))
        self.assertEqual(page.content.decode().count(f'name="{CLEAR}"'), 1)  # Django's own box is not drawn

    def test_a_small_file_is_not_said_to_be_zero(self):
        # "0.0 MB" is what a file lost from the disk would read (audit, 2026-12-24)
        self.comp.file_regulations.save("small.pdf", ContentFile(b"%PDF-1.4 " + b"0" * 11_262))
        file = self.comp.file_regulations
        name = Path(file.name).name
        said = gettext("Uploaded: %(name)s, %(size)s KB") % {
            "name": f'<a href="{file.url}" target="_blank" rel="noopener">{name}</a>',
            "size": "11,0",
        }
        self.assertContains(self.client.get(reverse("competition_edit", args=[self.comp.pk])), said)

    def test_a_kept_file_removed_leaves_the_event_and_the_disk(self):
        old = Path(self.comp.file_announcement.path)
        self._edit(**{CLEAR: "on"})
        self.comp.refresh_from_db()
        self.assertFalse(self.comp.file_announcement)
        self.assertFalse(old.exists())

    def test_a_kept_file_left_alone_stays(self):
        kept = Path(self.comp.file_announcement.path)
        self._edit(**{CLEAR: ""})
        self.comp.refresh_from_db()
        self.assertEqual(Path(self.comp.file_announcement.path), kept)

    def test_a_form_sent_back_keeps_the_file_and_still_says_it_goes(self):
        kept = Path(self.comp.file_announcement.path)
        page = self._edit(title_ru="", **{CLEAR: "on"})
        self.assertEqual(page.status_code, 200)
        self.assertTrue(kept.exists())
        self.assertContains(page, f'<input type="hidden" name="{CLEAR}" value="on">', html=True)
        self.assertContains(page, "kept-file small mt-1 kept-gone")

    def test_a_file_removed_makes_room_under_a_participant_s_cap(self):
        # the cap is 1 MB: the kept 0.6 MB and a new 0.6 MB are past it, the new one alone is not
        refused = self._edit({"file_regulations": _pdf("rules.pdf")})
        self.assertEqual(refused.status_code, 200)
        self._edit({"file_regulations": _pdf("rules.pdf")}, **{CLEAR: "on"})
        self.comp.refresh_from_db()
        self.assertFalse(self.comp.file_announcement)
        self.assertTrue(self.comp.file_regulations)


class KeptMaterialFileTests(EventFilesTestCase):
    def setUp(self):
        super().setUp()
        self.material = CompetitionMaterial.objects.create(competition=self.comp, title="Results", order=0)
        self.material.file.save("results.pdf", ContentFile(b"%PDF-1.4 " + b"0" * PART))

    def _row(self, **fields):
        return [{"id": str(self.material.pk), "title": "Results", "url": "", **fields}]

    def test_a_material_s_file_removed_wants_a_link_or_another_file(self):
        kept = Path(self.material.file.path)
        page = self._edit(materials=self._row(**{"file-clear": "on"}))
        self.assertContains(page, gettext("Add a link or a file to this material."))
        self.assertTrue(kept.exists())

    def test_a_material_s_file_removed_for_a_link_leaves_the_disk(self):
        kept = Path(self.material.file.path)
        self._edit(materials=self._row(url="https://example.com/results", **{"file-clear": "on"}))
        self.material.refresh_from_db()
        self.assertEqual((self.material.url, self.material.file.name), ("https://example.com/results", ""))
        self.assertFalse(kept.exists())

    def test_a_saved_material_goes_by_its_hidden_delete_box(self):
        page = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        hidden = '<input type="hidden" name="materials-0-DELETE" id="id_materials-0-DELETE">'
        self.assertContains(page, hidden, html=True)
        self.assertNotContains(page, 'type="checkbox" name="materials-0-DELETE"')
        kept = Path(self.material.file.path)
        self._edit(materials=self._row(DELETE="on"))
        self.assertFalse(CompetitionMaterial.objects.filter(pk=self.material.pk).exists())
        self.assertFalse(kept.exists())
