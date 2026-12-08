"""An event's optional schedule (issue #614): rows of a day, a time, a text in three languages, the mark of
the start and a place."""

import datetime
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import Competition, CompetitionScheduleItem
from locations.models import add_location_child

DAY = timezone.localdate() + datetime.timedelta(days=20)


def _event(**kwargs):
    defaults = {
        "title_ru": "Gonka",
        "date_start": DAY,
        "status": Competition.Status.APPROVED,
        "approved_at": timezone.now(),
    }
    return Competition.objects.create(**{**defaults, **kwargs})


def _row(event, time, **kwargs):
    return CompetitionScheduleItem.objects.create(competition=event, time=time, **kwargs)


class ScheduleRowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.venue = add_location_child(city, name="Medeu", name_ru="Medeu", lat=Decimal("43.15"), lng=Decimal("77.05"))
        cls.event = _event(location=cls.venue, date_end=DAY + datetime.timedelta(days=1))

    def test_rows_are_in_order_of_day_and_time_whatever_order_they_were_written_in(self):
        finish = _row(self.event, datetime.time(1, 30), day=2, text_ru="Finish")
        start = _row(self.event, datetime.time(22, 0), text_ru="Start", is_start=True)
        meeting = _row(self.event, datetime.time(21, 15), text_ru="Meeting")
        self.assertEqual(list(self.event.schedule.all()), [meeting, start, finish])

    def test_an_event_has_one_start_at_most(self):
        _row(self.event, datetime.time(7, 0), is_start=True)
        _row(self.event, datetime.time(6, 45))
        with self.assertRaises(IntegrityError), transaction.atomic():
            _row(self.event, datetime.time(8, 0), is_start=True)

    def test_two_events_each_have_their_own_start(self):
        other = _event()
        _row(self.event, datetime.time(7, 0), is_start=True)
        _row(other, datetime.time(7, 0), is_start=True)
        self.assertEqual(CompetitionScheduleItem.objects.filter(is_start=True).count(), 2)

    def test_a_row_names_a_venue_or_a_point_not_both(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            _row(self.event, datetime.time(9, 0), location=self.venue, lat=Decimal("43.1"), lng=Decimal("77.1"))
        _row(self.event, datetime.time(9, 0), location=self.venue)
        _row(self.event, datetime.time(10, 0), lat=Decimal("43.1"), lng=Decimal("77.1"))

    def test_a_point_has_both_of_its_numbers(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            _row(self.event, datetime.time(9, 0), lat=Decimal("43.1"))

    def test_the_first_day_is_day_one(self):
        self.assertEqual(_row(self.event, datetime.time(9, 0)).day, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            _row(self.event, datetime.time(9, 0), day=0)

    def test_a_text_left_empty_in_a_language_reads_in_russian(self):
        row = _row(self.event, datetime.time(5, 0), text_ru="Start u Halyk Areny", text_en="Start at Halyk Arena")
        with translation_override("en"):
            self.assertEqual(row.text, "Start at Halyk Arena")
        with translation_override("kk"):
            self.assertEqual(row.text, "Start u Halyk Areny")

    def test_a_deleted_event_keeps_its_rows(self):
        _row(self.event, datetime.time(7, 0), is_start=True)
        self.event.is_deleted = True
        self.event.save(update_fields=["is_deleted"])
        self.assertEqual(self.event.schedule.count(), 1)

    def test_the_admin_edits_an_event_s_own_rows_beside_its_materials(self):
        admin = User.objects.create_superuser(username="root", email="root@example.com", password="pw")
        self.client.force_login(admin)
        _row(self.event, datetime.time(7, 0), text_ru="Start", is_start=True)
        response = self.client.get(reverse("admin:calendar_app_competition_change", args=[self.event.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="schedule-0-time"')
        self.assertContains(response, 'name="schedule-0-text_kk"')
