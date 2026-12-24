"""Event photos from an indexed Dropbox folder (issue #349): the index check, the import, the bibs a
start list assigns, and the participants' own marks. No test reaches Dropbox: FakeAdapter stands in."""

import datetime
import hashlib
import json
import re
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path
from typing import ClassVar
from unittest import mock

from django.conf import settings
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from calendar_app.models import Competition
from event_photos import actions, bindings
from event_photos import index as index_module
from event_photos.dropbox import DropboxError
from event_photos.models import (
    BibObservation,
    DeclaredBib,
    ExternalAlbum,
    IndexedPhoto,
    IssuedBib,
    IssuedBibEvent,
    PhotoDecision,
    PhotoDecisionEvent,
)
from event_photos.templatetags.event_photos_tags import photos_in
from registrations.models import CompetitionRegistration
from tests.language_urls import in_language

EXAMPLE = Path(settings.BASE_DIR) / "specs" / "349-external-photo-albums" / "examples" / "photo-index.v1.json"
FOLDER = "https://www.dropbox.com/scl/fo/abc123/DEF456?rlkey=k&st=s"
MEDIA = tempfile.mkdtemp()


class FakeAdapter:
    files: ClassVar[dict[str, bytes]] = {}
    thumbnails_served = 0
    links_asked = 0

    def read_file(self, folder_url, path, limit=None):
        from event_photos.dropbox import DropboxError

        if path not in self.files:
            raise DropboxError("not-found")
        if limit is not None and len(self.files[path]) > limit:
            raise DropboxError("too-large")
        return self.files[path]

    def thumbnail(self, folder_url, path):
        FakeAdapter.thumbnails_served += 1
        return b"jpeg:" + path.encode()

    def file_url(self, folder_url, path):
        FakeAdapter.links_asked += 1
        return f"https://www.dropbox.com/scl/fo/abc123/AK{len(path)}/{path}?rlkey=k&dl=0"


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _photo(n: int, bibs=(), *, content="v1", state="processed"):
    original = _sha(f"photo-{n}-{content}")
    return {
        "id": str(uuid.UUID(int=n + 1)),
        "original": {"path": f"IMG_{n:04d}.jpg", "sha256": original, "bytes": 1000 + n, "media_type": "image/jpeg"},
        "processing_state": state,
        "bibs": [
            {"value": b, "state": s, "method": m, **({"content_sha256": original} if m == "manual" else {})}
            for b, s, m in bibs
        ],
    }


ALBUM = uuid.UUID(int=999)


def _index(photos, *, revision=1, album=ALBUM, removed=(), complete=True) -> bytes:
    return json.dumps(
        {
            "schema_version": 1,
            "album_id": str(album),
            "revision": revision,
            "generated_at": "2026-10-26T00:00:00Z",
            "producer": {"name": "test", "version": "0"},
            "bib_normalization": "trim-nfc-exact-v1",
            "processing": {"inventory_complete": complete, "complete": complete, "total": len(photos), "processed": 0},
            "photos": photos,
            "removed_photo_ids": [str(uuid.UUID(int=n + 1)) for n in removed],
        }
    ).encode()


class AdapterTests(TestCase):
    @override_settings(DROPBOX_APP_KEY="k", DROPBOX_APP_SECRET="s")
    def test_a_files_own_address_is_asked_for_and_must_lie_inside_the_folder(self):
        from event_photos.dropbox import DropboxAdapter, DropboxError

        def answer(url, body=None):
            response = mock.MagicMock(status_code=200)
            response.iter_content.return_value = [body or json.dumps({".tag": "file", "url": url}).encode()]
            response.__enter__.return_value = response
            return response

        inside = "https://www.dropbox.com/scl/fo/abc123/AKfile/a.jpg?rlkey=k&dl=0"
        with mock.patch("event_photos.dropbox.requests.post", return_value=answer(inside)) as post:
            self.assertEqual(DropboxAdapter().file_url(FOLDER, "a.jpg"), inside)
        self.assertEqual(post.call_args.args[0], "https://api.dropboxapi.com/2/sharing/get_shared_link_metadata")
        self.assertEqual(post.call_args.kwargs["json"], {"url": FOLDER, "path": "/a.jpg"})
        for elsewhere in ("https://example.com/a.jpg", "https://www.dropbox.com/scl/fo/other/AKfile/a.jpg?rlkey=x", ""):
            with (
                self.subTest(elsewhere),
                mock.patch("event_photos.dropbox.requests.post", return_value=answer(elsewhere)),
            ):
                with self.assertRaises(DropboxError):
                    DropboxAdapter().file_url(FOLDER, "a.jpg")
        # an answer that is not the metadata it should be counts as Dropbox being unavailable
        for body in (b"<html>", b"[]", b'{"name": "a.jpg"}', b'{"url": 7}'):
            with self.subTest(body), mock.patch("event_photos.dropbox.requests.post", return_value=answer("", body)):
                with self.assertRaises(DropboxError):
                    DropboxAdapter().file_url(FOLDER, "a.jpg")

    @override_settings(DROPBOX_APP_KEY="k", DROPBOX_APP_SECRET="s")
    def test_thumbnail_requests_have_a_shorter_timeout_than_index_imports(self):
        from event_photos.dropbox import DropboxAdapter

        response = mock.MagicMock(status_code=200)
        response.iter_content.return_value = [b"jpeg"]
        response.__enter__.return_value = response
        with mock.patch("event_photos.dropbox.requests.post", return_value=response) as post:
            DropboxAdapter().thumbnail(FOLDER, "a.jpg")
            self.assertEqual(post.call_args.kwargs["timeout"], (3.05, 5))
            DropboxAdapter().read_file(FOLDER, "photo-index.v1.json")
            self.assertEqual(post.call_args.kwargs["timeout"], 20)

    @override_settings(DROPBOX_APP_KEY="k", DROPBOX_APP_SECRET="s", PHOTO_INDEX_MAX_BYTES=5_000_000)
    def test_an_oversized_index_is_abandoned_without_reading_the_rest(self):
        from event_photos.dropbox import DropboxAdapter, DropboxError

        served = []

        def chunks(size):
            for _ in range(200):  # 200 x 64 KB = 13 MB on offer, no Content-Length
                served.append(size)
                yield b"x" * size

        response = mock.MagicMock(status_code=200, headers={})
        response.iter_content.side_effect = chunks
        response.__enter__.return_value = response
        with mock.patch("event_photos.dropbox.requests.post", return_value=response) as post:
            with self.assertRaisesRegex(DropboxError, "too-large"):
                DropboxAdapter().read_file(FOLDER, "photo-index.v1.json")
        self.assertTrue(post.call_args.kwargs["stream"])
        self.assertLess(sum(served), 5_200_000)
        response.__exit__.assert_called_once()


class IndexCheckTests(TestCase):
    def test_camera_originals_need_a_web_preview_and_keep_their_original_path(self):
        for mime, suffix in (
            ("image/heic", "heic"),
            ("image/heif", "heif"),
            ("image/tiff", "tiff"),
            ("image/bmp", "bmp"),
            ("image/gif", "gif"),
            ("image/avif", "avif"),
        ):
            with self.subTest(mime=mime):
                photo = _photo(1, [("12", "accepted", "ocr")])
                photo["original"].update(path=f"phone.{suffix}", media_type=mime)
                with self.assertRaises(index_module.IndexValidationError):
                    index_module.parse(_index([photo]), "0" * 64)
                photo["preview"] = {
                    "path": "_previews/phone.jpg",
                    "sha256": "a" * 64,
                    "bytes": 200,
                    "media_type": "image/jpeg",
                }
                parsed = index_module.parse(_index([photo]), "0" * 64)
                self.assertEqual(parsed.photos[0].original_path, f"phone.{suffix}")
                self.assertEqual(parsed.photos[0].preview_path, "_previews/phone.jpg")
                photo["preview"]["media_type"] = mime
                with self.assertRaises(index_module.IndexValidationError):
                    index_module.parse(_index([photo]), "0" * 64)

    def _parse(self, raw):
        return index_module.parse(raw, hashlib.sha256(raw).hexdigest())

    def test_the_specification_example_passes(self):
        parsed = self._parse(EXAMPLE.read_bytes())
        self.assertEqual(parsed.photos[0].bibs[0].value, "00120")  # leading zeroes kept

    def test_a_bib_is_trimmed_but_otherwise_kept_as_written(self):
        parsed = self._parse(_index([_photo(1, [(" 07A ", "accepted", "ocr")])]))
        self.assertEqual(parsed.photos[0].bibs[0].value, "07A")

    def test_a_manual_mark_must_name_the_bytes_it_was_made_on(self):
        photo = _photo(1, [("12", "accepted", "manual")])
        photo["bibs"][0]["content_sha256"] = "0" * 64
        with self.assertRaisesRegex(index_module.IndexValidationError, "content_sha256"):
            self._parse(_index([photo]))

    def test_an_appearance_match_cannot_be_accepted_by_the_producer(self):
        with self.assertRaisesRegex(index_module.IndexValidationError, "always a candidate"):
            self._parse(_index([_photo(1, [("12", "accepted", "appearance")])]))

    def test_paths_that_leave_the_folder_are_refused(self):
        for bad in ("../x.jpg", "/abs.jpg", "a//b.jpg", "https://evil/x.jpg", "a\\b.jpg"):
            photo = _photo(1)
            photo["original"]["path"] = bad
            with self.subTest(bad), self.assertRaisesRegex(index_module.IndexValidationError, "original.path"):
                self._parse(_index([photo]))

    def test_the_downloadable_example_passes_the_check(self):
        from event_photos.index import SAMPLE

        self.assertEqual(len(self._parse(SAMPLE.encode()).photos), 1)

    def test_a_provider_hash_is_not_a_sha256(self):
        photo = _photo(1)
        photo["original"]["sha256"] = "ABC"
        with self.assertRaisesRegex(index_module.IndexValidationError, "SHA-256"):
            self._parse(_index([photo]))

    @override_settings(PHOTO_INDEX_MAX_PHOTOS=2)
    def test_too_many_photos_names_the_limit(self):
        with self.assertRaisesRegex(index_module.IndexValidationError, "more than 2 photos"):
            self._parse(_index([_photo(n) for n in range(3)]))

    def test_a_successor_must_keep_or_tombstone_every_live_photo(self):
        live = {uuid.UUID(int=n + 1) for n in range(100)}
        partial = self._parse(_index([_photo(n) for n in range(50)], revision=2, complete=False))
        with self.assertRaisesRegex(index_module.IndexValidationError, "50 photo"):
            index_module.check_successor(partial, revision=1, sha256="x", live=live)
        tombstoned = self._parse(_index([_photo(n) for n in range(50)], revision=2, removed=range(50, 100)))
        self.assertTrue(index_module.check_successor(tombstoned, revision=1, sha256="x", live=live))

    def test_an_incomplete_scan_cannot_remove_a_published_photo(self):
        live = {uuid.UUID(int=n + 1) for n in range(2)}
        partial = self._parse(_index([_photo(0)], revision=2, removed=[1], complete=False))
        with self.assertRaisesRegex(index_module.IndexValidationError, "incomplete scan"):
            index_module.check_successor(partial, revision=1, sha256="x", live=live)

    def test_revisions_only_move_forward(self):
        parsed = self._parse(_index([_photo(1)], revision=3))
        with self.assertRaisesRegex(index_module.IndexValidationError, "older"):
            index_module.check_successor(parsed, revision=4, sha256="x", live=set())
        self.assertFalse(index_module.check_successor(parsed, revision=3, sha256=parsed.sha256, live=set()))
        with self.assertRaisesRegex(index_module.IndexValidationError, "different index"):
            index_module.check_successor(parsed, revision=3, sha256="other", live=set())


