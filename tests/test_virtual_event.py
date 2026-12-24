"""An event held in virtual rides (issue #614, Stories 7 and 8): its days follow its rides, written by one function,
and its forms and the API show them fixed."""

import base64
import datetime
import json
import tempfile
import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest import mock

from django.contrib.admin.sites import site as admin_site
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import User
from calendar_app import catch_up, ride_picture, schedule
from calendar_app.models import Competition, CompetitionScheduleItem
from calendar_app.views import EVENT_DRAFT, _draft_lines
from cycling_site.sanitize import sanitize_rich_html
from locations.models import add_location_child
from registrations.tests import make_open_competition, make_user
from tests.language_urls import in_language
from trainer.models import GroupRide

API = "/api/v1/virtual-ride"
ALMATY = datetime.timezone(datetime.timedelta(hours=5))


class VirtualEventTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        kz = add_location_child(None, name="Kazakhstan", name_ru="Kazakhstan")
        region = add_location_child(kz, name="Almaty region", name_ru="Almaty region")
        city = add_location_child(region, name="Almaty", name_ru="Almaty", lat=Decimal("43.2"), lng=Decimal("76.9"))
        cls.venue = add_location_child(city, name="Arena", name_ru="Arena", lat=Decimal("43.22"), lng=Decimal("76.85"))

    def setUp(self):
        self.organizer = make_user("organizer", role=User.Role.ORGANIZER, api_token=uuid.uuid4())
        self.event = make_open_competition(submitted_by=self.organizer, location=self.venue)
        self.client.force_login(self.organizer)

    def _at(self, days_ahead, hour=19):
        day = timezone.localdate() + datetime.timedelta(days=days_ahead)
        return datetime.datetime.combine(day, datetime.time(hour, 0), tzinfo=ALMATY)

    def _gather(self, start, **over):
        payload = {"route": "granfondo", "route_name": "Granfondo", "start_at": start.isoformat(), **over}
        payload.setdefault("competition_id", self.event.pk)
        response = self.client.post(f"{API}/groups", payload, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["id"]

    def _days(self):
        self.event.refresh_from_db()
        return self.event.date_start, self.event.date_end

    def _cancelled_before_716(self, ride):
        """An event's only ride cancelled as before a ride and its event were one: the last one cancelled now takes the
        event with it (specs/716-invite-only-virtual-rides), and the events left so stay on the site."""
        GroupRide.objects.filter(pk=ride).update(cancelled=True)
        schedule.follow_ride(GroupRide.objects.get(pk=ride))

    def test_a_race_gathered_for_an_event_gives_it_its_day_at_the_event_s_place(self):
        start = self._at(3, hour=1)  # 01:00 at the place, the evening before in UTC
        self._gather(start)
        self.assertEqual(self._days(), (start.date(), None))

    def test_a_race_gathered_for_another_day_and_the_first_cancelled_moves_the_event_there(self):
        # the last ride cancelled takes the event with it (specs/716-invite-only-virtual-rides): the new one comes first
        first = self._gather(self._at(3))
        self._gather(self._at(10))
        self.assertEqual(self.client.post(f"{API}/groups/{first}/cancel").status_code, 200)
        self.assertEqual(self._days(), (self._at(10).date(), None))

    def test_an_event_left_with_every_ride_cancelled_keeps_its_days(self):
        self._cancelled_before_716(self._gather(self._at(3)))
        self.assertEqual(self._days(), (self._at(3).date(), None))
        self._gather(self._at(10))
        self.assertEqual(self._days(), (self._at(10).date(), None))

    def test_the_days_a_ride_gives_are_saved_as_any_change_is_the_journal_hearing_of_them(self):
        from audit.models import AuditLog

        self._gather(self._at(3))
        saved = AuditLog.objects.filter(
            object_type="calendar_app.Competition", object_id=str(self.event.pk), action=AuditLog.ACTION_UPDATED
        )
        self.assertIn("date_end, date_start, updated_at", [entry.changes for entry in saved])

    def test_rides_on_two_days_give_the_event_both(self):
        self._gather(self._at(3))
        self._gather(self._at(4))
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_a_time_trial_s_last_rider_starting_past_midnight_adds_no_day(self):
        ride = GroupRide.objects.create(
            route="granfondo", host=self.organizer, start_at=self._at(3, hour=23), competition=self.event,
            mode=GroupRide.Mode.ITT, last_start_at=self._at(4, hour=1),
        )  # fmt: skip
        schedule.follow_ride(ride)
        self.assertEqual(self._days(), (self._at(3).date(), None))

    def test_an_own_row_past_the_rides_days_keeps_them_long_enough_for_it(self):
        Competition.objects.filter(pk=self.event.pk).update(date_start=self._at(3).date())
        self.event.refresh_from_db()
        CompetitionScheduleItem.objects.create(competition=self.event, day=2, time=datetime.time(12, 0))
        self._gather(self._at(3))
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_the_admin_shows_a_ride_s_start_and_its_other_changes_are_followed(self):
        admin = make_user("root", role=User.Role.ADMIN, is_staff=True, is_superuser=True)
        ride_id = self._gather(self._at(3))
        GroupRide.objects.create(
            route="granfondo", host=self.organizer, start_at=self._at(12), competition=self.event, cancelled=True
        )
        later = GroupRide.objects.get(competition=self.event, cancelled=True)
        staff = Client()
        staff.force_login(admin)
        page = staff.get(reverse("admin:trainer_groupride_change", args=[ride_id]))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="start_at')
        # a ride added in the admin is given its start there
        self.assertContains(staff.get(reverse("admin:trainer_groupride_add")), 'name="start_at')
        later.cancelled = False  # brought back in the admin: rides on two days
        model_admin = admin_site._registry[GroupRide]
        request = RequestFactory().post("/")
        request.user = admin
        model_admin.save_model(request, later, form=None, change=True)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(12).date()))
        first = GroupRide.objects.get(pk=ride_id)
        first.cancelled = True  # the first one cancelled there: the later one's day alone
        model_admin.save_model(request, first, form=None, change=True)
        self.assertEqual(self._days(), (self._at(12).date(), None))

    def test_the_edit_form_shows_the_days_and_the_rides_starts_fixed_and_takes_no_other_days(self):
        self._gather(self._at(3))
        page = self.client.get(in_language(reverse("competition_edit", args=[self.event.pk]), "en"))
        self.assertContains(page, 'id="schedule-rides"')
        self.assertContains(page, "Granfondo")
        self.assertContains(page, "The days follow the event&#x27;s virtual rides")
        self.assertRegex(page.content.decode(), r'<input type="date" name="date_start"[^>]*disabled')
        self.assertNotContains(page, 'name="schedule-start"')
        response = self.client.post(
            in_language(reverse("competition_edit", args=[self.event.pk]), "en"),
            {
                "title_ru": self.event.title_ru,
                "date_start": "2030-01-01",
                "date_end": "2030-01-02",
                "preview_text_en": "Meet at 6:15",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._days(), (self._at(3).date(), None))
        # the line under its link is built from its rides when shown, never stored as its own
        self.assertFalse(Competition.objects.get(pk=self.event.pk).preview_text_en)

    def test_a_repeat_takes_the_line_of_its_own_ride_and_not_the_one_the_page_wrote_before(self):
        self._gather(self._at(3))
        Competition.objects.filter(pk=self.event.pk).update(preview_text_en="Virtual race: the page wrote this before")
        ride = GroupRide.objects.create(
            route="granfondo", route_name="Granfondo", host=self.organizer, start_at=self._at(10)
        )
        # repeated on the virtual ride page, whose draft names the event repeated and the ride of its own (issue #613)
        draft = {"title_ru": "Virtual race", "date_start": self._at(10).date().isoformat(), "virtual_ride": ride.pk}
        self.client.post(reverse("calendar_submit_draft"), {**draft, "repeat": self.event.pk})
        page = self.client.get(in_language(reverse("calendar_submit"), "en") + "?draft=1")
        self.assertEqual(page.context["repeat_source"], self.event)
        line = page.context["form"]["preview_text_en"].value()
        self.assertTrue(line.startswith(f"Virtual race, {self._at(10):%-d %B}, "), line)

    def test_an_edit_of_anything_but_its_place_leaves_the_days_of_an_event_made_before_the_change(self):
        self._gather(self._at(3))
        Competition.objects.filter(pk=self.event.pk).update(date_start=self._at(2).date())  # as the page left it
        edit = in_language(reverse("competition_edit", args=[self.event.pk]), "en")
        posted = {"title_ru": self.event.title_ru, "location": str(self.venue.pk), "description_en": "<p>Lights</p>"}
        self.assertEqual(self.client.post(edit, posted).status_code, 302)
        self.assertEqual(self._days(), (self._at(2).date(), None))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}", "content_type": "application/json"}
        self.assertEqual(self.client.patch(url, json.dumps({"title": {"ru": "Renamed"}}), **headers).status_code, 200)
        self.assertEqual(self._days(), (self._at(2).date(), None))
        # its own place sent again moves it nowhere, as on the form
        self.assertEqual(self.client.patch(url, json.dumps({"location_id": self.venue.pk}), **headers).status_code, 200)
        self.assertEqual(self._days(), (self._at(2).date(), None))
        # moved, it takes its rides' days at its place
        track = add_location_child(self.venue.get_parent(), name="Track", name_ru="Track", lat=43.23, lng=76.86)
        self.assertEqual(self.client.patch(url, json.dumps({"location_id": track.pk}), **headers).status_code, 200)
        self.assertEqual(self._days(), (self._at(3).date(), None))

    def test_an_own_row_a_day_past_its_rides_is_taken_and_the_event_s_days_reach_it(self):
        self._gather(self._at(3, hour=22))  # its finish after midnight
        edit = in_language(reverse("competition_edit", args=[self.event.pk]), "en")
        self.assertContains(self.client.get(edit), 'data-held-days="2"')
        rows = {
            "schedule-TOTAL_FORMS": "1", "schedule-INITIAL_FORMS": "0", "schedule-MIN_NUM_FORMS": "0",
            "schedule-MAX_NUM_FORMS": "20", "schedule-0-day": "2", "schedule-0-time": "00:30",
            "schedule-0-text_en": "Finish",
        }  # fmt: skip
        response = self.client.post(edit, {"title_ru": self.event.title_ru, "location": str(self.venue.pk), **rows})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))
        # the day after its rides' last and no further: the day its own row took adds no other (the maintainer)
        self.assertContains(self.client.get(edit), 'data-held-days="2"')
        further = {**rows, "schedule-0-day": "3"}
        response = self.client.post(edit, {"title_ru": self.event.title_ru, "location": str(self.venue.pk), **further})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_the_api_takes_an_own_row_a_day_past_a_held_event_s_rides_and_no_further(self):
        self._gather(self._at(3, hour=22))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}", "content_type": "application/json"}
        row = {"day": 2, "time": "00:30", "text": {"en": "Finish"}}
        self.assertEqual(self.client.patch(url, json.dumps({"schedule": [row]}), **headers).status_code, 200)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))
        for day in (3, 4):  # its days now reach its row: still the day after its rides' last, no further
            far = {**row, "day": day}
            self.assertEqual(self.client.patch(url, json.dumps({"schedule": [far]}), **headers).status_code, 422)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_own_rows_keep_their_dates_as_the_first_ride_moves(self):
        first = self._gather(self._at(3))
        self._gather(self._at(5))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}", "content_type": "application/json"}
        row = {"day": 3, "time": "21:00", "text": {"en": "Awards"}}  # the second ride's day
        self.assertEqual(self.client.patch(url, json.dumps({"schedule": [row]}), **headers).status_code, 200)
        self.client.post(f"{API}/groups/{first}/cancel")
        self.assertEqual(self._days(), (self._at(5).date(), None))
        self.assertEqual(list(self.event.schedule.values_list("day", flat=True)), [1])
        self._gather(self._at(2))
        self.assertEqual(self._days(), (self._at(2).date(), self._at(5).date()))
        self.assertEqual(list(self.event.schedule.values_list("day", flat=True)), [4])

    def test_an_event_left_with_every_ride_cancelled_opens_none_and_links_no_row(self):
        # a cancelled ride is nobody's: its link would only say "missing" (specs/716-invite-only-virtual-rides)
        ride = self._gather(self._at(3))
        self._cancelled_before_716(ride)
        page = self.client.get(in_language(reverse("competition_detail", args=[self.event.pk]), "en"))
        self.assertNotContains(page, "virtual-ride-link")
        self.assertNotContains(page, f"?group={ride}")
        bearer = f"Bearer {self.organizer.api_token}"
        detail = self.client.get(f"/api/v1/competitions/{self.event.pk}", HTTP_AUTHORIZATION=bearer).json()
        self.assertEqual(detail["virtual_ride_url"], "")
        # nor does its edit page link it (review, cycle 7)
        form = self.client.get(in_language(reverse("competition_edit", args=[self.event.pk]), "en"))
        self.assertNotContains(form, f"?group={ride}")

    def test_its_delete_says_its_rides_go_with_it(self):
        # deleting an event cancels its virtual rides, past ones too (the maintainer, 2026-12-22)
        self._gather(self._at(3))
        with translation.override("en"):
            told = gettext(
                "Are you sure you want to delete this event? Its virtual rides and races are cancelled with it."
            )
        page = self.client.get(in_language(reverse("competition_detail", args=[self.event.pk]), "en"))
        self.assertContains(page, told)

    def test_every_ride_cancelled_offers_no_day_past_the_event_s(self):
        self._cancelled_before_716(self._gather(self._at(3)))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}", "content_type": "application/json"}
        row = {"day": 2, "time": "00:30", "text": {"en": "Finish"}}
        self.assertEqual(self.client.patch(url, json.dumps({"schedule": [row]}), **headers).status_code, 422)

    def test_a_row_past_the_event_s_days_stops_no_patch_that_leaves_its_dates(self):
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}", "content_type": "application/json"}
        # a row past its days, left by an older rule: a change of its title is still taken, a change of its dates not
        CompetitionScheduleItem.objects.create(competition=self.event, day=2, time=datetime.time(0, 30), text_en="x")
        self.assertEqual(self.client.patch(url, json.dumps({"title": {"en": "Renamed"}}), **headers).status_code, 200)
        start = self.event.date_start.isoformat()
        self.assertEqual(self.client.patch(url, json.dumps({"date_start": start}), **headers).status_code, 422)

    def test_a_draft_s_ride_offers_the_day_after_it_only_while_it_is_the_member_s_and_to_be_ridden(self):
        from types import SimpleNamespace

        from calendar_app.views import _offered_days

        form = {"date_start": SimpleNamespace(value=lambda: "2026-12-12"), "date_end": SimpleNamespace(value=str)}
        ride = self._gather(self._at(3), competition_id=None)
        self.assertEqual(_offered_days(self.organizer, form, draft={"virtual_ride": ride}), 2)
        other = make_user("other")
        self.assertIsNone(_offered_days(other, form, draft={"virtual_ride": ride}))
        self.client.post(f"{API}/groups/{ride}/cancel")
        self.assertIsNone(_offered_days(self.organizer, form, draft={"virtual_ride": ride}))

    def test_a_category_added_to_a_race_whose_categories_start_apart_moves_the_event_s_days(self):
        from registrations.models import RegistrationCategory

        start = self._at(3, hour=23).replace(minute=30)
        self._gather(start, group_gap_s=600)
        made = [RegistrationCategory.objects.create(competition=self.event, name=f"C{i}", order=i) for i in range(3)]
        self.event.follow_rides()
        self.assertEqual(self._days(), (start.date(), None))  # 23:30, 23:40, 23:50
        edit = in_language(reverse("competition_edit", args=[self.event.pk]), "en")
        listed = [{"id": c.pk, "name": c.name} for c in made] + [{"name": "C3"}]  # its start at 00:00
        posted = {"title_ru": self.event.title_ru, "location": str(self.venue.pk), "registration_enabled": "on"}
        response = self.client.post(edit, {**posted, "categories_json": json.dumps(listed)})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._days(), (start.date(), start.date() + datetime.timedelta(days=1)))

    def test_a_category_added_or_deleted_in_the_admin_moves_the_event_s_days(self):
        from registrations.models import RegistrationCategory

        start = self._at(3, hour=23).replace(minute=30)
        self._gather(start, group_gap_s=600)
        for i in range(3):
            RegistrationCategory.objects.create(competition=self.event, name=f"C{i}", order=i)
        self.event.follow_rides()
        self.assertEqual(self._days(), (start.date(), None))  # 23:30, 23:40, 23:50
        staff = Client()
        staff.force_login(make_user("root", role=User.Role.ADMIN, is_staff=True, is_superuser=True))
        added = staff.post(
            reverse("admin:registrations_registrationcategory_add"),
            {"competition": self.event.pk, "name": "C3", "male": "on", "female": "on", "order": 3},
        )
        self.assertEqual(added.status_code, 302)
        self.assertEqual(self._days(), (start.date(), start.date() + datetime.timedelta(days=1)))  # its start at 00:00
        late = RegistrationCategory.objects.get(competition=self.event, name="C3")
        deleted = staff.post(
            reverse("admin:registrations_registrationcategory_delete", args=[late.pk]), {"post": "yes"}
        )
        self.assertEqual(deleted.status_code, 302)
        self.assertEqual(self._days(), (start.date(), None))

    def test_a_place_or_own_rows_changed_in_the_admin_move_the_event_s_days_and_its_other_fields_do_not(self):
        self._gather(self._at(3))
        Competition.objects.filter(pk=self.event.pk).update(date_start=self._at(2).date())  # made before the change
        event = Competition.objects.get(pk=self.event.pk)
        request = RequestFactory().post("/")
        request.user = make_user("root", role=User.Role.ADMIN, is_staff=True, is_superuser=True)

        def saved(changed, rows_changed=False):
            # what the admin's change page hands its hook once the event and its inlines are saved
            form = SimpleNamespace(changed_data=changed, instance=event, save_m2m=lambda: None)
            rows = SimpleNamespace(model=CompetitionScheduleItem, has_changed=lambda: rows_changed, save=lambda: None)
            admin_site._registry[Competition].save_related(request, form, [rows], change=True)

        saved(["title_ru"])
        self.assertEqual(self._days(), (self._at(2).date(), None))  # left to the catch-up
        saved(["location"])
        self.assertEqual(self._days(), (self._at(3).date(), None))
        # a row as its inline saves it
        CompetitionScheduleItem.objects.create(competition=event, day=2, time=datetime.time(9, 0))
        saved([], rows_changed=True)
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_the_api_takes_a_held_event_s_days_as_they_are_and_refuses_others(self):
        self._gather(self._at(3))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}"}
        same = self.client.patch(
            url, json.dumps({"date_start": self._at(3).date().isoformat()}), content_type="application/json", **headers
        )
        self.assertEqual(same.status_code, 200, same.content)
        other = self.client.patch(
            url, json.dumps({"date_start": "2030-01-01"}), content_type="application/json", **headers
        )
        self.assertEqual(other.status_code, 422)
        self.assertIn("date_start", other.json()["detail"])

    def test_the_form_opened_from_a_draft_shows_its_ride_s_start_and_its_day_fixed(self):
        ride = GroupRide.objects.create(
            route="granfondo", route_name="Granfondo", host=self.organizer, start_at=self._at(3)
        )
        session = self.client.session
        session[EVENT_DRAFT] = {
            "key": "k1",
            "title_ru": "Virtual race",
            "date_start": self._at(3).date().isoformat(),
            "location": self.venue.pk,
            "virtual_ride": ride.pk,
        }
        session.save()
        page = self.client.get(in_language(reverse("calendar_submit"), "en") + "?draft=1")
        self.assertContains(page, 'id="schedule-rides"')
        self.assertContains(page, "19:00")
        self.assertRegex(page.content.decode(), r'<input type="date" name="date_start"[^>]*disabled')

    def test_the_fixed_values_leave_what_the_form_was_filled_with_as_it_was(self):
        from calendar_app.forms import SubmitCompetitionForm

        draft = {"title_ru": "Virtual race", "date_start": "2026-12-13"}  # the session's own draft
        form = SubmitCompetitionForm(initial=draft, fixed={"date_start": datetime.date(2026, 12, 13), "date_end": None})
        self.assertEqual(form.initial["date_start"], datetime.date(2026, 12, 13))
        self.assertEqual(draft, {"title_ru": "Virtual race", "date_start": "2026-12-13"})

    def test_an_event_held_in_rides_keeps_its_own_rows_none_of_them_its_start(self):
        self._gather(self._at(3))
        own = CompetitionScheduleItem.objects.create(
            competition=self.event, time=datetime.time(18, 30), text_ru="Discord", is_start=True
        )
        self.assertEqual(Competition.objects.get(pk=self.event.pk).start_moment(), self._at(3))
        rows = Competition.objects.get(pk=self.event.pk).schedule_rows()
        self.assertEqual([(r.item, r.is_start) for r in rows], [(own, False), (None, True)])


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class VirtualEventWordsTests(VirtualEventTests):
    """The words bound to the start of an event held in virtual rides follow them (Story 8.2-8.4)."""

    def setUp(self):
        super().setUp()
        self.event.title_en = "Virtual race: Old centre"
        self.event.save(update_fields=["title_en"])

    def test_the_line_under_its_link_is_built_from_its_rides_start_when_shown(self):
        ride = self._gather(self._at(3))
        event = Competition.objects.get(pk=self.event.pk)
        day = self._at(3)
        self.assertEqual(event.link_line("en"), f"Virtual race: Old centre, {day.day} {day:%B}, 19:00 (UTC+5)")
        page = self.client.get(in_language(reverse("competition_detail", args=[event.pk]), "en"))
        self.assertContains(page, f"Virtual race: Old centre, {day.day} {day:%B}, 19:00 (UTC+5)")
        self._cancelled_before_716(ride)
        self.assertEqual(
            Competition.objects.get(pk=event.pk).link_line("en"), f"Virtual race: Old centre, {day.day} {day:%B}"
        )

    def test_a_long_title_is_cut_short_so_that_the_line_fits_and_the_form_and_the_api_take_it_back(self):
        self.event.title_en = "Virtual race: " + "very " * 45 + "long"
        self.event.save(update_fields=["title_en"])
        self._gather(self._at(3))
        line = Competition.objects.get(pk=self.event.pk).link_line("en")
        self.assertLessEqual(len(line), 200)
        self.assertTrue(line.endswith(", 19:00 (UTC+5)"), line)
        self.assertIn("\u2026", line)
        response = self.client.post(
            in_language(reverse("competition_edit", args=[self.event.pk]), "en"), {"title_ru": self.event.title_ru}
        )
        self.assertEqual(response.status_code, 302)
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}"}
        sent = self.client.get(url, **headers).json()["preview_text"]
        back = self.client.patch(url, json.dumps({"preview_text": sent}), content_type="application/json", **headers)
        self.assertEqual(back.status_code, 200, back.content)

    def test_an_event_on_the_road_keeps_its_own_line(self):
        self.event.preview_text_en = "Meet at 6:15 by the main entrance"
        self.event.save(update_fields=["preview_text_en"])
        self.assertEqual(Competition.objects.get(pk=self.event.pk).link_line("en"), "Meet at 6:15 by the main entrance")

    def test_the_api_gives_the_built_line_and_refuses_another(self):
        self._gather(self._at(3))
        url = f"/api/v1/competitions/{self.event.pk}"
        headers = {"HTTP_AUTHORIZATION": f"Bearer {self.organizer.api_token}"}
        line = self.client.get(url, **headers).json()["preview_text"]
        self.assertIn("19:00 (UTC+5)", line["en"])
        same = self.client.patch(url, json.dumps({"preview_text": line}), content_type="application/json", **headers)
        self.assertEqual(same.status_code, 200, same.content)
        # sent back as it was, the built line is not stored as the event's own
        self.assertFalse(Competition.objects.get(pk=self.event.pk).preview_text_en)
        other = {**line, "en": "Meet at 6:15"}
        refused = self.client.patch(
            url, json.dumps({"preview_text": other}), content_type="application/json", **headers
        )
        self.assertEqual(refused.status_code, 422)
        self.assertIn("preview_text", refused.json()["detail"])
        empty = self.client.patch(url, json.dumps({"preview_text": None}), content_type="application/json", **headers)
        self.assertEqual(empty.status_code, 422)

    def _drawn(self, name="ride-{pk}.jpg"):
        data = ride_picture.draw("oldtown", "when", "Virtual race: Old centre", "4.5 km")
        self.assertIsNotNone(data)
        self.event.preview_image.save(name.format(pk=self.event.pk), ContentFile(data), save=False)
        lines = {"route": "oldtown", "title": "Virtual race: Old centre", "facts": "4.5 km", "language": "en"}
        Competition.objects.filter(pk=self.event.pk).update(
            preview_image=self.event.preview_image.name, picture_lines={**lines, "when": "when"}
        )

    def test_a_picture_drawn_again_stays_on_the_disk_while_a_repeat_of_the_event_names_it(self):
        self._gather(self._at(3))
        self._drawn()
        old = Competition.objects.get(pk=self.event.pk).preview_image.name
        make_open_competition(submitted_by=self.organizer, location=self.venue, preview_image=old)  # a repeat keeps it
        with self.captureOnCommitCallbacks(execute=True):
            self.assertTrue(ride_picture.redraw(Competition.objects.get(pk=self.event.pk)))
        self.assertNotEqual(Competition.objects.get(pk=self.event.pk).preview_image.name, old)
        self.assertTrue(default_storage.exists(old))

    def test_the_edit_form_shows_the_line_and_the_picture_the_site_drew_fixed(self):
        self._gather(self._at(3))
        self._drawn()
        page = self.client.get(in_language(reverse("competition_edit", args=[self.event.pk]), "en"))
        html = page.content.decode()
        self.assertRegex(
            html, r'<input type="text" name="preview_text_en"[^>]*value="Virtual race: Old centre, [^"]*"[^>]*disabled'
        )
        self.assertRegex(html, r'<input type="file" name="preview_image"[^>]*disabled')
        self.assertContains(page, 'id="rides-words"')

    def test_the_picture_the_site_drew_is_drawn_again_when_the_start_moves_and_an_own_one_is_not(self):
        first = self._gather(self._at(3))
        self._drawn()
        self._cancelled_before_716(first)
        event = Competition.objects.get(pk=self.event.pk)
        self.assertTrue(event.picture_lines["when"].endswith("The ride is cancelled"))
        self._gather(self._at(10))
        event = Competition.objects.get(pk=self.event.pk)
        later = self._at(10)
        self.assertEqual(event.picture_lines["when"], f"{later.day} {later:%B}, 19:00 (UTC+5)")
        self.assertRegex(event.preview_image.name, rf"ride-{event.pk}[^/]*\.jpg$")
        # one its organizer put in its place stays as it is
        self._drawn(name="own-{pk}.jpg")
        own = Competition.objects.get(pk=self.event.pk).preview_image.name
        self._gather(self._at(12))
        self.assertEqual(Competition.objects.get(pk=self.event.pk).preview_image.name, own)

    def test_the_draft_s_picture_gives_its_ride_s_day_and_time_at_its_venue(self):
        ride = GroupRide.objects.create(route="oldtown", host=self.organizer, start_at=self._at(3, hour=1))
        draft = {"virtual_ride": ride.pk, "location": self.venue.pk, "picture": {"route": "oldtown", "language": "en"}}
        day = self._at(3, hour=1)
        self.assertEqual(_draft_lines(draft)["when"], f"{day.day} {day:%B}, 01:00 (UTC+5)")


