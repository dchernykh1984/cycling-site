"""An event's schedule through the API (issue #614, Story 6): `schedule` in, out and refused, and `start_at`."""

import datetime
import json
import uuid
from decimal import Decimal
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import User
from calendar_app import schedule
from calendar_app.models import Competition, CompetitionScheduleItem
from locations.models import add_location_child
from registrations.models import RegistrationCategory
from trainer.models import GroupRide

UTC = datetime.UTC
URL = "/api/v1/competitions/"


def _user(name, role):
    return User.objects.create_user(
        username=name, email=f"{name}@example.com", password="pw", role=role, api_token=uuid.uuid4()
    )


class ScheduleApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        kz = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(kz, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.arena = add_location_child(
            cls.city, name="Arena", name_ru="Arena", lat=Decimal("43.22"), lng=Decimal("76.85")
        )
        cls.shop = add_location_child(cls.city, name="Shop", name_ru="Shop", lat=Decimal("43.1"), lng=Decimal("76.9"))
        cls.organizer = _user("organizer", User.Role.ORGANIZER)

    def _headers(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}"}

    def _create(self, **payload):
        body = {"title": {"ru": "Gonka"}, "date_start": "2026-12-13", "location_id": self.arena.pk, **payload}
        return self.client.post(URL, json.dumps(body), content_type="application/json", **self._headers())

    def _patch(self, event, **payload):
        return self.client.patch(
            f"{URL}{event.pk}", json.dumps(payload), content_type="application/json", **self._headers()
        )

    def _read(self, event):
        return self.client.get(f"{URL}{event.pk}", **self._headers()).json()

    def _event(self, **kwargs):
        defaults = {
            "title_ru": "Gonka",
            "date_start": datetime.date(2026, 12, 13),
            "location": self.arena,
            "status": Competition.Status.APPROVED,
            "approved_at": timezone.now(),
            "submitted_by": self.organizer,
        }
        return Competition.objects.create(**{**defaults, **kwargs})

    def test_every_event_carries_a_schedule_and_its_start_none_by_default(self):
        event = self._event()
        body = self._read(event)
        self.assertEqual((body["schedule"], body["start_at"]), ([], None))
        listed = self.client.get(URL).json()
        self.assertEqual([(e["schedule"], e["start_at"]) for e in listed], [([], None)])

    def test_a_create_takes_the_event_s_own_rows_and_gives_them_back_in_order(self):
        rows = [
            {"time": "05:00", "text": {"ru": "Start", "en": "Start"}, "start": True, "location_id": self.arena.pk},
            {"time": "04:30:00", "text": {"ru": "Sbor"}, "point": {"lat": 43.1, "lng": 76.95}},
        ]
        response = self._create(schedule=rows)
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(
            body["schedule"],
            [
                {
                    "day": 1, "time": "04:30", "text": {"ru": "Sbor", "kk": "", "en": ""}, "start": False,
                    "source": "event", "location_id": None, "point": {"lat": 43.1, "lng": 76.95},
                    "ride_id": None, "category_id": None, "last_start": False, "cancelled": False,
                },
                {
                    "day": 1, "time": "05:00", "text": {"ru": "Start", "kk": "", "en": "Start"}, "start": True,
                    "source": "event", "location_id": self.arena.pk, "point": None,
                    "ride_id": None, "category_id": None, "last_start": False, "cancelled": False,
                },
            ],
        )  # fmt: skip
        self.assertEqual(body["start_at"], "2026-12-13T05:00:00+05:00")

    def test_a_patch_replaces_the_rows_leaves_them_when_silent_clears_them_with_none_and_refuses_null(self):
        event = self._event()
        CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(7, 0), is_start=True)
        self.assertEqual(self._patch(event, schedule=[{"time": "08:00", "start": True}]).status_code, 200)
        self.assertEqual(list(event.schedule.values_list("time", flat=True)), [datetime.time(8, 0)])
        self.assertEqual(self._patch(event, title={"ru": "Drugaya"}).status_code, 200)
        self.assertEqual(event.schedule.count(), 1)
        response = self._patch(event, schedule=None)
        self.assertEqual(response.status_code, 422)
        self.assertIn("schedule cannot be null", response.json()["detail"])
        self.assertEqual(self._patch(event, schedule=[]).status_code, 200)
        self.assertFalse(event.schedule.exists())

    def test_a_ride_s_rows_are_given_marked_and_passed_over_when_sent_back(self):
        event = self._event(registration_enabled=True)
        elite = RegistrationCategory.objects.create(competition=event, name="Elite", order=0)
        later = RegistrationCategory.objects.create(competition=event, name="M40", order=1)
        race = GroupRide.objects.create(
            route="center", host=self.organizer, start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC),
            competition=event, group_gap_s=120,
        )  # fmt: skip
        CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(18, 30), text_ru="Discord")
        with mock.patch.object(schedule, "ride_rows", wraps=schedule.ride_rows) as built:
            body = self._read(event)
        self.assertEqual(built.call_count, 1)  # its rows built once a response, its link lines built from them
        rides = [r for r in body["schedule"] if r["source"] == "virtual_ride"]
        self.assertEqual(
            [(r["ride_id"], r["category_id"], r["time"], r["start"]) for r in rides],
            [(race.pk, elite.pk, "19:00", True), (race.pk, later.pk, "19:02", True)],
        )
        self.assertEqual(body["start_at"], "2026-12-13T19:00:00+05:00")
        self.assertEqual(self._patch(event, schedule=body["schedule"]).status_code, 200)
        self.assertEqual(list(event.schedule.values_list("text_ru", flat=True)), ["Discord"])
        # twenty rows of its own beside the ride's, and a ride's start before the event's first day, go back as read
        for minute in range(19):
            CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(20, minute))
        Competition.objects.filter(pk=event.pk).update(date_start=datetime.date(2026, 12, 14))
        body = self._read(event)
        self.assertEqual(len(body["schedule"]), 22)
        self.assertEqual({r["day"] for r in body["schedule"] if r["source"] == "virtual_ride"}, {0})
        self.assertEqual(self._patch(event, schedule=body["schedule"]).status_code, 200)
        self.assertEqual(event.schedule.count(), 20)

    def test_each_wrong_row_is_a_422_naming_the_row_and_its_field(self):
        held = self._event(virtual_ride=GroupRide.objects.create(
            route="center", host=self.organizer, start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC)
        ).pk)  # fmt: skip
        cases = [
            ([{"text": {"ru": "x"}}], "time"),
            ([{"time": "07:00:30"}], "time"),
            ([{"time": "07:00+05:00"}], "time"),
            ([{"time": 25200}], "time"),
            ([{"time": "07:00", "text": {"kk": "x" * 101}}], "kk"),
            ([{"time": "07:00"}] * 21, "schedule"),
            ([{"time": "07:00", "day": 0}], "schedule[0].day"),
            ([{"time": "07:00", "day": 2}], "schedule[0].day"),
            ([{"time": "07:00", "start": True}, {"time": "08:00", "start": True}], "schedule[1].start"),
            ([{"time": "07:00", "location_id": self.arena.pk, "point": {"lat": 43.1, "lng": 76.9}}], "schedule[0]"),
            ([{"time": "07:00", "location_id": self.city.pk}], "schedule[0].location_id"),
            ([{"time": "07:00", "point": {"lat": 91, "lng": 76.9}}], "lat"),
        ]
        for rows, named in cases:
            with self.subTest(named=named, rows=rows[:2]):
                response = self._create(schedule=rows)
                self.assertEqual(response.status_code, 422, response.content)
                self.assertIn(named, json.dumps(response.json()))
        response = self._patch(held, schedule=[{"time": "07:00", "start": True}])
        self.assertEqual(response.status_code, 422)
        self.assertIn("schedule[0].start", response.json()["detail"])
        self.assertEqual(Competition.objects.count(), 1)

    def test_a_client_that_does_not_know_the_schedule_creates_and_patches_as_before(self):
        response = self._create()
        self.assertEqual(response.status_code, 201)
        event = Competition.objects.get(pk=response.json()["id"])
        self.assertFalse(event.schedule.exists())
        CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(7, 0), is_start=True)
        self.assertEqual(self._patch(event, url_route="https://example.kz/route").status_code, 200)
        self.assertTrue(event.schedule.exists())

    def test_start_at_is_only_read(self):
        response = self._create(start_at="2026-12-13T07:00:00+05:00")
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.json()["start_at"])

    def test_a_ride_cancelled_gives_no_start(self):
        ride = GroupRide.objects.create(
            route="center", host=self.organizer, start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC),
            cancelled=True,
        )  # fmt: skip
        body = self._read(self._event(virtual_ride=ride.pk))
        self.assertIsNone(body["start_at"])
        self.assertEqual([(r["source"], r["cancelled"]) for r in body["schedule"]], [("virtual_ride", True)])

    def test_dates_shortened_past_a_row_s_day_are_refused(self):
        event = self._event(date_end=datetime.date(2026, 12, 14))
        CompetitionScheduleItem.objects.create(competition=event, day=2, time=datetime.time(1, 30))
        response = self._patch(event, date_end=None)
        self.assertEqual(response.status_code, 422)
        self.assertIn("date_end", response.json()["detail"])

    def test_the_list_s_queries_do_not_grow_with_its_events(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.client.get(URL)
            return len(captured)

        first = self._event()
        CompetitionScheduleItem.objects.create(competition=first, time=datetime.time(7, 0), is_start=True)
        queries()  # what a first request reads once and keeps
        one = queries()
        for day in (14, 15):
            event = self._event(date_start=datetime.date(2026, 12, day))
            CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(7, 0), is_start=True)
        self.assertEqual(queries(), one)
