"""A floating month link remains a month after switching to the filtered list."""

import datetime
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from calendar_app.models import Competition, EventType
from calendar_app.views import end_of_month, opening_last_day


class OpeningDaysTests(TestCase):
    """With less than a week of the month left a listing opens on the next month too: on 31 December it held three
    events, with seventeen ahead in January (audit, 2026-12-24)."""

    def _last_day(self, page, day, **query):
        noon = timezone.make_aware(datetime.datetime.fromisoformat(f"{day}T12:00"))
        with mock.patch("django.utils.timezone.now", return_value=noon):
            context = self.client.get(f"/en/calendar/{page}/", query).context
        self.assertEqual(context["date_from"].isoformat(), day)
        return context["date_to"].isoformat()

    def test_the_list_and_the_map_run_on_through_the_next_month_near_the_end_of_one(self):
        event_type = EventType.objects.create(name_ru="Race")
        for page in ("list", "map"):
            for query in ({}, {"period": "month", "event_type": event_type.pk}):
                with self.subTest(page=page, query=query):
                    self.assertEqual(self._last_day(page, "2026-12-24", **query), "2026-12-31")
                    self.assertEqual(self._last_day(page, "2026-12-25", **query), "2027-01-31")
                    self.assertEqual(self._last_day(page, "2027-01-31", **query), "2027-02-28")

    def test_days_the_reader_asks_for_stay(self):
        for page in ("list", "map"):
            self.assertEqual(self._last_day(page, "2026-12-30", date_to="2026-12-31"), "2026-12-31")


class ExplicitMonthTests(TestCase):
    def test_explicit_month_keeps_the_filtered_list_inside_the_opening_days(self):
        event_type = EventType.objects.create(name_ru="Race")
        event = Competition.objects.create(
            title_ru="Later race",
            date_start=timezone.localdate() + datetime.timedelta(days=60),
            status=Competition.Status.APPROVED,
        )
        event.event_types.add(event_type)
        response = self.client.get("/en/calendar/list/", {"event_type": event_type.pk, "period": "month"})
        self.assertEqual(response.context["date_to"], opening_last_day(timezone.localdate()))
        self.assertNotContains(response, "Later race")
        # A plain faceted landing page still keeps its documented open future window.
        response = self.client.get("/en/calendar/list/", {"event_type": event_type.pk})
        self.assertContains(response, "Later race")

    def test_explicit_dates_win_over_the_month_marker(self):
        response = self.client.get("/en/calendar/list/", {"period": "month", "date_to": "2027-12-31"})
        self.assertEqual(response.context["date_to"], datetime.date(2027, 12, 31))


class LastDayBeforeTheFirstTests(TestCase):
    """The first day moved past the last one the page had filled in left a period of no days, "10 January - 31 December"
    (audit, 2026-12-24): it runs to the end of the first day's month."""

    def test_the_list_and_the_map_run_to_the_end_of_that_month(self):
        first = end_of_month(timezone.localdate()) + datetime.timedelta(days=10)
        event = Competition.objects.create(
            title_ru="Race next month", date_start=end_of_month(first), status=Competition.Status.APPROVED
        )
        for page in ("list", "map"):
            for query in (
                {"date_from": first.isoformat()},
                {"date_from": first.isoformat(), "date_to": timezone.localdate().isoformat()},
            ):
                with self.subTest(page=page, query=query):
                    response = self.client.get(f"/en/calendar/{page}/", query)
                    self.assertEqual(response.context["date_from"], first)
                    self.assertEqual(response.context["date_to"], end_of_month(first))
                    if page == "list":
                        self.assertContains(response, event.title_ru)

    def test_a_last_day_after_the_first_stays(self):
        first = timezone.localdate() + datetime.timedelta(days=40)
        last = first + datetime.timedelta(days=100)
        for page in ("list", "map"):
            response = self.client.get(f"/en/calendar/{page}/", {"date_from": str(first), "date_to": str(last)})
            self.assertEqual(response.context["date_to"], last)


class AllUpcomingTests(TestCase):
    """``?period=upcoming``: every day from today on, with no last one, filtered or not."""

    def setUp(self):
        self.later = Competition.objects.create(
            title_ru="Race next season",
            date_start=timezone.localdate() + datetime.timedelta(days=200),
            status=Competition.Status.APPROVED,
        )

    def test_the_list_runs_from_today_with_no_last_day(self):
        response = self.client.get("/en/calendar/list/", {"period": "upcoming"})
        self.assertEqual(response.context["date_from"], timezone.localdate())
        self.assertIsNone(response.context["date_to"])
        self.assertContains(response, "Race next season")
        # The form keeps asking for it, so a filter changed next does not end it.
        self.assertContains(response, 'name="period" id="filter-period" value="upcoming">')
        # Without it the plain list is this month, the form sends no period.
        response = self.client.get("/en/calendar/list/")
        self.assertNotContains(response, "Race next season")
        self.assertContains(response, 'name="period" id="filter-period" value="upcoming" disabled>')

    def test_a_last_day_given_still_wins(self):
        day = timezone.localdate() + datetime.timedelta(days=10)
        response = self.client.get("/en/calendar/list/", {"period": "upcoming", "date_to": day.isoformat()})
        self.assertEqual(response.context["date_to"], day)
        self.assertNotContains(response, "Race next season")

    def test_the_map_opens_with_no_last_day(self):
        response = self.client.get("/en/calendar/map/", {"period": "upcoming"})
        self.assertEqual(response.context["date_from"], timezone.localdate())
        self.assertIsNone(response.context["date_to"])
        plain = self.client.get("/en/calendar/map/").context["date_to"]
        self.assertEqual(plain, opening_last_day(timezone.localdate()))