# the description the virtual ride page wrote before the change (ev.rideText in text/*.js), cut short: before
# its "Start" item, the item as the page wrote it, and after it
OLD_WORDS = {
    "ru": (
        "<p>\u0421\u043e\u0432\u043c\u0435\u0441\u0442\u043d\u044b\u0439 \u0437\u0430\u0435\u0437\u0434.</p><ul>",
        "<li><strong>\u0421\u0442\u0430\u0440\u0442</strong>: \u0432 19:00 (UTC+5), "
        '<a href="https://universalbicycle.team/ru/virtual-ride/?group={ride}">'
        "\u043d\u0430 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0435 "
        "\u0432\u0438\u0440\u0442\u0443\u0430\u043b\u044c\u043d\u043e\u0433\u043e "
        "\u0437\u0430\u0435\u0437\u0434\u0430"
        "</a></li>",
        "<li><strong>\u041c\u0430\u0440\u0448\u0440\u0443\u0442</strong>: \u043a\u0440\u0443\u0433; "
        "4,5 \u043a\u043c, \u043d\u0430\u0431\u043e\u0440 "
        "\u0432\u044b\u0441\u043e\u0442\u044b 35 \u043c.</li></ul>",
    ),
    "kk": (
        "<p>\u0411\u0456\u0440\u0433\u0435 \u0437\u0430\u0435\u0437\u0434.</p><ul>",
        "<li><strong>\u0421\u0442\u0430\u0440\u0442</strong>: \u0441\u0430\u0493\u0430\u0442 19:00 (UTC+5), "
        '<a href="https://universalbicycle.team/kk/virtual-ride/?group={ride}">'
        "\u0432\u0438\u0440\u0442\u0443\u0430\u043b\u0434\u044b \u0437\u0430\u0435\u0437\u0434 "
        "\u0431\u0435\u0442\u0456\u043d\u0434\u0435</a></li>",
        "<li><strong>\u041c\u04d9\u0440\u0435</strong>: "
        "\u0435\u043a\u0456 \u0430\u0439\u043d\u0430\u043b\u044b\u043c</li></ul>",
    ),
    "en": (
        "<p>A ride together.</p><ul>",
        "<li><strong>Start</strong>: at 19:00 (UTC+5), "
        '<a href="https://universalbicycle.team/en/virtual-ride/?group={ride}">on the virtual ride page</a></li>',
        "<li><strong>Finish</strong>: after two laps</li></ul>",
    ),
}


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class CatchUpTests(VirtualEventTests):
    """The helpers of the one-off catch-up of the events held in virtual rides made before the change (FR-014): each
    listed first with nothing written and kept for rollback, then moved to its rides' days, the "Start" item out of its
    description and the picture the site drew drawn again; one its organizer put in its place left."""

    FACTS = "4,5 \u043a\u043c, \u043d\u0430\u0431\u043e\u0440 35 \u043c"

    def _old(self, language, ride, item=True):
        before, start, after = OLD_WORDS[language]
        return sanitize_rich_html(before + (start.format(ride=ride) if item else "") + after, allow_img=True)

    def _made_before(self, ride, picture_name="ride-{pk}.jpg"):
        """The event as the page left it before the change: the member's day, the start in its description, its
        picture drawn with no lines kept."""
        data = ride_picture.draw("oldtown", "Fri, 12 December, 19:00 (UTC+5)", "Virtual ride: Old centre", "")
        self.assertIsNotNone(data)
        self.event.preview_image.save(picture_name.format(pk=self.event.pk), ContentFile(data), save=False)
        Competition.objects.filter(pk=self.event.pk).update(
            date_start=self._at(2).date(),
            date_end=None,
            preview_image=self.event.preview_image.name,
            picture_lines={},
            **{f"description_{lang}": self._old(lang, ride) for lang in ("ru", "kk", "en")},
        )
        return data

    def test_the_start_item_the_page_wrote_comes_out_in_each_language_and_an_organizer_s_own_stays(self):
        for language in ("ru", "kk", "en"):
            with self.subTest(language=language):
                old = self._old(language, ride=7)
                self.assertIn('?group=7" rel="noopener" target="_blank">', old)  # as the event's save keeps it
                self.assertEqual(catch_up.without_start(old, language), self._old(language, ride=7, item=False))
        # its earlier wordings: the link named after the race's or ride's page, earliest those words before its address
        link = "https://universalbicycle.team/en/virtual-ride/?group=7"
        finish = "<li><strong>Finish</strong>: after two laps</li>"
        for item in (
            f"<li><strong>Start</strong>: at 19:00 (UTC+5), <a href='{link}'>on the race's page</a></li>",
            f"<li><strong>Start</strong>: at 19:00 (UTC+5), on the ride's page: <a href='{link}'>{link}</a></li>",
        ):
            with self.subTest(item=item):
                old = sanitize_rich_html(f"<ul>{item}{finish}</ul>")
                self.assertEqual(catch_up.without_start(old, "en"), sanitize_rich_html(f"<ul>{finish}</ul>"))
        ru_link = "https://universalbicycle.team/ru/virtual-ride/?group=7"
        earliest = (
            "<ul><li><strong>\u0421\u0442\u0430\u0440\u0442</strong>: \u0432 19:00 (UTC+5), "
            "\u043d\u0430 \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0435 \u0433\u043e\u043d\u043a\u0438: "
            f"<a href='{ru_link}'>{ru_link}</a></li></ul>"
        )
        self.assertEqual(catch_up.without_start(sanitize_rich_html(earliest), "ru"), "<ul></ul>")
        own = sanitize_rich_html(
            "<ul><li><strong>Start</strong>: 06:15 by the main gate</li></ul>"
            '<p><a href="https://universalbicycle.team/en/virtual-ride/?group=7">Open the ride</a></p>'
        )
        self.assertEqual(catch_up.without_start(own, "en"), own)

    def test_an_old_event_is_listed_with_nothing_written_then_brought_into_step_and_can_be_put_back(self):
        ride = self._gather(self._at(3), route="oldtown")
        drawn = self._made_before(ride)
        title = Competition.objects.get(pk=self.event.pk).title_ru
        [event] = catch_up.events()
        found = catch_up.changes(event)
        lines = {"route": "oldtown", "title": title, "facts": self.FACTS, "language": "ru"}
        self.assertEqual(
            found,
            {
                "id": self.event.pk,
                "title": title,
                "days": {"from": [str(self._at(2).date()), None], "to": [str(self._at(3).date()), None]},
                "start_item": ["ru", "kk", "en"],
                "picture": {"drawn again": lines},
            },
        )
        event = Competition.objects.get(pk=self.event.pk)
        self.assertEqual((event.date_start, event.description_en), (self._at(2).date(), self._old("en", ride)))
        self.assertEqual(event.picture_lines, {})
        path = catch_up.keep([event], folder=tempfile.mkdtemp())  # a file outside the repository, before any write
        [old] = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(old, catch_up.kept(event))
        self.assertEqual(base64.b64decode(old["picture"]["data"]), drawn)

        with self.captureOnCommitCallbacks(execute=True):
            catch_up.catch_up(event)
        event = Competition.objects.get(pk=self.event.pk)
        self.assertEqual((event.date_start, event.date_end), (self._at(3).date(), None))
        for language in ("ru", "kk", "en"):
            self.assertEqual(getattr(event, f"description_{language}"), self._old(language, ride, item=False))
        self.assertEqual({k: v for k, v in event.picture_lines.items() if k != "when"}, lines)
        self.assertTrue(event.picture_lines["when"].endswith(", 19:00 (UTC+5)"), event.picture_lines["when"])
        self.assertNotEqual(event.preview_image.read(), drawn)
        self.assertEqual((catch_up.changes(event)["days"], catch_up.changes(event)["start_item"]), (None, []))

        with mock.patch.object(Competition, "save", side_effect=RuntimeError("the write fails")):
            with self.assertRaises(RuntimeError), self.captureOnCommitCallbacks(execute=True) as deleted:
                catch_up.put_back_from(path)
        self.assertEqual(deleted, [])  # the picture drawn since stays while the event still names it
        self.assertEqual(catch_up.put_back_from(path), 1)
        event = Competition.objects.get(pk=self.event.pk)
        self.assertEqual((event.date_start, event.date_end), (self._at(2).date(), None))
        self.assertEqual(event.description_ru, self._old("ru", ride))
        self.assertEqual(event.picture_lines, {})
        self.assertEqual(event.preview_image.read(), drawn)

    def test_putting_an_event_back_keeps_its_own_rows_on_their_dates(self):
        self._gather(self._at(3))
        old_day = self._at(4).date()
        Competition.objects.filter(pk=self.event.pk).update(date_start=old_day, date_end=None)  # made before the change
        CompetitionScheduleItem.objects.create(competition=self.event, day=1, time=datetime.time(9, 0), text_en="Desk")
        old = catch_up.kept(Competition.objects.get(pk=self.event.pk))

        def dates():
            event = Competition.objects.get(pk=self.event.pk)
            rows = [event.date_start + datetime.timedelta(days=row.day - 1) for row in event.schedule.order_by("pk")]
            return (event.date_start, event.date_end), rows

        catch_up.catch_up(Competition.objects.get(pk=self.event.pk))
        self.assertEqual(dates(), ((self._at(3).date(), old_day), [old_day]))
        catch_up.put_back(old)
        self.assertEqual(dates(), ((old_day, None), [old_day]))  # its days as they were, its row where it was

        catch_up.catch_up(Competition.objects.get(pk=self.event.pk))
        CompetitionScheduleItem.objects.create(competition=self.event, day=1, time=datetime.time(18, 0), text_en="Talk")
        catch_up.put_back(old)
        # a row put since on a day before its old first: its days reach it rather than leave it on none of them
        self.assertEqual(dates(), ((self._at(3).date(), old_day), [old_day, self._at(3).date()]))

    def test_a_picture_its_organizer_put_in_place_of_the_site_s_is_left(self):
        ride = self._gather(self._at(3), route="oldtown")
        self._made_before(ride, picture_name="own-{pk}.jpg")
        event = Competition.objects.get(pk=self.event.pk)
        own = event.preview_image.name
        self.assertEqual(catch_up.changes(event)["picture"], {"left": "its organizer's own"})
        catch_up.catch_up(event)
        event = Competition.objects.get(pk=self.event.pk)
        self.assertEqual((event.preview_image.name, event.picture_lines), (own, {}))
        self.assertEqual(event.date_start, self._at(3).date())
