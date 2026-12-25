"""An event's optional schedule (issue #614): rows of a day, a time, a text in three languages, the mark of
the start and a place."""

import datetime
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app import schedule
from calendar_app.models import Competition, CompetitionScheduleItem
from locations.models import Location, add_location_child, asked_point
from registrations.models import RegistrationCategory
from tests.language_urls import in_language
from trainer.models import GroupRide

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


UTC = datetime.UTC


def _utc(*args):
    return datetime.datetime(*args, tzinfo=UTC)


class ScheduleMomentTests(TestCase):
    """The start, the entry's beginning and its end: each row's moment at the event's place (issue #344)."""

    @classmethod
    def setUpTestData(cls):
        kz = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(kz, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.almaty = add_location_child(city, name="Medeu", name_ru="Medeu", lat=Decimal("43.15"), lng=Decimal("77.05"))
        de = add_location_child(None, name="Germany", name_ru="Germany")
        land = add_location_child(de, name="Berlin", name_ru="Berlin")
        cls.berlin = add_location_child(
            land, name="Berlin", name_ru="Berlin", lat=Decimal("52.52"), lng=Decimal("13.405")
        )
        cls.host = User.objects.create_user(username="host", email="host@example.com", password="pw")

    def _race(self, event, start, **kwargs):
        return GroupRide.objects.create(
            route="center", route_name="Central loop", host=self.host, start_at=start, **kwargs
        )

    def test_the_start_is_its_marked_row_at_the_place_s_clock_and_the_entry_its_earliest(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(6, 45), text_ru="Meeting")
        _row(event, datetime.time(7, 0), is_start=True)
        self.assertEqual(event.start_moment(), _utc(2026, 12, 13, 2, 0))
        self.assertEqual(event.entry_start(), _utc(2026, 12, 13, 1, 45))

    def test_without_a_place_the_times_are_utc(self):
        event = _event(date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(7, 0), is_start=True)
        self.assertEqual(event.start_moment(), _utc(2026, 12, 13, 7, 0))

    def test_a_clock_time_the_place_skips_reads_with_the_offset_before_the_jump(self):
        event = _event(location=self.berlin, date_start=datetime.date(2026, 3, 29))
        _row(event, datetime.time(2, 30), is_start=True)
        self.assertEqual(event.start_moment(), _utc(2026, 3, 29, 1, 30))

    def test_rows_on_a_day_the_clocks_jump_stand_in_the_order_written_the_entry_still_from_the_earliest_moment(self):
        event = _event(location=self.berlin, date_start=datetime.date(2026, 3, 29))
        _row(event, datetime.time(3, 15), text_en="Later")
        _row(event, datetime.time(2, 30), text_en="Skipped hour", is_start=True)  # read as 03:30, after 03:15
        self.assertEqual([r.time for r in event.schedule_rows()], [datetime.time(2, 30), datetime.time(3, 15)])
        self.assertEqual(event.entry_start(), _utc(2026, 3, 29, 1, 15))
        self.assertEqual(event.end_moment(), _utc(2026, 3, 29, 1, 30))

    def test_an_event_not_saved_yet_holds_no_ride(self):
        event = Competition(title_ru="Draft", date_start=datetime.date(2026, 12, 13), virtual_ride=1)
        self.assertEqual((event.rides(), event.held_in_rides, event.schedule_rows()), ([], False, []))

    def test_a_clock_time_the_place_passes_twice_is_the_first_of_the_two(self):
        event = _event(location=self.berlin, date_start=datetime.date(2026, 10, 25))
        _row(event, datetime.time(2, 30), is_start=True)
        self.assertEqual(event.start_moment(), _utc(2026, 10, 25, 0, 30))

    def test_no_row_marked_gives_no_start_but_the_entry_still_begins_at_the_earliest_row(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(9, 0))
        _row(event, datetime.time(8, 0))
        self.assertIsNone(event.start_moment())
        self.assertEqual(event.entry_start(), _utc(2026, 12, 13, 3, 0))

    def test_a_row_s_day_puts_it_on_that_day_of_the_event(self):
        event = _event(
            location=self.almaty, date_start=datetime.date(2026, 12, 13), date_end=datetime.date(2026, 12, 14)
        )
        _row(event, datetime.time(22, 0), is_start=True)
        finish = _row(event, datetime.time(1, 30), day=2)
        rows = event.schedule_rows()
        self.assertEqual([r.item for r in rows][-1], finish)
        self.assertEqual(rows[-1].date, datetime.date(2026, 12, 14))
        self.assertEqual(event.end_moment(), _utc(2026, 12, 13, 20, 30))

    def test_an_entry_of_one_row_on_one_day_is_that_moment(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(7, 0), is_start=True)
        self.assertIsNone(event.end_moment())

    def test_an_entry_of_one_row_over_several_days_runs_to_the_end_of_the_last_day_at_the_place(self):
        event = _event(
            location=self.almaty, date_start=datetime.date(2026, 12, 13), date_end=datetime.date(2026, 12, 15)
        )
        _row(event, datetime.time(7, 0), is_start=True)
        self.assertEqual(event.end_moment(), _utc(2026, 12, 15, 19, 0))

    def test_without_a_schedule_there_is_no_start_and_the_entry_is_whole_days(self):
        event = _event(location=self.almaty)
        self.assertEqual(event.schedule_rows(), [])
        self.assertIsNone(event.start_moment())
        self.assertIsNone(event.entry_start())
        self.assertIsNone(event.end_moment())

    def test_a_race_whose_categories_start_apart_gives_each_category_s_start(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        later = RegistrationCategory.objects.create(competition=event, name="M40", order=1)
        first = RegistrationCategory.objects.create(competition=event, name="Elite", order=0)
        race = self._race(event, _utc(2026, 12, 13, 14, 0), competition=event, group_gap_s=120)
        rows = event.schedule_rows()
        self.assertEqual(
            [(r.ride, r.category, r.moment) for r in rows],
            [
                (race, first, _utc(2026, 12, 13, 14, 0)),
                (race, later, _utc(2026, 12, 13, 14, 2)),
            ],
        )
        self.assertTrue(all(r.is_start for r in rows))
        self.assertEqual(event.start_moment(), _utc(2026, 12, 13, 14, 0))
        self.assertEqual(event.end_moment(), _utc(2026, 12, 13, 14, 2))

    def test_a_race_whose_categories_start_together_gives_one_row(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        RegistrationCategory.objects.create(competition=event, name="Elite")
        RegistrationCategory.objects.create(competition=event, name="M40")
        self._race(event, _utc(2026, 12, 13, 14, 0), competition=event)
        self.assertEqual(len(event.schedule_rows()), 1)

    def test_a_time_trial_gives_its_first_start_and_its_last_rider_s(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        start = _utc(2026, 12, 13, 14, 0)
        self._race(
            event,
            start,
            competition=event,
            mode=GroupRide.Mode.ITT,
            last_start_at=start + datetime.timedelta(minutes=10),
        )
        rows = event.schedule_rows()
        self.assertEqual(
            [(r.is_start, r.last_start, r.moment) for r in rows],
            [
                (True, False, start),
                (False, True, start + datetime.timedelta(minutes=10)),
            ],
        )

    def test_the_ride_the_page_opens_gives_its_start_with_the_event_s_own_rows(self):
        ride = self._race(None, _utc(2026, 12, 13, 14, 0), kind=GroupRide.Kind.RIDE)
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13), virtual_ride=ride.pk)
        room = _row(event, datetime.time(18, 30), text_ru="Discord", is_start=True)
        rows = event.schedule_rows()
        self.assertEqual([(r.item, r.ride, r.is_start) for r in rows], [(room, None, False), (None, ride, True)])
        self.assertEqual(event.start_moment(), _utc(2026, 12, 13, 14, 0))
        self.assertEqual(event.entry_start(), _utc(2026, 12, 13, 13, 30))

    def test_a_cancelled_race_gives_no_row_beside_one_still_to_come(self):
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13))
        self._race(event, _utc(2026, 12, 13, 14, 0), competition=event, cancelled=True)
        live = self._race(event, _utc(2026, 12, 20, 14, 0), competition=event)
        self.assertEqual([r.ride for r in event.schedule_rows()], [live])

    def test_every_ride_cancelled_leaves_the_opened_one_s_start_marked_cancelled_and_no_time(self):
        ride = self._race(None, _utc(2026, 12, 13, 14, 0), cancelled=True)
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13), virtual_ride=ride.pk)
        _row(event, datetime.time(18, 30), text_ru="Discord")
        rows = event.schedule_rows()
        self.assertEqual([(r.ride, r.cancelled) for r in rows if r.ride], [(ride, True)])
        self.assertIsNone(event.start_moment())
        self.assertIsNone(event.entry_start())
        self.assertIsNone(event.end_moment())

    def test_every_ride_cancelled_gives_whole_days_with_own_rows_whatever_ride_its_page_names(self):
        ride = self._race(None, _utc(2026, 12, 13, 14, 0), cancelled=True)
        event = _event(location=self.almaty, date_start=datetime.date(2026, 12, 13), virtual_ride=ride.pk + 1000)
        self._race(event, _utc(2026, 12, 13, 14, 0), competition=event, cancelled=True)
        _row(event, datetime.time(18, 30), text_ru="Discord")
        self.assertIsNone(event.start_moment())
        self.assertEqual(schedule.entry_bounds(event), (None, None))

    def test_a_list_reads_the_categories_of_all_its_gapped_races_in_one_query(self):
        events = []
        for day in (13, 14):
            event = _event(location=self.almaty, date_start=datetime.date(2026, 12, day), registration_enabled=True)
            for order in (0, 1):
                RegistrationCategory.objects.create(competition=event, name=f"C{order}", order=order)
            self._race(event, _utc(2026, 12, day, 14, 0), competition=event, group_gap_s=120)
            events.append(event)
        listed = list(
            Competition.objects.filter(pk__in=[e.pk for e in events])
            .select_related("location")
            .prefetch_related("schedule")
        )
        with self.assertNumQueries(2):  # the rides, and the categories of every race whose categories start apart
            schedule.attach_rides(listed)
        with self.assertNumQueries(0):
            rows = [schedule.rows_of(event) for event in listed]
        self.assertEqual([len(r) for r in rows], [2, 2])

    def test_a_list_reads_its_events_rides_in_one_query(self):
        ride = self._race(None, _utc(2026, 12, 13, 14, 0))
        held = _event(location=self.almaty, virtual_ride=ride.pk)
        gathered = _event(location=self.almaty)
        race = self._race(gathered, _utc(2026, 12, 14, 14, 0), competition=gathered)
        plain = _event(location=self.almaty)
        events = list(Competition.objects.filter(pk__in=[held.pk, gathered.pk, plain.pk]).order_by("pk"))
        with self.assertNumQueries(1):
            schedule.attach_rides(events)
        self.assertEqual([e.rides() for e in events], [[ride], [race], []])