@override_settings(EVENT_PHOTOS_ADAPTER="tests.test_event_photos.FakeAdapter", MEDIA_ROOT=MEDIA)
class EventPhotosTestCase(TestCase):
    def setUp(self):
        FakeAdapter.files = {}
        FakeAdapter.thumbnails_served = 0
        FakeAdapter.links_asked = 0
        self.race = Competition.objects.create(
            title_ru="Alatau XCO", date_start=datetime.date(2026, 10, 11), status=Competition.Status.APPROVED
        )
        self.album = ExternalAlbum.objects.create(competition=self.race, folder_url=FOLDER, title="Folder A")

    def _publish(self, raw, album=None):
        FakeAdapter.files[actions.INDEX_FILE] = raw
        return actions.import_album(album or self.album, None)

    def _registration(self, last="Ivanov"):
        return CompetitionRegistration.objects.create(
            competition=self.race, first_name="Ivan", last_name=last, birth_date=datetime.date(1990, 1, 1), gender="M"
        )

    def _bib(self, registration, bib):
        return IssuedBib.objects.create(competition=self.race, registration=registration, bib=bib)


class ImportTests(EventPhotosTestCase):
    def test_an_import_publishes_the_photos_and_their_bibs(self):
        self.assertTrue(self._publish(_index([_photo(1, [("12", "accepted", "ocr")]), _photo(2)])))
        self.album.refresh_from_db()
        self.assertEqual((self.album.photo_count, self.album.revision, self.album.last_error), (2, 1, ""))
        self.assertEqual(IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=2)).bibs.get().value, "12")

    def test_the_same_snapshot_twice_changes_nothing(self):
        raw = _index([_photo(1)])
        self._publish(raw)
        self.assertFalse(self._publish(raw))

    def test_a_good_read_forgets_the_failure_before_it_even_with_nothing_new(self):
        raw = _index([_photo(1)])
        self._publish(raw)
        FakeAdapter.files = {}
        with self.assertRaises(actions.ImportFailedError):
            actions.import_album(self.album, None)
        self.assertFalse(self._publish(raw))
        self.album.refresh_from_db()
        self.assertEqual(self.album.last_error, "")

    def test_an_incomplete_index_never_takes_photos_away(self):
        self._publish(_index([_photo(n) for n in range(100)]))
        with self.assertRaises(actions.ImportFailedError):
            self._publish(_index([_photo(n) for n in range(50)], revision=2, complete=False))
        self.album.refresh_from_db()
        self.assertEqual(IndexedPhoto.objects.filter(album=self.album, in_index=True).count(), 100)
        self.assertIn("missing without being listed", self.album.last_error)

    def test_a_removed_photo_keeps_its_marks_and_comes_back_with_them(self):
        reg = self._registration()
        self._publish(_index([_photo(1), _photo(2)]))
        photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=3))  # _photo(2)
        actions.decide(reg, photo, PhotoDecision.State.ME, None)
        self._publish(_index([_photo(1)], revision=2, removed=[2]))
        photo.refresh_from_db()
        self.assertFalse(photo.in_index)
        self._publish(_index([_photo(1), _photo(2)], revision=3))
        photo.refresh_from_db()
        self.assertTrue(photo.in_index)
        self.assertEqual(PhotoDecision.objects.get(photo=photo).state, PhotoDecision.State.ME)

    def test_an_older_index_arriving_late_does_not_roll_the_album_back(self):
        newer, older = _index([_photo(1), _photo(2)], revision=3), _index([_photo(1)], revision=2)
        self._publish(newer)
        with self.assertRaises(actions.ImportFailedError):
            self._publish(older)
        self.album.refresh_from_db()
        self.assertEqual((self.album.revision, self.album.photo_count), (3, 2))

    def test_another_folder_cannot_take_over_a_connected_album(self):
        self._publish(_index([_photo(1)]))
        copy = ExternalAlbum.objects.create(competition=self.race, folder_url=FOLDER + "x", title="Copy")
        with self.assertRaisesRegex(actions.ImportFailedError, "already connected"):
            self._publish(_index([_photo(1)]), album=copy)

    def test_malformed_fields_are_refused_by_name_not_with_a_server_error(self):
        self._publish(_index([_photo(1)]))
        cases = {
            "media_type": lambda p: p["original"].__setitem__("media_type", []),
            "processing_state": lambda p: p.__setitem__("processing_state", []),
            "bytes": lambda p: p["original"].__setitem__("bytes", 2**100),
            "NUL": lambda p: p["original"].__setitem__("view_url", "https://www.dropbox.com/scl/fi/a\x00b/x.jpg"),
        }
        for where, spoil in cases.items():
            photo = _photo(1)
            spoil(photo)
            with self.subTest(where), self.assertRaisesRegex(actions.ImportFailedError, where):
                self._publish(_index([photo], revision=2))
            self.album.refresh_from_db()
            self.assertIn(where, self.album.last_error)
            self.assertEqual(self.album.revision, 1)

    def test_a_missing_index_is_reported_and_keeps_the_last_publication(self):
        self._publish(_index([_photo(1)]))
        FakeAdapter.files = {}
        with self.assertRaises(actions.ImportFailedError):
            actions.import_album(self.album, None)
        self.assertEqual(IndexedPhoto.objects.filter(album=self.album).count(), 1)


class ThumbnailTests(EventPhotosTestCase):
    def test_a_failed_thumbnail_publish_keeps_the_complete_previous_file(self):
        self._publish(_index([_photo(1)]))
        photo = IndexedPhoto.objects.get()
        directory = actions._thumb_root() / str(self.album.pk)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{photo.pk}-{photo.source_sha256[:16]}.jpg"
        path.write_bytes(b"previous complete image")
        with mock.patch.object(Path, "replace", side_effect=OSError("disk failure")):
            with self.assertRaises(OSError):
                actions.thumbnail_path(photo)
        self.assertEqual(path.read_bytes(), b"previous complete image")
        self.assertEqual(list(directory.iterdir()), [path])
        photo.refresh_from_db()
        self.assertEqual(photo.thumb_file, "")

    def test_a_thumbnail_is_fetched_once_and_kept_where_media_does_not_serve_it(self):
        self._publish(_index([_photo(1)]))
        photo = IndexedPhoto.objects.get()
        path = actions.thumbnail_path(photo)
        photo.refresh_from_db()
        actions.thumbnail_path(photo)
        self.assertEqual(FakeAdapter.thumbnails_served, 1)
        self.assertIn("/private/", str(path))
        relative = path.relative_to(MEDIA)
        self.assertEqual(self.client.get(f"/media/{relative}").status_code, 404)
        self.assertEqual(self.client.get(f"/media/x/../{relative}").status_code, 404)

    def test_a_full_disk_refuses_a_thumbnail_before_asking_storage_for_it(self):
        from event_photos.dropbox import DropboxError

        self._publish(_index([_photo(1)]))
        served = FakeAdapter.thumbnails_served
        with override_settings(MEDIA_DISK_RESERVE_MB=10**12), self.assertRaises(DropboxError) as refused:
            actions.thumbnail_path(IndexedPhoto.objects.get())
        self.assertEqual(refused.exception.kind, "unavailable")
        self.assertEqual(FakeAdapter.thumbnails_served, served)

    def test_a_thumbnail_that_would_cut_into_the_reserve_is_not_written(self):
        # room before the download, none for the bytes that came: the media disk keeps its reserve
        from unittest import mock

        from event_photos.dropbox import DropboxError

        self._publish(_index([_photo(1)]))
        photo = IndexedPhoto.objects.get()
        before = set(Path(MEDIA).rglob("*"))
        with mock.patch("event_photos.actions.has_room", side_effect=[True, False]), self.assertRaises(DropboxError):
            actions.thumbnail_path(photo)
        photo.refresh_from_db()
        self.assertEqual(photo.thumb_file, "")
        self.assertEqual([path for path in set(Path(MEDIA).rglob("*")) - before if path.is_file()], [])

    def test_new_bytes_make_a_new_thumbnail(self):
        self._publish(_index([_photo(1)]))
        old = actions.thumbnail_path(IndexedPhoto.objects.get())
        with self.captureOnCommitCallbacks(execute=True):
            self._publish(_index([_photo(1, content="v2")], revision=2))
        photo = IndexedPhoto.objects.get()
        self.assertEqual(photo.thumb_file, "")
        self.assertFalse(old.exists())
        self.assertNotEqual(actions.thumbnail_path(photo), old)


class StartLineTests(TestCase):
    def test_lines_are_read_as_the_contract_says(self):
        cases = {
            "120#Ivanov#M40#3#1#1984#T#C##0 00:00:00.000#": ((("120",), (), False)),
            "120#Ivanov#M40#3#1#1984#T#C##0 00:00:00.000#r1234#": ((("120",), (1234,), True)),
            "120#Ivanov#M40#3#1#1984#T#C##0 00:00:00.000##": ((("120",), (), True)),
            "15#Kim / Lee#Relay#3#1#1990#T#C##0 00:00:00.000#r21,r17,x9,r21#": ((("15",), (21, 17), True)),
            "12#Team#Relay#3#3#1990#T#C##0 00:00:00.000#r5#": ((("12", "13", "14"), (5,), True)),
            "NOT_PAID#Ivanov#M40#3#1#1984#T#C##0 00:00:00.000#r9#": (((), (9,), True)),
        }
        for line, (bibs, refs, present) in cases.items():
            parsed, _ = bindings.parse_line(line, max_stages=20)
            self.assertEqual((parsed.bibs, parsed.refs, parsed.refs_present), (bibs, refs, present), line)

    def test_a_huge_stage_count_is_not_expanded(self):
        parsed, warning = bindings.parse_line("120#X#G#1#1000000000#1#T#C##0#r1#", max_stages=20)
        self.assertEqual(parsed.bibs, ("120",))
        self.assertIn("over the limit", warning)

    def test_conflicts_review_and_unlinking(self):
        uploads = [
            ("a", 1, ["1#A#G#1#1#1#T#C##0#r1#", "2#B#G#1#1#1#T#C##0#r2#", "3#C#G#1#1#1#T#C##0#r3#"]),
            ("b", 1, ["4#A#G#1#1#1#T#C##0#r1#", "5#D#G#1#1#1#T#C##0#", "6#E#G#1#1#1#T#C##0##"]),
        ]
        previous = {(5, "5"): "active", (6, "6"): "active"}
        result = bindings.compute(uploads, {1, 2, 3, 5, 6}, previous)
        self.assertEqual(result.assignments[(1, "1")][0], "conflict")  # one registration, two bibs
        self.assertEqual(result.assignments[(2, "2")][0], "active")
        self.assertEqual(result.assignments[(5, "5")][0], "review")  # an old program dropped the field
        self.assertNotIn((6, "6"), result.assignments)  # the referee unlinked it

    def test_a_restored_binding_still_conflicts_with_a_new_line(self):
        uploads = [("a", 2, ["12#Old#G#1#1#1#T#C##0#", "12#New#G#1#1#1#T#C##0#r2#"])]
        result = bindings.compute(uploads, {1, 2}, {(1, "12")})
        self.assertEqual(result.assignments[(1, "12")][0], "conflict")
        self.assertEqual(result.assignments[(2, "12")][0], "conflict")

    def test_a_rejected_registration_is_not_restored(self):
        uploads = [("a", 2, ["12#Old#G#1#1#1#T#C##0#"])]
        self.assertEqual(bindings.compute(uploads, set(), {(1, "12")}).assignments, {})


