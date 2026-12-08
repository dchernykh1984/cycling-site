"""One event's calendar file (issue #398).

`/<lang>/calendar/<id>/event.ics` is what "Add to calendar" on an event's page hands the reader's own
calendar: the subscription's entry for that one event, in the page's language, answering exactly
the people the page answers.
"""

import datetime
import uuid
from decimal import Decimal

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app import schedule
from calendar_app.models import Competition, CompetitionInvite, CompetitionScheduleItem
from locations.models import Location, add_location_child
from tests.language_urls import in_language
from tests.test_ics_feed import _events, _field
from trainer.models import GroupRide

DAY = timezone.localdate() + datetime.timedelta(days=20)


def _user(name, role):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)


def _event(**kwargs):
    defaults = {
        "title_ru": "Gonka",
        "title_kk": "Zharys",
        "date_start": DAY,
        "status": Competition.Status.APPROVED,
        "approved_at": timezone.now(),
    }
    return Competition.objects.create(**{**defaults, **kwargs})


class EventFileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        cls.city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.venue = add_location_child(
            cls.city, name="Medeu", name_ru="Medeu", lat=Decimal("43.157496"), lng=Decimal("77.059023")
        )
        cls.race = _event(location=cls.venue, date_end=DAY + datetime.timedelta(days=2))

    def _file(self, competition, language="ru"):
        return self.client.get(in_language(reverse("competition_ics", args=[competition.pk]), language))

    def test_it_is_the_one_event_all_day_from_its_first_day_to_the_day_after_its_last(self):
        response = self._file(self.race)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn(f'filename="event-{self.race.pk}.ics"', response["Content-Disposition"])
        [lines] = _events(response.content.decode())
        self.assertEqual(_field(lines, "DTSTART"), f"{DAY:%Y%m%d}")
        self.assertEqual(_field(lines, "DTEND"), f"{DAY + datetime.timedelta(days=3):%Y%m%d}")
        self.assertEqual(_field(lines, "LOCATION"), "Medeu")

    def test_it_speaks_the_language_of_its_address(self):
        [lines] = _events(self._file(self.race, "kk").content.decode())
        self.assertEqual(_field(lines, "SUMMARY"), "Zharys")
        self.assertTrue(_field(lines, "URL").endswith(f"/kk/calendar/{self.race.pk}/"), _field(lines, "URL"))

    def test_it_carries_the_venue_s_own_point(self):
        [lines] = _events(self._file(self.race).content.decode())
        self.assertEqual(_field(lines, "GEO"), "43.157496;77.059023")

    def test_a_city_s_point_is_not_handed_out_as_the_start(self):
        catch_all = Location.get_or_create_other_location(self.city)
        Location.objects.filter(pk=catch_all.pk).update(lat=Decimal("43.2"), lng=Decimal("76.9"))
        nowhere = add_location_child(self.city, name="Somewhere", name_ru="Somewhere")
        for location in (catch_all, nowhere):
            [lines] = _events(self._file(_event(location=location)).content.decode())
            self.assertIsNone(_field(lines, "GEO"), location)

    def test_search_engines_are_told_to_keep_to_the_page(self):
        self.assertEqual(self._file(self.race)["X-Robots-Tag"], "noindex")

    def test_no_shared_cache_keeps_a_copy_for_others(self):
        self.assertIn("private", self._file(self.race)["Cache-Control"])


class WhoGetsTheFileTests(TestCase):
    """The page's own rule: whoever may open the page gets its file, everybody else a 404."""

    @classmethod
    def setUpTestData(cls):
        cls.author = _user("author", User.Role.ORGANIZER)
        cls.admin = _user("admin", User.Role.ADMIN)
        cls.invitee = _user("invitee", User.Role.PARTICIPANT)
        cls.stranger = _user("stranger", User.Role.PARTICIPANT)

    def _status(self, competition, user=None):
        if user is not None:
            self.client.force_login(user)
        status = self.client.get(reverse("competition_ics", args=[competition.pk])).status_code
        page = self.client.get(reverse("competition_detail", args=[competition.pk])).status_code
        self.assertEqual(status, page, "the file and the page disagree")
        self.client.logout()
        return status

    def test_an_event_awaiting_review_is_its_author_s_and_its_moderators(self):
        pending = _event(status=Competition.Status.PENDING_APPROVAL, approved_at=None, submitted_by=self.author)
        self.assertEqual(self._status(pending), 404)
        self.assertEqual(self._status(pending, self.stranger), 404)
        self.assertEqual(self._status(pending, self.author), 200)
        self.assertEqual(self._status(pending, self.admin), 200)

    def test_a_hidden_event_is_its_managers(self):
        hidden = _event(is_hidden=True, submitted_by=self.author)
        self.assertEqual(self._status(hidden), 404)
        self.assertEqual(self._status(hidden, self.stranger), 404)
        self.assertEqual(self._status(hidden, self.admin), 200)

    def test_an_invite_only_event_is_for_the_people_let_in(self):
        private = _event(invite_only=True, submitted_by=self.author)
        CompetitionInvite.objects.create(competition=private, user=self.invitee)
        self.assertEqual(self._status(private), 404)
        self.assertEqual(self._status(private, self.stranger), 404)
        self.assertEqual(self._status(private, self.invitee), 200)
        self.assertEqual(self._status(private, self.author), 200)

    def test_a_deleted_event_is_nobody_s(self):
        gone = _event(is_deleted=True, submitted_by=self.author)
        self.assertEqual(self._status(gone, self.admin), 404)