def _rows_posted(rows, start="schedule-0", initial=0):
    data = {
        "schedule-TOTAL_FORMS": str(len(rows)),
        "schedule-INITIAL_FORMS": str(initial),
        "schedule-MIN_NUM_FORMS": "0",
        "schedule-MAX_NUM_FORMS": "20",
        "schedule-start": start,
    }
    for index, row in enumerate(rows):
        data.update({f"schedule-{index}-{name}": value for name, value in row.items()})
    return data


class ScheduleFormTests(TestCase):
    """The add and edit forms carry the event's own rows (Story 2)."""

    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user(
            username="member", email="member@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        cls.host = User.objects.create_user(username="host", email="host@example.com", password="pw")

    def setUp(self):
        self.client.force_login(self.member)

    def _add(self, rows, start="schedule-0", **fields):
        data = {"title_ru": "Night ride", "date_start": "2026-12-13", **_rows_posted(rows, start), **fields}
        return self.client.post(in_language(reverse("calendar_submit"), "en"), data)

    def _event(self, **kwargs):
        return _event(submitted_by=self.member, status=Competition.Status.PENDING_APPROVAL, **kwargs)

    def _edit(self, event, rows, start, **fields):
        data = {
            "title_ru": event.title_ru,
            "date_start": event.date_start.isoformat(),
            **_rows_posted(rows, start, initial=sum(1 for row in rows if row.get("id"))),
            **fields,
        }
        return self.client.post(in_language(reverse("competition_edit", args=[event.pk]), "en"), data)

    def test_the_form_has_the_schedule_after_the_dates_with_one_row_ready_as_the_start(self):
        response = self.client.get(in_language(reverse("calendar_submit"), "en"))
        html = response.content.decode()
        self.assertLess(html.index('id="id_date_end"'), html.index('id="schedule"'))
        self.assertContains(response, 'name="schedule-0-time"')
        self.assertContains(response, 'name="schedule-start" value="schedule-0" id="schedule-0-start" checked')
        self.assertContains(response, 'placeholder="Start"')
        self.assertContains(response, "Local time at the event's place.")

    def test_a_ride_gives_its_start_by_one_time(self):
        self._add([{"day": "1", "time": "07:00", "text_ru": ""}])
        row = Competition.objects.get(title_ru="Night ride").schedule.get()
        self.assertEqual((row.time, row.is_start, row.text_ru or ""), (datetime.time(7, 0), True, ""))

    def test_the_ready_row_left_without_a_time_is_no_schedule(self):
        self._add([{"day": "1", "time": "", "text_ru": ""}])
        self.assertFalse(Competition.objects.get(title_ru="Night ride").schedule.exists())

    def test_with_the_ready_row_left_empty_the_other_rows_have_no_start(self):
        self._add([{"day": "1", "time": ""}, {"day": "1", "time": "09:00", "text_ru": "Shop"}])
        row = Competition.objects.get(title_ru="Night ride").schedule.get()
        self.assertEqual((row.text_ru, row.is_start), ("Shop", False))

    def test_rows_written_in_any_order_are_kept_in_order_and_the_start_is_the_row_marked(self):
        rows = [
            {"day": "1", "time": "12:00", "text_ru": "Finish"},
            {"day": "1", "time": "05:00", "text_ru": "Start at the arena", "text_en": "Start at the arena"},
            {"day": "1", "time": "04:30", "text_ru": "Meeting"},
        ]
        self._add(rows, start="schedule-1")
        saved = Competition.objects.get(title_ru="Night ride").schedule.all()
        self.assertEqual(
            [(r.text_ru, r.is_start) for r in saved],
            [
                ("Meeting", False),
                ("Start at the arena", True),
                ("Finish", False),
            ],
        )

    def test_a_text_without_a_time_comes_back_with_its_error_and_keeps_what_was_entered(self):
        response = self._add([{"day": "1", "time": "", "text_ru": "Shop in Tuganbai"}])
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Give this row its time.")
        self.assertContains(response, 'value="Shop in Tuganbai"')
        self.assertFalse(Competition.objects.exists())

    def test_a_bad_time_a_text_too_long_and_too_many_rows_are_refused(self):
        cases = [
            ([{"day": "1", "time": "25:00"}], "Enter a time of day, such as 07:30."),
            ([{"day": "1", "time": "07:00:30"}], "Enter a time of day, such as 07:30."),  # to the minute, as the API
            ([{"day": "1", "time": "07:00", "text_kk": "x" * 101}], "at most 100 characters"),
            ([{"day": "1", "time": f"{h:02d}:00"} for h in range(21)], "A schedule has at most 20 rows."),
        ]
        for rows, error in cases:
            with self.subTest(error=error):
                response = self._add(rows)
                self.assertContains(response, error)
                self.assertFalse(Competition.objects.exists())

    def test_a_row_s_error_stands_under_its_field_tied_to_it(self):
        response = self._add([{"day": "1", "time": "25:00"}])
        under = '<div class="text-danger small mt-1" id="id_schedule-0-time_error">'
        self.assertContains(response, under + "Enter a time of day, such as 07:30.")
        self.assertContains(response, 'aria-describedby="id_schedule-0-time_error"')

    def test_rows_taken_off_the_page_do_not_count_toward_the_twenty(self):
        posted = _rows_posted([{"day": "1", "time": f"{h:02d}:00"} for h in range(3)])
        posted["schedule-TOTAL_FORMS"] = "25"  # added and taken out again on the page: nothing posted for 3..24
        data = {"title_ru": "Night ride", "date_start": "2026-12-13", **posted}
        response = self.client.post(in_language(reverse("calendar_submit"), "en"), data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Competition.objects.get(title_ru="Night ride").schedule.count(), 3)

    def test_no_day_or_dates_posted_make_the_list_of_days_endless(self):
        response = self._add([{"day": "100000000", "time": "07:00"}])
        self.assertContains(response, "Ensure this value is less than or equal to 366.")
        self.assertLess(response.content.count(b"<option"), 2000)
        response = self._add([{"day": "1", "time": "25:00"}], date_end="9999-12-31")
        self.assertContains(response, "Enter a time of day, such as 07:30.")
        self.assertContains(response, 'data-max-days="366"')
        self.assertLess(response.content.count(b"<option"), 2000)

    @override_settings(MAP_DEFAULT_VIEW={"center": [0.0, 0.0], "zoom": 3})
    def test_a_row_s_map_opens_at_the_site_s_default_view_without_a_venue(self):
        page = self.client.get(in_language(reverse("calendar_submit"), "en"))
        view = '{"center": [0.0, 0.0], "zoom": 3}'
        self.assertContains(page, f'<script id="schedule-map-view" type="application/json">{view}</script>')

    def test_a_row_names_one_of_the_event_s_days_and_no_other(self):
        self._add([{"day": "2", "time": "01:30", "text_ru": "Finish"}], date_end="2026-12-14")
        self.assertEqual(Competition.objects.get(title_ru="Night ride").schedule.get().day, 2)
        response = self._add([{"day": "3", "time": "01:30"}], title_ru="Shortened", date_end="2026-12-14")
        self.assertContains(response, "The event has no day 3: change this row&#x27;s day or the event&#x27;s dates.")
        self.assertFalse(Competition.objects.filter(title_ru="Shortened").exists())

    def test_the_edit_form_shows_the_rows_and_the_mark_moves_from_one_to_another(self):
        event = self._event(date_start=datetime.date(2026, 12, 13))
        meeting = _row(event, datetime.time(6, 45), text_ru="Meeting")
        start = _row(event, datetime.time(7, 0), text_ru="Start", is_start=True)
        page = self.client.get(in_language(reverse("competition_edit", args=[event.pk]), "en"))
        self.assertContains(page, 'value="schedule-1" id="schedule-1-start" checked')
        self.assertNotContains(page, 'placeholder="Start"')
        rows = [
            {"id": str(meeting.pk), "day": "1", "time": "06:45", "text_ru": "Meeting"},
            {"id": str(start.pk), "day": "1", "time": "07:00", "text_ru": "Start"},
        ]
        self.assertEqual(self._edit(event, rows, "schedule-0").status_code, 302)
        self.assertEqual(list(event.schedule.values_list("text_ru", "is_start")), [("Meeting", True), ("Start", False)])

    def test_a_saved_row_taken_out_is_erased_when_the_form_is_saved(self):
        event = self._event()
        gone = _row(event, datetime.time(6, 45), text_ru="Meeting")
        kept = _row(event, datetime.time(7, 0), is_start=True)
        rows = [
            {"id": str(gone.pk), "day": "1", "time": "06:45", "text_ru": "Meeting", "DELETE": "on"},
            {"id": str(kept.pk), "day": "1", "time": "07:00"},
        ]
        self._edit(event, rows, "schedule-1")
        self.assertEqual([(row.time, row.is_start) for row in event.schedule.all()], [(kept.time, True)])

    def test_an_edit_that_never_mentions_the_schedule_leaves_it_as_it_was(self):
        event = self._event()
        _row(event, datetime.time(7, 0), is_start=True)
        response = self.client.post(
            in_language(reverse("competition_edit", args=[event.pk]), "en"),
            {"title_ru": event.title_ru, "date_start": event.date_start.isoformat()},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(event.schedule.get().time, datetime.time(7, 0))

    def test_a_repeat_on_the_form_starts_with_its_source_s_own_rows_the_start_marked(self):
        source = self._event(date_start=datetime.date(2026, 12, 13))
        _row(source, datetime.time(13, 30), text_ru="Discord", text_kk="Discord-ta", text_en="Discord")
        _row(source, datetime.time(14, 0), text_ru="Start", text_en="Start", is_start=True)
        form = in_language(reverse("calendar_submit"), "en") + f"?clone={source.pk}"
        formset = self.client.get(form).context["schedule_formset"]
        self.assertEqual(
            [(f.initial["time"], f.initial["text_en"], f.initial["is_start"]) for f in formset.forms],
            [(datetime.time(13, 30), "Discord", False), (datetime.time(14, 0), "Start", True)],
        )
        self.assertEqual(formset.forms[0].initial["text_kk"], "Discord-ta")
        self.assertEqual(formset.start_prefix, "schedule-1")
        # one held in a virtual ride is repeated on the virtual ride page, with a ride of its own (issue #613)
        start = datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC)
        GroupRide.objects.create(route="center", host=self.host, start_at=start, competition=source)
        held = self.client.get(form)
        self.assertEqual(held.status_code, 302)
        self.assertIn(f"/en/virtual-ride/?repeat={source.pk}&", held["Location"])

    def test_a_repeat_of_more_rows_than_twenty_shows_them_all(self):
        source = self._event(date_start=datetime.date(2026, 12, 13))
        for minute in range(21):
            _row(source, datetime.time(10, minute), text_ru=f"Row {minute}")
        page = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?clone={source.pk}")
        self.assertEqual(len(page.context["schedule_formset"].forms), 21)


class SchedulePageTests(TestCase):
    """The event's page shows its schedule under its dates (Story 1, Story 7.3 and 7.4)."""

    @classmethod
    def setUpTestData(cls):
        kz = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(kz, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.venue = add_location_child(city, name="Medeu", name_ru="Medeu", lat=Decimal("43.15"), lng=Decimal("77.05"))
        cls.host = User.objects.create_user(username="host", email="host@example.com", password="pw")

    def _page(self, event, reader_zone=None):
        if reader_zone:
            self.client.cookies["tz"] = reader_zone
        return self.client.get(in_language(reverse("competition_detail", args=[event.pk]), "en"))

    def test_the_page_reads_its_rows_and_their_venues_once_however_many_rows(self):
        event = _event(location=self.venue, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(7, 0), is_start=True, location=self.venue)
        self._page(event)  # the caches the first view fills
        with CaptureQueriesContext(connection) as one:
            self._page(event)
        for hour in range(8, 18):
            _row(event, datetime.time(hour, 0), text_en=f"Row {hour}", location=self.venue)
        with CaptureQueriesContext(connection) as eleven:
            self._page(event)
        self.assertEqual(len(eleven), len(one))

    def _schedule(self, response) -> str:
        html = response.content.decode()
        start = html.index('<section class="event-schedule')
        return html[start : html.index("</section>", start)]

    def test_the_schedule_stands_under_the_dates_its_start_marked_and_its_zone_said_once(self):
        event = _event(location=self.venue, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(12, 0), text_en="Expected finish")
        _row(event, datetime.time(5, 0), text_en="Start at Halyk Arena", is_start=True)
        _row(event, datetime.time(4, 30), text_en="Meeting")
        response = self._page(event)
        html = response.content.decode()
        self.assertLess(html.index("<strong>Dates:</strong>"), html.index('id="event-schedule"'))
        block = self._schedule(response)
        self.assertLess(block.index("04:30"), block.index("05:00"))
        self.assertLess(block.index("05:00"), block.index("12:00"))
        self.assertRegex(
            block, r"05:00</time>\s*<span class=\"badge text-bg-primary\">Start</span>\s*Start at Halyk Arena"
        )
        self.assertEqual(block.count("badge text-bg-primary"), 1)
        self.assertEqual(html.count("UTC+5"), 1)
        self.assertIn("Local time at the event's place, UTC+5.", block)

    def test_an_event_over_several_days_names_its_rows_day_even_when_they_all_fall_on_one(self):
        days = {"date_start": datetime.date(2026, 12, 13), "date_end": datetime.date(2026, 12, 15)}
        event = _event(location=self.venue, **days)
        _row(event, datetime.time(7, 0), day=2, is_start=True)
        _row(event, datetime.time(12, 0), day=2, text_en="Finish")
        block = self._schedule(self._page(event))
        self.assertEqual(block.count('<span class="d-block small text-muted">14 December</span>'), 1)
        one_day = _event(location=self.venue, date_start=datetime.date(2026, 12, 20))
        _row(one_day, datetime.time(7, 0), is_start=True)
        self.assertNotIn("d-block small text-muted", self._schedule(self._page(one_day)))

    def test_a_start_without_words_reads_start(self):
        event = _event(location=self.venue)
        _row(event, datetime.time(7, 0), is_start=True)
        block = self._schedule(self._page(event))
        self.assertRegex(block, r"07:00</time>\s*Start")
        self.assertNotIn("badge text-bg-primary", block)

    def test_the_reader_s_time_and_day_are_given_beside_the_start_when_their_offset_differs(self):
        event = _event(location=self.venue, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(6, 45), text_en="Meeting")
        _row(event, datetime.time(7, 0), is_start=True)
        block = self._schedule(self._page(event, "America/New_York"))
        self.assertEqual(block.count("your time"), 1)
        self.assertIn("your time: 21:00 (UTC-5), 12 December", block)
        self.assertNotIn("your time", self._schedule(self._page(event, "Asia/Almaty")))

    def test_an_event_without_a_schedule_shows_none(self):
        self.assertNotContains(self._page(_event(location=self.venue)), 'id="event-schedule"')

    def test_every_row_of_an_event_held_in_virtual_rides_gives_the_reader_s_time_and_its_ride_s_page(self):
        ride = GroupRide.objects.create(
            route="center",
            route_name="Central loop",
            host=self.host,
            start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC),
        )
        event = _event(location=self.venue, date_start=datetime.date(2026, 12, 13), virtual_ride=ride.pk)
        _row(event, datetime.time(18, 30), text_en="Discord room opens")
        block = self._schedule(self._page(event, "Europe/Berlin"))
        self.assertEqual(block.count("your time"), 2)
        self.assertIn("your time: 15:00 (UTC+1)", block)
        self.assertIn(f'href="{in_language(reverse("virtual_ride"), "en")}?group={ride.pk}">Central loop</a>', block)

    def test_a_cancelled_ride_s_row_says_so_and_gives_no_time_of_the_reader_s(self):
        ride = GroupRide.objects.create(
            route="center",
            route_name="Central loop",
            host=self.host,
            start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=UTC),
            cancelled=True,
        )
        event = _event(location=self.venue, date_start=datetime.date(2026, 12, 13), virtual_ride=ride.pk)
        block = self._schedule(self._page(event, "Europe/Berlin"))
        self.assertIn("The ride is cancelled", block)
        self.assertNotIn("your time", block)
        self.assertNotIn("badge text-bg-primary", block)