class StartListUploadTests(EventPhotosTestCase):
    def test_an_upload_assigns_bibs_and_keeps_their_history(self):
        reg = self._registration()
        body = {
            "competition_token": str(self.race.upload_token),
            "device_id": "dev",
            "items": [f"120#Ivanov#M40#3#1#1990#T#C##0 00:00:00.000#r{reg.pk}#", "121#Hand#M40#3#1#1990#T#C##0#"],
            "client_revision": 1,
        }
        response = self.client.post("/api/v1/start-list/", body, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(IssuedBib.objects.values_list("registration_id", "bib", "state")), [(reg.pk, "120", "active")]
        )
        body.update(items=["120#Ivanov#M40#3#1#1990#T#C##0 00:00:00.000##"], client_revision=2)
        self.client.post("/api/v1/start-list/", body, content_type="application/json")
        self.assertFalse(IssuedBib.objects.exists())
        self.assertEqual(
            list(IssuedBibEvent.objects.order_by("pk").values_list("change", flat=True)), ["assigned", "withdrawn"]
        )

    def _upload(self, items, revision, device="dev"):
        body = {
            "competition_token": str(self.race.upload_token),
            "device_id": device,
            "items": items,
            "client_revision": revision,
        }
        return self.client.post("/api/v1/start-list/", body, content_type="application/json")

    def test_a_send_asks_no_more_of_the_database_for_more_riders(self):
        """A desk sends its whole list after every edit, and each rider's bib was written by a query of its own: some
        1500 for a race of 1500 (the maintainer, 2026-12-24)."""
        entries = [self._registration(f"Rider{n}") for n in range(12)]
        lines = [f"{200 + n}#A#G#1#1#1#T#C##0#r{entry.pk}#" for n, entry in enumerate(entries)]
        asked = []
        # one rider; then one more beside them; then ten more beside two; then the same list again
        for revision, sent in enumerate((lines[:1], lines[:2], lines, lines), 1):
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(self._upload(sent, revision).status_code, 200)
            asked.append(len([query for query in queries if '"event_photos_' in query["sql"]]))
        self.assertEqual(asked[2], asked[1])
        self.assertLess(asked[3], asked[2])
        self.assertEqual(
            set(IssuedBib.objects.values_list("registration_id", "bib", "client_revision")),
            {(entry.pk, str(200 + n), 4) for n, entry in enumerate(entries)},
        )
        self.assertEqual(IssuedBibEvent.objects.count(), 12)

    def test_too_many_assignments_keep_the_previous_ones(self):
        reg = self._registration()
        self._upload([f"120#A#G#1#1#1#T#C##0#r{reg.pk}#"], 1)
        with mock.patch.object(bindings, "_MAX_ASSIGNMENTS", 2):
            self._upload([f"120#A#G#1#3#1#T#C##0#r{reg.pk}#"], 2)
        self.assertEqual(list(IssuedBib.objects.values_list("bib", flat=True)), ["120"])
        warnings = self.race.start_list_diagnostics.warnings
        self.assertIn("previous ones are kept", warnings[0])

    def test_a_resend_updates_the_source_and_conflicts_are_explained(self):
        reg = self._registration()
        self._upload([f"120#A#G#1#1#1#T#C##0#r{reg.pk}#"], 1)
        self._upload([f"120#A#G#1#1#1#T#C##0#r{reg.pk}#"], 2)
        self.assertEqual(IssuedBib.objects.get().client_revision, 2)
        self._upload([f"121#A#G#1#1#1#T#C##0#r{reg.pk}#"], 1, device="other")
        self.assertEqual(set(IssuedBib.objects.values_list("state", flat=True)), {"conflict"})
        self.assertTrue(any("conflict" in w for w in self.race.start_list_diagnostics.warnings))


class MatchTests(EventPhotosTestCase):
    def setUp(self):
        super().setUp()
        self._publish(
            _index(
                [
                    _photo(1, [("12", "accepted", "ocr")]),
                    _photo(2, [("12", "candidate", "appearance")]),
                    _photo(3, [("99", "accepted", "ocr")]),
                    _photo(4),
                ]
            )
        )
        self.photos = {p.photo_uuid.int - 1: p for p in IndexedPhoto.objects.all()}

    def test_a_registration_album_holds_its_matches_and_its_own_marks(self):
        reg = self._registration()
        self._bib(reg, "12")
        actions.decide(reg, self.photos[4], PhotoDecision.State.ME, None)
        actions.decide(reg, self.photos[2], PhotoDecision.State.NOT_ME, None)
        shown = {p.photo_uuid.int - 1: p.confirmed for p in actions.registration_photos(reg)}
        self.assertEqual(shown, {1: True, 4: True})

    def test_a_team_mates_not_me_does_not_hide_the_photo_from_the_bib_search(self):
        first, second = self._registration("A"), self._registration("B")
        self._bib(first, "12")
        self._bib(second, "12")
        actions.decide(first, self.photos[1], PhotoDecision.State.NOT_ME, None)
        self.assertEqual([p.photo_uuid.int - 1 for p in actions.bib_photos(self.race, "12")], [1])
        self.assertEqual([p.photo_uuid.int - 1 for p in actions.registration_photos(second)], [1, 2])
        actions.decide(second, self.photos[1], PhotoDecision.State.NOT_ME, None)
        self.assertEqual(list(actions.bib_photos(self.race, "12")), [])

    def test_a_mark_counts_only_for_the_markers_own_bib(self):
        reg = self._registration()
        self._bib(reg, "12")
        photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=2))
        BibObservation.objects.create(photo=photo, value="7", state="accepted", method="manual")
        actions.decide(reg, photo, PhotoDecision.State.ME, None)
        stats = actions.mark_stats(self.album)
        self.assertEqual(stats["totals"]["confirmed"], 1)
        self.assertEqual(stats["by_method"], [{"method": "ocr", "confirmed": 1, "rejected": 0}])
        self.assertEqual(stats["totals"]["unchecked"], 2)  # photos 2 and 3 carry bibs nobody marked

    def test_a_bib_in_conflict_gives_nobody_photos(self):
        reg = self._registration()
        IssuedBib.objects.create(competition=self.race, registration=reg, bib="12", state=IssuedBib.State.CONFLICT)
        self.assertEqual(list(actions.registration_photos(reg)), [])

    def test_a_personal_cover_is_confirmed_and_can_be_thumbnailed(self):
        reg = self._registration()
        self._bib(reg, "12")
        self.photos[1].is_hidden = True
        self.photos[1].save(update_fields=["is_hidden"])
        self.assertEqual(actions.registration_summary(reg)["count"], 1)
        self.assertIsNone(actions.registration_summary(reg)["cover"])
        self.photos[1].is_hidden = False
        self.photos[1].original_bytes = 21 * 1024 * 1024
        self.photos[1].save(update_fields=["is_hidden", "original_bytes"])
        self.assertIsNone(actions.registration_summary(reg)["cover"])
        self.photos[1].preview_path = "_previews/a.jpg"
        self.photos[1].save(update_fields=["preview_path"])
        self.assertEqual(actions.registration_summary(reg)["cover"], self.photos[1])


class DecisionTests(EventPhotosTestCase):
    def setUp(self):
        super().setUp()
        self._publish(_index([_photo(1)]))
        self.photo = IndexedPhoto.objects.get()
        self.reg = self._registration()

    def _state(self):
        return PhotoDecision.objects.get(registration=self.reg, photo=self.photo).state

    def test_me_then_not_me_then_undo_brings_the_check_back(self):
        actions.decide(self.reg, self.photo, "me", None)
        event = actions.decide(self.reg, self.photo, "not_me", None)
        actions.undo(self.reg, event.pk, None)
        self.assertEqual(self._state(), "me")

    def test_undo_of_a_first_cross_leaves_no_mark(self):
        event = actions.decide(self.reg, self.photo, "not_me", None)
        actions.undo(self.reg, event.pk, None)
        self.assertEqual(self._state(), "")

    def test_a_cross_is_final_and_repeating_it_changes_nothing(self):
        actions.decide(self.reg, self.photo, "not_me", None)
        self.assertIsNone(actions.decide(self.reg, self.photo, "not_me", None))
        with self.assertRaises(actions.DecisionRefusedError):
            actions.decide(self.reg, self.photo, "me", None)

    def test_a_late_or_repeated_undo_is_refused(self):
        event = actions.decide(self.reg, self.photo, "not_me", None)
        later = timezone.now() + timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS + 1)
        with (
            mock.patch("django.utils.timezone.now", return_value=later),
            self.assertRaises(actions.DecisionRefusedError),
        ):
            actions.undo(self.reg, event.pk, None)
        actions.undo(self.reg, event.pk, None)
        with self.assertRaises(actions.DecisionRefusedError):
            actions.undo(self.reg, event.pk, None)

    def test_an_undo_cannot_revert_an_older_change(self):
        first = actions.decide(self.reg, self.photo, "me", None)
        actions.decide(self.reg, self.photo, "not_me", None)
        with self.assertRaisesRegex(actions.DecisionRefusedError, "newer"):
            actions.undo(self.reg, first.pk, None)


