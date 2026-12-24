"""The photo gallery: albums named like "Gran Fondo 2026", one photo picked as the album's cover.

Admins and the owner make albums, fill them and pick their covers; everybody else -- organizers
included -- looks. An album may belong to an event, and the event page links to it.
"""

import datetime
import io
import shutil
import tempfile
from pathlib import Path

from bs4 import BeautifulSoup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import override as translation_override
from PIL import Image

from accounts.models import User
from calendar_app.models import Competition
from gallery.images import THUMB_SIDE, PhotoError, process
from gallery.models import Album, Photo

MEDIA = tempfile.mkdtemp()


def _user(email, role):
    return User.objects.create_user(username=email, email=email, password="password123", role=role)


def _jpeg(name="photo.jpg", size=(1600, 1067), color="orange", exif=False):
    buffer = io.BytesIO()
    image = Image.new("RGB", size, color)
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "PhoneMaker"  # Make
        data[0x0112] = 6  # Orientation: rotate 90 CW to display
        kwargs["exif"] = data.tobytes()
    image.save(buffer, format="JPEG", **kwargs)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


@override_settings(MEDIA_ROOT=MEDIA)
class GalleryTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.organizer = _user("org@example.com", User.Role.ORGANIZER)
        self.admin = _user("admin@example.com", User.Role.ADMIN)
        self.participant = _user("rider@example.com", User.Role.PARTICIPANT)

    def _album(self, title="Changan race 2026", date=datetime.date(2026, 9, 6), **kwargs):
        kwargs.setdefault("created_by", self.admin)
        return Album.objects.create(title=title, date=date, **kwargs)

    def _photo(self, album, **kwargs):
        full, thumb, (width, height) = process(_jpeg())
        photo = Photo(album=album, width=width, height=height, **kwargs)
        photo.image.save(full.name, full, save=False)
        photo.thumbnail.save(thumb.name, thumb, save=False)
        photo.save()
        return photo


class ImageProcessingTests(GalleryTestCase):
    def test_a_camera_s_jpeg_with_its_preview_after_the_picture_is_taken(self):
        """(audit, 2026-12-24) Pillow names it MPO, and it was "not an image we can read"."""
        shot, preview = Image.new("RGB", (1600, 1067), "orange"), Image.new("RGB", (160, 106), "orange")
        file = io.BytesIO()
        shot.save(file, "MPO", save_all=True, append_images=[preview])
        self.assertEqual(Image.open(file).format, "MPO")
        original, _thumb, size = process(SimpleUploadedFile("DSC0001.JPG", file.getvalue()))
        self.assertTrue(original.name.endswith(".jpg"))
        self.assertEqual((original.read(), size), (file.getvalue(), (1600, 1067)))

    def test_the_photo_is_kept_byte_for_byte_and_gets_a_thumbnail(self):
        upload = _jpeg(size=(5000, 3000), exif=True)
        original, thumb, _size = process(upload)
        upload.seek(0)
        self.assertEqual(original.read(), upload.read())
        self.assertTrue(original.name.endswith(".jpg"))
        with Image.open(thumb) as image:
            self.assertEqual(max(image.size), THUMB_SIDE)

    def test_the_thumbnail_is_turned_upright_and_carries_no_metadata(self):
        _, thumb, size = process(_jpeg(size=(1200, 800), exif=True))
        self.assertEqual(size, (800, 1200))  # the size as shown, turned like the picture
        with Image.open(thumb) as image:
            self.assertEqual(image.size, (667, 1000))
            self.assertNotIn(0x010F, image.getexif())

    def test_a_png_keeps_its_format(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (800, 600), (255, 0, 0, 128)).save(buffer, format="PNG")
        original, thumb, size = process(SimpleUploadedFile("shot.png", buffer.getvalue(), content_type="image/png"))
        self.assertEqual(size, (800, 600))
        self.assertTrue(original.name.endswith(".png"))
        with Image.open(thumb) as image:
            self.assertEqual(image.mode, "RGB")

    def test_a_file_that_is_not_an_image_is_refused(self):
        with self.assertRaises(PhotoError):
            process(SimpleUploadedFile("notes.jpg", b"not a picture", content_type="image/jpeg"))

    def test_a_tiny_image_is_refused(self):
        with self.assertRaises(PhotoError):
            process(_jpeg(size=(100, 80)))