class SchedulePlaceTests(TestCase):
    """A row says where (Story 9): a venue of the site's places or a point, linked to the site's map."""

    @classmethod
    def setUpTestData(cls):
        kz = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(kz, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.arena = add_location_child(
            cls.city, name="Halyk Arena", name_ru="Halyk Arena", lat=Decimal("43.22"), lng=Decimal("76.85")
        )
        cls.shop = add_location_child(
            cls.city, name="Tuganbai shop", name_ru="Tuganbai shop", lat=Decimal("43.1"), lng=Decimal("76.9")
        )
        cls.member = User.objects.create_user(
            username="member", email="member@example.com", password="pw", role=User.Role.PARTICIPANT
        )

    def setUp(self):
        self.client.force_login(self.member)

    def _add(self, rows, **fields):
        data = {"title_ru": "Night ride", "date_start": "2026-12-13", **_rows_posted(rows), **fields}
        return self.client.post(in_language(reverse("calendar_submit"), "en"), data)

    def _page(self, event):
        html = self.client.get(in_language(reverse("competition_detail", args=[event.pk]), "en")).content.decode()
        start = html.index('<section class="event-schedule')
        return html[start : html.index("</section>", start)]

    def test_a_row_names_a_venue_of_the_site_or_a_point(self):
        rows = [
            {"day": "1", "time": "05:00", "location": str(self.arena.pk)},
            {"day": "1", "time": "09:00", "lat": "43.123456", "lng": "76.654321"},
        ]
        self._add(rows)
        saved = list(Competition.objects.get(title_ru="Night ride").schedule.all())
        self.assertEqual(saved[0].location, self.arena)
        self.assertEqual((saved[1].lat, saved[1].lng), (Decimal("43.123456"), Decimal("76.654321")))

    def test_a_venue_awaiting_review_is_no_row_s_place_and_one_named_cannot_be_deleted(self):
        from locations.models import location_can_be_deleted

        own = Location.propose_venue(self.city, "My yard", submitted_by=self.member)  # theirs, still awaiting review
        response = self._add([{"day": "1", "time": "05:00", "location": str(own.pk)}])
        self.assertContains(response, "Select a valid choice.")
        # nor does the page's search offer it: the page and the server name the same venues
        page = self.client.get(in_language(reverse("calendar_submit"), "en"))
        self.assertContains(page, f'<script id="schedule-awaiting-venues" type="application/json">[{own.pk}]</script>')
        # nor is the name of someone else's proposal shown back for its id
        theirs = Location.propose_venue(self.city, "Secret garden", submitted_by=User.objects.create_user("other"))
        response = self._add([{"day": "1", "time": "05:00", "location": str(theirs.pk)}])
        self.assertNotContains(response, "Secret garden")
        self._add([{"day": "1", "time": "05:00", "location": str(self.shop.pk)}])
        self.assertFalse(location_can_be_deleted(self.shop))  # a live event's row stands there

    def test_a_row_whose_venue_was_deleted_names_none_and_saves_without_one(self):
        self._add([{"day": "1", "time": "05:00", "location": str(self.shop.pk)}])
        event = Competition.objects.get(title_ru="Night ride")
        Location.objects.filter(pk=self.shop.pk).update(is_deleted=True)  # as it was before rows kept it in use
        self.assertNotIn("Tuganbai shop", self._page(event))
        row = event.schedule.get()
        posted = _rows_posted([{"id": str(row.pk), "day": "1", "time": "05:00", "location": ""}], initial=1)
        edit = in_language(reverse("competition_edit", args=[event.pk]), "en")
        self.assertNotContains(self.client.get(edit), f'name="schedule-0-location" value="{self.shop.pk}"')
        response = self.client.post(edit, {"title_ru": "Night ride", "date_start": "2026-12-13", **posted})
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(event.schedule.get().location)

    def test_a_venue_and_a_point_together_half_a_point_and_a_place_not_a_venue_are_refused(self):
        cases = [
            ({"location": str(self.arena.pk), "lat": "43.1", "lng": "76.9"}, "a venue or a point on the map, not both"),
            ({"lat": "43.1"}, "Give both the latitude and the longitude, or neither."),
            ({"location": str(self.city.pk)}, "Select a valid choice."),
            ({"lat": "91", "lng": "76.9"}, "Ensure this value is less than or equal to 90"),
        ]
        for place, error in cases:
            with self.subTest(error=error):
                response = self._add([{"day": "1", "time": "05:00", **place}])
                self.assertContains(response, error)
                self.assertNotContains(response, "is violated")  # the friendly words alone, no constraint's own
                self.assertFalse(Competition.objects.exists())

    def test_the_page_names_each_place_and_links_it_to_the_site_s_map(self):
        event = _event(location=self.arena, date_start=datetime.date(2026, 12, 13))
        _row(event, datetime.time(5, 0), text_en="Start", is_start=True)
        _row(event, datetime.time(9, 0), text_en="Shop", location=self.shop)
        _row(event, datetime.time(10, 0), text_en="Spring", lat=Decimal("43.1"), lng=Decimal("76.95"))
        block = self._page(event)
        self.assertRegex(block, rf'href="/en/[^"]*\?location={self.arena.pk}">Halyk Arena</a>')
        self.assertRegex(block, rf'href="/en/[^"]*\?location={self.shop.pk}">Tuganbai shop</a>')
        self.assertRegex(block, r'href="/en/[^"]*\?point=43.100000,76.950000">a point on the map</a>')

    def test_a_start_at_its_city_s_other_location_says_its_place_is_not_given(self):
        other = Location.get_or_create_other_location(self.city)
        event = _event(location=other)
        _row(event, datetime.time(7, 0), is_start=True)
        self.assertIn("the start&#x27;s place is not given", self._page(event))

    def test_a_copy_keeps_its_rows_places(self):
        source = _event(location=self.arena, submitted_by=self.member, status=Competition.Status.PENDING_APPROVAL)
        _row(source, datetime.time(9, 0), location=self.shop)
        _row(source, datetime.time(10, 0), lat=Decimal("43.1"), lng=Decimal("76.95"))
        page = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?clone={source.pk}")
        initial = [f.initial for f in page.context["schedule_formset"].forms]
        self.assertEqual([(i["location"], i["lat"]) for i in initial], [(self.shop.pk, None), (None, Decimal("43.1"))])
        # a venue hidden since is no place a row may name: the row comes without it, and the form saves (the review,
        # 2026-12-10), rather than refusing a place the member cannot see
        Location.objects.filter(pk=self.shop.pk).update(is_hidden=True)
        page = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?repeat={source.pk}")
        self.assertIsNone(page.context["schedule_formset"].forms[0].initial["location"])

    def test_the_map_opens_at_a_point_asked_for(self):
        self.assertEqual(asked_point("43.25,76.9"), [43.25, 76.9])
        for wrong in ("", "43.25", "a,b", "91,10", "43,181", "nan,1"):
            with self.subTest(wrong=wrong):
                self.assertIsNone(asked_point(wrong))
        response = self.client.get("/en/map/?point=43.25,76.9")
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response, '<script id="map-point" type="application/json">[43.25, 76.9]</script>', html=False
        )