class PageAndApiTests(EventPhotosTestCase):
    def setUp(self):
        super().setUp()
        from accounts.models import User

        self.athlete = User.objects.create_user(username="a@x.kz", email="a@x.kz", password="pw", role="participant")
        self.stranger = User.objects.create_user(username="s@x.kz", email="s@x.kz", password="pw", role="participant")
        self.organizer = User.objects.create_user(username="o@x.kz", email="o@x.kz", password="pw", role="organizer")
        self.race.submitted_by = self.organizer
        self.race.save(update_fields=["submitted_by"])
        self.reg = self._registration()
        self.reg.user = self.athlete
        self.reg.save(update_fields=["user"])
        self._bib(self.reg, "12")
        self._publish(_index([_photo(1, [("12", "accepted", "ocr")]), _photo(2, [("12", "candidate", "ocr")])]))
        self.photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=2))

    def _url(self, name, *args):
        from django.urls import reverse

        return reverse(f"event_photos:{name}", args=[self.race.pk, *args])

    def test_the_athlete_sees_and_marks_their_album_and_others_do_not(self):
        self.client.force_login(self.athlete)
        page = self.client.get(self._url("registration", self.reg.pk))
        self.assertContains(page, "&#10003;")
        self.assertContains(page, f'href="{self._url("open", self.photo.pk)}"')
        response = self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "not_me"})
        self.assertIn("?undo=", response["Location"])
        self.assertEqual(PhotoDecision.objects.get().state, "not_me")
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self._url("registration", self.reg.pk)).status_code, 404)
        self.assertEqual(
            self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "me"}).status_code, 404
        )

    def test_the_organizer_sees_the_album_but_does_not_mark_it(self):
        self.client.force_login(self.organizer)
        page = self.client.get(self._url("registration", self.reg.pk))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "&#10007;")

    def test_undo_is_offered_while_it_works_and_refused_in_the_pages_language(self):
        from django.utils.text import capfirst
        from django.utils.translation import gettext, override

        self.client.force_login(self.athlete)
        undo = self._url("undo", self.reg.pk)
        marked = self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "not_me"})["Location"]
        self.assertContains(self.client.get(marked), undo)
        later = timezone.now() + timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS + 1)
        with mock.patch("django.utils.timezone.now", return_value=later):
            self.assertNotContains(self.client.get(marked), undo)  # the address kept, opened again
            late = self.client.post(
                in_language(undo, "kk"), {"event": PhotoDecisionEvent.objects.get().pk}, follow=True
            )
        with override("kk"):
            self.assertContains(late, capfirst(gettext("too late to undo")))
        self.assertNotContains(late, "oo late to undo")

    def test_retrying_not_me_keeps_one_mark_and_the_original_undo_window(self):
        self.client.force_login(self.athlete)
        url = self._url("decide", self.reg.pk, self.photo.pk)
        first = self.client.post(url, {"state": "not_me"})
        repeated = self.client.post(url, {"state": "not_me"})
        self.assertEqual(repeated.status_code, 302)
        self.assertEqual(repeated["Location"], first["Location"])
        self.assertEqual(PhotoDecisionEvent.objects.count(), 1)
        event = PhotoDecisionEvent.objects.get()
        later = event.at + timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS + 1)
        with mock.patch("django.utils.timezone.now", return_value=later):
            expired = self.client.post(url, {"state": "not_me"})
        self.assertEqual(expired.status_code, 302)
        self.assertNotIn("undo=", expired["Location"])
        self.assertEqual(PhotoDecisionEvent.objects.count(), 1)

    def test_api_retries_of_not_me_are_idempotent_but_never_expose_a_hidden_photo(self):
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.athlete.api_token}"}
        url = f"/api/v1/event-photos/registrations/{self.reg.pk}/photos/{self.photo.pk}/decision"
        first = self.client.post(url, {"state": "not_me"}, content_type="application/json", **headers)
        self.assertEqual(first.status_code, 200)
        response = self.client.post(url, {"state": "not_me"}, content_type="application/json", **headers)
        self.assertEqual(response.status_code, 200)
        # A client whose first answer was lost can still undo, inside the original window only.
        self.assertEqual(response.json()["event_id"], first.json()["event_id"])
        self.assertEqual(PhotoDecisionEvent.objects.count(), 1)
        later = PhotoDecisionEvent.objects.get().at + timedelta(seconds=settings.PHOTO_DECISION_UNDO_SECONDS + 1)
        with mock.patch("django.utils.timezone.now", return_value=later):
            expired = self.client.post(url, {"state": "not_me"}, content_type="application/json", **headers)
        self.assertIsNone(expired.json()["event_id"])
        self.photo.is_hidden = True
        self.photo.save(update_fields=["is_hidden"])
        self.assertEqual(
            self.client.post(url, {"state": "not_me"}, content_type="application/json", **headers).status_code, 404
        )

    def test_a_thumbnail_follows_the_albums_visibility_and_is_not_cached_publicly(self):
        url = self._url("thumb", self.photo.pk, self.photo.source_sha256[:16])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, max-age=3600")
        self.album.is_hidden = True
        self.album.save(update_fields=["is_hidden"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.race.is_hidden = True
        self.race.save(update_fields=["is_hidden"])
        self.assertEqual(self.client.get(self._url("event")).status_code, 404)

    def test_busy_thumbnails_leave_capacity_for_marks_and_can_be_retried(self):
        from threading import BoundedSemaphore

        slots = BoundedSemaphore(2)
        slots.acquire()
        slots.acquire()
        url = self._url("thumb", self.photo.pk, self.photo.source_sha256[:16])
        with mock.patch.object(actions, "_STORAGE_SLOTS", slots):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response["Retry-After"], "1")
            self.assertEqual(response["Cache-Control"], "private, no-store")
            self.assertEqual(FakeAdapter.thumbnails_served, 0)
            api_response = self.client.get(f"/api/v1/event-photos/photos/{self.photo.pk}/thumbnail")
            self.assertEqual(api_response.status_code, 503)
            self.assertEqual(api_response["Retry-After"], "1")
            self.client.force_login(self.athlete)
            marked = self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "me"})
            self.assertEqual(marked.status_code, 302)
            self.assertEqual(PhotoDecision.objects.get(photo=self.photo).state, "me")
            slots.release()
            slots.release()
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_storage_failure_releases_thumbnail_capacity(self):
        from event_photos.dropbox import DropboxError

        url = self._url("thumb", self.photo.pk, self.photo.source_sha256[:16])
        with mock.patch.object(FakeAdapter, "thumbnail", side_effect=DropboxError("throttled", retry_after=4)):
            for _ in range(3):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response["Retry-After"], "4")
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_a_thumbnail_evicted_while_responding_can_be_retried(self):
        url = self._url("thumb", self.photo.pk, self.photo.source_sha256[:16])
        path = actions.thumbnail_path(self.photo)
        path.unlink()  # a concurrent index refresh invalidated the cache after its lookup
        with mock.patch.object(actions, "thumbnail_path", return_value=path):
            response = self.client.get(url)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response["Retry-After"], "1")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_event_search_finds_the_bib_and_the_event_page_links_my_photos(self):
        self.assertContains(self.client.get(self._url("event") + "?bib=12"), "IMG_0001.jpg")
        self.client.force_login(self.athlete)
        event = self.client.get(self.race.get_absolute_url())
        self.assertContains(event, self._url("event"))
        self.assertNotContains(event, self._url("registration", self.reg.pk))
        overview = self.client.get(self._url("event"))
        self.assertContains(overview, self._url("registration", self.reg.pk))

    def test_an_album_with_no_photo_is_shown_neither_on_the_event_page_nor_in_the_profile(self):
        from accounts.models import VirtualMember
        from event_photos.models import DeclaredBib

        # the athlete's child, entered with a bib, who did not start; and a bib named for another, in no photo
        child = VirtualMember.objects.create(
            owner=self.athlete,
            last_name="Ivanova",
            first_name="Dasha",
            gender="F",
            birth_date=datetime.date(2016, 5, 5),
        )
        absent = CompetitionRegistration.objects.create(
            competition=self.race,
            virtual_member=child,
            registered_by=self.athlete,
            first_name="Dasha",
            last_name="Ivanova",
            birth_date=child.birth_date,
            gender="F",
        )
        self._bib(absent, "93")
        other = VirtualMember.objects.create(
            owner=self.athlete, last_name="Ivanov", first_name="Vanya", gender="M", birth_date=datetime.date(2018, 6, 6)
        )
        named = DeclaredBib.objects.create(competition=self.race, virtual_member=other, bib="65")
        self.client.force_login(self.athlete)
        for page in (self.client.get(self._url("event")), self.client.get("/ru/accounts/profile/")):
            self.assertContains(page, self._url("registration", self.reg.pk))
            self.assertNotContains(page, self._url("registration", absent.pk))
            self.assertNotContains(page, self._url("declared", named.pk))

    def test_photo_breadcrumbs_name_each_level_and_the_current_person_in_every_locale(self):
        from bs4 import BeautifulSoup
        from django.utils.translation import gettext, override

        self.client.force_login(self.athlete)
        for locale in ("ru", "kk", "en"):
            with self.subTest(locale=locale), override(locale):
                # _url uses the active language, just as the links on these pages do.
                event_url = self._url("event")
                personal = self.client.get(self._url("registration", self.reg.pk))
                crumbs = BeautifulSoup(personal.content, "html.parser").select_one(".breadcrumb")
                self.assertEqual(
                    [a["href"] for a in crumbs.select("a")][-2:], [self.race.get_absolute_url(), event_url]
                )
                title = gettext("Photos with me: %(participant)s") % {"participant": "Ivanov Ivan"}
                self.assertEqual(crumbs.select_one('[aria-current="page"]').get_text(), title)
                album = self.client.get(self._url("album", self.album.pk))
                crumbs = BeautifulSoup(album.content, "html.parser").select_one(".breadcrumb")
                self.assertEqual(crumbs.select_one('[aria-current="page"]').get_text(), self.album.title)
                search = self.client.get(event_url + "?bib=12")
                crumbs = BeautifulSoup(search.content, "html.parser").select_one(".breadcrumb")
                self.assertEqual(
                    crumbs.select_one('[aria-current="page"]').get_text(),
                    gettext("Photos with bib %(bib)s") % {"bib": "12"},
                )

        self.client.force_login(self.organizer)
        with override("en"):
            page = self.client.get(self._url("registration", self.reg.pk))
            self.assertEqual(page.context["photo_page_title"], "Photos of Ivanov Ivan")

    def test_a_relay_teams_album_is_named_after_its_members_as_they_typed_them(self):
        from django.http import HttpResponse
        from django.utils.translation import override

        self.reg.participant_names = "O&#x27;Brien<BR>Petrov"  # stored escaped, as an entry saves it
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        self.reg.save(update_fields=["participant_names"])
        self.client.force_login(self.athlete)
        with override("en"):
            page = self.client.get(self._url("registration", self.reg.pk))
            cards = self.client.get(self._url("event"))
        self.assertEqual(page.context["photo_page_title"], "Photos with me: O'Brien, Petrov")
        self.assertEqual(page.context["meta_title"], "Photos with me: O'Brien, Petrov - Alatau XCO")
        self.assertContains(cards, "O&#x27;Brien, Petrov</span>")
        with mock.patch("event_photos.views.archive_response", return_value=HttpResponse()) as archive:
            self.client.get(self._url("registration_archive", self.reg.pk))
        self.assertEqual(archive.call_args.args[1], "Alatau XCO - O'Brien, Petrov")
        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.athlete.api_token}"}
        api_cards = self.client.get("/api/v1/event-photos/me/registrations", **auth).json()
        self.assertEqual([card["participant"] for card in api_cards], ["O'Brien, Petrov"])

    def test_only_the_creator_or_an_admin_manages_albums(self):
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self._url("manage")).status_code, 404)
        self.client.force_login(self.organizer)
        page = self.client.get(self._url("manage"))
        self.assertContains(page, "Folder A")
        self.assertContains(page, "photos-guide/")
        bad = self.client.post(self._url("manage"), {"folder_url": "https://drive.google.com/x", "title_ru": "X"})
        self.assertContains(bad, "Dropbox")

    def test_a_hidden_photo_leaves_search_albums_and_thumbnails_and_stays_hidden(self):
        photo1 = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=2))
        self.client.force_login(self.organizer)
        self.client.post(self._url("photo_action", photo1.pk), {"action": "hide"})
        self.assertContains(self.client.get(self._url("album", self.album.pk)), 'value="show"')
        self.client.force_login(self.athlete)
        self.assertNotContains(self.client.get(self._url("event") + "?bib=12"), "IMG_0001.jpg")
        self.assertNotIn(photo1, list(actions.registration_photos(self.reg)))
        thumb = self._url("thumb", photo1.pk, photo1.source_sha256[:16])
        self.assertEqual(self.client.get(thumb).status_code, 404)
        self._publish(_index([_photo(1, [("12", "accepted", "ocr")]), _photo(2)], revision=2))
        photo1.refresh_from_db()
        self.assertTrue(photo1.is_hidden)
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        shown = self.client.post(
            f"/api/v1/event-photos/photos/{photo1.pk}/show", HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}"
        )
        self.assertEqual(shown.status_code, 204)
        photo1.refresh_from_db()
        self.assertFalse(photo1.is_hidden)

    def test_an_event_under_review_opens_its_photos_to_those_who_manage_them_and_links_nobody_else(self):
        from accounts.models import User

        self.race.status = Competition.Status.PENDING_APPROVAL
        self.race.save(update_fields=["status"])
        reviewer = User.objects.create_user(username="r@x.kz", email="r@x.kz", password="pw", role="organizer")
        for user, opens in ((self.organizer, True), (reviewer, False)):
            self.client.force_login(user)
            event_page = self.client.get(self.race.get_absolute_url())
            self.assertEqual(event_page.status_code, 200)
            self.assertEqual(f'href="{self._url("event")}"' in event_page.content.decode(), opens)
            self.assertEqual(self.client.get(self._url("event")).status_code, 200 if opens else 404)
            self.assertEqual(self.client.get(self._url("album", self.album.pk)).status_code, 200 if opens else 404)

    def test_the_list_counts_the_photos_the_album_shows(self):
        IndexedPhoto.objects.filter(pk=self.photo.pk).update(is_hidden=True)
        for user, shown in ((self.athlete, 1), (self.organizer, 2)):  # the organizer's album shows a hidden one too
            self.client.force_login(user)
            page = self.client.get(self._url("event"))
            self.assertEqual([a.shown_count for a in page.context["albums"]], [shown])
            self.assertEqual(
                self.client.get(self._url("album", self.album.pk)).context["photos"].paginator.count, shown
            )
            self.assertContains(page, f": {shown}</li>")
            user.api_token = uuid.uuid4()
            user.save(update_fields=["api_token"])
            answer = self.client.get(
                f"/api/v1/event-photos/competitions/{self.race.pk}/albums",
                HTTP_AUTHORIZATION=f"Bearer {user.api_token}",
            )
            self.assertEqual([album["photo_count"] for album in answer.json()], [shown])

    def test_the_photos_of_every_album_are_counted_in_one_query(self):
        self.client.force_login(self.athlete)
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        listed = f"/api/v1/event-photos/competitions/{self.race.pk}/albums"
        self.client.get(self._url("event"))  # warm the per-process caches
        asked = []
        for _more in range(2):
            counts = []
            for url, signed in ((self._url("event"), {}), (listed, self.athlete.api_token)):
                with CaptureQueriesContext(connection) as queries:
                    self.client.get(url, **({"HTTP_AUTHORIZATION": f"Bearer {signed}"} if signed else {}))
                counts.append(len(queries))
            asked.append(counts)
            for n in range(4):
                ExternalAlbum.objects.create(competition=self.race, title=f"Album {n}", imported_at=timezone.now())
        self.assertEqual(asked[0], asked[1])

    def test_a_failed_import_says_what_happened_and_what_to_do_in_the_pages_language(self):
        from django.utils.translation import override

        self.client.force_login(self.organizer)
        refresh, manage = (in_language(self._url(*to), "kk") for to in (("album_action", self.album.pk), ("manage",)))
        for kind in ("not-found", "forbidden", "invalid-link", "throttled", "unavailable", "too-large"):
            with self.subTest(kind), mock.patch.object(FakeAdapter, "read_file", side_effect=DropboxError(kind, "x")):
                page = self.client.post(refresh, {"action": "refresh"}, follow=True)
                self.assertRedirects(page, manage)
                with override("kk"):
                    words = actions.import_error_words(kind)
                self.assertFalse(words.isascii())  # Kazakh, not the English of the code
                self.assertContains(page, words, count=2)  # the message, and the album's own box
                self.assertNotContains(page, f"{kind}: x")
        self.assertEqual(actions.import_error_words("photos[3].id: not a UUID"), "photos[3].id: not a UUID")

    def test_disconnecting_an_album_names_how_many_marks_go_with_it(self):
        self.client.force_login(self.organizer)
        manage = in_language(self._url("manage"), "en")

        def asked():
            question = re.search(r"confirm\('(Disconnect.*?)'\)\">", self.client.get(manage).content.decode())[1]
            return question.encode().decode("unicode_escape")

        PhotoDecision.objects.all().delete()
        self.assertEqual(asked(), "Disconnect this album? Its photos leave the site.")
        one, other = self.album.photos.all()[:2]
        PhotoDecision.objects.create(registration=self.reg, photo=one, state="me")
        taken_back = PhotoDecision.objects.create(registration=self.reg, photo=other, state="")
        self.assertIn('and 1 participant\'s mark on them ("This is me" or "Not me") is deleted for good', asked())
        PhotoDecision.objects.filter(pk=taken_back.pk).update(state="not_me")
        self.assertIn('and 2 participants\' marks on them ("This is me" or "Not me") are deleted for good', asked())

    def test_a_failed_first_import_is_reported_to_the_manager_only(self):
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        FakeAdapter.files = {}
        created = self.client.post(
            f"/api/v1/event-photos/competitions/{self.race.pk}/albums",
            {"folder_url": FOLDER + "2", "title_ru": "B"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}",
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual((created.json()["import_state"], created.json()["last_error"]), ("failed", "not-found"))
        public = self.client.get(f"/api/v1/event-photos/competitions/{self.race.pk}/albums").json()
        self.assertEqual({a["last_error"] for a in public}, {None})

    def test_an_album_never_read_is_no_album_to_a_reader(self):
        never_read = ExternalAlbum.objects.create(competition=self.race, folder_url=FOLDER + "2", title="Folder B")
        self.assertNotContains(self.client.get(self._url("event")), "Folder B")
        self.assertEqual(self.client.get(self._url("album", never_read.pk)).status_code, 404)
        self.assertFalse(actions.registration_summary(self.reg)["indexing"])  # the good album's card
        self.album.delete()
        self.assertNotContains(self.client.get(self.race.get_absolute_url()), self._url("event"))
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self._url("event")), "Folder B")

    def test_profile_cards_follow_event_visibility_and_tell_registrations_apart(self):
        from django.urls import reverse
        from django.utils import translation
        from django.utils.translation import gettext

        second = self._registration()  # the same person entered for another distance
        second.user = self.athlete
        second.save(update_fields=["user"])
        # with a photo of its own: an album with none has no card at all
        self._bib(second, "13")
        self._publish(
            _index(
                [
                    _photo(1, [("12", "accepted", "ocr")]),
                    _photo(2, [("12", "candidate", "ocr")]),
                    _photo(3, [("13", "accepted", "ocr")]),
                ],
                revision=2,
            )
        )
        self.client.force_login(self.athlete)
        with translation.override("ru"):
            profile = self.client.get(reverse("account_profile"))
            bib = gettext("bib")
        self.assertContains(profile, self._url("registration", self.reg.pk))
        self.assertContains(profile, self._url("registration", second.pk))
        self.assertContains(profile, f"{bib} 12")  # each card names its own bib
        self.assertContains(profile, f"{bib} 13")
        self.assertEqual(actions.registration_summary(second)["count"], 1)
        self.assertEqual(actions.registration_summary(self.reg)["count"], 2)
        self.race.is_hidden = True
        self.race.save(update_fields=["is_hidden"])
        self.assertNotContains(self.client.get(reverse("account_profile")), self._url("registration", self.reg.pk))

    def test_curated_gallery_albums_count_as_the_events_photos(self):
        from gallery.models import Album

        Album.objects.create(title="Best shots", date=self.race.date_start, competition=self.race)
        self.album.delete()
        self.assertContains(self.client.get(self.race.get_absolute_url()), self._url("event"))
        self.assertContains(self.client.get(self._url("event")), "Best shots")

    def test_a_big_original_without_preview_gets_a_placeholder_and_a_note_for_the_organizer(self):
        big = _photo(3, [("12", "accepted", "ocr")])
        big["original"]["bytes"] = 25 * 1024 * 1024
        self._publish(
            _index([_photo(1, [("12", "accepted", "ocr")]), _photo(2, [("12", "candidate", "ocr")]), big], revision=2)
        )
        photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=4))
        page = self.client.get(self._url("event") + "?bib=12")
        self.assertNotContains(page, self._url("thumb", photo.pk, photo.source_sha256[:16]))
        self.assertContains(page, f'href="{self._url("open", photo.pk)}"')  # still opens in Dropbox
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self._url("manage")), "IMG_0003.jpg")
        served = FakeAdapter.thumbnails_served
        self.assertEqual(self.client.get(self._url("thumb", photo.pk, "x")).status_code, 404)
        self.assertEqual(FakeAdapter.thumbnails_served, served)  # Dropbox is not even asked

    @override_settings(PHOTO_INDEX_MAX_PHOTOS=1234)
    def test_the_guide_states_the_real_limits_in_every_language(self):
        from django.urls import reverse
        from django.utils.translation import override as translation_override

        for lang in ("ru", "kk", "en"):
            with translation_override(lang):
                url = reverse("event_photos:guide")
            guide = self.client.get(url)
            self.assertContains(guide, "1234")
            # The other way to index: the skill in the indexer's project.
            self.assertContains(guide, 'href="https://github.com/dchernykh1984/SportPhotoIndexer"')
        self.client.force_login(self.organizer)
        manage = self.client.get(self._url("manage"))
        self.assertContains(manage, "1234")
        self.assertContains(manage, "photo-index.v1.json")

    def test_the_creator_manages_albums_whatever_their_role(self):
        self.race.submitted_by = self.athlete  # a participant who created the event
        self.race.save(update_fields=["submitted_by"])
        self.client.force_login(self.athlete)
        self.assertEqual(self.client.get(self._url("manage")).status_code, 200)
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self._url("manage")).status_code, 404)

    def test_the_api_follows_the_same_rules(self):
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        self.stranger.api_token = uuid.uuid4()
        self.stranger.save(update_fields=["api_token"])
        mine = {"HTTP_AUTHORIZATION": f"Bearer {self.athlete.api_token}"}
        theirs = {"HTTP_AUTHORIZATION": f"Bearer {self.stranger.api_token}"}
        base = "/api/v1/event-photos"
        photos = self.client.get(f"{base}/registrations/{self.reg.pk}/photos", **mine).json()
        self.assertEqual(photos["count"], 2)
        self.assertEqual(self.client.get(f"{base}/registrations/{self.reg.pk}/photos", **theirs).status_code, 404)
        decided = self.client.post(
            f"{base}/registrations/{self.reg.pk}/photos/{self.photo.pk}/decision",
            {"state": "not_me"},
            content_type="application/json",
            **mine,
        ).json()
        undone = self.client.post(
            f"{base}/registrations/{self.reg.pk}/undo",
            {"event_id": decided["event_id"]},
            content_type="application/json",
            **mine,
        )
        self.assertEqual(undone.status_code, 204)
        self.assertEqual(self.client.get(f"{base}/competitions/{self.race.pk}/photos?bib=12").json()["count"], 1)
        self.assertEqual(self.client.get(f"{base}/albums/{self.album.pk}/stats", **mine).status_code, 404)

    def test_an_api_client_gets_thumbnails_of_an_invite_only_event_with_its_token(self):
        self.race.invite_only = True
        self.race.save(update_fields=["invite_only"])
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        mine = {"HTTP_AUTHORIZATION": f"Bearer {self.athlete.api_token}"}
        photos = self.client.get(f"/api/v1/event-photos/registrations/{self.reg.pk}/photos", **mine).json()
        thumb = photos["photos"][0]["thumbnail_url"]
        self.assertEqual(self.client.get(thumb, **mine).status_code, 200)
        self.assertEqual(self.client.get(thumb).status_code, 404)  # no token, not invited

    def test_start_list_problems_reach_the_organizer_and_explain_a_conflict(self):
        from event_photos.models import StartListDiagnostics

        StartListDiagnostics.objects.create(competition=self.race, warnings=["bib 12: r9 is in conflict"])
        IssuedBib.objects.filter(registration=self.reg).update(state=IssuedBib.State.CONFLICT)
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(self._url("manage")), "bib 12: r9 is in conflict")
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        api = self.client.get(
            f"/api/v1/event-photos/competitions/{self.race.pk}/start-list-diagnostics",
            HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}",
        )
        self.assertEqual(api.json(), ["bib 12: r9 is in conflict"])
        self.client.force_login(self.athlete)
        page = self.client.get(self._url("registration", self.reg.pk).replace("/ru/", "/en/", 1))
        self.assertContains(page, "organizer is sorting it out")

    def test_a_bad_index_on_refresh_is_a_422_with_the_field_named(self):
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        photo = _photo(1)
        photo["processing_state"] = []
        FakeAdapter.files[actions.INDEX_FILE] = _index([photo], revision=2)
        response = self.client.post(
            f"/api/v1/event-photos/albums/{self.album.pk}/refresh",
            HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}",
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn("processing_state", response.json()["detail"])

    def test_unsafe_json_is_rejected_without_a_server_error(self):
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        base = _index([_photo(1), _photo(2)], revision=2)
        bad_photo = _photo(1)
        bad_photo["original"]["path"] = "bad\ud800.jpg"
        cases = [
            _index([bad_photo, _photo(2)], revision=2),
            base[:-1] + b',"extra":' + b"[" * 1500 + b"0" + b"]" * 1500 + b"}",
            base[:-1] + b',"extra":' + b"9" * 5000 + b"}",
        ]
        for raw in cases:
            with self.subTest(raw_bytes=len(raw)):
                FakeAdapter.files[actions.INDEX_FILE] = raw
                result = self.client.post(
                    f"/api/v1/event-photos/albums/{self.album.pk}/refresh",
                    HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}",
                )
                self.assertEqual(result.status_code, 422)
                self.album.refresh_from_db()
                self.assertEqual(self.album.revision, 1)
                self.assertTrue(self.album.last_error)

    def test_unicode_digit_lookalikes_do_not_crash_stage_parsing(self):
        for number, stage in [("12", "\u00b2"), ("\u00b2", "2")]:
            line, warning = bindings.parse_line(f"{number}#A#G#1#{stage}#1990####0#r1#", max_stages=20)
            self.assertEqual(line.bibs, (number,))
            self.assertTrue(warning)

    def test_managers_can_list_hidden_photos_through_the_api_to_show_them_again(self):
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        actions.set_photo_hidden(self.photo, True)
        url = f"/api/v1/event-photos/albums/{self.album.pk}/photos"
        result = self.client.get(url, HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}").json()
        self.assertEqual(result["count"], 2)
        self.assertTrue(next(p for p in result["photos"] if p["id"] == self.photo.pk)["is_hidden"])
        self.assertEqual(self.client.get(url).json()["count"], 1)
        self.album.is_hidden = True
        self.album.save(update_fields=["is_hidden"])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(
            self.client.get(url, HTTP_AUTHORIZATION=f"Bearer {self.organizer.api_token}").json()["count"], 2
        )

    def test_confirmed_photos_stay_visible_when_the_bib_binding_disappears(self):
        actions.decide(self.reg, self.photo, "me", self.athlete)
        IssuedBib.objects.filter(registration=self.reg).delete()
        summary = actions.registration_summary(self.reg)
        self.assertEqual((summary["count"], summary["confirmed"], summary["state"]), (1, 1, "no-bib"))
        self.client.force_login(self.athlete)
        page = self.client.get(self._url("registration", self.reg.pk))
        self.assertContains(page, self.photo.file_name)
        self.assertEqual(page.context["bibs"], [])

    def test_a_card_reads_its_bibs_and_its_photos_once(self):
        # a coach's cabinet draws one for every entry of everybody they look after (audit, 2026-12-24)
        with self.assertNumQueries(3):  # the bibs, the photos, the event's albums
            card = actions.registration_summary(self.reg)
        self.assertIn(self.photo.pk, card["photo_ids"])
        self.assertEqual(card["count"], len(card["photo_ids"]))
        with self.assertNumQueries(0):
            self.assertEqual(photos_in([card, card]), card["count"])

    def test_a_restored_bib_is_reported_for_review_in_the_card_and_page(self):
        IssuedBib.objects.filter(registration=self.reg).update(state=IssuedBib.State.REVIEW)
        self.assertEqual(actions.registration_summary(self.reg)["state"], "review")
        self.client.force_login(self.athlete)
        from tests.language_urls import in_language

        page = self.client.get(in_language(self._url("registration", self.reg.pk), "en"))
        self.assertContains(page, "Bib needs review")
        result = bindings.compute([("old-device", 3, ["12#A#G#1#1#1#T#C##0#"])], {self.reg.pk}, {(self.reg.pk, "12")})
        self.assertTrue(any("review" in w and "old-device" in w and "3" in w for w in result.warnings))

    def _managed_by_a_coach(self):
        """A coach who manages the athlete's registrations and photos (issue #315), with a token."""
        from accounts import managing
        from accounts.models import User

        coach = User.objects.create_user(
            username="c@x.kz", email="c@x.kz", password="pw", role="participant", api_token=uuid.uuid4()
        )
        managing.ask(self.athlete, managing.issue_invite(coach).key)
        managing.accept(coach, self.athlete.pk)
        return coach

    def test_a_manager_sees_and_marks_a_members_album_on_the_site_and_through_the_api(self):
        coach = self._managed_by_a_coach()
        auth = {"HTTP_AUTHORIZATION": f"Bearer {coach.api_token}"}
        self.client.force_login(coach)
        page = self.client.get(self._url("registration", self.reg.pk))
        self.assertContains(page, "&#10007;")
        self.assertContains(page, "Ivanov Ivan")
        self.assertEqual(
            self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "me"}).status_code, 302
        )
        self.assertEqual(PhotoDecision.objects.get().state, "me")
        self.assertEqual(
            [card["registration"].pk for card in self.client.get(self._url("event")).context["registration_cards"]],
            [self.reg.pk],
        )
        self.assertContains(self.client.get("/en/accounts/profile/"), self._url("registration", self.reg.pk))
        cards = self.client.get("/api/v1/event-photos/me/registrations", **auth).json()
        self.assertEqual([card["registration_id"] for card in cards], [self.reg.pk])
        url = f"/api/v1/event-photos/registrations/{self.reg.pk}/photos"
        self.assertEqual(self.client.get(url, **auth).status_code, 200)
        archive = self.client.get(self._url("registration_archive", self.reg.pk))
        self.assertEqual(archive["Content-Type"], "application/zip")
        b"".join(archive.streaming_content)  # unread, it would keep the process's one archive slot

    def test_once_the_link_ends_the_former_manager_sees_nothing_of_the_members_photos(self):
        from accounts import managing

        coach = self._managed_by_a_coach()
        managing.leave(self.athlete, coach.pk)
        auth = {"HTTP_AUTHORIZATION": f"Bearer {coach.api_token}"}
        self.client.force_login(coach)
        self.assertEqual(self.client.get(self._url("registration", self.reg.pk)).status_code, 404)
        self.assertEqual(
            self.client.post(self._url("decide", self.reg.pk, self.photo.pk), {"state": "me"}).status_code, 404
        )
        self.assertEqual(self.client.get("/api/v1/event-photos/me/registrations", **auth).json(), [])
        url = f"/api/v1/event-photos/registrations/{self.reg.pk}/photos"
        self.assertEqual(self.client.get(url, **auth).status_code, 404)

    def test_a_member_sees_nothing_of_their_managers_or_another_members_albums(self):
        from accounts import managing
        from accounts.models import User

        coach = self._managed_by_a_coach()
        teammate = User.objects.create_user(username="t@x.kz", email="t@x.kz", password="pw", role="participant")
        managing.ask(teammate, managing.invite_of(coach).key)
        managing.accept(coach, teammate.pk)
        theirs = self._registration(last="Petrov")
        theirs.user = teammate
        theirs.save(update_fields=["user"])
        coachs = self._registration(last="Coach")
        coachs.user = coach
        coachs.save(update_fields=["user"])
        self.client.force_login(self.athlete)
        for registration in (theirs, coachs):
            with self.subTest(registration.last_name):
                self.assertEqual(self.client.get(self._url("registration", registration.pk)).status_code, 404)

    def test_personal_api_cards_include_the_same_counts_cover_and_state_as_the_site(self):
        self.athlete.api_token = uuid.uuid4()
        self.athlete.save(update_fields=["api_token"])
        auth = {"HTTP_AUTHORIZATION": f"Bearer {self.athlete.api_token}"}
        url = "/api/v1/event-photos/me/registrations"
        card = self.client.get(url, **auth).json()[0]
        self.assertEqual((card["count"], card["confirmed"], card["state"]), (2, 1, "ready"))
        self.assertIn("/api/v1/event-photos/photos/", card["cover_thumbnail_url"])
        self.assertEqual(card["registration_id"], self.reg.pk)
        IssuedBib.objects.filter(registration=self.reg).delete()
        card = self.client.get(url, **auth).json()[0]
        self.assertEqual(
            (card["count"], card["confirmed"], card["state"], card["cover_thumbnail_url"]), (0, 0, "no-bib", "")
        )

    @mock.patch("event_photos.views.PER_PAGE", 1)
    def test_marks_undo_and_moderation_return_to_the_current_gallery_page(self):
        last_photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=3))
        self.client.force_login(self.athlete)
        page_url = self._url("registration", self.reg.pk)
        page = self.client.get(page_url + "?page=2")
        self.assertContains(page, 'name="page" value="2"')
        marked = self.client.post(self._url("decide", self.reg.pk, last_photo.pk), {"state": "not_me", "page": "2"})
        self.assertIn("page=2", marked["Location"])
        event = PhotoDecisionEvent.objects.latest("pk")
        undone = self.client.post(self._url("undo", self.reg.pk), {"event": str(event.pk), "page": "2"})
        self.assertEqual(undone["Location"], page_url + "?page=2")
        self.client.force_login(self.organizer)
        hidden = self.client.post(self._url("photo_action", last_photo.pk), {"action": "hide", "page": "2"})
        self.assertIn("?page=2#", hidden["Location"])
        invalid = self.client.post(
            self._url("photo_action", last_photo.pk), {"action": "show", "page": "https://outside.test"}
        )
        self.assertNotIn("outside", invalid["Location"])

    @override_settings(SITE_BASE_URL="http://localhost:8000")
    def test_the_referee_url_hint_uses_the_host_and_port_serving_the_event(self):
        self.client.force_login(self.organizer)
        response = self.client.get(self.race.get_absolute_url(), HTTP_HOST="127.0.0.1:8349")
        self.assertContains(response, "HttpSiteUrl:")
        self.assertEqual(response.context["site_base_url"], "http://127.0.0.1:8349")

    def test_a_past_race_can_receive_registration_ids_and_historical_bibs(self):
        self.race.date_start = datetime.date(2020, 1, 1)
        self.race.save(update_fields=["date_start"])
        IssuedBib.objects.filter(registration=self.reg).delete()
        body = {
            "competition_token": str(self.race.upload_token),
            "device_id": "historical",
            "client_revision": 1,
            "items": [f"012#Rider#G#1#1#1990#T#C##0#r{self.reg.pk}#"],
        }
        response = self.client.post("/api/v1/start-list/", body, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(IssuedBib.objects.filter(registration=self.reg).values_list("bib", flat=True)), ["012"])

    def test_manual_review_locks_and_regions_are_checked_before_import(self):
        raw = json.loads(_index([_photo(1, [("12", "accepted", "ocr")])]))
        photo = raw["photos"][0]
        photo["manual_review"] = {
            "original_sha256": photo["original"]["sha256"],
            "lock_accepted_set": True,
            "review_id": "review-1",
        }
        with self.assertRaises(index_module.IndexValidationError):
            index_module.parse(json.dumps(raw).encode(), "0" * 64)
        photo["bibs"][0]["state"] = "candidate"
        index_module.parse(json.dumps(raw).encode(), "0" * 64)
        photo["manual_review"]["original_sha256"] = "f" * 64
        with self.assertRaises(index_module.IndexValidationError):
            index_module.parse(json.dumps(raw).encode(), "0" * 64)
        photo.pop("manual_review")
        for region in ([], {"x": 0, "y": 0, "w": 1.5, "h": 0.2}, {"x": 0.9, "y": 0, "w": 0.2, "h": 0.2}):
            photo["bibs"][0]["region"] = region
            with self.assertRaises(index_module.IndexValidationError):
                index_module.parse(json.dumps(raw).encode(), "0" * 64)

    def test_personal_cards_show_both_confirmed_and_to_check_counts(self):
        from django.template.loader import render_to_string
        from django.utils.translation import override

        with override("en"):
            html = render_to_string(
                "event_photos/_registration_cards.html", {"cards": [actions.registration_summary(self.reg)]}
            )
        self.assertIn("Confirmed: 1. To check: 1.", html)

    @mock.patch("event_photos.views.PER_PAGE", 1)
    def test_undo_returns_to_the_original_page_after_its_last_photo_is_removed(self):
        last_photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=3))
        self.client.force_login(self.athlete)
        response = self.client.post(
            self._url("decide", self.reg.pk, last_photo.pk), {"state": "not_me", "page": "2"}, follow=True
        )
        self.assertEqual(response.context["photos"].number, 1)
        self.assertContains(response, 'name="page" value="2"')
        event = PhotoDecisionEvent.objects.latest("pk")
        undone = self.client.post(
            self._url("undo", self.reg.pk), {"event": str(event.pk), "page": response.context["undo_page"]}, follow=True
        )
        self.assertEqual(undone.context["photos"].number, 2)
        self.assertContains(undone, last_photo.file_name)


