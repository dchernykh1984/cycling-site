"""What becomes of an event's files (calendar_app.files; the maintainer, 2026-12-02): a replaced one leaves the disk,
a deleted event's leave it at once, a participant's event keeps at most EVENT_FILES_PARTICIPANT_MAX_MB, and the owners
see which events and people take the disk (stats.disk_usage)."""

import datetime
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from accounts.adapters import user_display
from accounts.models import User
from calendar_app.models import Competition, CompetitionMaterial, EventUpload
from protocols.models import Protocol, ProtocolVersion
from stats import disk_usage
from trainer import tracks
from trainer.models import VirtualRide

MEDIA = tempfile.mkdtemp()
PART = 600_000  # bytes: two of them are over 1 MB, one is not
# the events here still to come: one that is over is deleted by an admin alone (tests/test_deleting_events_over.py)
AHEAD = datetime.date.today() + datetime.timedelta(days=30)


def _pdf(name: str, size: int = PART) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, b"%PDF-1.4 " + b"0" * (size - 9), content_type="application/pdf")


def _member(name: str, role: str) -> User:
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)


@override_settings(MEDIA_ROOT=MEDIA, EVENT_FILES_PARTICIPANT_MAX_MB=1, EVENT_FILES_PARTICIPANT_DAILY_MB=1)
class EventFilesTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.author = _member("files-author", User.Role.PARTICIPANT)
        self.comp = Competition.objects.create(
            title_ru="Race with files",
            date_start=AHEAD,
            status=Competition.Status.APPROVED,
            submitted_by=self.author,
        )
        self.comp.file_announcement.save("announcement.pdf", ContentFile(b"%PDF-1.4 " + b"0" * PART))
        self.client.force_login(self.author)

    def _edit(self, files=None, materials=None, **fields):
        payload = {
            "title_ru": "Race with files",
            "date_start": AHEAD.isoformat(),
            "materials-TOTAL_FORMS": str(len(materials or [])),
            "materials-INITIAL_FORMS": str(sum(1 for row in materials or [] if "id" in row)),
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
            **fields,
            **(files or {}),
        }
        for index, row in enumerate(materials or []):
            payload |= {f"materials-{index}-{key}": value for key, value in row.items()}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("competition_edit", args=[self.comp.pk]), payload)


class ReplacedFileTests(EventFilesTestCase):
    def test_a_replaced_event_file_leaves_the_disk(self):
        old = Path(self.comp.file_announcement.path)
        self._edit({"file_announcement": _pdf("new.pdf")})
        self.comp.refresh_from_db()
        self.assertFalse(old.exists())
        self.assertTrue(Path(self.comp.file_announcement.path).exists())

    def test_a_file_left_alone_stays(self):
        kept = Path(self.comp.file_announcement.path)
        self._edit()
        self.assertTrue(kept.exists())

    def test_a_form_that_does_not_save_keeps_the_old_file(self):
        kept = Path(self.comp.file_announcement.path)
        response = self._edit({"file_announcement": _pdf("new.pdf")}, title_ru="")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(kept.exists())
        self.comp.refresh_from_db()
        self.assertEqual(Path(self.comp.file_announcement.path), kept)

    def test_a_save_the_disk_has_no_room_for_keeps_the_old_file(self):
        from unittest import mock

        kept = Path(self.comp.file_announcement.path)
        with mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=0)):
            self._edit({"file_announcement": _pdf("new.pdf")})
        self.assertTrue(kept.exists())
        self.comp.refresh_from_db()
        self.assertEqual(Path(self.comp.file_announcement.path), kept)