class PermissionTests(GalleryTestCase):
    def test_a_guest_a_participant_and_an_organizer_cannot_create_albums(self):
        response = self.client.get(reverse("gallery_album_create"))
        self.assertEqual(response.status_code, 302)
        for user in (self.participant, self.organizer):
            with self.subTest(role=str(user.role)):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("gallery_album_create")).status_code, 403)

    def test_an_organizer_cannot_change_an_album_even_one_they_created(self):
        album = self._album(created_by=self.organizer)
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.get(reverse("gallery_album_edit", args=[album.pk])).status_code, 403)

    def test_an_admin_and_the_owner_create_and_manage_every_album(self):
        owner = _user("owner@example.com", User.Role.OWNER)
        album = self._album(created_by=_user("admin2@example.com", User.Role.ADMIN))
        for user in (self.admin, owner):
            with self.subTest(role=str(user.role)):
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("gallery_album_create")).status_code, 200)
                self.assertEqual(self.client.get(reverse("gallery_album_edit", args=[album.pk])).status_code, 200)

    def test_a_participant_cannot_change_the_cover(self):
        album = self._album()
        photo = self._photo(album)
        self.client.force_login(self.participant)
        self.assertEqual(self.client.post(reverse("gallery_photo_cover", args=[photo.pk])).status_code, 403)


