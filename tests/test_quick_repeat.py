"""Repeating an event (issue #613; calendar_app.repeat): who may repeat which event, the day, the "Repeat" list, what a
copy takes and keeps, the files two events share, a participant's day of copies, the author's box and profile, the
notice and the reminder of the rule, the moderation page and the mail."""

import datetime
import shutil
import tempfile
import uuid
from pathlib import Path

from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.functional import cached_property
from django.utils.translation import gettext

from accounts.models import User
from calendar_app import repeat
from calendar_app.files import delete_event
from calendar_app.models import (
    Competition,
    CompetitionMaterial,
    CompetitionReport,
    CompetitionScheduleItem,
    CompetitionStatusChange,
    Discipline,
    DisciplineCategory,
    EventType,
)
from locations.models import Location
from registrations.models import RegistrationCategory
from tests.language_urls import in_language

MEDIA = tempfile.mkdtemp()
TODAY = datetime.date.today()


def _member(name: str, role: str = User.Role.PARTICIPANT, **fields) -> User:
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role, **fields)


def _pdf(name: str) -> ContentFile:
    return ContentFile(b"%PDF-1.4 " + b"0" * 1000, name=name)


@override_settings(MEDIA_ROOT=MEDIA, SITE_BASE_URL="https://site.test")
class RepeatTestCase(TestCase):
    city: Location
    venue: Location
    organizer: User
    author: User
    rider: User
    admin: User
    discipline: Discipline
    event_type: EventType

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        cls.city = (
            Location.add_root(name_ru="Country", name_en="Country")
            .add_child(name_ru="Region", name_en="Region")
            .add_child(name_ru="City", name_en="City", lat=43.25, lng=76.93)
        )
        cls.venue = cls.city.add_child(name_ru="Medeu", name_en="Medeu", lat=43.15, lng=77.06)
        cls.organizer = _member("organizer", User.Role.ORGANIZER)
        cls.author = _member("author")
        cls.rider = _member("rider")
        cls.admin = _member("admin", User.Role.ADMIN)
        category = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", order=1)
        cls.discipline = Discipline.objects.create(name_ru="Group", name_en="Group", category=category, order=1)
        cls.event_type = EventType.objects.create(name_ru="Ride", name_en="Ride", order=1)

    def _event(self, author=None, **fields) -> Competition:
        values = {
            "title_ru": "Sunday ride",
            "title_en": "Sunday ride",
            "description_ru": "<p>Meet at the gate.</p>",
            "preview_text_ru": "Start 8:00",
            "date_start": TODAY - datetime.timedelta(days=3),
            "status": Competition.Status.APPROVED,
            "submitted_by": author or self.author,
            "location": self.venue,
            "url_route": "https://example.org/route",
            "url_announcement": "https://example.org/announcement",
            "url_registration": "https://example.org/register",
            "url_regulations": "https://example.org/rules",
            "url_results": "https://example.org/results",
            **fields,
        }
        event = Competition.objects.create(**values)
        event.event_types.set([self.event_type])
        event.disciplines.set([self.discipline])
        return event

    def _with_files(self, event) -> Competition:
        event.file_route.save("route.gpx", ContentFile(b"<gpx></gpx>"), save=False)
        event.file_announcement.save("announcement.pdf", _pdf("announcement.pdf"), save=False)
        event.file_regulations.save("rules.pdf", _pdf("rules.pdf"), save=False)
        event.file_results.save("results.pdf", _pdf("results.pdf"), save=False)
        event.preview_image.save("picture.jpg", ContentFile(b"\xff\xd8\xff"), save=False)
        event.save()
        return event

    def _card(self, event, user, language="en"):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("competition_repeat", args=[event.pk]), language))

    def _publish(self, event, user, day=None):
        self.client.force_login(user)
        day = day or repeat.next_day(event)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                in_language(reverse("competition_repeat", args=[event.pk]), "en"), {"date_start": day.isoformat()}
            )

    def _copy_of(self, event, user) -> Competition:
        return Competition.objects.filter(submitted_by=user).exclude(pk=event.pk).latest("pk")