class DeletedEventTests(EventFilesTestCase):
    def _with_every_kind_of_file(self) -> list[Path]:
        material = CompetitionMaterial.objects.create(competition=self.comp, title="Results")
        material.file.save("results.pdf", ContentFile(b"%PDF-1.4 results"))
        protocol = Protocol.objects.create(competition=self.comp, protocol_type="absolute")
        protocol.html_file.save("protocol.html", ContentFile(b"<p>1. Rider</p>"))
        version = ProtocolVersion.objects.create(protocol=protocol, file_hash="x")
        version.html_file.save("v_protocol.html", ContentFile(b"<p>1. Rider</p>"))
        return [
            Path(path) for path in (self.comp.file_announcement.path, material.file.path, protocol.html_file.path)
        ] + [Path(version.html_file.path)]

    def _assert_gone(self, paths):
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.is_deleted)
        self.assertEqual([path for path in paths if path.exists()], [])
        self.assertFalse(self.comp.file_announcement)
        self.assertFalse(CompetitionMaterial.objects.filter(competition=self.comp).exclude(file="").exists())
        self.assertFalse(Protocol.objects.filter(competition=self.comp).exclude(html_file="").exists())

    def test_the_delete_button_takes_the_event_s_files_off_the_disk_at_once(self):
        paths = self._with_every_kind_of_file()
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("competition_delete", args=[self.comp.pk]))
        self._assert_gone(paths)

    def test_deleting_one_event_leaves_another_s_files_alone(self):
        other = Competition.objects.create(
            title_ru="Another race", date_start=AHEAD + datetime.timedelta(days=31), submitted_by=self.author
        )
        other.file_regulations.save("rules.pdf", ContentFile(b"%PDF-1.4 rules"))
        theirs = Path(other.file_regulations.path)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("competition_delete", args=[self.comp.pk]))
        self.assertTrue(theirs.exists())
        other.refresh_from_db()
        self.assertEqual(Path(other.file_regulations.path), theirs)

    def test_a_file_another_event_names_stays_until_the_last_lets_it_go(self):
        """A repeat keeps its original's files rather than writing them again (issue #613): one stored file, two
        events. Deleting either, or replacing the file on either, leaves it to the other; the last to let it go
        takes it off the disk."""
        kept = Path(self.comp.file_announcement.path)
        other = Competition.objects.create(
            title_ru="Its repeat",
            date_start=AHEAD + datetime.timedelta(days=7),
            submitted_by=self.author,
            file_announcement=self.comp.file_announcement.name,
        )
        self._edit({"file_announcement": _pdf("new.pdf")})
        self.assertTrue(kept.exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("competition_delete", args=[self.comp.pk]))
        self.assertTrue(kept.exists())
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("competition_delete", args=[other.pk]))
        self.assertFalse(kept.exists())

    def test_the_api_s_delete_does_the_same(self):
        paths = self._with_every_kind_of_file()
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.delete(
                f"/api/v1/competitions/{self.comp.pk}", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}"
            )
        self.assertEqual(response.status_code, 204)
        self._assert_gone(paths)


class ParticipantCapTests(EventFilesTestCase):
    def _refusal(self, total_mb: int) -> str:
        # said to the participant, in the second person (the maintainer, 2026-12-02)
        return gettext(
            "You can keep at most %(limit)s MB of files in an event; after this save it would hold %(total)s MB. "
            "Remove or replace a file, or ask an organizer to add it."
        ) % {"limit": 1, "total": total_mb}

    def test_a_participant_s_event_keeps_no_more_than_its_cap(self):
        response = self._edit({"file_regulations": _pdf("rules.pdf")})
        self.assertEqual(response.context["form"].non_field_errors(), [self._refusal(2)])
        self.comp.refresh_from_db()
        self.assertFalse(self.comp.file_regulations)

    def test_a_file_replaced_counts_as_the_new_one_only(self):
        self._edit({"file_announcement": _pdf("new.pdf")})
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.file_announcement.name.endswith(".pdf"))
        self.assertIn("new", self.comp.file_announcement.name)

    def test_a_material_removed_in_the_same_save_makes_room(self):
        material = CompetitionMaterial.objects.create(competition=self.comp, title="Old")
        material.file.save("old.pdf", ContentFile(b"%PDF-1.4 " + b"0" * 300_000))
        self._edit(
            materials=[
                {"id": str(material.pk), "title": "Old", "url": "", "DELETE": "on"},
                {"title": "New", "url": "", "file": _pdf("new.pdf", 300_000)},
            ]
        )
        self.assertEqual(list(self.comp.materials.values_list("title", flat=True)), ["New"])

    def test_an_event_already_past_the_cap_still_takes_a_save_that_adds_no_file(self):
        # an organizer's upload, or files from before the cap, never lock its author out of fixing a word
        self.comp.file_results.save("results.pdf", ContentFile(b"%PDF-1.4 " + b"0" * PART))
        self._edit(description_en="Race with files, the English words")
        self.comp.refresh_from_db()
        self.assertIn("Race with files, the English words", self.comp.description_en)

    def test_an_organizer_s_event_has_no_such_cap(self):
        organizer = _member("files-organizer", User.Role.ORGANIZER)
        Competition.objects.filter(pk=self.comp.pk).update(submitted_by=organizer)
        self.client.force_login(organizer)
        self._edit({"file_regulations": _pdf("rules.pdf")})
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.file_regulations)

    def test_a_new_event_of_a_participant_is_held_to_it_too(self):
        payload = {
            "title_ru": "Another race",
            "date_start": "2026-08-01",
            "file_announcement": _pdf("a.pdf"),
            "file_regulations": _pdf("b.pdf"),
        }
        response = self.client.post(reverse("calendar_submit"), payload)
        self.assertEqual(response.context["form"].non_field_errors(), [self._refusal(2)])
        self.assertFalse(Competition.objects.filter(title_ru="Another race").exists())
        # its materials are files of the event's too
        del payload["file_regulations"]
        payload |= {"materials-TOTAL_FORMS": "1", "materials-INITIAL_FORMS": "0"}
        payload |= {"materials-0-title": "Map", "materials-0-file": _pdf("c.pdf"), "file_announcement": _pdf("a.pdf")}
        response = self.client.post(reverse("calendar_submit"), payload)
        self.assertEqual(response.context["form"].non_field_errors(), [self._refusal(2)])
        self.assertFalse(Competition.objects.filter(title_ru="Another race").exists())