class ButtonTests(TestCase):
    """ "Add to calendar" beside "Share" on a published event's page, leading to its file."""

    @classmethod
    def setUpTestData(cls):
        cls.author = _user("author", User.Role.ORGANIZER)

    def test_a_published_event_offers_its_file_in_the_page_s_language(self):
        race = _event(submitted_by=self.author)
        page = reverse("competition_detail", args=[race.pk])
        for language in ("ru", "kk", "en"):
            html = self.client.get(in_language(page, language)).content.decode()
            with translation_override(language):
                self.assertIn(f'aria-label="{gettext("Add to calendar")}"', html, language)
            self.assertIn(f'href="/{language}/calendar/{race.pk}/event.ics"', html, language)

    def test_an_event_awaiting_review_offers_none_even_to_its_author(self):
        pending = _event(status=Competition.Status.PENDING_APPROVAL, approved_at=None, submitted_by=self.author)
        self.client.force_login(self.author)
        response = self.client.get(reverse("competition_detail", args=[pending.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "calendar-btn")


class ApiFileTests(TestCase):
    """`GET /api/v1/competitions/{id}/ics`: the same file, under the API's own rule of who sees what."""

    @classmethod
    def setUpTestData(cls):
        cls.author = _user("author", User.Role.ORGANIZER)
        cls.invitee = _user("invitee", User.Role.PARTICIPANT)
        for user in (cls.author, cls.invitee):
            user.api_token = uuid.uuid4()
            user.save(update_fields=["api_token"])

    def _get(self, competition, user=None, **params):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {user.api_token}"} if user else {}
        return self.client.get(f"/api/v1/competitions/{competition.pk}/ics", params, **headers)

    def test_it_is_the_page_s_file_in_the_language_asked_for(self):
        race = _event(submitted_by=self.author)
        response = self._get(race, lang="kk")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/calendar; charset=utf-8")
        self.assertIn("private", response["Cache-Control"])
        [lines] = _events(response.content.decode())
        self.assertEqual(_field(lines, "SUMMARY"), "Zharys")
        self.assertTrue(_field(lines, "URL").endswith(f"/kk/calendar/{race.pk}/"), _field(lines, "URL"))
        # Without a language, the site's own
        [lines] = _events(self._get(race).content.decode())
        self.assertEqual(_field(lines, "SUMMARY"), "Gonka")

    def test_a_language_the_site_does_not_speak_is_refused(self):
        self.assertEqual(self._get(_event(), lang="de").status_code, 422)

    def test_what_the_api_does_not_show_it_does_not_hand_out(self):
        private = _event(invite_only=True, submitted_by=self.author)
        CompetitionInvite.objects.create(competition=private, user=self.invitee)
        pending = _event(status=Competition.Status.PENDING_APPROVAL, approved_at=None, submitted_by=self.author)
        hidden = _event(is_hidden=True, submitted_by=self.author)
        for competition in (private, pending, hidden):
            self.assertEqual(self._get(competition).status_code, 404)
            # An invitation opens the site for the person who accepted it, not the API (issue #313)
            self.assertEqual(self._get(competition, self.invitee).status_code, 404)
            self.assertEqual(self._get(competition, self.author).status_code, 200)


class ScheduleEntryTests(TestCase):
    """With a schedule the entry is timed (issue #614): from its earliest row to its latest, in UTC."""

    @classmethod
    def setUpTestData(cls):
        country = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(country, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.venue = add_location_child(city, name="Medeu", name_ru="Medeu", lat=Decimal("43.15"), lng=Decimal("77.05"))
        cls.host = _user("host", User.Role.ORGANIZER)

    def _event(self, **kwargs):
        return _event(**{"location": self.venue, "date_start": datetime.date(2026, 12, 13), **kwargs})

    def _row(self, event, hour, minute=0, **kwargs):
        return CompetitionScheduleItem.objects.create(competition=event, time=datetime.time(hour, minute), **kwargs)

    def _entry(self, event):
        response = self.client.get(in_language(reverse("competition_ics", args=[event.pk]), "en"))
        return _events(response.content.decode())[0]

    def test_an_entry_with_rows_runs_from_the_earliest_to_the_latest_in_utc(self):
        event = self._event()
        self._row(event, 12, text_en="Finish")
        self._row(event, 5, is_start=True)
        self._row(event, 4, 45, text_en="Meeting")
        lines = self._entry(event)
        self.assertIn("DTSTART:20261212T234500Z", lines)
        self.assertIn("DTEND:20261213T070000Z", lines)
        self.assertFalse(any("VALUE=DATE" in line for line in lines))

    def test_one_row_of_a_one_day_event_is_its_moment(self):
        event = self._event()
        self._row(event, 7, is_start=True)
        lines = self._entry(event)
        self.assertEqual(_field(lines, "DTSTART"), "20261213T020000Z")
        self.assertIsNone(_field(lines, "DTEND"))

    def test_one_row_of_an_event_over_several_days_runs_to_the_end_of_its_last_day_at_the_place(self):
        event = self._event(date_end=datetime.date(2026, 12, 15))
        self._row(event, 7, is_start=True)
        lines = self._entry(event)
        self.assertEqual(_field(lines, "DTSTART"), "20261213T020000Z")
        self.assertEqual(_field(lines, "DTEND"), "20261215T190000Z")

    def test_while_every_ride_is_cancelled_the_entry_is_whole_days(self):
        ride = GroupRide.objects.create(
            route="center",
            host=self.host,
            start_at=datetime.datetime(2026, 12, 13, 14, 0, tzinfo=datetime.UTC),
            cancelled=True,
        )
        event = self._event(virtual_ride=ride.pk)
        self._row(event, 18, 30, text_en="Discord")
        lines = self._entry(event)
        self.assertIn("DTSTART;VALUE=DATE:20261213", lines)
        self.assertIn("DTEND;VALUE=DATE:20261214", lines)

    def test_the_subscription_and_the_api_carry_the_same_entry(self):
        event = self._event()
        self._row(event, 7, is_start=True)
        own = self._entry(event)
        feed = _events(self.client.get(reverse("calendar_ics")).content.decode())
        api = _events(self.client.get(f"/api/v1/competitions/{event.pk}/ics").content.decode())
        mine = [lines for lines in feed if _field(lines, "UID") == f"competition-{event.pk}@universalbicycle.team"]
        for other in (mine[0], api[0]):
            self.assertEqual(_field(other, "DTSTART"), _field(own, "DTSTART"))
            self.assertEqual(_field(other, "DTEND"), _field(own, "DTEND"))

    def test_a_row_past_the_last_day_gives_no_end_before_its_start(self):
        event = self._event(date_end=datetime.date(2026, 12, 15))
        self._row(event, 7, day=3, is_start=True)
        Competition.objects.filter(pk=event.pk).update(date_end=datetime.date(2026, 12, 14))  # cut in the admin
        lines = self._entry(event)
        self.assertIn("DTSTART:20261215T020000Z", lines)
        self.assertFalse(any(line.startswith("DTEND") for line in lines), lines)

    def test_the_schedule_adds_no_query_per_event_to_the_subscription(self):
        def queries():
            with CaptureQueriesContext(connection) as captured:
                self.client.get(reverse("calendar_ics"))
            return len(captured)

        events = [self._event(date_start=datetime.date(2026, 12, day)) for day in (13, 14, 15)]
        queries()  # the first request's own once-a-while work out of the count
        self._row(events[0], 6, text_en="Meeting")
        self._row(events[0], 7, is_start=True)
        one = queries()  # the place's zone worked out once a build, for the events with a schedule
        for event in events[1:]:
            self._row(event, 6, text_en="Meeting")
            self._row(event, 7, is_start=True)
        self.assertEqual(queries(), one)
        # an event without a schedule at a venue with no point of its own, as a city's "Other location" is, costs no
        # query to find its place's zone: it needs none
        elsewhere = add_location_child(self.venue.get_parent(), name="Other", name_ru="Other")
        pk = self._event(location=elsewhere).pk
        event = Competition.objects.select_related("location").prefetch_related("schedule").get(pk=pk)
        schedule.attach_rides([event])
        with self.assertNumQueries(0):
            self.assertEqual(schedule.entry_bounds(event), (None, None))