class WhoMayRepeatTests(RepeatTestCase):
    def test_its_author_repeats_their_event_whatever_its_state(self):
        for status in (Competition.Status.PENDING_APPROVAL, Competition.Status.REJECTED, Competition.Status.APPROVED):
            with self.subTest(status=status.value):
                self.assertTrue(repeat.may_repeat(self.author, self._event(status=status, is_hidden=True)))

    def test_any_member_repeats_someone_elses_public_event(self):
        self.assertTrue(repeat.may_repeat(self.rider, self._event()))
        self.assertEqual(self._card(self._event(), self.rider).status_code, 200)

    def test_a_ticked_box_keeps_others_out_but_not_its_author_nor_an_admin(self):
        event = self._event(repeat_forbidden=True)
        self.assertFalse(repeat.may_repeat(self.rider, event))
        self.assertEqual(self._card(event, self.rider).status_code, 403)
        self.assertTrue(repeat.may_repeat(self.author, event))
        self.assertTrue(repeat.may_repeat(self.admin, event))

    def test_the_authors_profile_closes_every_event_already_published_too_and_opens_them_again(self):
        event = self._event()
        self.author.forbid_repeats = True
        self.author.save(update_fields=["forbid_repeats"])
        event = Competition.objects.select_related("submitted_by").get(pk=event.pk)
        self.assertFalse(repeat.may_repeat(self.rider, event))
        self.assertTrue(repeat.may_repeat(self.author, event))
        self.author.forbid_repeats = False
        self.author.save(update_fields=["forbid_repeats"])
        event = Competition.objects.select_related("submitted_by").get(pk=event.pk)
        self.assertTrue(repeat.may_repeat(self.rider, event))

    def test_the_profile_s_rule_outlives_the_deleted_account(self):
        """Its events, left without an author, keep the rule each on its own box (the maintainer, 2026-12-10); those
        of an author who forbade nothing stay open."""
        event = self._event()
        self.author.forbid_repeats = True
        self.author.save(update_fields=["forbid_repeats"])
        self.author.delete()
        event = Competition.objects.select_related("submitted_by").get(pk=event.pk)
        self.assertIsNone(event.submitted_by)
        self.assertTrue(event.repeat_forbidden)
        self.assertFalse(repeat.may_repeat(self.rider, event))
        open_event = self._event(author=self.organizer, title_ru="Open")
        self.organizer.delete()
        self.assertFalse(Competition.objects.get(pk=open_event.pk).repeat_forbidden)

    def test_a_copy_of_another_members_event_is_repeated_by_nobody_else(self):
        original = self._event()
        copy = self._event(author=self.organizer, repeated_from=original, date_start=TODAY + datetime.timedelta(days=4))
        self.assertFalse(repeat.may_repeat(self.rider, copy))
        self.assertTrue(repeat.may_repeat(self.organizer, copy))

    def test_someone_elses_hidden_invite_only_or_unapproved_event_is_not_there_for_them(self):
        for fields in ({"is_hidden": True}, {"invite_only": True}, {"status": "pending_approval"}):
            with self.subTest(**fields):
                self.assertEqual(self._card(self._event(**fields), self.rider).status_code, 404)

    def test_a_visitor_is_sent_to_sign_in(self):
        response = self.client.get(in_language(reverse("competition_repeat", args=[self._event().pk]), "en"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_a_guest_is_sent_to_confirm_their_address(self):
        guest = _member("guest", User.Role.GUEST)
        response = self._card(self._event(), guest)
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("/repeat/", response["Location"])


class HiddenEventTests(RepeatTestCase):
    def test_its_author_repeats_an_event_an_admin_hid_on_the_site_as_through_the_api(self):
        """Its page is no longer theirs to open, but the event is theirs to edit, and so to repeat (FR-EVT-002)."""
        event = self._event(is_hidden=True)
        self.assertEqual(self._card(event, self.author).status_code, 200)
        form = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?repeat={event.pk}")
        self.assertEqual(form.status_code, 200)
        self.assertEqual(self._publish(event, self.author).status_code, 302)
        self.assertEqual(self._copy_of(event, self.author).status, Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self._card(event, self.rider).status_code, 404)


class DayTests(RepeatTestCase):
    def test_last_weeks_ride_goes_to_the_coming_weekday(self):
        sunday = datetime.date(2026, 12, 6)
        event = self._event(date_start=sunday)
        self.assertEqual(repeat.next_day(event, today=datetime.date(2026, 12, 9)), datetime.date(2026, 12, 13))

    def test_a_ride_already_on_the_coming_weekday_goes_to_the_one_after(self):
        event = self._event(date_start=datetime.date(2026, 12, 13))
        self.assertEqual(repeat.next_day(event, today=datetime.date(2026, 12, 9)), datetime.date(2026, 12, 20))

    def test_an_original_on_todays_weekday_last_week_goes_to_today(self):
        event = self._event(date_start=datetime.date(2026, 12, 2))
        self.assertEqual(repeat.next_day(event, today=datetime.date(2026, 12, 9)), datetime.date(2026, 12, 9))

    def test_an_original_of_today_goes_to_the_next_week(self):
        event = self._event(date_start=datetime.date(2026, 12, 9))
        self.assertEqual(repeat.next_day(event, today=datetime.date(2026, 12, 9)), datetime.date(2026, 12, 16))

    def test_a_multi_day_event_keeps_its_length(self):
        event = self._event(date_start=datetime.date(2026, 12, 5), date_end=datetime.date(2026, 12, 6))
        self.assertEqual(repeat.end_for(event, datetime.date(2026, 12, 12)), datetime.date(2026, 12, 13))
        self.assertIsNone(repeat.end_for(self._event(), datetime.date(2026, 12, 12)))

    def test_the_deadline_keeps_its_wall_clock_at_the_place(self):
        zone = self.venue.competitions.model(location=self.venue).timezone
        event = self._event(
            author=self.organizer,
            registration_enabled=True,
            registration_deadline=datetime.datetime(2026, 12, 5, 20, 0, tzinfo=zone),
            date_start=datetime.date(2026, 12, 6),
        )
        copy = repeat.copy(event, self.organizer, day=datetime.date(2026, 12, 13))
        local = timezone.localtime(copy.registration_deadline, zone)
        self.assertEqual((local.date(), local.hour), (datetime.date(2026, 12, 12), 20))

    def test_a_day_further_than_a_repeat_goes_is_refused_and_nothing_fails(self):
        """Near the calendar's end a multi-day event's last day and deadline fell off it, a 500 (the review,
        2026-12-09): the repeat refuses the day, the card names the limit under it, the full form's address falls back
        to the repeat's own day, and nothing is made."""
        event = self._event(
            author=self.organizer,
            date_end=TODAY - datetime.timedelta(days=1),
            registration_deadline=timezone.now() - datetime.timedelta(days=5),
        )
        # the first day the calendar has, too: the deadline moved back fell off it (the review, 2026-12-10)
        for far in (datetime.date(9999, 12, 30), datetime.date(1, 1, 1)):
            with self.subTest(day=far.isoformat()):
                with self.assertRaises(repeat.RepeatRefusedError) as refused:
                    repeat.copy(event, self.organizer, day=far)
                self.assertEqual(refused.exception.kind, repeat.RepeatRefusedError.DATES)
                self.assertContains(self._publish(event, self.organizer, day=far), "at most five years from today")
                full = self.client.get(f"{in_language(reverse('calendar_submit'), 'en')}?repeat={event.pk}&day={far}")
                self.assertContains(full, repeat.next_day(event).isoformat())
        self.assertFalse(Competition.objects.exclude(pk=event.pk).exists())


class ListTests(RepeatTestCase):
    def test_the_list_reads_a_place_s_time_zone_once_however_many_events_it_holds(self):
        """A member's weekly rides at a place without coordinates cost a query each (the review, 2026-12-11)."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        place = self.city.add_child(name_ru="Park", name_en="Park")  # no coordinates: its zone is its city's
        counts = []
        for weeks in (range(1, 3), range(3, 11)):
            for week in weeks:
                event = self._event(
                    author=self.rider, location=place, date_start=TODAY - datetime.timedelta(weeks=week)
                )
                CompetitionScheduleItem.objects.create(
                    competition=event, day=1, time=datetime.time(8, 0), text_ru="Start", is_start=True
                )
            with CaptureQueriesContext(connection) as queries:
                self.assertEqual(len(repeat.choices(self.rider)), 1)
            counts.append(len(queries))
        self.assertEqual(counts[0], counts[1])

    def _add_page(self, user, query=""):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("calendar_submit"), "en") + query)

    def test_a_member_with_events_of_their_own_gets_the_list_first(self):
        event = self._event()
        response = self._add_page(self.author)
        self.assertTemplateUsed(response, "calendar_app/add.html")
        self.assertContains(response, in_language(reverse("competition_repeat", args=[event.pk]), "en"))
        self.assertContains(response, "?new=1")

    def test_the_same_title_place_and_weekday_are_one_row_the_latest(self):
        old = self._event(date_start=TODAY - datetime.timedelta(days=14))
        new = self._event(date_start=TODAY - datetime.timedelta(days=7), title_ru=" sunday RIDE ")
        rows = repeat.choices(self.author)
        self.assertEqual([row.pk for row in rows], [new.pk])
        self.assertNotIn(old.pk, [row.pk for row in rows])

    def test_deleted_hidden_rejected_and_others_events_are_left_out(self):
        self._event(is_deleted=True)
        self._event(is_hidden=True, title_ru="Hidden")
        self._event(status=Competition.Status.REJECTED, title_ru="Rejected")
        self._event(author=self.rider, title_ru="Not mine")
        self.assertEqual(repeat.choices(self.author), [])

    def test_at_most_five_the_latest_first(self):
        for day in range(7):
            self._event(title_ru=f"Ride {day}", date_start=TODAY - datetime.timedelta(days=day))
        titles = [row.title_ru for row in repeat.choices(self.author)]
        self.assertEqual(titles, ["Ride 0", "Ride 1", "Ride 2", "Ride 3", "Ride 4"])

    def test_a_member_with_none_gets_the_form(self):
        self.assertTemplateUsed(self._add_page(self.rider), "calendar_app/submit.html")

    def test_new_a_draft_and_a_repeat_open_the_form(self):
        event = self._event()
        for query in ("?new=1", "?draft=1", f"?repeat={event.pk}"):
            with self.subTest(query=query):
                self.assertTemplateUsed(self._add_page(self.author, query), "calendar_app/submit.html")

    def test_a_row_names_the_weekday_and_the_place(self):
        self._event(date_start=datetime.date(2026, 12, 6))
        response = self._add_page(self.author)
        self.assertContains(response, "Sunday")
        self.assertContains(response, "Medeu")


class ScheduleTests(RepeatTestCase):
    """A repeat keeps the event's own schedule and its start time (FR-004, FR-005; the review, 2026-12-10)."""

    def _rows(self, event):
        return [
            (row.day, row.time, row.text_ru, row.is_start)
            for row in CompetitionScheduleItem.objects.filter(competition=event).order_by("day", "time")
        ]

    def _timed(self, **fields):
        event = self._event(author=self.organizer, **fields)
        CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(7, 30), text_ru="Meet")
        CompetitionScheduleItem.objects.create(
            competition=event, day=1, time=datetime.time(8, 0), text_ru="Start", is_start=True
        )
        return event

    def test_the_copy_takes_the_rows_on_the_same_days_and_times(self):
        event = self._timed()
        copy = repeat.copy(event, self.organizer)
        self.assertEqual(self._rows(copy), self._rows(event))
        self.assertEqual(repeat.start_clock(copy), datetime.time(8, 0))

    def test_a_row_keeps_its_place_on_the_copy(self):
        """A row naming a venue failed the whole repeat, on the card and through the API (audit, 2026-12-25)."""
        event = self._timed()
        event.schedule.filter(text_ru="Meet").update(location=self.venue)
        event.schedule.filter(text_ru="Start").update(lat="43.250000", lng="76.950000")
        copy = repeat.copy(event, self.organizer)
        places = [list(one.schedule.values_list("location", "lat", "lng")) for one in (event, copy)]
        self.assertEqual(places[0], places[1])
        self.assertEqual(places[1][0][0], self.venue.pk)

    def test_a_start_time_asked_for_moves_the_start_alone_and_gives_one_to_an_event_without(self):
        event = self._timed()
        copy = repeat.copy(event, self.organizer, start=datetime.time(9, 15))
        self.assertEqual(
            self._rows(copy), [(1, datetime.time(7, 30), "Meet", False), (1, datetime.time(9, 15), "Start", True)]
        )
        bare = repeat.copy(
            self._event(author=self.organizer, title_ru="Bare"), self.organizer, start=datetime.time(6, 0)
        )
        self.assertEqual(self._rows(bare), [(1, datetime.time(6, 0), "", True)])

    def test_the_card_asks_the_start_time_filled_in_and_publishes_it(self):
        event = self._timed()
        card = self._card(event, self.organizer)
        self.assertEqual(card.context["form"].initial["start_time"], datetime.time(8, 0))
        self.assertContains(card, 'name="start_time"')
        self.assertContains(card, "the start at the time above")
        self.client.post(
            in_language(reverse("competition_repeat", args=[event.pk]), "en"),
            {"date_start": repeat.next_day(event).isoformat(), "start_time": "10:45"},
        )
        self.assertEqual(repeat.start_clock(self._copy_of(event, self.organizer)), datetime.time(10, 45))

    def test_the_card_names_the_start_time_in_the_page_s_language(self):
        event = self._event()
        self.client.force_login(self.organizer)
        for language in ("ru", "kk"):
            card = self.client.get(in_language(reverse("competition_repeat", args=[event.pk]), language))
            self.assertContains(card, 'name="start_time"')
            self.assertNotContains(card, "Start time")

    def test_the_api_takes_the_start_time_and_by_default_the_original_s(self):
        event = self._timed()
        self.organizer.api_token = uuid.uuid4()
        self.organizer.save(update_fields=["api_token"])
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}"}
        url = f"/api/v1/competitions/{event.pk}/repeat"
        same = self.client.post(url, {}, content_type="application/json", **headers)
        self.assertEqual(same.status_code, 201, same.content)
        self.assertEqual(repeat.start_clock(Competition.objects.get(pk=same.json()["id"])), datetime.time(8, 0))
        later = {"date_start": (repeat.next_day(event) + datetime.timedelta(days=7)).isoformat(), "start_time": "18:30"}
        moved = self.client.post(url, later, content_type="application/json", **headers)
        self.assertEqual(moved.status_code, 201, moved.content)
        self.assertEqual(repeat.start_clock(Competition.objects.get(pk=moved.json()["id"])), datetime.time(18, 30))


class CopyOfOwnEventTests(RepeatTestCase):
    def test_it_takes_what_made_the_event(self):
        event = self._with_files(self._event(author=self.organizer, invite_only=True, repeat_forbidden=True))
        copy = repeat.copy(event, self.organizer)
        for name in repeat.WORDS + repeat.OWN_LINKS:
            self.assertEqual(getattr(copy, name), getattr(event, name), name)
        self.assertEqual(list(copy.event_types.all()), [self.event_type])
        self.assertEqual(list(copy.disciplines.all()), [self.discipline])
        self.assertEqual(copy.location, self.venue)
        self.assertTrue(copy.invite_only)
        self.assertTrue(copy.repeat_forbidden)
        for field in repeat.FILES + repeat.OWN_FILES:
            self.assertEqual(getattr(copy, field).name, getattr(event, field).name, field)
        self.assertIsNone(copy.repeated_from)

    def test_nothing_of_the_edition_repeated(self):
        event = self._with_files(self._event(author=self.organizer, is_top=True, virtual_ride=None))
        CompetitionMaterial.objects.create(competition=event, title="Photos", url="https://example.org/photos")
        copy = repeat.copy(event, self.organizer)
        self.assertEqual(copy.url_results, "")
        self.assertFalse(copy.file_results)
        self.assertFalse(copy.is_top)
        self.assertFalse(copy.materials.exists())
        self.assertNotEqual(copy.upload_token, event.upload_token)

    def test_an_invite_only_copy_gets_its_own_invitation(self):
        event = self._event(author=self.organizer, invite_only=True)
        copy = repeat.copy(event, self.organizer)
        self.assertIsNotNone(copy.invite_key)
        self.assertNotEqual(copy.invite_key, event.invite_key)

    def test_an_organizer_takes_the_registration_and_its_categories(self):
        event = self._event(author=self.organizer, registration_enabled=True, max_participants=40)
        RegistrationCategory.objects.create(competition=event, name="Women", female=True, male=False, laps=2)
        RegistrationCategory.objects.create(competition=event, name="Gone", is_deleted=True)
        copy = repeat.copy(event, self.organizer)
        self.assertTrue(copy.registration_enabled)
        self.assertTrue(copy.registration_mode_locked)
        self.assertEqual(copy.max_participants, 40)
        rows = list(RegistrationCategory.objects.filter(competition=copy).values_list("name", "male", "laps"))
        self.assertEqual(rows, [("Women", False, 2)])

    def test_a_participant_takes_neither(self):
        event = self._event(registration_enabled=True)
        RegistrationCategory.objects.create(competition=event, name="Open")
        copy = repeat.copy(event, self.author)
        self.assertFalse(copy.registration_enabled)
        self.assertFalse(RegistrationCategory.objects.filter(competition=copy).exists())

    def test_an_organizers_copy_is_published_a_participants_waits(self):
        self.assertEqual(repeat.copy(self._event(author=self.organizer), self.organizer).status, "approved")
        self.assertEqual(repeat.copy(self._event(), self.author).status, "pending_approval")

    def test_an_organizers_copy_on_a_city_awaiting_approval_waits(self):
        from locations.models import LocationProposal

        LocationProposal.objects.create(location=self.city, status=LocationProposal.Status.PENDING_APPROVAL)
        copy = repeat.copy(self._event(author=self.organizer), self.organizer)
        self.assertEqual(copy.status, Competition.Status.PENDING_APPROVAL)
        self.assertFalse(copy.registration_enabled)

    def test_the_card_opens_the_new_events_page(self):
        event = self._event(author=self.organizer)
        response = self._publish(event, self.organizer)
        copy = self._copy_of(event, self.organizer)
        self.assertRedirects(response, reverse("competition_detail", args=[copy.pk]), fetch_redirect_response=False)
        self.assertEqual(copy.date_start, repeat.next_day(event))

    def test_the_card_names_its_button_for_what_happens(self):
        self.assertContains(self._card(self._event(author=self.organizer), self.organizer), "Publish")
        self.assertContains(self._card(self._event(), self.author), "Submit for review")

    def test_the_history_records_the_copy_being_added(self):
        copy = repeat.copy(self._event(), self.author)
        step = CompetitionStatusChange.objects.get(competition=copy)
        self.assertTrue(step.added)
        self.assertEqual(step.changed_by, self.author)