class CreateAlbumTests(GalleryTestCase):
    def test_an_album_takes_its_name_and_date_as_typed(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("gallery_album_create"),
            {"title_ru": "Gran Fondo 2026", "date": "2026-05-17", "photos": [_jpeg("a.jpg"), _jpeg("b.jpg")]},
        )
        album = Album.objects.get()
        self.assertRedirects(response, reverse("gallery_album_edit", args=[album.pk]))
        self.assertEqual(album.title, "Gran Fondo 2026")
        self.assertEqual(album.date, datetime.date(2026, 5, 17))
        self.assertEqual(album.photos.count(), 2)
        self.assertEqual(album.created_by, self.admin)

    def test_the_first_photo_becomes_the_cover_until_another_is_picked(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("gallery_album_create"), {"title_ru": "Road Race 2026", "date": "2026-06-01", "photos": [_jpeg()]}
        )
        album = Album.objects.get()
        self.assertEqual(album.cover, album.photos.first())

    def test_an_event_fills_an_empty_title_and_date(self):
        race = Competition.objects.create(
            title_ru="UBT Giant Time Trial", date_start=datetime.date(2026, 7, 12), status=Competition.Status.APPROVED
        )
        self.client.force_login(self.admin)
        self.client.post(reverse("gallery_album_create"), {"competition": race.pk, "title_ru": "", "date": ""})
        album = Album.objects.get()
        self.assertEqual(album.title, "UBT Giant Time Trial")
        self.assertEqual(album.date, datetime.date(2026, 7, 12))
        self.assertEqual(album.competition, race)

    def test_only_public_events_are_offered(self):
        from gallery.forms import AlbumForm

        day = datetime.date(2026, 9, 6)
        approved = Competition.Status.APPROVED
        public = Competition.objects.create(title_ru="Open race", date_start=day, status=approved)
        private = Competition.objects.create(title_ru="Club only", date_start=day, status=approved, invite_only=True)
        hidden = Competition.objects.create(title_ru="Taken down", date_start=day, status=approved, is_hidden=True)
        offered = set(AlbumForm().fields["competition"].queryset)
        self.assertIn(public, offered)
        self.assertNotIn(private, offered)
        self.assertNotIn(hidden, offered)

    def test_a_year_that_can_only_be_a_slip_is_refused(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("gallery_album_create"), {"title_ru": "Autumn", "date": "0026-10-23"})
        with translation_override("ru"):
            slip = gettext("Check the year: from 1900 to five years from today.")
        self.assertEqual(response.context["form"].errors["date"], [slip])
        self.assertFalse(Album.objects.exists())

    def test_a_typed_title_wins_over_the_event(self):
        race = Competition.objects.create(
            title_ru="Giro", date_start=datetime.date(2026, 8, 2), status=Competition.Status.APPROVED
        )
        self.client.force_login(self.admin)
        self.client.post(
            reverse("gallery_album_create"), {"competition": race.pk, "title_ru": "Giro d'Almaty", "date": ""}
        )
        self.assertEqual(Album.objects.get().title, "Giro d'Almaty")

    def test_without_a_title_or_an_event_the_form_asks_for_one(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("gallery_album_create"), {"title_ru": "", "date": "2026-06-01"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Album.objects.exists())

    def test_a_broken_file_is_reported_and_the_rest_are_kept(self):
        self.client.force_login(self.admin)
        bad = SimpleUploadedFile("broken.jpg", b"nope", content_type="image/jpeg")
        response = self.client.post(
            reverse("gallery_album_create"),
            {"title_ru": "Camp 2026", "date": "2026-03-01", "photos": [_jpeg(), bad]},
            follow=True,
        )
        self.assertEqual(Album.objects.get().photos.count(), 1)
        self.assertContains(response, "broken.jpg")

    @override_settings(GALLERY_MAX_FILES_PER_UPLOAD=2)
    def test_too_many_files_at_once_are_refused(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("gallery_album_create"),
            {"title_ru": "Big", "date": "2026-03-01", "photos": [_jpeg(), _jpeg(), _jpeg()]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Album.objects.exists())


class DiskReserveTests(GalleryTestCase):
    def test_an_upload_that_would_eat_into_the_reserve_is_refused(self):
        from unittest import mock

        album = self._album()
        self.client.force_login(self.admin)
        nearly_full = shutil._ntuple_diskusage(total=10**9, used=10**9 - 150 * 1024 * 1024, free=150 * 1024 * 1024)
        with mock.patch("cycling_site.system.shutil.disk_usage", return_value=nearly_full):
            response = self.client.post(
                reverse("gallery_album_edit", args=[album.pk]),
                {"title_ru": album.title, "date": "2026-09-06", "photos": [_jpeg()]},
            )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(album.photos.exists())
        with translation_override("ru"):
            refusal = gettext("Not enough room left on the site's disk for these photos. Ask the owner to make room.")
        self.assertContains(response, refusal.replace("'", "&#x27;"))

    def test_a_photo_whose_thumbnail_finds_no_room_is_not_kept_nor_the_ones_after_it(self):
        # the form counts the originals; their thumbnails come on top, and the disk keeps its reserve for them too
        from unittest import mock

        from gallery import actions

        album = self._album()
        before = {path for path in Path(MEDIA).rglob("*") if path.is_file()}
        files = [_jpeg("one.jpg"), _jpeg("two.jpg"), _jpeg("three.jpg")]
        # the first photo's original and thumbnail fit, and the second's original; not its thumbnail
        with mock.patch("cycling_site.storage.has_room", side_effect=[True, True, True, False]):
            saved, failed = actions.save_uploads(album, files, self.admin)
        self.assertEqual([photo.pk for photo in saved], list(album.photos.values_list("pk", flat=True)))
        self.assertEqual(len(saved), 1)
        self.assertEqual([reason.split(":")[0] for reason in failed], ["two.jpg", "three.jpg"])
        kept = {path for path in Path(MEDIA).rglob("*") if path.is_file()} - before
        self.assertEqual(kept, {Path(saved[0].image.path), Path(saved[0].thumbnail.path)})


class BatchSizeTests(GalleryTestCase):
    @override_settings(GALLERY_MAX_BATCH_MB=0)
    def test_a_batch_over_the_limit_is_refused_whole(self):
        album = self._album()
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("gallery_album_edit", args=[album.pk]),
            {"title_ru": album.title, "date": "2026-09-06", "photos": [_jpeg()]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(album.photos.exists())


class CoverTests(GalleryTestCase):
    def setUp(self):
        super().setUp()
        self.album = self._album()
        self.first = self._photo(self.album, sort_order=1)
        self.second = self._photo(self.album, sort_order=2)
        self.client.force_login(self.admin)

    def _edit(self, **data):
        payload = {"title_ru": self.album.title, "date": "2026-09-06", **data}
        return self.client.post(reverse("gallery_album_edit", args=[self.album.pk]), payload)

    def test_without_a_pick_the_first_photo_stands_in(self):
        self.assertEqual(self.album.cover_photo, self.first)

    def test_the_cover_is_picked_in_the_album_form(self):
        self._edit(cover=self.second.pk)
        self.album.refresh_from_db()
        self.assertEqual(self.album.cover, self.second)

    def test_a_refused_save_comes_back_with_what_was_ticked(self):
        answer = self._edit(date="", delete=[self.first.pk], cover=self.second.pk, photos=[_jpeg()])
        page = BeautifulSoup(answer.content, "html.parser")
        self.assertEqual([box["value"] for box in page.select("input[name=delete][checked]")], [str(self.first.pk)])
        self.assertEqual([box["value"] for box in page.select("input[name=cover][checked]")], [str(self.second.pk)])
        with translation_override("ru"):
            again = gettext("Choose the photos again: a page that comes back does not keep them.")
        self.assertIn(again, page.text)
        self.assertNotIn(again, self.client.get(reverse("gallery_album_edit", args=[self.album.pk])).content.decode())

    def test_the_cover_is_picked_from_the_photo_page(self):
        self.client.post(reverse("gallery_photo_cover", args=[self.second.pk]))
        self.album.refresh_from_db()
        self.assertEqual(self.album.cover, self.second)

    def test_a_photo_of_another_album_cannot_become_the_cover(self):
        other = self._photo(self._album("Other"))
        self._edit(cover=other.pk)
        self.album.refresh_from_db()
        self.assertNotEqual(self.album.cover_id, other.pk)

    def test_deleting_the_cover_hands_it_to_the_next_photo(self):
        self.album.cover = self.first
        self.album.save()
        self._edit(delete=[self.first.pk], cover=self.first.pk)
        self.album.refresh_from_db()
        self.assertEqual(self.album.cover, self.second)

    def test_a_deleted_photo_takes_its_files_with_it(self):
        paths = [Path(self.first.image.path), Path(self.first.thumbnail.path)]
        self._edit(delete=[self.first.pk])
        for path in paths:
            self.assertFalse(path.exists(), path)

    def test_the_cover_is_what_a_shared_link_shows(self):
        self.album.cover = self.second
        self.album.save()
        html = self.client.get(self.album.get_absolute_url()).content.decode()
        # The thumbnail: an original of many megabytes is more than a messenger takes for a preview.
        self.assertIn(f'property="og:image" content="http://testserver{self.second.thumbnail.url}"', html)
        self.assertNotIn(self.second.image.url, html)

    def test_a_photo_link_shows_its_thumbnail_in_a_chat(self):
        html = self.client.get(self.second.get_absolute_url()).content.decode()
        self.assertIn(f'property="og:image" content="http://testserver{self.second.thumbnail.url}"', html)


class GalleryPageTests(GalleryTestCase):
    def test_the_gallery_lists_every_album_newest_first(self):
        self._album("Old ride 2025", datetime.date(2025, 6, 1))
        self._album("Changan race 2026", datetime.date(2026, 9, 6))
        self._album("Gran Fondo 2026", datetime.date(2026, 5, 17))
        html = self.client.get(reverse("gallery_index")).content.decode()
        positions = [html.index(title) for title in ("Changan race 2026", "Gran Fondo 2026", "Old ride 2025")]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn('class="gallery-tab', html)  # a list of albums, not one album with tabs

    def test_an_albums_page_has_the_newest_others_as_tabs_and_leads_back_to_the_gallery(self):
        self._album("Gran Fondo 2026", datetime.date(2026, 5, 17))
        album = self._album("Changan race 2026", datetime.date(2026, 9, 6))
        response = self.client.get(album.get_absolute_url())
        self.assertContains(response, 'class="gallery-tab active"')
        self.assertContains(response, "Gran Fondo 2026")
        self.assertContains(response, f'class="gallery-tab gallery-tab-more" href="{reverse("gallery_index")}"')

    def test_the_lists_former_address_redirects_to_the_gallery_keeping_its_page(self):
        response = self.client.get(reverse("gallery_albums") + "?page=2")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], reverse("gallery_index") + "?page=2")
        self.assertRedirects(self.client.get(reverse("gallery_albums")), reverse("gallery_index"), 301)

    def test_an_empty_gallery_says_so(self):
        response = self.client.get(reverse("gallery_index"))
        self.assertEqual(response.status_code, 200)

    def test_a_hidden_album_is_not_shown_to_readers(self):
        album = self._album("Draft 2026", is_hidden=True)
        self.assertEqual(self.client.get(album.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("gallery_index")), "Draft 2026")
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(album.get_absolute_url()).status_code, 200)
        self.assertContains(self.client.get(reverse("gallery_index")), "Draft 2026")

    def test_a_hidden_album_offers_no_share_button(self):
        album = self._album(is_hidden=True)
        photo = self._photo(album)
        self.client.force_login(self.admin)
        self.assertNotContains(self.client.get(photo.get_absolute_url()), "share-btn")

    def test_a_photo_page_steps_through_the_album(self):
        album = self._album()
        first, second = self._photo(album, sort_order=1), self._photo(album, sort_order=2)
        html = self.client.get(first.get_absolute_url()).content.decode()
        self.assertIn(reverse("gallery_photo", args=[second.pk]), html)
        self.assertIn("1 / 2", html)

    def test_the_albums_page_shows_each_cover(self):
        album = self._album()
        self._photo(album)
        chosen = self._photo(album)
        album.cover = chosen
        album.save()
        self.assertContains(self.client.get(reverse("gallery_index")), chosen.thumbnail.url)

    def test_deleting_an_album_removes_it_and_its_photos(self):
        album = self._album()
        photo = self._photo(album)
        path = Path(photo.image.path)
        self.client.force_login(self.admin)
        self.client.post(reverse("gallery_album_delete", args=[album.pk]))
        self.assertFalse(Album.objects.exists())
        self.assertFalse(path.exists())


