"""An event that is over is deleted only by an administrator: its riders' protocols, results and photos stay theirs
(the maintainer, 2026-12-22; specs/716-invite-only-virtual-rides). Its author deletes it while it is ahead or on."""

import datetime
import shutil
import tempfile
import uuid
from decimal import Decimal
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app.models import Competition
from locations.models import Location, add_location_child
from registrations.tests import make_open_competition, make_user
from trainer.models import GroupRide

API = "/api/v1/virtual-ride"
MEDIA = tempfile.mkdtemp()


def _days_from_today(days: int) -> datetime.date:
    return timezone.localdate() + datetime.timedelta(days=days)


class DeletingAnEventOverTests(TestCase):
    def setUp(self):
        self.author = make_user("author", role=User.Role.ORGANIZER, first_name="Author", last_name="Rider")
        self.admin = make_user("admin", role=User.Role.ADMIN, first_name="Admin", last_name="Rider")
        self.over = make_open_competition(submitted_by=self.author, date_start=_days_from_today(-3))
        self.ahead = make_open_competition(submitted_by=self.author, date_start=_days_from_today(3))

    def client_of(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def test_its_author_does_not_delete_it_on_the_site(self):
        answer = self.client_of(self.author).post(reverse("competition_delete", args=[self.over.pk]))
        self.assertEqual(answer.status_code, 403)
        self.assertFalse(Competition.objects.get(pk=self.over.pk).is_deleted)

    def test_nor_through_the_api(self):
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        answer = Client().delete(
            f"/api/v1/competitions/{self.over.pk}", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}"
        )
        self.assertEqual(answer.status_code, 403, answer.content)
        self.assertIn("deleted only by an administrator", answer.json()["detail"])
        self.assertFalse(Competition.objects.get(pk=self.over.pk).is_deleted)

    def test_an_admin_does(self):
        answer = self.client_of(self.admin).post(reverse("competition_delete", args=[self.over.pk]))
        self.assertEqual(answer.status_code, 302)
        self.assertTrue(Competition.objects.get(pk=self.over.pk).is_deleted)

    def test_its_author_deletes_one_still_ahead(self):
        answer = self.client_of(self.author).post(reverse("competition_delete", args=[self.ahead.pk]))
        self.assertEqual(answer.status_code, 302)
        self.assertTrue(Competition.objects.get(pk=self.ahead.pk).is_deleted)

    def test_its_page_offers_its_author_no_delete_and_says_who_deletes_it(self):
        delete = reverse("competition_delete", args=[self.over.pk])
        page = self.client_of(self.author).get(reverse("competition_detail", args=[self.over.pk]))
        self.assertNotContains(page, delete)
        self.assertContains(page, 'id="over-deleted-by-admins"')
        admins = self.client_of(self.admin).get(reverse("competition_detail", args=[self.over.pk]))
        self.assertContains(admins, delete)
        self.assertNotContains(admins, 'id="over-deleted-by-admins"')

    def test_the_cabinet_offers_no_delete_for_it_and_one_for_an_event_ahead(self):
        page = self.client_of(self.author).get(reverse("account_profile"))
        self.assertNotContains(page, reverse("competition_delete", args=[self.over.pk]))
        self.assertContains(page, reverse("competition_delete", args=[self.ahead.pk]))

    def test_its_last_ride_is_not_cancelled_by_its_author_either(self):
        # the event's last ride still on takes the event with it: the same rule (an event left so by hand)
        start = (timezone.now() + datetime.timedelta(hours=2)).isoformat()
        made = self.client_of(self.author).post(
            f"{API}/groups",
            {"route": "granfondo", "route_name": "Granfondo 2026", "start_at": start, "kind": "ride"},
            content_type="application/json",
        )
        self.assertEqual(made.status_code, 201, made.content)
        Competition.objects.filter(pk=self.over.pk).update(virtual_ride=made.json()["id"])
        answer = self.client_of(self.author).post(f"{API}/groups/{made.json()['id']}/cancel?delete_event=true")
        self.assertEqual(answer.status_code, 403, answer.content)
        self.assertFalse(Competition.objects.get(pk=self.over.pk).is_deleted)