class CopyOfSomeoneElsesEventTests(RepeatTestCase):
    def test_it_leaves_out_the_organizers_links_and_files(self):
        event = self._with_files(self._event())
        copy = repeat.copy(event, self.rider)
        self.assertEqual((copy.url_announcement, copy.url_registration, copy.url_regulations), ("", "", ""))
        self.assertFalse(copy.file_announcement)
        self.assertFalse(copy.file_regulations)
        self.assertEqual(copy.url_route, event.url_route)
        self.assertEqual(copy.file_route.name, event.file_route.name)
        self.assertEqual(copy.preview_image.name, event.preview_image.name)

    def test_registration_comes_switched_off_with_its_categories(self):
        event = self._event(author=self.organizer, registration_enabled=True, max_participants=40)
        RegistrationCategory.objects.create(competition=event, name="Open")
        other = _member("other-organizer", User.Role.ORGANIZER)
        copy = repeat.copy(event, other)
        self.assertFalse(copy.registration_enabled)
        self.assertFalse(copy.registration_mode_locked)
        self.assertEqual(copy.max_participants, 40)
        self.assertTrue(RegistrationCategory.objects.filter(competition=copy, name="Open").exists())

    def test_it_waits_for_review_an_organizers_too_and_another_moderator_approves_it(self):
        """Its maker does not review it: any organizer approves any event, so their own look would be a formality
        (the maintainer, 2026-12-08)."""
        maker = _member("other-organizer", User.Role.ORGANIZER)
        copy = repeat.copy(self._event(), maker)
        self.assertEqual(copy.status, Competition.Status.PENDING_APPROVAL)
        self.client.force_login(maker)
        page = self.client.get(in_language(reverse("competition_detail", args=[copy.pk]), "en"))
        self.assertFalse(page.context["can_moderate"])
        queue = self.client.get(in_language(reverse("calendar_moderate"), "en"))
        self.assertNotIn(copy, queue.context["competitions"])
        for action in ("competition_approve", "competition_reject"):
            response = self.client.post(reverse(action, args=[copy.pk]), {"rejection_reason": "No", "next": "/"})
            self.assertEqual(response.status_code, 404)
        copy.refresh_from_db()
        self.assertEqual(copy.status, Competition.Status.PENDING_APPROVAL)
        self.client.force_login(self.organizer)
        self.client.post(reverse("competition_approve", args=[copy.pk]), {"next": "/"})
        copy.refresh_from_db()
        self.assertEqual(copy.status, Competition.Status.APPROVED)

    def test_it_names_its_original_and_so_do_its_makers_repeats_of_it(self):
        original = self._event()
        copy = repeat.copy(original, self.rider)
        self.assertEqual(copy.repeated_from, original)
        self.assertFalse(copy.repeat_noticed)
        copy.approve(self.organizer)  # public: its author is told of it
        again = repeat.copy(copy, self.rider, day=copy.date_start + datetime.timedelta(days=7))
        self.assertEqual(again.repeated_from, original)
        self.assertTrue(again.repeat_noticed)  # its author hears of each maker once

    def test_a_repeat_of_ones_copy_still_to_be_approved_waits_too_and_is_told_of(self):
        """Its words no moderator but its maker has passed, and its author has heard nothing (FR-017, SC-009): an
        organizer's repeat of their copy waits while the copy does -- or was rejected --, and its author is told once
        it is public. Once the copy is approved, its repeats are the maker's own."""
        maker = _member("other-organizer", User.Role.ORGANIZER)
        copy = repeat.copy(self._event(), maker)
        for weeks, status in ((1, Competition.Status.PENDING_APPROVAL), (2, Competition.Status.REJECTED)):
            with self.subTest(status=status.value):
                Competition.objects.filter(pk=copy.pk).update(status=status)
                copy.refresh_from_db()
                self.assertContains(self._card(copy, maker), "Submit for review")
                again = repeat.copy(copy, maker, day=copy.date_start + datetime.timedelta(weeks=weeks))
                self.assertEqual(again.status, Competition.Status.PENDING_APPROVAL)
                self.assertFalse(again.repeat_noticed)
        Competition.objects.filter(pk=copy.pk).update(status=Competition.Status.PENDING_APPROVAL)
        copy.refresh_from_db()
        copy.approve(self.organizer)
        self.assertContains(self._card(copy, maker), "Publish")
        later = repeat.copy(copy, maker, day=copy.date_start + datetime.timedelta(weeks=3))
        self.assertEqual(later.status, Competition.Status.APPROVED)
        self.assertTrue(later.repeat_noticed)

    def test_the_card_of_ones_copy_still_waiting_says_its_repeat_waits_and_is_told_of(self):
        """Its repeat waits for review, its registration comes switched off and the original's author hears of it, as
        of any copy of someone else's event (as_own)."""
        maker = _member("other-organizer", User.Role.ORGANIZER)
        copy = repeat.copy(self._event(), maker)
        response = self._card(copy, maker)
        self.assertContains(response, "will wait for a moderator")
        self.assertContains(response, "Its author will be told")
        self.assertContains(response, "registration on the site off until you turn it on")

    def test_the_card_says_what_it_leaves_out_and_what_to_check(self):
        response = self._card(self._event(), self.rider)
        self.assertContains(response, "will wait for a moderator")
        self.assertContains(response, "Its author will be told")
        self.assertContains(response, "add your own on the full form")
        self.assertContains(response, "check them for names, phones and dates")

    def test_the_card_tells_of_no_notice_for_the_agents_account(self):
        agent = _member("agent", is_service_account=True)
        response = self._card(self._event(author=agent), self.rider)
        self.assertNotContains(response, "Its author will be told")
        copy = repeat.copy(self._event(author=agent, title_ru="Agent ride"), self.rider)
        self.assertTrue(copy.repeat_noticed)


@override_settings(MEDIA_ROOT=MEDIA)
class FilesTests(RepeatTestCase):
    def test_a_copy_writes_no_file_and_counts_against_no_cap(self):
        event = self._with_files(self._event())
        before = sorted(path.name for path in Path(MEDIA).rglob("*") if path.is_file())
        with override_settings(EVENT_FILES_PARTICIPANT_MAX_MB=0, EVENT_FILES_PARTICIPANT_DAILY_MB=0):
            response = self._publish(event, self.rider)
        self.assertEqual(response.status_code, 302)
        after = sorted(path.name for path in Path(MEDIA).rglob("*") if path.is_file())
        self.assertEqual(before, after)

    def test_deleting_the_original_leaves_the_copys_files(self):
        event = self._with_files(self._event())
        copy = repeat.copy(event, self.author)
        with self.captureOnCommitCallbacks(execute=True):
            delete_event(Competition.objects.get(pk=event.pk))
        copy.refresh_from_db()
        for field in repeat.FILES + repeat.OWN_FILES:
            self.assertTrue(Path(getattr(copy, field).path).exists(), field)
        # the file only the original kept goes
        self.assertFalse(Competition.objects.get(pk=event.pk).file_results)

    def test_replacing_the_copys_route_leaves_the_originals(self):
        event = self._with_files(self._event())
        copy = repeat.copy(event, self.author)
        self.client.force_login(self.author)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse("competition_edit", args=[copy.pk]),
                {
                    "title_ru": copy.title_ru,
                    "date_start": copy.date_start.isoformat(),
                    "location": self.venue.pk,
                    "file_route": SimpleUploadedFile("other.gpx", b"<gpx>other</gpx>"),
                },
            )
        copy.refresh_from_db()
        self.assertNotEqual(copy.file_route.name, event.file_route.name)
        self.assertTrue(Path(event.file_route.path).exists())

    def test_the_last_event_to_let_a_file_go_takes_it_off_the_disk(self):
        event = self._with_files(self._event())
        copy = repeat.copy(event, self.author)
        path = Path(event.file_route.path)
        with self.captureOnCommitCallbacks(execute=True):
            delete_event(Competition.objects.get(pk=event.pk))
        self.assertTrue(path.exists())
        with self.captureOnCommitCallbacks(execute=True):
            delete_event(Competition.objects.get(pk=copy.pk))
        self.assertFalse(path.exists())

    def test_a_file_missing_from_the_disk_is_left_out_and_named(self):
        event = self._with_files(self._event())
        Path(event.file_route.path).unlink()
        self.assertContains(self._card(event, self.author), "is no longer on the site")
        copy = repeat.copy(event, self.author)
        self.assertFalse(copy.file_route)
        self.assertEqual(copy.missing_files, ["file_route"])


class DayOfCopiesTests(RepeatTestCase):
    def _originals(self, count):
        return [self._event(title_ru=f"Ride {n}") for n in range(count)]

    def test_the_fourth_copy_of_other_members_events_in_a_day_is_refused_with_when(self):
        events = self._originals(4)
        for event in events[:3]:
            repeat.copy(event, self.rider)
        with translation.override("en"), self.assertRaises(repeat.RepeatRefusedError) as refused:
            repeat.copy(events[3], self.rider)
        self.assertEqual(refused.exception.kind, repeat.RepeatRefusedError.DAY_CAP)
        self.assertIn("in 24 h 0 min", refused.exception.message)

    def test_a_day_later_the_next_one_goes(self):
        events = self._originals(4)
        for event in events[:3]:
            repeat.copy(event, self.rider)
        CompetitionStatusChange.objects.filter(added=True).update(
            changed_at=timezone.now() - datetime.timedelta(days=1, minutes=1)
        )
        self.assertIsNotNone(repeat.copy(events[3], self.rider).pk)

    def test_their_own_events_and_an_organizers_copies_do_not_count(self):
        own = [self._event(author=self.rider, title_ru=f"Mine {n}") for n in range(4)]
        for event in own:
            repeat.copy(event, self.rider)
        events = self._originals(4)
        for event in events:
            repeat.copy(event, self.organizer)
        self.assertIsNotNone(repeat.copy(events[0], self.rider).pk)

    def test_repeats_of_such_copies_count(self):
        events = self._originals(3)
        copy = repeat.copy(events[0], self.rider)
        repeat.copy(events[1], self.rider)
        repeat.copy(copy, self.rider, day=copy.date_start + datetime.timedelta(days=7))
        with self.assertRaises(repeat.RepeatRefusedError):
            repeat.copy(events[2], self.rider)