class DailyCapTests(EventFilesTestCase):
    def _refusal(self, total_mb: int, wait: str) -> str:
        return gettext(
            "You can upload at most %(limit)s MB of files in a day; with these it would be %(total)s MB in the last "
            "24 hours. You can upload them in %(wait)s, or ask an organizer to add them."
        ) % {"limit": 1, "total": total_mb, "wait": wait}

    def test_a_participant_uploads_no_more_than_the_day_s_cap_replacements_included(self):
        self._edit({"file_announcement": _pdf("first.pdf")})
        response = self._edit({"file_announcement": _pdf("second.pdf")})
        # the first upload stops counting a day after it: then these fit
        wait = gettext("%(hours)s h %(minutes)s min") % {"hours": 24, "minutes": 0}
        self.assertEqual(response.context["form"].non_field_errors(), [self._refusal(2, wait)])
        self.comp.refresh_from_db()
        self.assertIn("first", self.comp.file_announcement.name)
        self.assertEqual(EventUpload.objects.count(), 1)  # a refused save is not counted

    def test_the_refusal_says_when_the_files_would_fit(self):
        EventUpload.objects.create(user=self.author, bytes=PART, at=timezone.now() - datetime.timedelta(hours=23))
        response = self._edit({"file_announcement": _pdf("second.pdf")})
        wait = gettext("%(hours)s h %(minutes)s min") % {"hours": 1, "minutes": 0}
        self.assertEqual(response.context["form"].non_field_errors(), [self._refusal(2, wait)])

    @override_settings(EVENT_FILES_PARTICIPANT_MAX_MB=10)
    def test_files_more_than_a_day_s_cap_alone_are_told_so(self):
        response = self._edit({"file_regulations": _pdf("big.pdf", 2 * PART)})
        refusal = gettext(
            "You can upload at most %(limit)s MB of files in a day, and these alone take %(total)s MB. Save fewer at "
            "once, or ask an organizer to add them."
        ) % {"limit": 1, "total": 2}
        self.assertEqual(response.context["form"].non_field_errors(), [refusal])

    def test_a_day_later_there_is_room_again(self):
        self._edit({"file_announcement": _pdf("first.pdf")})
        EventUpload.objects.update(at=timezone.now() - datetime.timedelta(hours=25))
        self._edit({"file_announcement": _pdf("second.pdf")})
        self.comp.refresh_from_db()
        self.assertIn("second", self.comp.file_announcement.name)

    def test_a_save_with_no_file_is_never_held_by_it(self):
        self._edit({"file_announcement": _pdf("first.pdf")})
        EventUpload.objects.update(bytes=10 * 1024 * 1024)
        self._edit(description_en="English words")
        self.comp.refresh_from_db()
        self.assertIn("English words", self.comp.description_en)

    def test_an_organizer_has_no_daily_cap(self):
        organizer = _member("daily-organizer", User.Role.ORGANIZER)
        Competition.objects.filter(pk=self.comp.pk).update(submitted_by=organizer)
        self.client.force_login(organizer)
        self._edit({"file_announcement": _pdf("first.pdf")})
        self._edit({"file_announcement": _pdf("second.pdf")})
        self.comp.refresh_from_db()
        self.assertIn("second", self.comp.file_announcement.name)


class WaitTests(TestCase):
    def test_when_an_upload_fits_the_day(self):
        from calendar_app.files import wait_for

        frees = [(600, 400), (3600, 300)]  # seconds until each stops counting, bytes
        self.assertEqual(wait_for(frees, 200, 1000), 0)  # 700 + 200 fit now
        self.assertEqual(wait_for(frees, 500, 1000), 600)  # once the first goes
        self.assertEqual(wait_for(frees, 900, 1000), 3600)  # once both go
        self.assertIsNone(wait_for(frees, 1001, 1000))  # never: more than a day alone

    def test_the_wait_in_words(self):
        from calendar_app.files import wait_text

        self.assertEqual(wait_text(59), gettext("%(minutes)s min") % {"minutes": 1})
        self.assertEqual(wait_text(3601), gettext("%(hours)s h %(minutes)s min") % {"hours": 1, "minutes": 1})