class MovingAnEventOverAheadTests(TestCase):
    """Moved ahead again -- its days, or its place -- an event that was over would be its author's to delete after all:
    below an admin that is refused (review, cycle 9)."""

    def setUp(self):
        self.author = make_user("mover", role=User.Role.PARTICIPANT, first_name="Mover", last_name="Rider")
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        self.admin = make_user("admin", role=User.Role.ADMIN, first_name="Admin", last_name="Rider")
        self.over = make_open_competition(submitted_by=self.author, date_start=_days_from_today(-3))

    def patch(self, user, **fields):
        return Client().patch(
            f"/api/v1/competitions/{self.over.pk}",
            fields,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {user.api_token}",
        )

    def test_its_author_does_not_move_it_ahead_through_the_api_and_so_does_not_delete_it(self):
        answer = self.patch(self.author, date_start=_days_from_today(2).isoformat())
        self.assertEqual(answer.status_code, 403, answer.content)
        self.assertEqual(Competition.objects.get(pk=self.over.pk).date_start, _days_from_today(-3))
        gone = Client().delete(
            f"/api/v1/competitions/{self.over.pk}", HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}"
        )
        self.assertEqual(gone.status_code, 403)

    def test_nor_on_its_edit_page(self):
        client = Client()
        client.force_login(self.author)
        payload = {
            "title_ru": "Moved",
            "date_start": _days_from_today(2).isoformat(),
            "materials-TOTAL_FORMS": "0",
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
        }
        page = client.post(reverse("competition_edit", args=[self.over.pk]), payload)
        self.assertEqual(page.status_code, 200)
        self.assertIn("date_start", page.context["form"].errors)
        self.assertEqual(Competition.objects.get(pk=self.over.pk).date_start, _days_from_today(-3))

    def test_its_author_still_mends_its_days_in_the_past(self):
        self.assertEqual(self.patch(self.author, date_start=_days_from_today(-4).isoformat()).status_code, 200)

    def test_an_admin_moves_it_ahead(self):
        self.admin.api_token = uuid.uuid4()
        self.admin.save(update_fields=["api_token"])
        self.assertEqual(self.patch(self.admin, date_start=_days_from_today(2).isoformat()).status_code, 200)


@override_settings(MEDIA_ROOT=MEDIA)
class RefusedEditTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def test_an_edit_refused_for_moving_it_ahead_leaves_no_file_on_the_disk(self):
        # it was refused after the save, its upload already written and named by no row (review, cycle 11)
        author = make_user("uploader", role=User.Role.ORGANIZER, first_name="Up", last_name="Loader")
        over = make_open_competition(submitted_by=author, date_start=_days_from_today(-3))
        client = Client()
        client.force_login(author)
        payload = {
            "title_ru": "Over",
            "date_start": _days_from_today(5).isoformat(),
            "materials-TOTAL_FORMS": "0",
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
            "file_regulations": SimpleUploadedFile("regs.pdf", b"%PDF-1.4 rules", content_type="application/pdf"),
        }
        with self.captureOnCommitCallbacks(execute=True):
            page = client.post(reverse("competition_edit", args=[over.pk]), payload)
        self.assertEqual(page.status_code, 200)
        self.assertEqual([path for path in Path(MEDIA).rglob("*") if path.is_file()], [])


class OwnRowsOfAnEventOverTests(TestCase):
    """An event held in a virtual ride offers its own rows up to the day after its ride's: one there, added once the
    event is over, would stretch its days to today and leave it its author's to delete (review, cycle 10)."""

    def setUp(self):
        self.author = make_user("rows", role=User.Role.ORGANIZER, first_name="Rows", last_name="Rider")
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        start = (timezone.now() - datetime.timedelta(days=1)).replace(hour=12, minute=0, second=0, microsecond=0)
        ride = GroupRide.objects.create(
            route="granfondo", route_name="G", kind=GroupRide.Kind.RIDE, host=self.author, start_at=start
        )
        self.day = start.astimezone(datetime.UTC).date()  # its place has no coordinates: UTC
        self.event = make_open_competition(submitted_by=self.author, date_start=self.day, virtual_ride=ride.pk)

    def _days(self):
        event = Competition.objects.get(pk=self.event.pk)
        return event.date_start, event.last_day

    def test_its_row_on_the_day_after_does_not_move_it_ahead_through_the_api(self):
        answer = Client().patch(
            f"/api/v1/competitions/{self.event.pk}",
            {"schedule": [{"source": "event", "day": 2, "time": "10:00"}]},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.author.api_token}",
        )
        self.assertEqual(answer.status_code, 403, answer.content)
        self.assertEqual(self._days(), (self.day, self.day))

    def test_nor_on_its_edit_page(self):
        client = Client()
        client.force_login(self.author)
        payload = {
            "title_ru": "Rows",
            "date_start": self.day.isoformat(),
            "materials-TOTAL_FORMS": "0",
            "materials-INITIAL_FORMS": "0",
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
            "schedule-TOTAL_FORMS": "1",
            "schedule-INITIAL_FORMS": "0",
            "schedule-MIN_NUM_FORMS": "0",
            "schedule-MAX_NUM_FORMS": "1000",
            "schedule-0-day": "2",
            "schedule-0-time": "10:00",
            "schedule-0-text_ru": "Awards",
        }
        page = client.post(reverse("competition_edit", args=[self.event.pk]), payload)
        self.assertEqual(page.status_code, 200)
        self.assertIn("date_start", page.context["form"].errors)
        self.assertEqual(self._days(), (self.day, self.day))