class OneCopyADayTests(RepeatTestCase):
    def test_a_second_repeat_onto_the_day_is_refused_naming_the_first(self):
        event = self._event()
        first = repeat.copy(event, self.author)
        with self.assertRaises(repeat.RepeatRefusedError) as refused:
            repeat.copy(event, self.author, day=first.date_start)
        self.assertEqual(refused.exception.existing, first)
        response = self._publish(event, self.author, day=first.date_start)
        self.assertEqual(response.status_code, 409)
        link = in_language(reverse("competition_detail", args=[first.pk]), "en")
        self.assertContains(response, link, status_code=409)

    def test_the_same_training_at_another_time_that_day_is_another_event(self):
        """A training at 07:00 and one at 19:00 are two events (the maintainer, 2026-12-10): both repeat onto the same
        day and stand as two rows of the "Repeat" list, the time beside each; a second tap on either is refused."""
        morning = self._event()
        evening = self._event(date_start=morning.date_start)
        for event, hour in ((morning, 7), (evening, 19)):
            CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(hour), is_start=True)
        day = repeat.next_day(morning)
        first = repeat.copy(morning, self.author, day=day)
        second = repeat.copy(evening, self.author, day=day)
        self.assertNotEqual(first.pk, second.pk)
        with self.assertRaises(repeat.RepeatRefusedError) as refused:
            repeat.copy(evening, self.author, day=day)
        self.assertEqual(refused.exception.existing, second)
        # one asked for at another time is another event again
        self.assertIsNotNone(repeat.copy(evening, self.author, day=day, start=datetime.time(20, 0)).pk)
        self.assertEqual(len(repeat.choices(self.author)), 3)
        self.client.force_login(self.author)
        page = self.client.get(in_language(reverse("calendar_submit"), "en"))
        self.assertContains(page, ", 07:00, ")
        self.assertContains(page, ", 19:00, ")

    def test_an_end_before_the_start_is_refused(self):
        with self.assertRaises(repeat.RepeatRefusedError) as refused:
            repeat.copy(self._event(), self.author, day=TODAY, end=TODAY - datetime.timedelta(days=1))
        self.assertEqual(refused.exception.kind, repeat.RepeatRefusedError.DATES)


class FullFormTests(RepeatTestCase):
    def _form(self, event, user, query=""):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("calendar_submit"), "en") + f"?repeat={event.pk}{query}")

    def test_the_card_opens_the_full_form_with_the_day_and_start_it_holds(self):
        """A link drawn with the card's first day left behind what the member typed (the review, 2026-12-11)."""
        event = self._event(author=self.organizer)
        CompetitionScheduleItem.objects.create(
            competition=event, day=1, time=datetime.time(8, 0), text_ru="Start", is_start=True
        )
        day = repeat.next_day(event) + datetime.timedelta(days=1)
        self.client.force_login(self.organizer)
        card = in_language(reverse("competition_repeat", args=[event.pk]), "en")
        self.assertContains(self.client.get(card), 'name="full"')
        response = self.client.post(card, {"date_start": day.isoformat(), "start_time": "19:30", "full": "1"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Competition.objects.filter(submitted_by=self.organizer).exclude(pk=event.pk).exists())
        form = self.client.get(response["Location"])
        self.assertEqual(form.context["form"].initial["date_start"], day)
        starts = [row.initial["time"] for row in form.context["schedule_formset"].forms if row.initial.get("is_start")]
        self.assertEqual(starts, [datetime.time(19, 30)])

    def _post(self, event, user, **fields):
        payload = {
            "repeat": event.pk,
            "title_ru": event.title_ru,
            "date_start": repeat.next_day(event).isoformat(),
            "location": self.venue.pk,
            **fields,
        }
        self.client.force_login(user)
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(in_language(reverse("calendar_submit"), "en"), payload)

    def test_it_is_filled_in_as_the_card_would_publish_it(self):
        event = self._with_files(self._event())
        response = self._form(event, self.author, "&day=2027-01-03")
        form = response.context["form"]
        self.assertEqual(form.initial["date_start"], datetime.date(2027, 1, 3))
        self.assertEqual(form.initial["url_announcement"], event.url_announcement)
        self.assertNotIn("url_results", form.initial)
        self.assertContains(response, 'name="repeat"')
        self.assertContains(response, Path(event.file_route.name).name)

    def test_someone_elses_event_fills_in_less(self):
        event = self._with_files(self._event())
        response = self._form(event, self.rider)
        self.assertNotIn("url_announcement", response.context["form"].initial)
        self.assertNotIn(Path(event.file_announcement.name).name, response.content.decode())
        self.assertContains(response, Path(event.file_route.name).name)

    def test_the_originals_files_are_kept_unless_removed_or_replaced(self):
        event = self._with_files(self._event())
        self._post(
            event,
            self.author,
            **{"file_regulations-clear": "on", "file_announcement": SimpleUploadedFile("new.pdf", b"%PDF-1.4 new")},
        )
        copy = self._copy_of(event, self.author)
        self.assertEqual(copy.file_route.name, event.file_route.name)
        self.assertFalse(copy.file_regulations)
        self.assertNotEqual(copy.file_announcement.name, event.file_announcement.name)
        self.assertTrue(Path(event.file_regulations.path).exists())

    def test_the_categories_it_shows_are_the_copys_once_saved(self):
        """The editor had the original's own rows, which the save looked up on the new event and dropped."""
        event = self._event(author=self.organizer, registration_enabled=True)
        RegistrationCategory.objects.create(competition=event, name="Women", female=True, male=False, laps=2)
        rows = self._form(event, self.organizer).context["categories_json"]
        self._post(event, self.organizer, registration_enabled="on", categories_json=rows)
        copy = self._copy_of(event, self.organizer)
        names = RegistrationCategory.objects.filter(competition=copy).values_list("name", "male", "laps")
        self.assertEqual(list(names), [("Women", False, 2)])
        self.assertEqual(RegistrationCategory.objects.filter(competition=event).count(), 1)

    def test_a_file_gone_from_the_disk_is_named_not_offered_and_told_of_after_saving(self):
        """As the card does: not "Uploaded: its name, 0.0 MB" on the form, then silently left out."""
        from django.contrib.messages import get_messages

        event = self._with_files(self._event())
        Path(event.file_route.path).unlink()
        page = self._form(event, self.author)
        self.assertContains(page, f"Route: {Path(event.file_route.name).name} is no longer on the site")
        self.assertNotIn("file_route", page.context["repeat_files"])
        response = self._post(event, self.author)
        self.assertFalse(self._copy_of(event, self.author).file_route)
        said = " ".join(str(message) for message in get_messages(response.wsgi_request))
        self.assertIn("were not copied", said)

    def test_a_profile_forbidding_repeats_leaves_the_events_box_ticked_on_the_copy(self):
        """Their form has no box -- the profile says it for all their events --, and the copy keeps their event's, as
        the card's copy does."""
        self.author.forbid_repeats = True
        self.author.save(update_fields=["forbid_repeats"])
        event = self._event(repeat_forbidden=True)
        self._post(event, self.author)
        self.assertTrue(self._copy_of(event, self.author).repeat_forbidden)

    def test_saving_follows_the_rules_of_a_repeat(self):
        event = self._event()
        self._post(event, self.rider)
        copy = self._copy_of(event, self.rider)
        self.assertEqual(copy.repeated_from, event)
        self.assertEqual(copy.status, Competition.Status.PENDING_APPROVAL)
        response = self._post(event, self.rider)
        self.assertContains(response, "You already have this event on that day")

    def test_an_old_clone_link_still_opens_it(self):
        event = self._event()
        self.client.force_login(self.author)
        response = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?clone={event.pk}")
        self.assertEqual(response.context["repeat_source"], event)

    def test_an_event_others_may_not_repeat_is_refused(self):
        self.assertEqual(self._form(self._event(repeat_forbidden=True), self.rider).status_code, 403)


class BoxTests(RepeatTestCase):
    def _edit_page(self, event, user):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("competition_edit", args=[event.pk]), "en"))

    def test_the_forms_offer_it_unticked_and_keep_it_as_left(self):
        event = self._event()
        self.client.force_login(self.author)
        response = self.client.get(in_language(reverse("calendar_submit"), "en") + "?new=1")
        self.assertIn("repeat_forbidden", response.context["form"].fields)
        self.assertFalse(response.context["form"]["repeat_forbidden"].value())
        self.client.post(
            reverse("competition_edit", args=[event.pk]),
            {
                "title_ru": event.title_ru,
                "date_start": event.date_start.isoformat(),
                "location": self.venue.pk,
                "repeat_forbidden": "on",
            },
        )
        event.refresh_from_db()
        self.assertTrue(event.repeat_forbidden)
        self.assertTrue(self._edit_page(event, self.author).context["form"]["repeat_forbidden"].value())

    def test_a_line_stands_in_its_place_on_a_copy_of_someone_elses_event(self):
        copy = self._event(author=self.rider, repeated_from=self._event())
        response = self._edit_page(copy, self.rider)
        self.assertNotIn("repeat_forbidden", response.context["form"].fields)
        self.assertContains(response, "nobody else can repeat it")

    def test_a_line_stands_in_its_place_while_the_profile_forbids_repeats(self):
        self.author.forbid_repeats = True
        self.author.save(update_fields=["forbid_repeats"])
        event = self._event(repeat_forbidden=True)
        response = self._edit_page(event, self.author)
        self.assertContains(response, "forbids other members to repeat")
        self.client.post(
            reverse("competition_edit", args=[event.pk]),
            {"title_ru": event.title_ru, "date_start": event.date_start.isoformat(), "location": self.venue.pk},
        )
        event.refresh_from_db()
        self.assertTrue(event.repeat_forbidden)  # a form without the box leaves it as it was


class ProfileTests(RepeatTestCase):
    def test_both_settings_are_off_by_default_and_saved_from_the_form(self):
        member = _member("profile-member")
        self.assertFalse(member.forbid_repeats)
        self.assertFalse(member.repeat_mail)
        self.client.force_login(member)
        response = self.client.get(in_language(reverse("account_profile_edit"), "en"))
        self.assertContains(response, "Forbid others to repeat my events")
        self.client.post(
            reverse("account_profile_edit"), {"first_name": "A", "forbid_repeats": "on", "repeat_mail": "on"}
        )
        member.refresh_from_db()
        self.assertTrue(member.forbid_repeats)
        self.assertTrue(member.repeat_mail)