class RoomTests(EventFilesTestCase):
    def _line(self, event_left: int, day_left: int) -> str:
        return gettext(
            "You can add %(event_left)s MB more to this event (of %(event_cap)s MB) and upload %(day_left)s MB more "
            "now (%(day_cap)s MB a day)."
        ) % {"event_left": event_left, "event_cap": 2, "day_left": day_left, "day_cap": 3}

    @override_settings(EVENT_FILES_PARTICIPANT_MAX_MB=2, EVENT_FILES_PARTICIPANT_DAILY_MB=3)
    def test_a_participant_sees_what_the_event_and_the_day_still_take(self):
        EventUpload.objects.create(user=self.author, bytes=1024 * 1024)
        page = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        self.assertContains(page, self._line(1, 2))  # 0.6 MB kept of 2; 1 MB uploaded of 3
        # what the page's check before sending counts with: the files kept, by field, and the day's uploads
        found = re.search(r'<script id="files-room-data" type="application/json">(.*?)</script>', page.text, re.S)
        data = json.loads(found.group(1))
        self.assertEqual((data["event_kept"], data["kept"]["file_announcement"]), (PART + 9, PART + 9))
        self.assertEqual([nbytes for _seconds, nbytes in data["frees"]], [1024 * 1024])

    @override_settings(EVENT_FILES_PARTICIPANT_MAX_MB=2, EVENT_FILES_PARTICIPANT_DAILY_MB=3)
    def test_a_new_event_has_the_whole_cap(self):
        # "New event": a member with events of their own meets the "Repeat" list first (issue #613)
        page = self.client.get(reverse("calendar_submit") + "?new=1")
        self.assertContains(page, self._line(2, 3))

    def test_an_organizer_sees_no_such_line(self):
        organizer = _member("room-organizer", User.Role.ORGANIZER)
        Competition.objects.filter(pk=self.comp.pk).update(submitted_by=organizer)
        self.client.force_login(organizer)
        page = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        self.assertNotContains(page, 'id="files-room"')
        self.assertNotContains(page, 'id="files-room-data"')


class DiskUsageTests(EventFilesTestCase):
    def test_the_owners_see_which_events_and_people_take_the_disk(self):
        deleted = Competition.objects.create(
            title_ru="Gone race", date_start=datetime.date(2026, 6, 1), is_deleted=True, submitted_by=self.author
        )
        deleted.file_results.save("results.pdf", ContentFile(b"%PDF-1.4 " + b"0" * 100))
        found = disk_usage.tops()
        self.assertEqual([row["id"] for row in found["events"]], [self.comp.pk, deleted.pk])
        self.assertEqual(found["events"][0]["bytes"], PART + 9)
        self.assertEqual(
            found["people"], [{"id": self.author.pk, "name": found["people"][0]["name"], "bytes": PART + 118}]
        )
        owner = _member("files-owner", User.Role.OWNER)
        self.client.force_login(owner)
        page = self.client.get("/en/stats/")
        self.assertContains(page, f'<a href="{reverse("competition_detail", args=[self.comp.pk])}">Race with files</a>')
        self.assertContains(page, 'Gone race <span class="text-muted">(deleted)</span>')
        owner.api_token = uuid.uuid4()
        owner.save(update_fields=["api_token"])
        api = self.client.get("/api/v1/stats/", HTTP_AUTHORIZATION=f"Bearer {owner.api_token}").json()
        self.assertEqual(api["disk"], found)

    def test_the_tracks_of_a_member_s_virtual_rides_count_to_them(self):
        """Their rides' tracks are files on the media disk since #597: they count to the member as well (the
        maintainer, 2026-12-06); a file missing from the disk takes nothing."""
        points = [[i, 43.24 + i / 1e5, 76.93, 832.0, i * 8.0, 8.0, 200, 88, 140] for i in range(600)]
        rides = [
            VirtualRide.objects.create(user=self.author, route="center", duration_s=600, distance_m=5000)
            for _ in range(2)
        ]
        rider = _member("files-rider", User.Role.PARTICIPANT)
        alone = VirtualRide.objects.create(user=rider, route="center", duration_s=600, distance_m=5000)
        before = {row["id"]: row["bytes"] for row in disk_usage.tops()["people"]}
        self.assertNotIn(rider.pk, before)  # nothing of theirs yet
        for ride in (*rides, alone):
            tracks.keep(ride, points, [])
        taken = tracks.path_of(rides[0].pk).stat().st_size
        tracks.path_of(rides[1].pk).unlink()
        people = {row["id"]: row["bytes"] for row in disk_usage.tops()["people"]}
        self.assertEqual(people[self.author.pk], before[self.author.pk] + taken)
        self.assertEqual(people[rider.pk], tracks.path_of(alone.pk).stat().st_size)
        self.client.force_login(_member("tracks-owner", User.Role.OWNER))
        page = self.client.get("/en/stats/")
        self.assertContains(page, "and the tracks of their virtual rides.")
        self.assertContains(page, f"<td>{user_display(rider)}</td>")  # a member with tracks alone has a row