class DeclaredBibTests(EventPhotosTestCase):
    """A member whose bib the start lists do not give names one: its photos come to them as a
    registration's would, and nobody can mark them."""

    def setUp(self):
        super().setUp()
        from accounts.models import User

        self.member = User.objects.create_user(
            username="m@x.kz", email="m@x.kz", password="pw", role="participant", first_name="Aliya", last_name="Nur"
        )
        self.stranger = User.objects.create_user(username="s@x.kz", email="s@x.kz", password="pw", role="participant")
        self._publish(
            _index(
                [
                    _photo(1, [("7", "accepted", "ocr")]),
                    _photo(2, [("7", "candidate", "appearance")]),
                    _photo(3, [("8", "accepted", "ocr")]),
                ]
            )
        )
        self.photos = {p.photo_uuid.int - 1: p for p in IndexedPhoto.objects.all()}

    def _url(self, name, *args):
        from django.urls import reverse

        return reverse(f"event_photos:{name}", args=[self.race.pk, *args])

    def _declare(self, bib, user=None, **extra):
        self.client.force_login(user or self.member)
        return self.client.post(self._url("declare"), {"bib": bib, "action": "save"}, **extra)

    def _own_registration(self):
        registration = self._registration()
        registration.user = self.member
        registration.save(update_fields=["user"])
        return registration

    def _managed_by_a_coach(self):
        from accounts import managing
        from accounts.models import User

        coach = User.objects.create_user(
            username="c@x.kz", email="c@x.kz", password="pw", role="participant", api_token=uuid.uuid4()
        )
        managing.ask(self.member, managing.issue_invite(coach).key)
        managing.accept(coach, self.member.pk)
        return coach

    def test_a_member_without_a_bib_names_one_and_gets_its_album_here_and_in_the_profile(self):
        self.client.force_login(self.member)
        self.assertIsNotNone(self.client.get(self._url("event")).context["declare_form"])
        self.assertEqual(self._declare(" 7 ").status_code, 302)
        declared = DeclaredBib.objects.get()
        self.assertEqual((declared.user, declared.competition, declared.bib), (self.member, self.race, "7"))
        cards = self.client.get(self._url("event")).context["declared_cards"]
        self.assertEqual(
            [(c["declared"], c["count"], c["confirmed"], c["state"]) for c in cards], [(declared, 2, 1, "ready")]
        )
        album = self.client.get(self._url("declared", declared.pk))
        # the bib's accepted match first, then its candidate, as a registration holding it has them
        self.assertEqual(
            [(p.photo_uuid.int - 1, p.confirmed) for p in album.context["photos"]], [(1, True), (2, False)]
        )
        self.assertContains(album, "Aliya Nur")
        self.assertNotContains(album, 'name="state"')
        archive = self.client.get(self._url("declared_archive", declared.pk))
        self.assertEqual(archive["Content-Type"], "application/zip")
        b"".join(archive.streaming_content)  # unread, it would keep the process's one archive slot
        self.assertContains(self.client.get("/en/accounts/profile/"), self._url("declared", declared.pk))

    def test_a_named_bib_lets_neither_the_member_nor_their_manager_mark_a_photo(self):
        registration = self._own_registration()  # the start list gave it no bib
        self._declare("7")
        declared = DeclaredBib.objects.get()
        coach = self._managed_by_a_coach()
        for who in (self.member, coach):
            with self.subTest(who.username):
                self.client.force_login(who)
                album = self.client.get(self._url("declared", declared.pk))
                self.assertEqual(album.status_code, 200)
                self.assertNotContains(album, 'name="state"')
                self.assertContains(self.client.get("/en/accounts/profile/"), self._url("declared", declared.pk))
                for state in PhotoDecision.State.values:
                    marked = self.client.post(self._url("decide", registration.pk, self.photos[1].pk), {"state": state})
                    self.assertEqual(marked.status_code, 404)
        auth = {"HTTP_AUTHORIZATION": f"Bearer {coach.api_token}"}
        url = f"/api/v1/event-photos/registrations/{registration.pk}/photos/{self.photos[2].pk}/decision"
        self.assertEqual(
            self.client.post(url, {"state": "me"}, content_type="application/json", **auth).status_code, 404
        )
        self.assertEqual(list(actions.registration_photos(registration)), [])
        self.assertFalse(PhotoDecision.objects.exists())

    def test_a_member_names_one_bib_per_event_and_can_take_it_back(self):
        self._declare("7")
        self._declare("8")
        self.assertEqual(list(DeclaredBib.objects.values_list("bib", flat=True)), ["8"])
        self.client.post(self._url("declare"), {"action": "remove"})
        self.assertFalse(DeclaredBib.objects.exists())

    def test_a_bib_the_start_list_bound_takes_the_place_of_a_named_one_and_search_stays(self):
        self._declare("7")
        declared = DeclaredBib.objects.get()
        registration = self._own_registration()
        self.assertEqual(self.client.get(self._url("declared", declared.pk)).status_code, 200)  # no bib bound yet
        for state in (IssuedBib.State.ACTIVE, IssuedBib.State.CONFLICT):
            with self.subTest(state):
                IssuedBib.objects.update_or_create(
                    competition=self.race, registration=registration, bib="12", defaults={"state": state}
                )
                page = self.client.get(self._url("event"))
                self.assertEqual((page.context["declared_cards"], page.context["declare_form"]), ([], None))
                self.assertEqual(self.client.get(self._url("declared", declared.pk)).status_code, 404)
                self.assertNotContains(self.client.get("/en/accounts/profile/"), self._url("declared", declared.pk))
                refused = self._declare("9", follow=True)
                self.assertEqual(len(list(refused.context["messages"])), 1)
                self.assertEqual(DeclaredBib.objects.get().bib, "7")
                found = self.client.get(self._url("event"), {"bib": "7"}).context["photos"]
                self.assertEqual([p.photo_uuid.int - 1 for p in found], [1])
        IssuedBib.objects.filter(registration=registration).delete()  # a later start list took it back
        self.assertEqual(self.client.get(self._url("declared", declared.pk)).status_code, 200)

    def test_a_bib_is_named_only_at_an_event_with_an_indexed_album(self):
        self.client.force_login(self.member)
        for fields in ({"is_hidden": True}, {"is_hidden": False, "imported_at": None}):
            with self.subTest(**fields):
                ExternalAlbum.objects.filter(pk=self.album.pk).update(**fields)
                self.assertIsNone(self.client.get(self._url("event")).context["declare_form"])
                self._declare("7")
                self.assertFalse(DeclaredBib.objects.exists())

    def test_a_named_bib_can_still_be_taken_back_once_the_events_albums_are_hidden(self):
        self._declare("7")
        ExternalAlbum.objects.filter(pk=self.album.pk).update(is_hidden=True)
        self.assertEqual(self.client.get(self._url("event")).context["declare_form"].initial, {"bib": "7"})
        refused = self._declare("8", follow=True)
        self.assertEqual(len(list(refused.context["messages"])), 1)
        self.assertEqual(DeclaredBib.objects.get().bib, "7")
        self.client.post(self._url("declare"), {"action": "remove"})
        self.assertFalse(DeclaredBib.objects.exists())

    def test_a_named_bib_in_no_photo_is_said_to_have_none_yet(self):
        said = "No photos with bib %s yet."
        self._declare("404")  # it has no card (Story 3.8), and nothing said that it was kept
        self.assertContains(self.client.get(in_language(self._url("event"), "en")), said % "404")
        self._declare("7")
        self.assertNotContains(self.client.get(in_language(self._url("event"), "en")), said % "7")

    def test_a_bib_of_an_added_person_in_no_photo_is_said_to_have_none_yet(self):
        from accounts.models import VirtualMember

        child = VirtualMember.objects.create(
            owner=self.member, last_name="Lee", first_name="Kid", gender="M", birth_date=datetime.date(2015, 1, 1)
        )
        self.client.force_login(self.member)
        for bib, found in (("404", False), ("7", True)):
            self.client.post(self._url("declare"), {"bib": bib, "person": child.pk, "action": "save"})
            page = self.client.get(in_language(self._url("event"), "en"))
            (self.assertNotContains if found else self.assertContains)(page, f"{child}: No photos with bib {bib} yet.")

    def test_a_named_bib_is_read_as_an_index_reads_a_bib(self):
        for bib in ("7\x07", "x" * 33, "   "):
            with self.subTest(bib=bib):
                self._declare(bib)
                self.assertFalse(DeclaredBib.objects.exists())

    def test_a_named_bib_changes_nothing_anybody_else_sees(self):
        holder = self._registration(last="Holder")
        self._bib(holder, "7")
        actions.decide(holder, self.photos[2], PhotoDecision.State.NOT_ME, None)
        before = (list(actions.bib_photos(self.race, "7")), list(actions.registration_photos(holder)))
        self._declare("7")
        self.assertEqual((list(actions.bib_photos(self.race, "7")), list(actions.registration_photos(holder))), before)
        # a holder's marks are about the holder: the photo they crossed out stays in the named bib's album
        named = actions.declared_photos(DeclaredBib.objects.get())
        self.assertEqual([p.photo_uuid.int - 1 for p in named], [1, 2])

    def test_nobody_else_opens_a_named_bibs_album(self):
        self._declare("7")
        declared = DeclaredBib.objects.get()
        self.client.force_login(self.stranger)
        self.assertEqual(self.client.get(self._url("declared", declared.pk)).status_code, 404)
        self.assertEqual(self.client.get(self._url("declared_archive", declared.pk)).status_code, 404)
        self.assertEqual(self.client.get(self._url("event")).context["declared_cards"], [])
        self.client.logout()
        self.assertEqual(self.client.get(self._url("declared", declared.pk)).status_code, 302)
        self.assertIsNone(self.client.get(self._url("event")).context["declare_form"])

    def _token(self, user):
        user.api_token = uuid.uuid4()
        user.save(update_fields=["api_token"])
        return {"HTTP_AUTHORIZATION": f"Bearer {user.api_token}"}

    def test_the_api_names_changes_and_takes_back_a_bib_by_the_pages_rules(self):
        auth = self._token(self.member)
        url = f"/api/v1/event-photos/competitions/{self.race.pk}/my-bib"

        def name(bib):
            return self.client.put(url, {"bib": bib}, content_type="application/json", **auth)

        named = name(" 7 ")
        self.assertEqual((named.status_code, named.json()["bib"]), (200, "7"))
        self.assertEqual(name("8").json()["id"], named.json()["id"])  # one bib per member and event
        for bad in ("7\x07", "x" * 33):
            with self.subTest(bib=bad):
                self.assertEqual(name(bad).status_code, 422)
        cards = self.client.get("/api/v1/event-photos/me/declared-bibs", **auth).json()
        self.assertEqual(
            [(c["bib"], c["own"], c["count"], c["confirmed"], c["state"]) for c in cards], [("8", True, 1, 1, "ready")]
        )
        album = f"/api/v1/event-photos/declared-bibs/{named.json()['id']}/photos"
        photos = self.client.get(album, **auth).json()["photos"]
        self.assertEqual(
            [(p["file_name"], p["confirmed"], p["decision"]) for p in photos], [("IMG_0003.jpg", True, None)]
        )
        self._bib(self._own_registration(), "12")  # the start list bound a bib: it takes the named one's place
        self.assertEqual(name("7").status_code, 409)
        self.assertEqual(self.client.get("/api/v1/event-photos/me/declared-bibs", **auth).json(), [])
        self.assertEqual(self.client.get(album, **auth).status_code, 404)
        self.assertEqual(self.client.delete(url, **auth).status_code, 204)
        self.assertFalse(DeclaredBib.objects.exists())

    def test_the_api_shows_a_named_bib_to_its_member_and_their_manager_and_to_nobody_else(self):
        self._declare("7")
        declared = DeclaredBib.objects.get()
        coach_auth = self._token(self._managed_by_a_coach())
        album = f"/api/v1/event-photos/declared-bibs/{declared.pk}/photos"
        cards = self.client.get("/api/v1/event-photos/me/declared-bibs", **coach_auth).json()
        self.assertEqual(
            [(c["declared_bib_id"], c["own"], c["participant"]) for c in cards], [(declared.pk, False, "Aliya Nur")]
        )
        self.assertEqual(self.client.get(album, **coach_auth).status_code, 200)
        archive = self.client.get(album + "/archive", **coach_auth)
        self.assertEqual(archive["Content-Type"], "application/zip")
        b"".join(archive.streaming_content)
        # my-bib is always the caller's own: a manager names nothing for the member
        coachs = self.client.put(
            f"/api/v1/event-photos/competitions/{self.race.pk}/my-bib",
            {"bib": "9"},
            content_type="application/json",
            **coach_auth,
        )
        self.assertEqual(coachs.status_code, 200)
        self.assertEqual(DeclaredBib.objects.get(user=self.member).bib, "7")
        stranger_auth = self._token(self.stranger)
        for url in (album, album + "/archive"):
            with self.subTest(url):
                self.assertEqual(self.client.get(url, **stranger_auth).status_code, 404)
        self.assertEqual(self.client.get("/api/v1/event-photos/me/declared-bibs", **stranger_auth).json(), [])


