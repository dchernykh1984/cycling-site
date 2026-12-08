"""An event held in virtual rides (issue #614, Stories 7 and 8): its days follow its rides, written by one function,
and its forms and the API show them fixed."""

import datetime
import json
import tempfile
import uuid
from decimal import Decimal

from django.contrib.admin.sites import site as admin_site
from django.core.files.base import ContentFile
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app import ride_picture
from calendar_app.models import Competition, CompetitionScheduleItem
from calendar_app.views import EVENT_DRAFT, _draft_lines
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

    def test_a_race_gathered_for_an_event_gives_it_its_day_at_the_event_s_place(self):
        start = self._at(3, hour=1)  # 01:00 at the place, the evening before in UTC
        self._gather(start)
        self.assertEqual(self._days(), (start.date(), None))

    def test_a_race_cancelled_and_another_gathered_for_another_day_moves_the_event_there(self):
        first = self._gather(self._at(3))
        self.client.post(f"{API}/groups/{first}/cancel")
        self.assertEqual(self._days(), (self._at(3).date(), None))  # every ride cancelled: the days stay
        self._gather(self._at(10))
        self.assertEqual(self._days(), (self._at(10).date(), None))

    def test_rides_on_two_days_give_the_event_both(self):
        self._gather(self._at(3))
        self._gather(self._at(4))
        self.assertEqual(self._days(), (self._at(3).date(), self._at(4).date()))

    def test_an_own_row_past_the_rides_days_keeps_them_long_enough_for_it(self):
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
            {"title_ru": self.event.title_ru, "date_start": "2030-01-01", "date_end": "2030-01-02"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._days(), (self._at(3).date(), None))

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
        self.client.post(f"{API}/groups/{ride}/cancel")
        self.assertEqual(
            Competition.objects.get(pk=event.pk).link_line("en"), f"Virtual race: Old centre, {day.day} {day:%B}"
        )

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
        other = {**line, "en": "Meet at 6:15"}
        refused = self.client.patch(
            url, json.dumps({"preview_text": other}), content_type="application/json", **headers
        )
        self.assertEqual(refused.status_code, 422)
        self.assertIn("preview_text", refused.json()["detail"])

    def _drawn(self, name="ride-{pk}.jpg"):
        data = ride_picture.draw("oldtown", "when", "Virtual race: Old centre", "4.5 km")
        self.assertIsNotNone(data)
        self.event.preview_image.save(name.format(pk=self.event.pk), ContentFile(data), save=False)
        lines = {"route": "oldtown", "title": "Virtual race: Old centre", "facts": "4.5 km", "language": "en"}
        Competition.objects.filter(pk=self.event.pk).update(
            preview_image=self.event.preview_image.name, picture_lines={**lines, "when": "when"}
        )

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
        self.client.post(f"{API}/groups/{first}/cancel")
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