class NoticeTests(RepeatTestCase):
    def _page(self, user):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("calendar_list"), "en"))

    def _published_copy(self, original, maker=None, **fields):
        copy = repeat.copy(original, maker or self.rider, **fields)
        copy.status = Competition.Status.APPROVED
        copy.save(update_fields=["status"])
        return copy

    def test_the_author_is_told_of_a_public_copy_with_its_day_and_maker(self):
        self.rider.first_name, self.rider.last_name = "Ann", "Rider"
        self.rider.save(update_fields=["first_name", "last_name"])
        copy = self._published_copy(self._event())
        response = self._page(self.author)
        self.assertContains(response, "Your events were repeated")
        self.assertContains(response, in_language(reverse("competition_detail", args=[copy.pk]), "en"))
        self.assertContains(response, "Ann Rider")
        self.assertContains(response, "report it from its page")

    def test_a_maker_whose_account_is_gone_is_named_as_the_mail_names_them(self):
        """Their name was left empty -- "Sunday ride", repeated by : -- on the page and in the API (the review,
        2026-12-11)."""
        maker = _member("gone")
        copy = self._published_copy(self._event(), maker)
        maker.delete()
        with translation.override("en"):
            word = gettext("Participant")
        self.assertContains(self._page(self.author), f"repeated by {word}:")
        self.author.api_token = uuid.uuid4()
        self.author.save(update_fields=["api_token"])
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.author.api_token}"}
        listed = self.client.get("/api/v1/cabinet/repeat-notices", **headers).json()
        self.assertEqual([row["copy_id"] for row in listed], [copy.pk])
        self.assertTrue(listed[0]["maker"])

    def test_three_at_a_time_the_newest_first(self):
        copies = [self._published_copy(self._event(title_ru=f"Ride {n}")) for n in range(3)]
        copies.append(self._published_copy(self._event(title_ru="Ride 3"), maker=self.organizer))
        self.assertEqual([c.pk for c in repeat.notices(self.author)], [c.pk for c in reversed(copies)][:3])

    def test_nothing_for_a_copy_not_public_their_own_a_deleted_original_or_the_agents_account(self):
        repeat.copy(self._event(), self.rider)  # awaiting review
        self._published_copy(self._event(title_ru="Mine"), maker=self.author)
        deleted = self._event(title_ru="Gone")
        self._published_copy(deleted)
        Competition.objects.filter(pk=deleted.pk).update(is_deleted=True)
        self.assertEqual(repeat.notices(self.author), [])
        agent = _member("agent-notice", is_service_account=True)
        self._published_copy(self._event(author=agent, title_ru="Agent ride"))
        self.assertEqual(repeat.notices(agent), [])

    def test_ok_answers_it_and_forbid_ticks_the_box(self):
        original = self._event()
        copy = self._published_copy(original)
        self.client.force_login(self.author)
        self.client.post(reverse("competition_repeat_notice", args=[copy.pk]), {"forbid": "1", "next": "/en/"})
        copy.refresh_from_db()
        original.refresh_from_db()
        self.assertTrue(copy.repeat_noticed)
        self.assertTrue(original.repeat_forbidden)
        other = self._published_copy(self._event(title_ru="Other"))
        self.client.post(reverse("competition_repeat_notice", args=[other.pk]))
        other.refresh_from_db()
        self.assertTrue(other.repeat_noticed)
        self.assertFalse(other.repeated_from.repeat_forbidden)

    def test_anyone_else_gets_a_404_and_an_unsafe_next_is_not_followed(self):
        copy = self._published_copy(self._event())
        self.client.force_login(self.rider)
        self.assertEqual(self.client.post(reverse("competition_repeat_notice", args=[copy.pk])).status_code, 404)
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("competition_repeat_notice", args=[copy.pk]), {"next": "https://elsewhere.example/"}
        )
        self.assertNotIn("elsewhere", response["Location"])

    def test_a_copy_its_author_is_not_told_of_is_not_answered(self):
        """A copy still waiting, or of a deleted original, is a 404 as an event that is no copy is: the author is not
        told it exists, and its notice is kept for when it is public (the review, 2026-12-09)."""
        waiting = repeat.copy(self._event(), self.rider)
        gone = self._event(title_ru="Gone")
        of_gone = self._published_copy(gone)
        Competition.objects.filter(pk=gone.pk).update(is_deleted=True)
        self.client.force_login(self.author)
        for copy in (waiting, of_gone):
            with self.subTest(copy=copy.title_ru):
                response = self.client.post(reverse("competition_repeat_notice", args=[copy.pk]), {"forbid": "1"})
                self.assertEqual(response.status_code, 404)
                copy.refresh_from_db()
                self.assertFalse(copy.repeat_noticed)
        self.assertFalse(Competition.objects.filter(submitted_by=self.author, repeat_forbidden=True).exists())


class RuleReminderTests(RepeatTestCase):
    def _page(self, user):
        self.client.force_login(user)
        return self.client.get(in_language(reverse("calendar_list"), "en"))

    def test_the_notices_buttons_and_the_reminders_say_what_each_does(self):
        """Both can stand on one page: no two of their buttons share a name, and none is a bare "OK" (the interface's
        principle 12)."""
        import re

        copy = repeat.copy(self._event(), self.rider)
        copy.approve(self.organizer)
        page = self._page(self.author).content.decode()
        self.assertIn("Your events were repeated", page)
        self.assertIn("Other members may repeat your public events", page)
        names = re.findall(r'<button type="submit"[^>]*>([^<]+)</button>', page)
        self.assertNotIn("OK", names)
        for name in ("Forbid others to repeat", "Hide", "Forbid for all my events", "Let them repeat"):
            self.assertEqual(names.count(name), 1, name)
        for language in ("ru", "kk"):
            with translation.override(language):
                self.assertNotEqual(gettext("Let them repeat"), "Let them repeat")

    def test_told_once_to_a_member_with_a_public_event_others_may_repeat(self):
        self._event()
        self.assertContains(self._page(self.author), "Other members may repeat your public events")
        self.assertNotContains(self._page(self.rider), "Other members may repeat your public events")

    def test_forbid_turns_the_setting_on_and_ok_only_closes_it(self):
        self._event()
        self.client.force_login(self.author)
        self.client.post(reverse("competition_repeat_rule"), {"forbid": "1"})
        self.author.refresh_from_db()
        self.assertTrue(self.author.forbid_repeats)
        self.assertIn(repeat.RULE_HINT, self.author.dismissed_hints)
        self._event(author=self.rider)
        self.client.force_login(self.rider)
        self.client.post(reverse("competition_repeat_rule"))
        self.rider.refresh_from_db()
        self.assertFalse(self.rider.forbid_repeats)
        self.assertNotContains(self._page(self.rider), "Other members may repeat your public events")


class ModerationPageTests(RepeatTestCase):
    def test_a_copy_names_its_original_and_its_author_and_their_report_is_marked(self):
        self.author.first_name = "Olga"
        self.author.save(update_fields=["first_name"])
        original = self._event()
        copy = repeat.copy(original, self.rider)
        self.client.force_login(self.admin)
        response = self.client.get(in_language(reverse("calendar_moderate"), "en"))
        self.assertContains(response, "A repeat of")
        self.assertContains(response, in_language(reverse("competition_detail", args=[original.pk]), "en"))
        self.assertContains(response, "Olga")
        copy.status = Competition.Status.APPROVED
        copy.save(update_fields=["status"])
        CompetitionReport.objects.create(competition=copy, reported_by=self.author, reason="My text")
        response = self.client.get(in_language(reverse("calendar_moderate"), "en"))
        self.assertContains(response, "the original's author")


class MailTests(RepeatTestCase):
    def _approve(self, copy):
        with self.captureOnCommitCallbacks(execute=True):
            copy.approve(self.organizer)

    def test_one_mail_on_approval_to_an_author_who_asked_in_their_language(self):
        self.author.repeat_mail = True
        self.author.preferred_language = "en"
        self.author.save(update_fields=["repeat_mail", "preferred_language"])
        copy = repeat.copy(self._event(), self.rider)
        self._approve(copy)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertEqual(mail.outbox[0].to, [self.author.email])
        self.assertIn(f"https://site.test/en/calendar/{copy.pk}/", body)
        self.assertIn("report it from its page", body)
        self.assertIn("#repeats", body)

    def test_a_copy_published_from_the_admins_status_field_mails_too_and_once(self):
        """The Wagtail and Django admins set the status and save (#741): the same first approval as the moderation
        page's, after which a later approval mails no more."""
        self.author.repeat_mail = True
        self.author.save(update_fields=["repeat_mail"])
        copy = repeat.copy(self._event(), self.rider)
        with self.captureOnCommitCallbacks(execute=True):
            copy.status = Competition.Status.APPROVED
            copy.save()
        self.assertEqual(len(mail.outbox), 1)
        Competition.objects.filter(pk=copy.pk).update(status=Competition.Status.PENDING_APPROVAL)
        copy.refresh_from_db()
        self._approve(copy)
        self.assertEqual(len(mail.outbox), 1)

    def test_no_mail_to_one_who_did_not_ask_nor_for_their_own_copy(self):
        self._approve(repeat.copy(self._event(), self.rider))
        self.author.repeat_mail = True
        self.author.save(update_fields=["repeat_mail"])
        self._approve(repeat.copy(self._event(title_ru="Mine"), self.author))
        self.assertEqual(mail.outbox, [])


class EventPageTests(RepeatTestCase):
    def _detail(self, event, user=None):
        if user:
            self.client.force_login(user)
        return self.client.get(in_language(reverse("competition_detail", args=[event.pk]), "en"))

    def test_repeat_stands_under_the_title_for_who_may_repeat(self):
        event = self._event()
        link = in_language(reverse("competition_repeat", args=[event.pk]), "en")
        self.assertContains(self._detail(event, self.author), link)
        self.assertContains(self._detail(event, self.rider), link)
        self.assertNotContains(self._detail(event, self.rider), "?clone=")

    def test_none_for_a_visitor_or_on_an_event_others_may_not_repeat(self):
        event = self._event(repeat_forbidden=True)
        link = in_language(reverse("competition_repeat", args=[event.pk]), "en")
        self.assertNotContains(self._detail(event), link)
        self.assertNotContains(self._detail(event, self.rider), link)


class DefaultsTests(TestCase):
    def test_an_event_and_a_member_start_open_to_repeating(self):
        member = _member("defaults")
        event = Competition.objects.create(title_ru="Old", date_start=TODAY, submitted_by=member)
        self.assertFalse(event.repeat_forbidden)
        self.assertIsNone(event.repeated_from)
        self.assertFalse(member.forbid_repeats)
        self.assertFalse(member.repeat_mail)