class OpenPhotoTests(EventPhotosTestCase):
    """A photo opens as itself, also in Dropbox's phone app: by the file's own address, which the app
    opens as the file -- a folder's preview address it opens as the whole folder."""

    def setUp(self):
        super().setUp()
        self._publish(_index([_photo(1), _photo(2)]))
        self.photo = IndexedPhoto.objects.get(photo_uuid=uuid.UUID(int=2))
        self.own_address = "https://www.dropbox.com/scl/fo/abc123/AK12/IMG_0001.jpg?rlkey=k&dl=0"

    def _url(self, name, *args):
        from django.urls import reverse

        return reverse(f"event_photos:{name}", args=[self.race.pk, *args])

    def test_a_photo_opens_by_the_files_own_address_which_is_asked_for_once(self):
        page = self.client.get(self._url("album", self.album.pk))
        self.assertContains(page, f'href="{self._url("open", self.photo.pk)}"')
        self.assertNotContains(page, "preview=")
        for _ in range(2):
            opened = self.client.get(self._url("open", self.photo.pk))
            self.assertRedirects(opened, self.own_address, fetch_redirect_response=False)
        self.assertEqual(FakeAdapter.links_asked, 1)
        listed = self.client.get(f"/api/v1/event-photos/albums/{self.album.pk}/photos").json()["photos"]
        api_link = next(p["open_url"] for p in listed if p["id"] == self.photo.pk)
        self.assertEqual(api_link, f"http://testserver/api/v1/event-photos/photos/{self.photo.pk}/open")
        self.assertRedirects(self.client.get(api_link), self.own_address, fetch_redirect_response=False)
        self.assertEqual(FakeAdapter.links_asked, 1)

    def test_while_dropbox_cannot_be_asked_a_photo_opens_by_the_folders_preview_as_before(self):
        from event_photos.dropbox import DropboxError

        with mock.patch.object(FakeAdapter, "file_url", side_effect=DropboxError("unavailable")):
            opened = self.client.get(self._url("open", self.photo.pk))
        self.assertIn("&preview=IMG_0001.jpg", opened["Location"])
        self.assertEqual(IndexedPhoto.objects.get(pk=self.photo.pk).file_url, "")

    def test_with_both_storage_slots_busy_a_photo_opens_by_the_folders_preview_at_once(self):
        from threading import BoundedSemaphore

        slots = BoundedSemaphore(2)
        slots.acquire()
        slots.acquire()
        with mock.patch.object(actions, "_STORAGE_SLOTS", slots):
            opened = self.client.get(self._url("open", self.photo.pk))
        self.assertIn("&preview=IMG_0001.jpg", opened["Location"])
        self.assertEqual(FakeAdapter.links_asked, 0)

    def test_a_hidden_photo_does_not_open_and_a_moved_one_is_asked_for_again(self):
        self.client.get(self._url("open", self.photo.pk))
        IndexedPhoto.objects.filter(pk=self.photo.pk).update(is_hidden=True)
        self.assertEqual(self.client.get(self._url("open", self.photo.pk)).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/event-photos/photos/{self.photo.pk}/open").status_code, 404)
        IndexedPhoto.objects.filter(pk=self.photo.pk).update(is_hidden=False)
        moved = _photo(1)
        moved["original"]["path"] = "day-2/IMG_0001.jpg"
        self._publish(_index([moved, _photo(2)], revision=2))
        self.assertEqual(IndexedPhoto.objects.get(pk=self.photo.pk).file_url, "")
        self.assertIn("/day-2/IMG_0001.jpg?", self.client.get(self._url("open", self.photo.pk))["Location"])