class MissingStartTests(TestCase):
    """An event without a start stands out (Story 10): to the moderators, and to whoever may edit it."""

    @classmethod
    def setUpTestData(cls):
        cls.author = User.objects.create_user(
            username="author", email="author@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        cls.admin = User.objects.create_user(
            username="admin", email="admin@example.com", password="pw", role=User.Role.ADMIN
        )
        waiting = {"submitted_by": cls.author, "status": Competition.Status.PENDING_APPROVAL}
        cls.without = _event(title_ru="Without a start", **waiting)
        cls.timed = _event(title_ru="With a start", **waiting)
        _row(cls.timed, datetime.time(7, 0), is_start=True)

    def _page(self, event, user=None):
        if user is not None:
            self.client.force_login(user)
        return self.client.get(in_language(reverse("competition_detail", args=[event.pk]), "en"))

    def test_the_moderators_queue_marks_a_waiting_event_without_a_start(self):
        self.client.force_login(self.admin)
        html = self.client.get(in_language(reverse("calendar_moderate"), "en")).content.decode()
        self.assertEqual(html.count("No start time"), 1)
        mark = html.index("No start time")
        self.assertLess(html.index("Without a start"), mark)
        self.assertLess(mark, html.index("With a start"))

    def test_the_approve_button_on_its_page_says_so(self):
        self.assertContains(self._page(self.without, self.admin), 'id="approve-no-start"')
        self.assertNotContains(self._page(self.timed, self.admin), 'id="approve-no-start"')

    def test_its_page_says_so_to_whoever_may_edit_it_until_it_is_over_and_to_nobody_else(self):
        self.assertContains(self._page(self.without, self.author), 'id="no-start"')
        self.assertNotContains(self._page(self.timed, self.author), 'id="no-start"')
        public = _event(title_ru="Published", submitted_by=self.author)
        self.client.logout()
        self.assertNotContains(self._page(public), 'id="no-start"')
        over = _event(
            title_ru="Over", submitted_by=self.author, date_start=timezone.localdate() - datetime.timedelta(days=3)
        )
        self.assertNotContains(self._page(over, self.author), 'id="no-start"')