class ApiTests(RepeatTestCase):
    """``POST /api/v1/competitions/{id}/repeat`` and its neighbours, by the site's rules (the second answer)."""

    def _token(self, user) -> dict:
        user.api_token = uuid.uuid4()
        user.save(update_fields=["api_token"])
        return {"HTTP_AUTHORIZATION": f"Bearer {user.api_token}"}

    def _repeat(self, event, user, body=None):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(
                f"/api/v1/competitions/{event.pk}/repeat",
                body or {},
                content_type="application/json",
                **self._token(user),
            )

    def test_a_copy_made_shorter_keeps_no_row_past_its_last_day(self):
        """A three-day event repeated as one day left its start on a day the copy has not: refused, as the site's form
        and the API's own create refuse such a row (the review, 2026-12-11)."""
        event = self._event(author=self.organizer, date_end=TODAY - datetime.timedelta(days=1))
        CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(7, 30), text_ru="Meet")
        CompetitionScheduleItem.objects.create(
            competition=event, day=3, time=datetime.time(9, 0), text_ru="Start", is_start=True
        )
        day = repeat.next_day(event).isoformat()
        response = self._repeat(event, self.organizer, {"date_start": day, "date_end": day})
        self.assertEqual(response.status_code, 422)
        self.assertIn("no day 3", response.json()["detail"])
        self.assertFalse(Competition.objects.filter(submitted_by=self.organizer).exclude(pk=event.pk).exists())
        # made shorter where its rows still fit: made
        CompetitionScheduleItem.objects.filter(competition=event, day=3).update(day=1)
        self.assertEqual(self._repeat(event, self.organizer, {"date_start": day, "date_end": day}).status_code, 201)

    def test_a_start_with_seconds_is_one_copy_however_often_it_is_sent(self):
        """A retried request whose start had seconds made a second copy: a start counts to the minute (the review,
        2026-12-11)."""
        event = self._event(author=self.organizer)
        body = {"date_start": repeat.next_day(event).isoformat(), "start_time": "08:00:30"}
        self.assertEqual([self._repeat(event, self.organizer, body).status_code for _ in range(2)], [201, 409])
        self.assertEqual(Competition.objects.filter(submitted_by=self.organizer).exclude(pk=event.pk).count(), 1)

    def test_one_request_makes_the_copy_and_answers_with_it(self):
        event = self._event(author=self.organizer)
        response = self._repeat(event, self.organizer, {"date_start": "2027-01-03"})
        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(body["date_start"], "2027-01-03")
        self.assertEqual(body["status"], "approved")
        self.assertEqual(body["submitted_by_id"], self.organizer.pk)
        self.assertIsNone(body["repeated_from_id"])

    def test_the_default_day_and_the_participants_review_are_the_sites(self):
        event = self._event()
        body = self._repeat(event, self.rider).json()
        self.assertEqual(body["date_start"], repeat.next_day(event).isoformat())
        self.assertEqual(body["status"], "pending_approval")
        self.assertEqual(body["repeated_from_id"], event.pk)
        self.assertEqual(body["url_announcement"], "")

    def test_an_event_the_caller_may_not_see_is_not_there(self):
        self.assertEqual(self._repeat(self._event(is_hidden=True), self.rider).status_code, 404)
        self.assertEqual(self.client.post("/api/v1/competitions/999999/repeat").status_code, 401)

    def test_a_member_below_participant_repeats_nothing_their_own_events_neither(self):
        """A repeat adds an event, which a guest may not: a participant made a guest keeps their events and their
        token, and the API refuses them as the site sends them to confirm their address."""
        demoted = _member("demoted")
        event = self._event(author=demoted)
        headers = self._token(demoted)
        User.objects.filter(pk=demoted.pk).update(role=User.Role.GUEST)
        demoted.refresh_from_db()
        self.assertFalse(repeat.may_repeat(demoted, event))
        response = self.client.post(
            f"/api/v1/competitions/{event.pk}/repeat", {}, content_type="application/json", **headers
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Competition.objects.filter(submitted_by=demoted).count(), 1)

    def test_a_box_a_setting_or_an_original_named_is_refused(self):
        self.assertEqual(self._repeat(self._event(repeat_forbidden=True), self.rider).status_code, 403)
        copy = self._event(author=self.organizer, repeated_from=self._event(title_ru="Original"))
        self.assertEqual(self._repeat(copy, self.rider).status_code, 403)
        self.author.forbid_repeats = True
        self.author.save(update_fields=["forbid_repeats"])
        self.assertEqual(self._repeat(self._event(title_ru="Closed"), self.rider).status_code, 403)

    def test_a_second_repeat_onto_the_day_is_a_conflict_naming_the_first(self):
        event = self._event()
        first = self._repeat(event, self.author).json()
        response = self._repeat(event, self.author, {"date_start": first["date_start"]})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["existing_id"], first["id"])

    def test_bad_days_and_a_used_day_of_copies_are_unprocessable(self):
        event = self._event()
        response = self._repeat(event, self.author, {"date_start": "2027-01-03", "date_end": "2027-01-02"})
        self.assertEqual(response.status_code, 422)
        for n in range(3):
            self.assertEqual(self._repeat(self._event(title_ru=f"Ride {n}"), self.rider).status_code, 201)
        response = self._repeat(self._event(title_ru="Ride 3"), self.rider)
        self.assertEqual(response.status_code, 422)
        self.assertIn("next one in", response.json()["detail"])

    def test_an_event_tied_to_a_virtual_ride_names_the_page_and_makes_nothing(self):
        event = self._event(author=self.organizer, virtual_ride=12345)
        response = self._repeat(event, self.organizer)
        self.assertEqual(response.status_code, 409)
        self.assertIn("/virtual-ride/?repeat=", response.json()["virtual_ride_url"])
        self.assertEqual(Competition.objects.filter(submitted_by=self.organizer).count(), 1)

    def test_the_box_is_read_and_written_and_copies_are_listed_by_their_original(self):
        event = self._event()
        headers = self._token(self.author)
        response = self.client.patch(
            f"/api/v1/competitions/{event.pk}", {"repeat_forbidden": True}, content_type="application/json", **headers
        )
        self.assertTrue(response.json()["repeat_forbidden"])
        event.refresh_from_db()
        self.assertTrue(event.repeat_forbidden)
        open_event = self._event(title_ru="Open")
        copy = repeat.copy(open_event, self.rider)
        Competition.objects.filter(pk=copy.pk).update(status=Competition.Status.APPROVED)
        listed = self.client.get(f"/api/v1/competitions/?repeated_from_ids={open_event.pk}").json()
        self.assertEqual([row["id"] for row in listed], [copy.pk])

    def test_a_null_for_a_field_that_holds_none_is_unprocessable_rather_than_a_failure(self):
        event = self._event()
        headers = self._token(self.author)
        for field in ("repeat_forbidden", "url_route", "date_start"):
            with self.subTest(field=field):
                response = self.client.patch(
                    f"/api/v1/competitions/{event.pk}", {field: None}, content_type="application/json", **headers
                )
                self.assertEqual(response.status_code, 422)
                self.assertIn(field, response.json()["detail"])
        event.refresh_from_db()
        self.assertFalse(event.repeat_forbidden)

    def test_the_notices_of_copies_are_read_and_answered_as_on_the_site(self):
        original = self._event()
        copy = repeat.copy(original, self.rider)
        copy.approve(self.organizer)
        headers = self._token(self.author)
        listed = self.client.get("/api/v1/cabinet/repeat-notices", **headers).json()
        self.assertEqual([(row["copy_id"], row["original_id"]) for row in listed], [(copy.pk, original.pk)])
        rider_headers = self._token(self.rider)
        url = f"/api/v1/cabinet/repeat-notices/{copy.pk}"
        self.assertEqual(self.client.post(url, {}, content_type="application/json", **rider_headers).status_code, 404)
        response = self.client.post(url, {"forbid": True}, content_type="application/json", **headers)
        self.assertEqual(response.status_code, 204)
        original.refresh_from_db()
        self.assertTrue(original.repeat_forbidden)
        self.assertEqual(self.client.get("/api/v1/cabinet/repeat-notices", **headers).json(), [])

    def test_a_notice_its_author_is_not_told_of_is_a_404_as_for_no_copy(self):
        waiting = repeat.copy(self._event(), self.rider)
        response = self.client.post(
            f"/api/v1/cabinet/repeat-notices/{waiting.pk}",
            {"forbid": True},
            content_type="application/json",
            **self._token(self.author),
        )
        self.assertEqual(response.status_code, 404)
        waiting.refresh_from_db()
        self.assertFalse(waiting.repeat_noticed)
        self.assertFalse(waiting.repeated_from.repeat_forbidden)

    def test_the_answer_names_the_files_the_copy_could_not_keep(self):
        """As the site's warning after a repeat does (the review, 2026-12-09)."""
        event = self._with_files(self._event(author=self.organizer))
        Path(event.file_route.path).unlink()
        self.assertEqual(self._repeat(event, self.organizer).json()["missing_files"], ["file_route"])
        whole = self._repeat(self._event(author=self.organizer, title_ru="Whole"), self.organizer)
        self.assertEqual(whole.json()["missing_files"], [])

    def test_a_day_further_than_a_repeat_goes_is_a_422(self):
        event = self._event(date_end=TODAY - datetime.timedelta(days=1))
        for days in (
            {"date_start": "9999-12-30"},
            {"date_start": TODAY.isoformat(), "date_end": "9999-12-31"},
            {"date_start": "0001-01-01"},
        ):
            with self.subTest(days=days):
                response = self._repeat(event, self.author, days)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"], "A repeat goes at most five years from today: choose another day."
                )
        self.assertFalse(Competition.objects.exclude(pk=event.pk).exists())

    def test_the_members_two_settings_are_read_and_written(self):
        headers = self._token(self.rider)
        self.assertEqual(
            self.client.get("/api/v1/cabinet/repeats", **headers).json(),
            {"forbid_repeats": False, "repeat_mail": False},
        )
        response = self.client.patch(
            "/api/v1/cabinet/repeats", {"forbid_repeats": True}, content_type="application/json", **headers
        )
        self.assertEqual(response.json(), {"forbid_repeats": True, "repeat_mail": False})
        self.rider.refresh_from_db()
        self.assertTrue(self.rider.forbid_repeats)