class EventLinkTests(GalleryTestCase):
    def test_curated_albums_share_the_event_photo_entry_and_keep_their_visibility(self):
        race = Competition.objects.create(
            title_ru="Gran Fondo", date_start=datetime.date(2026, 5, 17), status=Competition.Status.APPROVED
        )
        public = self._album("Gran Fondo 2026", competition=race)
        hidden = self._album("Gran Fondo draft", competition=race, is_hidden=True)
        html = self.client.get(race.get_absolute_url()).content.decode()
        self.assertNotIn(public.get_absolute_url(), html)
        self.assertNotIn(hidden.get_absolute_url(), html)
        overview = reverse("event_photos:event", args=[race.pk])
        self.assertIn(overview, html)
        html = self.client.get(overview).content.decode()
        self.assertIn(public.get_absolute_url(), html)
        self.assertNotIn(hidden.get_absolute_url(), html)

    def test_an_event_without_albums_has_no_album_block(self):
        race = Competition.objects.create(
            title_ru="Quiet race", date_start=datetime.date(2026, 5, 17), status=Competition.Status.APPROVED
        )
        self.assertNotContains(self.client.get(race.get_absolute_url()), "competition-albums")


class NavigationAndSitemapTests(GalleryTestCase):
    def test_every_page_links_the_gallery(self):
        html = self.client.get(reverse("calendar")).content.decode()
        self.assertIn(reverse("gallery_index"), html)

    def test_public_albums_are_in_the_sitemap_and_hidden_ones_are_not(self):
        public = self._album("Public 2026")
        hidden = self._album("Hidden 2026", is_hidden=True)
        self._photo(public)
        self._photo(hidden)
        body = self.client.get(reverse("sitemap_section", args=["gallery"])).content.decode()
        self.assertIn(public.get_absolute_url(), body)
        self.assertNotIn(hidden.get_absolute_url(), body)

    def test_an_album_without_photos_is_not_in_the_sitemap(self):
        empty = self._album(title="Still empty")
        self.assertNotIn(empty.get_absolute_url(), self.client.get("/sitemap-gallery.xml").content.decode())

    def test_the_gallery_strings_are_translated(self):
        for locale in ("ru", "kk"):
            with translation_override(locale):
                for msgid in (
                    "Gallery",
                    "Cover photo",
                    "Make cover",
                    "New album",
                    "View more",
                    "No linked event",
                    "Remove event",
                    "Searching events...",
                    "No events found.",
                    "More matches. Refine the search.",
                    "Could not load events. Try again.",
                ):
                    self.assertNotEqual(gettext(msgid), msgid, f"{msgid!r} in {locale}")