class MovedWestTests(TestCase):
    """An event held in a ride takes its days from it at its new place only once saved: moved west across the date
    line it stays over, and was refused all the same by its old days read at its new place (review, cycle 12)."""

    def setUp(self):
        self.author = make_user("west", role=User.Role.ORGANIZER, first_name="West", last_name="Rider")
        kiribati = add_location_child(None, name="Kiribati", name_ru="Kiribati")
        islands = add_location_child(kiribati, name="Line Islands", name_ru="Line Islands")
        kiritimati = add_location_child(
            islands, name="Kiritimati", name_ru="Kiritimati", lat=Decimal("1.87"), lng=Decimal("-157.36")
        )
        self.east = add_location_child(  # UTC+14
            kiritimati, name="K venue", name_ru="K venue", lat=Decimal("1.871"), lng=Decimal("-157.361")
        )
        usa = add_location_child(None, name="USA", name_ru="USA")
        hawaii = add_location_child(usa, name="Hawaii", name_ru="Hawaii")
        honolulu = add_location_child(
            hawaii, name="Honolulu", name_ru="Honolulu", lat=Decimal("21.31"), lng=Decimal("-157.86")
        )
        self.west = add_location_child(  # UTC-10
            honolulu, name="H venue", name_ru="H venue", lat=Decimal("21.311"), lng=Decimal("-157.861")
        )
        ride = GroupRide.objects.create(
            route="granfondo",
            route_name="G",
            kind=GroupRide.Kind.RIDE,
            host=self.author,
            start_at=timezone.now() - datetime.timedelta(hours=24),
        )
        event = make_open_competition(
            submitted_by=self.author, location=self.east, date_start=datetime.date(2000, 1, 1), virtual_ride=ride.pk
        )
        event.follow_rides()  # its ride's day at Kiritimati: yesterday there
        self.event = Competition.objects.get(pk=event.pk)

    def test_moved_west_it_stays_over_and_the_move_is_taken(self):
        self.assertTrue(self.event.is_over)
        client = Client()
        client.force_login(self.author)
        answer = client.post(
            reverse("competition_edit", args=[self.event.pk]),
            {"title_ru": self.event.title_ru, "location": str(self.west.pk)},
        )
        self.assertEqual(answer.status_code, 302)
        moved = Competition.objects.get(pk=self.event.pk)
        self.assertEqual(moved.location_id, self.west.pk)
        self.assertTrue(moved.is_over)


class IsOverTests(TestCase):
    """Over once its last day is gone at its place, whatever the day in UTC."""

    NOW = datetime.datetime(2026, 9, 2, 5, 0, tzinfo=datetime.UTC)  # 19:00 on the 1st in Honolulu

    def _event(self, last_day, location=None) -> Competition:
        made = Competition.objects.create(
            title_ru="R", date_start=last_day, status=Competition.Status.APPROVED, location=location
        )
        return Competition.objects.get(pk=made.pk)  # nothing of its place read yet

    def _over(self, event) -> bool:
        with mock.patch("django.utils.timezone.now", return_value=self.NOW):
            return event.is_over

    def test_its_last_day_is_not_over_while_it_lasts_at_its_place(self):
        honolulu = Location.add_root(name_ru="Honolulu", name_en="Honolulu", lat=21.31, lng=-157.86)
        self.assertFalse(self._over(self._event(datetime.date(2026, 9, 1), honolulu)))

    def test_it_is_over_where_that_day_is_gone(self):
        utc = Location.add_root(name_ru="Nowhere", name_en="Nowhere")  # no coordinates: UTC
        self.assertTrue(self._over(self._event(datetime.date(2026, 9, 1), utc)))

    def test_a_day_far_from_the_utc_one_reads_nothing_of_its_place(self):
        place = Location.add_root(name_ru="Nowhere", name_en="Nowhere")
        gone, ahead = self._event(datetime.date(2026, 8, 30), place), self._event(datetime.date(2026, 9, 3), place)
        with self.assertNumQueries(0):
            self.assertTrue(self._over(gone))
            self.assertFalse(self._over(ahead))