class VirtualRideRepeatTests(RepeatTestCase):
    """An event tied to a virtual ride is repeated on the virtual ride page, with a ride of its own (decision 14)."""

    @cached_property
    def _start(self):
        """The minute every ride of a test starts in: a start counts to the minute (``repeat.same_day``), and where the
        minute turned between two rides, the second copy was another event, not the one refused (CI, 2026-12-23)."""
        return timezone.now() + datetime.timedelta(days=2)

    def _ride(self, host, kind="race"):
        from trainer.models import GroupRide

        # each at a second of its own, as real rides are: two starts in one minute are one
        start_at = self._start.replace(second=GroupRide.objects.count())
        return GroupRide.objects.create(route="oldtown", host=host, kind=kind, start_at=start_at)

    def _ride_event(self, author=None, **fields):
        author = author or self.organizer
        ride = self._ride(author)
        return self._event(author=author, virtual_ride=ride.pk, **fields), ride

    def test_every_door_leads_to_the_virtual_ride_page_with_its_ride_and_start(self):
        event, ride = self._ride_event()
        self.client.force_login(self.organizer)
        card = self.client.get(in_language(reverse("competition_repeat", args=[event.pk]), "en"))
        form = self.client.get(in_language(reverse("calendar_submit"), "en") + f"?repeat={event.pk}")
        for response in (card, form):
            self.assertEqual(response.status_code, 302)
            self.assertIn(f"/en/virtual-ride/?repeat={event.pk}&ride={ride.pk}&start=", response["Location"])
        start = datetime.datetime.fromisoformat(
            card["Location"].split("start=")[1].replace("%3A", ":").replace("%2B", "+")
        )
        there = timezone.localtime(ride.start_at, event.timezone)
        self.assertEqual(start.date(), repeat.next_day(event, first=there.date()))  # on the weekday of the ride's start
        self.assertEqual(start.time(), there.time().replace(microsecond=0))

    def test_a_ride_whose_time_has_gone_today_is_offered_a_week_later(self):
        """The gather form takes no start in the past: last Sunday's 08:00 ride, repeated on Sunday at noon, starts
        the Sunday after -- unless the member asked for that day themselves."""
        from unittest import mock
        from urllib.parse import parse_qs, urlsplit

        event, ride = self._ride_event()
        zone = event.timezone
        Competition.objects.filter(pk=event.pk).update(date_start=datetime.date(2026, 12, 27))  # a Sunday
        type(ride).objects.filter(pk=ride.pk).update(start_at=datetime.datetime(2026, 12, 27, 8, 0, tzinfo=zone))
        event.refresh_from_db()

        def start(url: str) -> datetime.datetime:
            return datetime.datetime.fromisoformat(parse_qs(urlsplit(url).query)["start"][0])

        with mock.patch("django.utils.timezone.now", return_value=datetime.datetime(2027, 1, 3, 12, 0, tzinfo=zone)):
            offered = start(repeat.ride_url(event, ride.pk))
            asked = start(repeat.ride_url(event, ride.pk, datetime.date(2027, 1, 3)))
        self.assertEqual((offered.date(), offered.time()), (datetime.date(2027, 1, 10), datetime.time(8, 0)))
        self.assertEqual(asked.date(), datetime.date(2027, 1, 3))

    def test_of_several_rides_the_earliest_start_not_cancelled_is_repeated_on_its_own_weekday(self):
        """As the event's page shows it (the review, 2026-12-10): a Saturday 19:00 race cancelled and gathered again
        for 10:00 repeats the 10:00 one; one held on Friday and on Saturday repeats Friday's on a Friday."""
        from urllib.parse import parse_qs, urlsplit

        from trainer.models import GroupRide

        event, cancelled = self._ride_event()
        zone = event.timezone
        saturday = datetime.date(2027, 1, 9)
        GroupRide.objects.filter(pk=cancelled.pk).update(
            start_at=datetime.datetime.combine(saturday, datetime.time(19, 0), tzinfo=zone), cancelled=True
        )
        again = GroupRide.objects.create(
            route="oldtown",
            host=self.organizer,
            kind="race",
            start_at=datetime.datetime.combine(saturday, datetime.time(10, 0), tzinfo=zone),
            competition=event,
        )
        Competition.objects.filter(pk=event.pk).update(date_start=saturday)
        self.assertEqual(repeat.ride_of(Competition.objects.get(pk=event.pk)), again.pk)
        friday = GroupRide.objects.create(
            route="oldtown",
            host=self.organizer,
            kind="race",
            start_at=datetime.datetime.combine(
                saturday - datetime.timedelta(days=1), datetime.time(18, 0), tzinfo=zone
            ),
            competition=event,
        )
        Competition.objects.filter(pk=event.pk).update(date_start=saturday - datetime.timedelta(days=1))
        event = Competition.objects.get(pk=event.pk)
        self.assertEqual(repeat.ride_of(event), friday.pk)
        start = parse_qs(urlsplit(repeat.ride_url(event, friday.pk)).query)["start"][0]
        at = datetime.datetime.fromisoformat(start)
        self.assertEqual((at.weekday(), at.time()), (4, datetime.time(18, 0)))
        # every one cancelled: the one its page opens
        GroupRide.objects.filter(competition=event).update(cancelled=True)
        self.assertEqual(repeat.ride_of(Competition.objects.get(pk=event.pk)), cancelled.pk)

    def test_the_page_tells_its_frame_which_event_to_repeat(self):
        event, ride = self._ride_event()
        url = in_language(reverse("virtual_ride"), "en") + f"?repeat={event.pk}&ride={ride.pk}&start=2027-01-03T08:00"
        self.client.force_login(self.organizer)
        query = self.client.get(url).context["trainer_query"]
        self.assertIn(f"repeat={event.pk}", query)
        self.assertIn(f"ride={ride.pk}", query)
        self.assertIn("repeat_title=Sunday+ride", query)
        forbidden, _ride = self._ride_event(repeat_forbidden=True, title_ru="Closed")
        self.client.force_login(self.rider)
        closed = in_language(reverse("virtual_ride"), "en") + f"?repeat={forbidden.pk}&ride={_ride.pk}"
        self.assertNotIn("repeat=", self.client.get(closed).context["trainer_query"])

    def test_a_member_with_the_copy_on_that_day_is_told_before_gathering_a_second_ride(self):
        """The page let them gather a ride for a copy the event's form then refused as already there (the review,
        2026-12-11)."""
        from urllib.parse import urlencode

        event, ride = self._ride_event(author=self.author)
        start = timezone.localtime(timezone.now() + datetime.timedelta(days=9), event.timezone)
        start = start.replace(hour=8, minute=0, second=0, microsecond=0)
        mine = self._event(author=self.rider, date_start=start.date(), virtual_ride=None)  # their copy, made before
        CompetitionScheduleItem.objects.create(
            competition=mine, day=1, time=datetime.time(8, 0), text_ru="Start", is_start=True
        )
        query = urlencode({"repeat": event.pk, "ride": ride.pk, "start": start.isoformat()})
        self.client.force_login(self.rider)
        with translation.override("en"):
            page = self.client.get(in_language(reverse("virtual_ride"), "en") + f"?{query}")
        self.assertNotIn("repeat=", page.context["trainer_query"])
        self.assertContains(page, "You already have this event on that day")
        # another time that day is another event
        later = urlencode({"repeat": event.pk, "ride": ride.pk, "start": start.replace(hour=19).isoformat()})
        page = self.client.get(in_language(reverse("virtual_ride"), "en") + f"?{later}")
        self.assertIn(f"repeat={event.pk}", page.context["trainer_query"])

    def test_a_draft_with_a_day_no_repeat_takes_is_no_error(self):
        """A draft posted with 0001-01-01 moved the registration's deadline off the calendar: a 500 (the review,
        2026-12-11)."""
        # its registration closing a week before its start, as registration does
        closes = timezone.now() - datetime.timedelta(days=10)
        event, _ride = self._ride_event(registration_enabled=True, registration_deadline=closes)
        self.client.force_login(self.organizer)
        payload = {
            "title_ru": "Virtual race",
            "date_start": "0001-01-01",
            "virtual_ride": str(self._ride(self.rider).pk),  # not theirs: the posted day is kept
            "registration": "1",
            "repeat": str(event.pk),
        }
        self.assertEqual(self.client.post(reverse("calendar_submit_draft"), payload).status_code, 302)

    def test_the_form_from_a_ride_s_draft_says_it_repeats_with_a_ride_of_its_own(self):
        """Not that it is filled in as the card would publish it: an event tied to a ride has no card (the review,
        2026-12-11)."""
        event, _ride = self._ride_event(author=self.author)
        with translation.override("en"):
            page = self._draft(event, self._ride(self.rider, kind="ride"), self.rider)
        self.assertContains(page, "with a virtual ride of its own")
        self.assertNotContains(page, "as its card would publish it")

    def test_a_participant_whose_day_of_copies_is_used_up_is_told_before_gathering(self):
        """Not once the ride is gathered and the event's form refuses it (the review, 2026-12-10)."""
        for n in range(3):
            repeat.copy(self._event(title_ru=f"Ride {n}"), self.rider)
        event, ride = self._ride_event(author=self.author)
        url = in_language(reverse("virtual_ride"), "en") + f"?repeat={event.pk}&ride={ride.pk}&start=2027-01-03T08:00"
        self.client.force_login(self.rider)
        with translation.override("en"):
            page = self.client.get(url)
        self.assertNotIn("repeat=", page.context["trainer_query"])
        self.assertContains(page, "copies of other members&#x27; events in a day")
        # their own event's ride counts nothing
        own, own_ride = self._ride_event(author=self.rider, title_ru="Mine")
        mine = in_language(reverse("virtual_ride"), "en") + f"?repeat={own.pk}&ride={own_ride.pk}"
        self.assertIn(f"repeat={own.pk}", self.client.get(mine).context["trainer_query"])

    def test_the_form_from_a_ride_s_draft_starts_with_the_original_s_own_rows_counted_from_its_ride_s_day(self):
        """A weekly virtual race's "Discord 13:30" is not lost (the review, 2026-12-10): its rows come on the form,
        their days counted from the original's ride's day, as the new event begins on its new ride's; a row before the
        ride has no day there."""
        from calendar_app.models import CompetitionScheduleItem

        event, ride = self._ride_event()
        ride_day = timezone.localtime(ride.start_at, event.timezone).date()
        Competition.objects.filter(pk=event.pk).update(date_start=ride_day - datetime.timedelta(days=1))
        CompetitionScheduleItem.objects.create(competition=event, day=1, time=datetime.time(18, 0), text_ru="Brief")
        CompetitionScheduleItem.objects.create(competition=event, day=2, time=datetime.time(13, 30), text_ru="Discord")
        page = self._draft(Competition.objects.get(pk=event.pk), self._ride(self.organizer), self.organizer)
        rows = [form.initial for form in page.context["schedule_formset"].forms]
        self.assertEqual(
            [(row["day"], row["time"], row["text_ru"], row["is_start"]) for row in rows],
            [(1, datetime.time(13, 30), "Discord", False)],
        )

    def test_the_form_from_a_ride_s_draft_does_not_call_its_words_the_author_s(self):
        """Its description and picture are the virtual ride page's, written for the new ride (the review, 2026-12-10);
        the repeat's own form, filled from the original, still says so."""
        event, _ride = self._ride_event(author=self.author)
        with translation.override("en"):
            page = self._draft(event, self._ride(self.rider, kind="ride"), self.rider)
        self.assertEqual(page.context["repeat_source"], event)
        self.assertNotContains(page, "check them for names, phones and dates")

    def _draft(self, event, ride, user):
        self.client.force_login(user)
        self.client.post(
            reverse("calendar_submit_draft"),
            {
                "title_ru": "Virtual race",
                "title_en": "Virtual race",
                "date_start": (TODAY + datetime.timedelta(days=2)).isoformat(),
                "virtual_ride": str(ride.pk),
                "registration": "1",
                "repeat": str(event.pk),
            },
        )
        return self.client.get(reverse("calendar_submit") + "?draft=1")

    def _submit(self, page, **fields):
        payload = {
            "title_ru": "Virtual race",
            "date_start": (TODAY + datetime.timedelta(days=2)).isoformat(),
            "location": self.venue.pk,
            "draft_key": page.context["draft_key"],
            "repeat": page.context["repeat_source"].pk,
            **fields,
        }
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(in_language(reverse("calendar_submit"), "en"), payload)

    def test_the_draft_takes_the_originals_registration_and_the_copy_rides_its_own_ride(self):
        event, ride = self._ride_event(registration_enabled=True, max_participants=40)
        self._with_files(event)
        RegistrationCategory.objects.create(competition=event, name="Elite", laps=5)
        new_ride = self._ride(self.organizer)
        page = self._draft(event, new_ride, self.organizer)
        self.assertEqual(page.context["repeat_source"], event)
        self.assertEqual(page.context["reg_form"].initial["max_participants"], 40)
        self.assertIn("Elite", page.context["categories_json"])
        self.assertNotIn("file_route", page.context["repeat_files"])  # the new ride's track takes its place
        self._submit(
            page, registration_enabled="on", max_participants="40", categories_json=page.context["categories_json"]
        )
        copy = self._copy_of(event, self.organizer)
        self.assertEqual(copy.virtual_ride, new_ride.pk)
        self.assertEqual(list(RegistrationCategory.objects.filter(competition=copy).values_list("name")), [("Elite",)])
        self.assertEqual(copy.file_announcement.name, event.file_announcement.name)
        self.assertNotEqual(copy.file_route.name, event.file_route.name)
        event.refresh_from_db()
        self.assertEqual(event.virtual_ride, ride.pk)

    def test_its_author_repeats_their_ride_event_an_admin_hid_on_the_ride_page_too(self):
        """As from the card: the page fills its form for the event, and the draft it hands over names it."""
        ride = self._ride(self.author, kind="ride")
        event = self._event(author=self.author, virtual_ride=ride.pk, is_hidden=True)
        url = in_language(reverse("virtual_ride"), "en") + f"?repeat={event.pk}&ride={ride.pk}&start=2027-01-03T08:00"
        self.client.force_login(self.author)
        self.assertIn(f"repeat={event.pk}", self.client.get(url).context["trainer_query"])
        page = self._draft(event, self._ride(self.author, kind="ride"), self.author)
        self.assertEqual(page.context["repeat_source"], event)

    def test_someone_elses_ride_event_is_copied_by_the_rules_of_a_repeat(self):
        event, _ride = self._ride_event()
        own_ride = self._ride(self.rider, kind="ride")
        page = self._draft(event, own_ride, self.rider)
        self.assertFalse(page.context["repeat_own"])
        self._submit(page)
        copy = self._copy_of(event, self.rider)
        self.assertEqual(copy.repeated_from, event)
        self.assertEqual(copy.status, Competition.Status.PENDING_APPROVAL)
        again = self._submit(self._draft(event, self._ride(self.rider, kind="ride"), self.rider))
        self.assertContains(again, "You already have this event on that day")

    def test_a_second_copy_is_refused_on_the_day_of_the_ride_at_the_events_place(self):
        """A ride at 02:00 in Almaty starts the day before by UTC, the day a draft naming no place is dated; the copy
        is saved on the ride's day at its place, and a second one is refused on that day (between 19:00 and 24:00
        UTC the test above made two copies)."""
        from trainer.models import GroupRide

        event, _ride = self._ride_event()
        night = datetime.datetime.combine(TODAY + datetime.timedelta(days=3), datetime.time(2, 0), event.timezone)
        for _ in range(2):
            ride = self._ride(self.rider, kind="ride")
            GroupRide.objects.filter(pk=ride.pk).update(start_at=night)
            answer = self._submit(self._draft(event, ride, self.rider))
        self.assertContains(answer, "You already have this event on that day")
        self.assertEqual(Competition.objects.filter(submitted_by=self.rider).count(), 1)


class TermsAndPrivacyTests(TestCase):
    """The terms of use and the privacy policy say that other members may repeat a public event (FR-022)."""

    def test_each_page_says_it_and_its_date_changed(self):
        # each date moved on with what changed the page since: last, a member deleting their own account (2026-12-29)
        # and, in the policy, the names of the ride's two boxes of segments (2027-01-02)
        for name, words, day in (
            ("terms_of_use", "other members may repeat a public event you published", "2026-12-29"),
            ("privacy_policy", "Repeats of your events.", "2027-01-02"),
        ):
            with self.subTest(page=name):
                page = self.client.get(in_language(reverse(name), "en"))
                self.assertContains(page, words)
                self.assertContains(page, day)


class RefusalOrderTests(RepeatTestCase):
    def test_an_event_others_may_not_repeat_is_refused_before_its_virtual_ride_is_named(self):
        event = self._event(repeat_forbidden=True, virtual_ride=12345)
        with self.assertRaises(repeat.RepeatRefusedError) as refused:
            repeat.copy(event, self.rider)
        self.assertEqual(refused.exception.kind, repeat.RepeatRefusedError.FORBIDDEN)

    def test_the_full_form_makes_no_copy_of_a_ride_event_but_from_its_page(self):
        event = self._event(author=self.organizer, virtual_ride=12345)
        self.client.force_login(self.organizer)
        response = self.client.post(
            in_language(reverse("calendar_submit"), "en"),
            {"repeat": event.pk, "title_ru": "Copy", "date_start": TODAY.isoformat(), "location": self.venue.pk},
        )
        self.assertContains(response, "virtual ride page")
        self.assertFalse(Competition.objects.filter(title_ru="Copy").exists())


class LockOrderTests(RepeatTestCase):
    def test_a_repeat_locks_the_place_before_the_event_as_every_write_does(self):
        """The other way round, a repeat and an edit of the event at the same place wait for each other until the
        database gives one of them up (locations.models)."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        event = self._event()
        with CaptureQueriesContext(connection) as queries:
            repeat.copy(event, self.author)
        locks = [query["sql"] for query in queries.captured_queries if "FOR UPDATE" in query["sql"]]
        place = next(n for n, sql in enumerate(locks) if '"locations_location"' in sql)
        competition = next(n for n, sql in enumerate(locks) if '"calendar_app_competition"' in sql)
        self.assertLess(place, competition)

    def test_an_event_moved_while_its_lock_was_waited_for_is_repeated_at_its_new_place(self):
        event = self._event()
        read_before = Competition.objects.select_related("location").get(pk=event.pk)
        other = self.city.add_child(name_ru="Other", name_en="Other", lat=43.2, lng=76.9)
        Competition.objects.filter(pk=event.pk).update(location=other)
        self.assertEqual(repeat.copy(read_before, self.author).location, other)


class FullFormRefusalTests(RepeatTestCase):
    def test_a_repeat_forbidden_while_the_form_was_open_comes_back_with_what_was_typed(self):
        event = self._event()
        Competition.objects.filter(pk=event.pk).update(repeat_forbidden=True)
        self.client.force_login(self.rider)
        response = self.client.post(
            in_language(reverse("calendar_submit"), "en"),
            {
                "repeat": event.pk,
                "title_ru": "My typed title",
                "date_start": TODAY.isoformat(),
                "location": self.venue.pk,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "forbidden others to repeat this event")
        self.assertContains(response, "My typed title")

    def test_a_posted_event_out_of_the_members_reach_shows_nothing_of_itself(self):
        """The form sends an event's number back: one the member may neither open nor edit is no event to them --
        neither its title nor its files come back, whether the rest of the form is wrong or right."""
        secret = self._with_files(self._event(title_ru="Secret ride", invite_only=True))
        self.client.force_login(self.rider)
        url = in_language(reverse("calendar_submit"), "en")
        for fields in ({}, {"title_ru": "Mine", "date_start": TODAY.isoformat(), "location": self.venue.pk}):
            with self.subTest(valid=bool(fields)):
                response = self.client.post(url, {"repeat": secret.pk, **fields})
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, "Secret ride")
                self.assertNotContains(response, Path(secret.file_route.name).name)
                self.assertContains(response, f'name="repeat" value="{secret.pk}"')
        self.assertContains(response, "This event is no longer on the site")
        self.assertFalse(Competition.objects.filter(title_ru="Mine").exists())

    def test_an_event_deleted_or_hidden_while_the_form_was_open_comes_back_with_what_was_typed(self):
        """Not a 404 that loses the form: the save says the event is gone, beside what was typed."""
        for name in ("is_deleted", "is_hidden"):
            with self.subTest(change=name):
                event = self._event(title_ru=f"Ride {name}")
                Competition.objects.filter(pk=event.pk).update(**{name: True})
                self.client.force_login(self.rider)
                response = self.client.post(
                    in_language(reverse("calendar_submit"), "en"),
                    {
                        "repeat": event.pk,
                        "title_ru": f"Typed {name}",
                        "date_start": TODAY.isoformat(),
                        "location": self.venue.pk,
                    },
                )
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "This event is no longer on the site")
                self.assertContains(response, f"Typed {name}")
                self.assertFalse(Competition.objects.filter(title_ru=f"Typed {name}").exists())


class WordsTests(RepeatTestCase):
    def test_the_card_speaks_russian_and_kazakh(self):
        event = self._event()
        for language in ("ru", "kk"):
            with self.subTest(language=language):
                response = self._card(event, self.rider, language)
                for words in ("Repeat the event", "What is copied", "Submit for review"):
                    with translation.override(language):
                        said = gettext(words)
                    self.assertNotEqual(said, words)
                    self.assertContains(response, said)


class ModerationCountTests(RepeatTestCase):
    def test_the_count_above_every_page_asks_no_more_for_more_copies(self):
        """The queue's count reads the columns it asks, whose a copy is among them (issue #613): its queries do not
        grow with the events waiting."""
        from django.db import connection
        from django.test import RequestFactory
        from django.test.utils import CaptureQueriesContext

        from cycling_site.context_processors import moderation_tasks

        request = RequestFactory().get("/")
        request.user = self.organizer

        def asked() -> tuple[int, int]:
            with CaptureQueriesContext(connection) as queries:
                count = moderation_tasks(request)["moderation_tasks"][0]["count"]
            return count, len(queries)

        repeat.copy(self._event(title_ru="Ride 0"), self.rider)
        one, one_asked = asked()
        for n in (1, 2):
            repeat.copy(self._event(title_ru=f"Ride {n}"), self.rider)
        three, three_asked = asked()
        self.assertEqual((one, three), (1, 3))
        self.assertEqual(three_asked, one_asked)
