import datetime
import json
import re

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import (
    Competition,
    CompetitionComment,
    CompetitionFavorite,
    CompetitionMaterial,
    CompetitionReport,
    Discipline,
    DisciplineCategory,
    EventType,
)
from locations.models import Location, LocationProposal
from tests.language_urls import in_language


def _event_today():
    """Today where an event without a place is: UTC (issue #344). The machine's own date is not it --
    between midnight and five in Almaty the two are different days, and a test asking about
    "yesterday's race" would ask about the wrong one."""
    return timezone.localdate(timezone=datetime.UTC)


def _make_user(email, role, is_staff=False):
    return User.objects.create_user(
        username=email,
        email=email,
        password="password123",
        role=role,
        is_staff=is_staff,
    )


def _make_competition(title="Test Race", status=Competition.Status.APPROVED, **kwargs):
    defaults = {
        "title_ru": title,
        "date_start": datetime.date(2026, 7, 1),
        "status": status,
    }
    defaults.update(kwargs)
    # disciplines and event_types are many-to-many - set them after the row exists.
    disciplines = defaults.pop("disciplines", None)
    event_types = defaults.pop("event_types", None)
    comp = Competition.objects.create(**defaults)
    if disciplines:
        comp.disciplines.set(disciplines)
    if event_types:
        comp.event_types.set(event_types)
    return comp


class CompetitionModelTests(TestCase):
    def setUp(self):
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.comp = _make_competition(status=Competition.Status.PENDING_APPROVAL)

    def test_approve_sets_status(self):
        self.comp.approve(reviewer=self.organizer)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.APPROVED)
        self.assertEqual(self.comp.approved_by, self.organizer)
        self.assertIsNotNone(self.comp.approved_at)

    def test_reject_sets_status_and_reason(self):
        self.comp.reject(reviewer=self.organizer, reason="Not relevant")
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.REJECTED)
        self.assertEqual(self.comp.rejection_reason, "Not relevant")

    def test_double_approve_raises_error(self):
        self.comp.approve(reviewer=self.organizer)
        with self.assertRaises(ValueError):
            self.comp.approve(reviewer=self.organizer)

    def test_approve_rejected_raises_error(self):
        self.comp.reject(reviewer=self.organizer)
        with self.assertRaises(ValueError):
            self.comp.approve(reviewer=self.organizer)

    def test_approve_refuses_an_event_whose_location_was_cleared_meanwhile(self):
        # Rejecting a proposed place clears its events' location; an event approved as loaded before
        # that was published with none (the concurrent rejection test on main, 2026-12-08).
        venue = Location.add_root(name_ru="Venue", name_en="Venue")
        self.comp.location = venue
        self.comp.save(update_fields=["location"])
        Competition.objects.filter(pk=self.comp.pk).update(location=None)  # the rejection, meanwhile
        with self.assertRaises(ValueError):
            self.comp.approve(reviewer=self.organizer)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)
        self.assertIsNone(self.comp.location_id)

    def test_reject_records_history(self):
        self.comp.reject(reviewer=self.organizer, reason="Fix the date")
        rejection = self.comp.rejections.get()
        self.assertEqual(rejection.reason, "Fix the date")
        self.assertEqual(rejection.rejected_by, self.organizer)
        self.assertIn(str(self.comp.pk), str(rejection))

    def test_resubmit_returns_to_pending_and_keeps_history(self):
        self.comp.reject(reviewer=self.organizer, reason="Fix the date")
        self.comp.resubmit()
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self.comp.rejection_reason, "")  # latest cleared...
        self.assertIsNone(self.comp.approved_by)
        self.assertEqual(self.comp.rejections.count(), 1)  # ...but the history survives

    def test_repeated_reject_resubmit_accumulates_history(self):
        for reason in ("first", "second"):
            self.comp.reject(reviewer=self.organizer, reason=reason)
            self.comp.resubmit()
        self.assertEqual(list(self.comp.rejections.values_list("reason", flat=True)), ["second", "first"])

    def test_resubmit_non_rejected_raises(self):
        with self.assertRaises(ValueError):  # comp is pending, not rejected
            self.comp.resubmit()

    def test_get_calendar_end_with_date_end(self):
        self.comp.date_end = datetime.date(2026, 7, 3)
        self.comp.save()
        self.assertEqual(self.comp.get_calendar_end(), "2026-07-04")

    def test_get_calendar_end_without_date_end(self):
        self.assertIsNone(self.comp.get_calendar_end())

    def test_str(self):
        self.assertEqual(str(self.comp), "Test Race")


class CompetitionAdditionalInfoModeTests(TestCase):
    def test_default_mode_is_free_and_shows_field(self):
        comp = _make_competition("AddInfoDefault")
        self.assertEqual(comp.additional_info_mode, Competition.AdditionalInfoMode.FREE)
        self.assertTrue(comp.show_additional_info_field)
        self.assertFalse(comp.additional_info_is_strava)

    def test_none_mode_hides_field(self):
        comp = _make_competition("AddInfoNone", additional_info_mode=Competition.AdditionalInfoMode.NONE)
        self.assertFalse(comp.show_additional_info_field)
        self.assertFalse(comp.additional_info_is_strava)

    def test_strava_mode_shows_field_and_is_strava(self):
        comp = _make_competition("AddInfoStrava", additional_info_mode=Competition.AdditionalInfoMode.STRAVA)
        self.assertTrue(comp.show_additional_info_field)
        self.assertTrue(comp.additional_info_is_strava)

    def test_show_additional_info_in_list_defaults_true(self):
        comp = _make_competition("AddInfoList")
        self.assertTrue(comp.show_additional_info_in_list)

    def test_additional_info_visible_publicly(self):
        shown = _make_competition("Vis1", additional_info_mode="strava", show_additional_info_in_list=True)
        hidden = _make_competition("Vis2", additional_info_mode="strava", show_additional_info_in_list=False)
        none_mode = _make_competition("Vis3", additional_info_mode="none", show_additional_info_in_list=True)
        self.assertTrue(shown.additional_info_visible_publicly)
        self.assertFalse(hidden.additional_info_visible_publicly)  # collected but hidden from public
        self.assertFalse(none_mode.additional_info_visible_publicly)  # nothing to show


class CalendarViewTests(TestCase):
    def test_calendar_returns_200(self):
        response = self.client.get(reverse("calendar"))
        self.assertEqual(response.status_code, 200)

    def test_calendar_has_context(self):
        response = self.client.get(reverse("calendar"))
        self.assertIn("event_types_json", response.context)
        self.assertIn("categories_json", response.context)
        self.assertIn("disciplines_json", response.context)
        # The location tree is no longer part of the page -- the cascade fetches it (see
        # tests/test_locations_payload.py).
        self.assertNotIn('id="locations-data"', response.content.decode())


class CalendarEventsAPIViewTests(TestCase):
    def setUp(self):
        self.event_type = EventType.objects.create(name_ru="Race")
        self.category = DisciplineCategory.objects.create(name_ru="Road Cycling")
        self.discipline = Discipline.objects.create(name_ru="Road", category=self.category)
        self.comp1 = _make_competition(
            "Race A",
            status=Competition.Status.APPROVED,
            date_start=datetime.date(2026, 7, 10),
            event_types=[self.event_type],
            disciplines=[self.discipline],
        )
        self.comp2 = _make_competition(
            "Race B",
            status=Competition.Status.APPROVED,
            date_start=datetime.date(2026, 8, 5),
        )
        self.pending = _make_competition(
            "Pending Race",
            status=Competition.Status.PENDING_APPROVAL,
            date_start=datetime.date(2026, 7, 15),
        )

    def test_a_location_that_is_no_id_filters_nothing_as_on_the_list(self):
        url = reverse("calendar_events_api")
        params = {"start": "2026-07-01", "end": "2026-09-01"}
        everything = sorted(e["title"] for e in json.loads(self.client.get(url, params).content))
        junk = sorted(e["title"] for e in json.loads(self.client.get(url, {**params, "location": "abc"}).content))
        self.assertEqual(junk, everything)
        self.assertIn("Race A", junk)

    def test_returns_only_approved(self):
        response = self.client.get(reverse("calendar_events_api"))
        data = json.loads(response.content)
        titles = [e["title"] for e in data]
        self.assertIn("Race A", titles)
        self.assertIn("Race B", titles)
        self.assertNotIn("Pending Race", titles)

    def test_date_range_filter(self):
        response = self.client.get(
            reverse("calendar_events_api"),
            {"start": "2026-07-01", "end": "2026-08-01"},
        )
        data = json.loads(response.content)
        titles = [e["title"] for e in data]
        self.assertIn("Race A", titles)
        self.assertNotIn("Race B", titles)

    def test_a_range_end_that_is_not_a_date_is_dropped_rather_than_failing(self):
        for bad in ("abc", "2026-13-45", "0", "null"):
            with self.subTest(bad=bad):
                response = self.client.get(reverse("calendar_events_api"), {"start": "2026-07-01", "end": bad})
                self.assertEqual(response.status_code, 200)
                titles = [e["title"] for e in json.loads(response.content)]
                self.assertEqual(sorted(titles), ["Race A", "Race B"])
                response = self.client.get(reverse("calendar_events_api"), {"start": bad})
                self.assertEqual(response.status_code, 200)

    def test_event_type_filter(self):
        response = self.client.get(
            reverse("calendar_events_api"),
            {"event_type": self.event_type.pk},
        )
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["title"], "Race A")

    def test_discipline_filter(self):
        response = self.client.get(
            reverse("calendar_events_api"),
            {"discipline": self.discipline.pk},
        )
        data = json.loads(response.content)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["title"], "Race A")

    def test_event_has_url(self):
        response = self.client.get(reverse("calendar_events_api"))
        data = json.loads(response.content)
        self.assertTrue(all("url" in e for e in data))

    def test_multiday_event_starting_before_range_is_included(self):
        _make_competition(
            "Multi-day",
            status=Competition.Status.APPROVED,
            date_start=datetime.date(2026, 6, 30),
            date_end=datetime.date(2026, 7, 2),
        )
        response = self.client.get(
            reverse("calendar_events_api"),
            {"start": "2026-07-01", "end": "2026-08-01"},
        )
        data = json.loads(response.content)
        titles = [e["title"] for e in data]
        self.assertIn("Multi-day", titles)


class CompetitionListViewTests(TestCase):
    def setUp(self):
        today = timezone.localdate()
        self.comp = _make_competition(
            "Upcoming Race",
            status=Competition.Status.APPROVED,
            # The default list ends this month; +5 days crosses it every month-end.
            date_start=today,
        )
        self.old = _make_competition(
            "Past Race",
            status=Competition.Status.APPROVED,
            date_start=today - datetime.timedelta(days=60),
        )

    def test_list_returns_200(self):
        response = self.client.get(reverse("calendar_list"))
        self.assertEqual(response.status_code, 200)

    def test_shows_upcoming_by_default(self):
        response = self.client.get(reverse("calendar_list"))
        titles = [c.title for c in response.context["competitions"]]
        self.assertIn("Upcoming Race", titles)

    def test_past_not_shown_by_default(self):
        response = self.client.get(reverse("calendar_list"))
        titles = [c.title for c in response.context["competitions"]]
        self.assertNotIn("Past Race", titles)

    def test_pagination_renders_editable_page_input(self):
        today = timezone.localdate()
        for i in range(25):
            _make_competition(f"Race {i:02d}", date_start=today + datetime.timedelta(days=i + 1))
        # Twenty-five days need not fit in what is left of this month, the list's default.
        span = {"date_to": (today + datetime.timedelta(days=30)).isoformat()}
        html = self.client.get(reverse("calendar_list"), span).content.decode()
        self.assertIn('name="page"', html)
        self.assertIn('type="number"', html)
        self.assertIn("page-jump", html)  # CSS hook that hides the spinner arrows

    def test_can_jump_to_arbitrary_page(self):
        today = timezone.localdate()
        for i in range(25):
            _make_competition(f"Race {i:02d}", date_start=today + datetime.timedelta(days=i + 1))
        response = self.client.get(
            reverse("calendar_list"), {"page": 2, "date_to": (today + datetime.timedelta(days=30)).isoformat()}
        )
        self.assertEqual(response.context["competitions"].number, 2)

    def test_date_range_filter(self):
        past_date = (timezone.localdate() - datetime.timedelta(days=60)).isoformat()
        response = self.client.get(
            reverse("calendar_list"),
            {"date_from": past_date, "date_to": past_date},
        )
        titles = [c.title for c in response.context["competitions"]]
        self.assertIn("Past Race", titles)
        self.assertNotIn("Upcoming Race", titles)


class CompetitionDetailViewTests(TestCase):
    def setUp(self):
        self.owner = _make_user("owner@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition(status=Competition.Status.APPROVED, submitted_by=self.owner)
        self.pending = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)
        self.url = reverse("competition_detail", args=[self.comp.pk])

    def _token(self):
        return str(self.comp.upload_token)

    def test_detail_returns_200_for_approved(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_detail_prefetches_disciplines(self):
        # direction_label + disciplines_label both walk disciplines (and their categories); the
        # view must prefetch them so the query count does not grow with the number of disciplines.
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        cats = [DisciplineCategory.objects.create(name_ru=f"C{i}", order=i) for i in range(3)]
        discs = [Discipline.objects.create(name_ru=f"D{i}", category=cats[i], order=i) for i in range(3)]
        one = _make_competition("One disc", disciplines=[discs[0]])
        many = _make_competition("Many disc", disciplines=discs)
        self.client.get(reverse("competition_detail", args=[one.pk]))  # warm process-level caches
        with CaptureQueriesContext(connection) as q_one:
            self.client.get(reverse("competition_detail", args=[one.pk]))
        with CaptureQueriesContext(connection) as q_many:
            self.client.get(reverse("competition_detail", args=[many.pk]))
        self.assertEqual(len(q_many.captured_queries), len(q_one.captured_queries))

    def test_detail_returns_404_for_pending(self):
        response = self.client.get(reverse("competition_detail", args=[self.pending.pk]))
        self.assertEqual(response.status_code, 404)

    def test_the_edit_button_is_translated_in_every_locale(self):
        """The button under the title says "Edit" in the page's language: short enough to share a phone's
        row with "Clone" in every language (issue #611), and never "competition" -- the calendar carries
        hikes and rides, not only races.

        Miss the catalogue and the Russian page quietly serves the English source instead.
        """
        self.client.force_login(self.owner)
        for lang in ("ru", "kk"):
            with self.subTest(lang=lang), translation_override(lang):
                label = gettext("Edit")
                self.assertNotEqual(label, "Edit", "no translation in the catalogue")
                response = self.client.get(in_language(self.url, lang))
                self.assertContains(response, f">{label}</a>")

    def test_token_hidden_from_anonymous(self):
        response = self.client.get(self.url)
        self.assertNotIn(self._token(), response.content.decode())

    def test_token_hidden_from_participant_non_owner(self):
        other = _make_user("other@example.com", User.Role.PARTICIPANT)
        self.client.force_login(other)
        response = self.client.get(self.url)
        self.assertNotIn(self._token(), response.content.decode())

    def test_token_visible_to_submitted_by(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertIn(self._token(), response.content.decode())

    def test_the_token_block_lists_every_timing_client(self):
        """A referee who only has a phone has to find the Android one from here too."""
        self.client.force_login(self.owner)
        page = self.client.get(self.url).content.decode()
        for repo in (
            "StartProtocolMakerPython",
            "FinishProtocolGeneratorPython",
            "ChronometerPython",
            "ChronometerAndroid",
        ):
            with self.subTest(repo=repo):
                self.assertIn(f"https://github.com/dchernykh1984/{repo}", page)

    def test_token_hidden_from_unrelated_organizer(self):
        # An organizer who did NOT submit this competition must not see its upload token.
        organizer = _make_user("org@example.com", User.Role.ORGANIZER)
        self.client.force_login(organizer)
        response = self.client.get(self.url)
        self.assertNotIn(self._token(), response.content.decode())

    def test_registration_section_precedes_description_and_comments(self):
        # Built-in registration comes before the announcement even without external links,
        # documents, protocols or materials on the event.
        comp = _make_competition(
            "RegOrder",
            date_start=timezone.localdate() + datetime.timedelta(days=10),
            description_ru="<p>Race announcement</p>",
            registration_enabled=True,
        )
        comp.registration_categories.create(name="All")
        content = self.client.get(reverse("competition_detail", args=[comp.pk])).content.decode()
        signup_pos = content.index(reverse("registrations:register", args=[comp.pk]))
        reg_pos = content.index(reverse("registrations:participant_list", args=[comp.pk]))
        description_pos = content.index("<p>Race announcement</p>")
        comments_pos = content.index('id="comments"')
        self.assertLess(signup_pos, reg_pos)
        self.assertLess(reg_pos, description_pos)
        self.assertLess(description_pos, comments_pos)

    def test_token_visible_to_organizer_who_submitted(self):
        # An organizer who submitted the competition sees its upload token.
        submitter = _make_user("submitter_org@example.com", User.Role.ORGANIZER)
        comp = _make_competition("Org Submitted", status=Competition.Status.APPROVED, submitted_by=submitter)
        self.client.force_login(submitter)
        response = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertIn(str(comp.upload_token), response.content.decode())

    def test_token_visible_to_admin_who_did_not_submit(self):
        admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.client.force_login(admin)
        response = self.client.get(self.url)
        self.assertIn(self._token(), response.content.decode())

    def test_token_visible_to_superuser(self):
        superuser = User.objects.create_superuser(
            username="super@example.com", email="super@example.com", password="pw"
        )
        self.client.force_login(superuser)
        response = self.client.get(self.url)
        self.assertIn(self._token(), response.content.decode())

    def test_location_with_coords_adds_context_variables(self):
        from locations.models import Location

        loc = Location.add_root(name_ru="Velodrome", name_en="Velodrome", lat="43.238949", lng="76.889709")
        comp = _make_competition("Mapped Race", location=loc)
        response = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertIn("location_lat", response.context)
        self.assertIn("location_lng", response.context)
        self.assertIn("location_lat_display", response.context)
        self.assertIn("location_lng_display", response.context)
        self.assertContains(response, "competition-map")
        self.assertContains(response, "43.238949")

    def test_location_without_coords_omits_map(self):
        from locations.models import Location

        loc = Location.add_root(name_ru="Country", name_en="Country")
        comp = _make_competition("No Coords Race", location=loc)
        response = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertNotIn("location_lat", response.context)
        self.assertNotContains(response, "competition-map")

    def test_coordless_venue_falls_back_to_ancestor_coords(self):
        # A venue may be the hidden "other location" placeholder with no coordinates of its own;
        # the map/lat-lng must fall back to the nearest ancestor (here the city) so it still renders.
        from locations.models import Location

        country = Location.add_root(name_ru="China", name_en="China", lat="34.541225", lng="108.923707")
        region = country.add_child(name_ru="Inner Mongolia", name_en="Inner Mongolia")
        city = region.add_child(name_ru="West Ujimqin", name_en="West Ujimqin", lat="44.580860", lng="117.610187")
        other = city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        self.assertIsNone(other.lat)
        comp = _make_competition("Steppe Race", location=other)
        response = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertContains(response, "competition-map")
        # falls back to the city pin, not the region/country
        self.assertEqual(response.context["location_lat"], "44.580860")
        self.assertEqual(response.context["location_lng"], "117.610187")

    def test_no_location_omits_map(self):
        response = self.client.get(self.url)
        self.assertNotIn("location_lat", response.context)
        self.assertNotContains(response, "competition-map")

    def test_positive_coords_show_abs_value_without_sign(self):
        from locations.models import Location

        loc = Location.add_root(name_ru="NE", name_en="NE", lat="43.238949", lng="76.889709")
        comp = _make_competition("NE Race", location=loc)
        response = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertIn("43.238949\u00b0", response.context["location_lat_display"])
        self.assertIn("76.889709\u00b0", response.context["location_lng_display"])
        self.assertNotIn("-", response.context["location_lat_display"])
        self.assertNotIn("-", response.context["location_lng_display"])

    def test_negative_coords_show_abs_value_and_different_direction_from_positive(self):
        from locations.models import Location

        south = Location.add_root(name_ru="SW", name_en="SW", lat="-33.868820", lng="-70.676150")
        north = Location.add_root(name_ru="NE", name_en="NE", lat="33.868820", lng="70.676150")
        comp_s = _make_competition("SW Race", location=south)
        comp_n = _make_competition("NE Race", location=north)
        resp_s = self.client.get(reverse("competition_detail", args=[comp_s.pk]))
        resp_n = self.client.get(reverse("competition_detail", args=[comp_n.pk]))
        # absolute value shown, no minus sign
        self.assertIn("33.868820\u00b0", resp_s.context["location_lat_display"])
        self.assertNotIn("-", resp_s.context["location_lat_display"])
        self.assertIn("70.676150\u00b0", resp_s.context["location_lng_display"])
        self.assertNotIn("-", resp_s.context["location_lng_display"])
        # direction label differs between south and north, west and east
        self.assertNotEqual(resp_s.context["location_lat_display"], resp_n.context["location_lat_display"])
        self.assertNotEqual(resp_s.context["location_lng_display"], resp_n.context["location_lng_display"])


class SubmitCompetitionViewTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.guest = _make_user("guest@example.com", User.Role.GUEST)

    def _submit_url(self):
        return reverse("calendar_submit")

    def _payload(self, **kwargs):
        data = {
            "title_ru": "My Race",
            "date_start": "2026-09-01",
        }
        data.update(kwargs)
        return data

    def test_a_clone_number_in_other_digits_opens_an_empty_form(self):
        # "\u00b2" (superscript two) passes str.isdigit() but not int(): it was a 500.
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.get(self._submit_url() + "?clone=%C2%B2")
        self.assertEqual(response.status_code, 200)

    def test_participant_submit_creates_pending(self):
        self.client.login(username="participant@example.com", password="password123")
        self.client.post(self._submit_url(), self._payload())
        comp = Competition.objects.get(title_ru="My Race")
        self.assertEqual(comp.status, Competition.Status.PENDING_APPROVAL)
        self.assertEqual(comp.submitted_by, self.participant)

    def test_organizer_submit_creates_approved(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(self._submit_url(), self._payload(title_ru="Organizer Race"))
        comp = Competition.objects.get(title_ru="Organizer Race")
        self.assertEqual(comp.status, Competition.Status.APPROVED)
        self.assertEqual(comp.approved_by, self.organizer)

    def test_anonymous_redirected_to_login(self):
        response = self.client.post(self._submit_url(), self._payload())
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response["Location"])

    def test_guest_redirected_to_profile(self):
        self.client.login(username="guest@example.com", password="password123")
        response = self.client.post(self._submit_url(), self._payload())
        self.assertRedirects(response, reverse("account_profile"))

    def test_invalid_date_range_shows_error(self):
        self.client.login(username="participant@example.com", password="password123")
        response = self.client.post(
            in_language(self._submit_url(), "en"),
            self._payload(date_start="2026-09-05", date_end="2026-09-01"),
            HTTP_ACCEPT_LANGUAGE="en",
        )
        self.assertEqual(response.status_code, 200)
        self.assertFormError(response.context["form"], None, "End date cannot be before start date.")

    def test_date_range_error_translated_to_ru(self):
        self.client.login(username="participant@example.com", password="password123")
        response = self.client.post(
            in_language(self._submit_url(), "ru"),
            self._payload(date_start="2026-09-05", date_end="2026-09-01"),
            HTTP_ACCEPT_LANGUAGE="ru",
        )
        self.assertEqual(response.status_code, 200)
        with translation_override("ru"):
            expected = gettext("End date cannot be before start date.")
        self.assertFormError(response.context["form"], None, expected)

    def test_get_shows_form(self):
        self.client.login(username="participant@example.com", password="password123")
        response = self.client.get(self._submit_url())
        self.assertEqual(response.status_code, 200)

    def test_organizer_form_shows_additional_info_mode_dropdown(self):
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.get(self._submit_url())
        self.assertContains(response, 'name="additional_info_mode"')

    def test_submit_form_defaults_additional_info_mode_to_free(self):
        # Regression: the create page must default to "free" (the old checkbox-on default),
        # so a new competition still shows the additional-info field.
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.get(self._submit_url())
        self.assertContains(response, '<option value="free" selected>')

    def test_organizer_sets_additional_info_mode_strava(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(
            self._submit_url(),
            self._payload(
                title_ru="StravaModeRace",
                registration_enabled="on",
                additional_info_mode="strava",
            ),
        )
        comp = Competition.objects.get(title_ru="StravaModeRace")
        self.assertTrue(comp.additional_info_is_strava)

    def test_organizer_sets_additional_info_mode_none(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(
            self._submit_url(),
            self._payload(
                title_ru="NoInfoRace",
                registration_enabled="on",
                additional_info_mode="none",
            ),
        )
        comp = Competition.objects.get(title_ru="NoInfoRace")
        self.assertFalse(comp.show_additional_info_field)

    def test_organizer_can_hide_additional_info_from_public_list(self):
        self.client.login(username="organizer@example.com", password="password123")
        # The checkbox is omitted -> unchecked -> hidden from the public list.
        self.client.post(
            self._submit_url(),
            self._payload(
                title_ru="HideInfoRace",
                registration_enabled="on",
                additional_info_mode="strava",
            ),
        )
        comp = Competition.objects.get(title_ru="HideInfoRace")
        self.assertFalse(comp.show_additional_info_in_list)
        self.assertFalse(comp.additional_info_visible_publicly)

    def test_organizer_shows_additional_info_in_list_when_checked(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(
            self._submit_url(),
            self._payload(
                title_ru="ShowInfoRace",
                registration_enabled="on",
                additional_info_mode="strava",
                show_additional_info_in_list="on",
            ),
        )
        comp = Competition.objects.get(title_ru="ShowInfoRace")
        self.assertTrue(comp.show_additional_info_in_list)

    def test_files_the_media_disk_has_no_room_for_are_refused_on_the_form(self):
        """Every upload leaves the disk its reserve (cycling_site.storage): said before anything is written."""
        from unittest import mock

        from django.core.files.uploadedfile import SimpleUploadedFile

        from calendar_app.forms import SubmitCompetitionForm
        from cycling_site.storage import NO_ROOM

        files = {
            "file_regulations": SimpleUploadedFile(
                "rules.pdf", b"%PDF-1.4 " + b"x" * 60, content_type="application/pdf"
            ),
            "file_results": SimpleUploadedFile("results.pdf", b"%PDF-1.4 " + b"x" * 60, content_type="application/pdf"),
        }
        room = 200 * 1024 * 1024 + 100  # each file fits alone, the two together do not
        with (
            override_settings(MEDIA_DISK_RESERVE_MB=200),
            mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=room)),
        ):
            form = SubmitCompetitionForm(data=self._payload(), files=files, user=self.participant)
            self.assertFalse(form.is_valid())
        self.assertEqual(form.non_field_errors(), [gettext(NO_ROOM)])

    def test_an_edit_with_no_file_is_kept_whatever_room_the_disk_has_left(self):
        """Only what is uploaded asks for room: a disk at its reserve still takes an event's words."""
        from unittest import mock

        from calendar_app.forms import SubmitCompetitionForm

        with (
            override_settings(MEDIA_DISK_RESERVE_MB=200),
            mock.patch("cycling_site.system.media_disk", return_value=mock.Mock(free=0)),
        ):
            form = SubmitCompetitionForm(data=self._payload(), files={}, user=self.participant)
            self.assertTrue(form.is_valid(), form.errors)

    def test_file_route_accepts_zip(self):
        """Route/document uploads may be zip archives."""
        from django.core.files.uploadedfile import SimpleUploadedFile

        from calendar_app.forms import SubmitCompetitionForm

        upload = SimpleUploadedFile("route.zip", b"PK\x03\x04 dummy", content_type="application/zip")
        form = SubmitCompetitionForm(data=self._payload(), files={"file_route": upload}, user=self.participant)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn("file_route", form.errors)

    def test_file_route_takes_every_track_format_the_map_draws(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from calendar_app.forms import SubmitCompetitionForm

        for ext in ("gpx", "kml", "kmz", "tcx", "fit", "geojson"):
            with self.subTest(ext=ext):
                upload = SimpleUploadedFile(f"route.{ext}", b"track", content_type="application/octet-stream")
                form = SubmitCompetitionForm(data=self._payload(), files={"file_route": upload}, user=self.participant)
                self.assertNotIn("file_route", form.errors)

    def test_only_the_route_takes_the_formats_of_a_track_alone(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from calendar_app.forms import SubmitCompetitionForm

        upload = SimpleUploadedFile("rules.fit", b"track", content_type="application/octet-stream")
        form = SubmitCompetitionForm(data=self._payload(), files={"file_regulations": upload}, user=self.participant)
        self.assertIn("file_regulations", form.errors)
        self.assertNotIn("fit", str(form.errors["file_regulations"]))

    def test_file_route_rejects_unsupported_extension(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from calendar_app.forms import SubmitCompetitionForm

        upload = SimpleUploadedFile("route.exe", b"MZ dummy", content_type="application/octet-stream")
        form = SubmitCompetitionForm(data=self._payload(), files={"file_route": upload}, user=self.participant)
        self.assertFalse(form.is_valid())
        self.assertIn("file_route", form.errors)

    # A Google form link copied out of Facebook carries an ~194-character fbclid; the real one that
    # broke a nightly agent run came to 294 characters against a varchar(200) column.
    LONG_URL = "https://example.com/forms/d/e/1FAIpQLSc1vdZvuul6bGC66IHZQ76mxiYPK6b-r791Mzlx/viewform?fbclid=" + (
        "a" * 200
    )

    def test_a_link_longer_than_the_column_is_a_field_error_not_a_500(self):
        """Left unbounded it reached the INSERT and came back as DataError -- a 500 and an email."""
        from calendar_app.forms import SubmitCompetitionForm

        form = SubmitCompetitionForm(data=self._payload(url_registration=self.LONG_URL), user=self.participant)
        self.assertFalse(form.is_valid())
        self.assertIn("url_registration", form.errors)

    def test_every_link_field_is_bounded_by_its_own_column(self):
        from calendar_app.forms import SubmitCompetitionForm
        from calendar_app.models import Competition

        form = SubmitCompetitionForm(user=self.participant)
        for name in ("url_announcement", "url_registration", "url_route", "url_regulations", "url_results"):
            with self.subTest(field=name):
                column = Competition._meta.get_field(name).max_length
                self.assertEqual(form.fields[name].max_length, column)

    def test_a_link_that_fits_is_still_accepted(self):
        """The bound must not turn away the ordinary links the site is full of."""
        from calendar_app.forms import SubmitCompetitionForm

        form = SubmitCompetitionForm(
            data=self._payload(url_registration="https://example.com/forms/d/e/abc/viewform"),
            user=self.participant,
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_the_browser_is_told_the_limit_too(self):
        """Being turned away after typing 300 characters is worse than not being able to."""
        from calendar_app.forms import SubmitCompetitionForm
        from calendar_app.models import Competition

        form = SubmitCompetitionForm(user=self.participant)
        rendered = str(form["url_route"])
        limit = Competition._meta.get_field("url_route").max_length
        self.assertIn(f'maxlength="{limit}"', rendered)

    def test_the_link_length_error_is_translated(self):
        """Same catalogue route as the title error, so KK does not fall back to Russian."""
        from calendar_app.forms import SubmitCompetitionForm

        for lang in ("ru", "kk", "en"):
            with self.subTest(lang=lang), translation_override(lang):
                form = SubmitCompetitionForm(data=self._payload(url_route=self.LONG_URL), user=self.participant)
                self.assertFalse(form.is_valid())
                expected = gettext("Ensure this value has at most %(limit_value)d characters.") % {"limit_value": 200}
                self.assertIn(expected, str(form.errors["url_route"]))

    def test_title_max_length_error_uses_project_catalog_kk(self):
        """Regression: the shared mixin routes the title max_length error through the project
        catalog so the KK tab shows Kazakh, not Django's Russian fallback."""
        from calendar_app.forms import SubmitCompetitionForm

        with translation_override("kk"):
            form = SubmitCompetitionForm(
                data={"title_ru": "x" * 256, "date_start": "2026-09-01"}, user=self.participant
            )
            self.assertFalse(form.is_valid())
            expected = gettext("Ensure this value has at most %(limit_value)d characters.") % {"limit_value": 255}
            self.assertIn(expected, str(form.errors["title_ru"]))


class ModerationViewTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.comp = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)

    def test_organizer_can_access_moderation(self):
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(self.comp, response.context["competitions"])

    def test_who_sent_an_event_is_named_never_by_address(self):
        # the page gave every organizer the address of whoever proposed an event (audit, 2026-12-24)
        named = _make_user("named@example.com", User.Role.PARTICIPANT)
        named.first_name, named.last_name = "Dana", "Sokolova"
        named.save()
        _make_competition("Of a named member", status=Competition.Status.PENDING_APPROVAL, submitted_by=named)
        _make_competition(
            "Of a nameless one", status=Competition.Status.PENDING_APPROVAL, submitted_by=self.participant
        )
        self.client.login(username="organizer@example.com", password="password123")
        page = self.client.get(reverse("calendar_moderate"))
        self.assertContains(page, "Dana Sokolova")
        self.assertNotContains(page, named.email)
        self.assertNotContains(page, self.participant.email)

    def test_event_on_pending_geography_hidden_from_organizer_shown_to_admin(self):
        from locations.models import Location, LocationProposal, add_location_child

        country = Location.add_root(name="KZ", name_ru="KZ")
        region = add_location_child(country, name="R", name_ru="R")
        pending_city = add_location_child(region, name="Pend", name_ru="Pend")
        LocationProposal.objects.create(location=pending_city, submitted_by=self.organizer)
        venue = add_location_child(pending_city, name="V", name_ru="V")
        LocationProposal.objects.create(location=venue, submitted_by=self.organizer)
        on_pending = _make_competition("OnPending", status=Competition.Status.PENDING_APPROVAL, location=venue)

        self.client.login(username="organizer@example.com", password="password123")
        organizer_view = self.client.get(reverse("calendar_moderate"))
        # The organizer cannot bless the geography, so the event they could only bounce off
        # LocationPendingError is kept out of their queue; the location-less one still shows.
        self.assertNotIn(on_pending, organizer_view.context["competitions"])
        self.assertIn(self.comp, organizer_view.context["competitions"])

        _make_user("mod-admin@example.com", User.Role.ADMIN)
        self.client.login(username="mod-admin@example.com", password="password123")
        admin_view = self.client.get(reverse("calendar_moderate"))
        self.assertIn(on_pending, admin_view.context["competitions"])

    def test_event_on_approved_geography_still_shown_to_organizer(self):
        from locations.models import Location, add_location_child

        country = Location.add_root(name="KZ2", name_ru="KZ2")
        region = add_location_child(country, name="R2", name_ru="R2")
        city = add_location_child(region, name="C2", name_ru="C2")
        venue = add_location_child(city, name="V2", name_ru="V2")  # whole chain approved
        on_approved = _make_competition("OnApproved", status=Competition.Status.PENDING_APPROVAL, location=venue)
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertIn(on_approved, response.context["competitions"])

    def test_every_column_of_the_proposed_places_is_named(self):
        """The buttons' column had an empty header: a screen reader named nothing, and Wagtail's check marked it beside
        the table, which made a phone's page wider than its screen (CI, 2026-12-10)."""
        from html.parser import HTMLParser

        from locations.models import Location, LocationProposal, add_location_child

        region = add_location_child(Location.add_root(name="KZ3", name_ru="KZ3"), name="R3", name_ru="R3")
        LocationProposal.objects.create(
            location=add_location_child(region, name="P3", name_ru="P3"), submitted_by=self.organizer
        )
        _make_user("names-admin@example.com", User.Role.ADMIN)
        self.client.login(username="names-admin@example.com", password="password123")

        class Headers(HTMLParser):
            def __init__(self):
                super().__init__()
                self.names, self.inside = [], False

            def handle_starttag(self, tag, attrs):
                if tag == "th":
                    self.inside = True
                    self.names.append("")

            def handle_endtag(self, tag):
                if tag == "th":
                    self.inside = False

            def handle_data(self, data):
                if self.inside:
                    self.names[-1] += data.strip()

        headers = Headers()
        headers.feed(self.client.get(reverse("calendar_moderate")).content.decode())
        self.assertTrue(headers.names)
        self.assertNotIn("", headers.names)

    def test_participant_gets_403(self):
        self.client.login(username="participant@example.com", password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected(self):
        response = self.client.get(reverse("calendar_moderate"))
        self.assertEqual(response.status_code, 302)


class DisciplineCategoryModelTests(TestCase):
    def test_str(self):
        cat = DisciplineCategory.objects.create(name_ru="Road Cycling")
        self.assertEqual(str(cat), "Road Cycling")

    def test_ordering_by_order_field(self):
        cat_z = DisciplineCategory.objects.create(name_ru="Z Category", order=200)
        cat_a = DisciplineCategory.objects.create(name_ru="A Category", order=100)
        pks = list(DisciplineCategory.objects.filter(pk__in=[cat_a.pk, cat_z.pk]).values_list("pk", flat=True))
        self.assertEqual(pks, [cat_a.pk, cat_z.pk])


class CalendarDirectionFilterTests(TestCase):
    def setUp(self):
        self.road_cat = DisciplineCategory.objects.create(name_ru="Road", order=1)
        self.mtb_cat = DisciplineCategory.objects.create(name_ru="MTB", order=2)
        self.road_disc = Discipline.objects.create(name_ru="Road Race", category=self.road_cat, order=1)
        self.mtb_disc = Discipline.objects.create(name_ru="XCO", category=self.mtb_cat, order=1)
        self.road_comp = _make_competition(
            "Road Race Event",
            status=Competition.Status.APPROVED,
            date_start=datetime.date(2026, 9, 1),
            disciplines=[self.road_disc],
        )
        self.mtb_comp = _make_competition(
            "MTB Race Event",
            status=Competition.Status.APPROVED,
            date_start=datetime.date(2026, 9, 1),
            disciplines=[self.mtb_disc],
        )

    def test_direction_filter_on_api(self):
        response = self.client.get(
            reverse("calendar_events_api"),
            {"direction": self.road_cat.pk},
        )
        data = json.loads(response.content)
        titles = [e["title"] for e in data]
        self.assertIn("Road Race Event", titles)
        self.assertNotIn("MTB Race Event", titles)

    def test_a_chosen_discipline_wins_over_the_directions(self):
        """With a discipline chosen, a ticked direction only offers its disciplines in the picker:
        the events shown are those of the chosen disciplines, as a city wins over its country."""
        response = self.client.get(
            reverse("calendar_events_api"),
            {"direction": self.road_cat.pk, "discipline": self.mtb_disc.pk},
        )
        titles = [e["title"] for e in json.loads(response.content)]
        self.assertNotIn("Road Race Event", titles)  # the road direction filters nothing here
        self.assertIn("MTB Race Event", titles)  # matched by the mtb discipline

    def test_direction_filter_on_list_view(self):
        response = self.client.get(
            reverse("calendar_list"),
            {
                "discipline_category": self.road_cat.pk,
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
            },
        )
        titles = [c.title for c in response.context["competitions"]]
        self.assertIn("Road Race Event", titles)
        self.assertNotIn("MTB Race Event", titles)


class SubmitViewDisciplineContextTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.category = DisciplineCategory.objects.create(name_ru="Road", order=1)
        Discipline.objects.create(name_ru="Road Race", category=self.category, order=1)

    def test_submit_view_has_discipline_context(self):
        self.client.force_login(self.participant)
        response = self.client.get(reverse("calendar_submit"))
        self.assertIn("discipline_categories_json", response.context)
        self.assertIn("disciplines_json", response.context)
        cat_pks = [c["pk"] for c in response.context["discipline_categories_json"]]
        self.assertIn(self.category.pk, cat_pks)
        disc_cat_ids = [d["category_id"] for d in response.context["disciplines_json"]]
        self.assertIn(self.category.pk, disc_cat_ids)


class ListViewDisciplineContextTests(TestCase):
    def setUp(self):
        self.category = DisciplineCategory.objects.create(name_ru="Road", order=1)
        self.discipline = Discipline.objects.create(name_ru="Road Race", category=self.category, order=1)

    def test_list_view_has_discipline_context(self):
        response = self.client.get(reverse("calendar_list"))
        self.assertIn("categories_json", response.context)
        self.assertIn("disciplines_json", response.context)
        cat_pks = [c["pk"] for c in response.context["categories_json"]]
        self.assertIn(self.category.pk, cat_pks)
        disc_pks = [d["pk"] for d in response.context["disciplines_json"]]
        self.assertIn(self.discipline.pk, disc_pks)


class PickerLocaleFallbackTests(TestCase):
    """The picker JSON helpers must resolve names with the modeltranslation fallback (ru->en->kk).
    A blank translation would render empty options that the cascade merges into one checkbox,
    binding unrelated disciplines/directions together."""

    def test_disciplines_use_fallback_when_translation_missing(self):
        from calendar_app.views import _disciplines_for_locale

        cat = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", name_kk="")
        d1 = Discipline.objects.create(name_ru="Road Race", name_en="Road Race", name_kk="", category=cat)
        d2 = Discipline.objects.create(name_ru="Crit", name_en="Crit", name_kk="", category=cat)
        with translation_override("kk"):
            names = {r["pk"]: r["name"] for r in _disciplines_for_locale()}
        self.assertEqual(names[d1.pk], "Road Race")
        self.assertEqual(names[d2.pk], "Crit")
        self.assertNotEqual(names[d1.pk], names[d2.pk])  # distinct => the cascade keeps them separate

    def test_categories_use_fallback_when_translation_missing(self):
        from calendar_app.views import _categories_for_locale

        c1 = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", name_kk="")
        c2 = DisciplineCategory.objects.create(name_ru="MTB", name_en="MTB", name_kk="")
        with translation_override("kk"):
            names = {r["pk"]: r["name"] for r in _categories_for_locale()}
        self.assertEqual(names[c1.pk], "Road")
        self.assertEqual(names[c2.pk], "MTB")


class DisciplineCategoryRequiredTests(TestCase):
    """Every discipline must belong to a direction: the category FK is mandatory and a category that
    is in use cannot be deleted (PROTECT)."""

    def test_discipline_requires_a_category(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            Discipline.objects.create(name_ru="No direction")

    def test_category_in_use_cannot_be_deleted(self):
        from django.db.models import ProtectedError

        cat = DisciplineCategory.objects.create(name_ru="Road")
        Discipline.objects.create(name_ru="Road Race", category=cat)
        with self.assertRaises(ProtectedError):
            cat.delete()


class ApproveCompetitionViewTests(TestCase):
    def setUp(self):
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)

    def test_organizer_can_approve(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(reverse("competition_approve", args=[self.comp.pk]))
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.APPROVED)

    def test_approve_redirects_to_moderation_by_default(self):
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.post(reverse("competition_approve", args=[self.comp.pk]))
        self.assertRedirects(response, reverse("calendar_moderate"))

    def test_approve_redirects_to_next_when_provided(self):
        self.client.login(username="organizer@example.com", password="password123")
        detail_url = reverse("competition_detail", args=[self.comp.pk])
        response = self.client.post(reverse("competition_approve", args=[self.comp.pk]), {"next": detail_url})
        self.assertRedirects(response, detail_url)

    def test_approve_ignores_unsafe_next(self):
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.post(
            reverse("competition_approve", args=[self.comp.pk]), {"next": "https://evil.example.com/x"}
        )
        self.assertRedirects(response, reverse("calendar_moderate"))

    def test_approve_refuses_http_downgrade_next_on_secure_request(self):
        # On an HTTPS request a same-host but plain-http next is a protocol downgrade and is refused.
        self.client.login(username="organizer@example.com", password="password123")
        detail = reverse("competition_detail", args=[self.comp.pk])
        response = self.client.post(
            reverse("competition_approve", args=[self.comp.pk]),
            {"next": "http://testserver" + detail},
            secure=True,
        )
        self.assertRedirects(response, reverse("calendar_moderate"), fetch_redirect_response=False)

    def test_approve_honors_relative_next_on_secure_request(self):
        self.client.login(username="organizer@example.com", password="password123")
        detail = reverse("competition_detail", args=[self.comp.pk])
        response = self.client.post(reverse("competition_approve", args=[self.comp.pk]), {"next": detail}, secure=True)
        self.assertRedirects(response, detail, fetch_redirect_response=False)

    def test_participant_cannot_approve(self):
        self.client.login(username="participant@example.com", password="password123")
        self.client.post(reverse("competition_approve", args=[self.comp.pk]))
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)

    def test_cannot_approve_non_pending(self):
        approved = _make_competition("Already approved", status=Competition.Status.APPROVED)
        self.client.login(username="organizer@example.com", password="password123")
        response = self.client.post(reverse("competition_approve", args=[approved.pk]))
        self.assertEqual(response.status_code, 404)


class RejectCompetitionViewTests(TestCase):
    def setUp(self):
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.comp = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)

    def test_organizer_can_reject_with_reason(self):
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(
            reverse("competition_reject", args=[self.comp.pk]),
            {"rejection_reason": "Too similar to another event"},
        )
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.REJECTED)
        self.assertEqual(self.comp.rejection_reason, "Too similar to another event")

    def test_organizer_cannot_reject_without_reason(self):
        # The reason is required now (it is shown to the author), so an empty one leaves the
        # competition pending rather than rejecting it silently.
        self.client.login(username="organizer@example.com", password="password123")
        self.client.post(reverse("competition_reject", args=[self.comp.pk]), {})
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)

    def test_reject_redirects_to_next_when_provided(self):
        self.client.login(username="organizer@example.com", password="password123")
        detail_url = reverse("competition_detail", args=[self.comp.pk])
        response = self.client.post(
            reverse("competition_reject", args=[self.comp.pk]),
            {"rejection_reason": "Duplicate", "next": detail_url},
        )
        self.assertRedirects(response, detail_url)


class PendingCompetitionDetailTests(TestCase):
    def setUp(self):
        self.moderator = _make_user("mod@example.com", User.Role.ORGANIZER)  # organizer, not the author
        self.author = _make_user("author@example.com", User.Role.PARTICIPANT)
        self.other = _make_user("other@example.com", User.Role.PARTICIPANT)
        self.pending = _make_competition(
            "Pending Race", status=Competition.Status.PENDING_APPROVAL, submitted_by=self.author
        )
        self.rejected = _make_competition(
            "Rejected Race",
            status=Competition.Status.REJECTED,
            submitted_by=self.author,
            rejection_reason="Duplicate event",
        )
        self.url_pending = reverse("competition_detail", args=[self.pending.pk])
        self.url_rejected = reverse("competition_detail", args=[self.rejected.pk])

    def test_pending_visible_to_moderator_with_actions(self):
        self.client.force_login(self.moderator)
        resp = self.client.get(self.url_pending)
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["can_moderate"])
        self.assertContains(resp, reverse("competition_approve", args=[self.pending.pk]))

    def test_pending_visible_to_author_without_actions(self):
        self.client.force_login(self.author)
        resp = self.client.get(self.url_pending)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context["can_moderate"])
        self.assertNotContains(resp, reverse("competition_approve", args=[self.pending.pk]))

    def test_pending_hidden_from_unrelated_user(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url_pending).status_code, 404)

    def test_pending_hidden_from_anonymous(self):
        self.assertEqual(self.client.get(self.url_pending).status_code, 404)

    def test_pending_page_hides_favorite_star(self):
        # Favoriting requires an approved competition, so the star must not appear on a pending
        # page where it would only 404 when clicked.
        self.client.force_login(self.moderator)
        self.assertNotContains(self.client.get(self.url_pending), 'id="favorite-form"')

    def test_pending_page_hides_comments_and_registration(self):
        # Commenting and registering both require an approved competition; those controls must not
        # appear on a pending page where they would only 404.
        self.pending.registration_enabled = True
        self.pending.save(update_fields=["registration_enabled"])
        self.client.force_login(self.moderator)
        html = self.client.get(self.url_pending).content.decode()
        self.assertNotIn('id="comments"', html)
        self.assertNotIn(reverse("registrations:register", args=[self.pending.pk]), html)

    def test_rejected_shows_reason_to_author(self):
        self.client.force_login(self.author)
        resp = self.client.get(self.url_rejected)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Duplicate event")
        self.assertFalse(resp.context["can_moderate"])  # rejected -> no approve/reject buttons

    def test_rejected_visible_to_moderator(self):
        self.client.force_login(self.moderator)
        self.assertEqual(self.client.get(self.url_rejected).status_code, 200)

    def test_rejected_hidden_from_unrelated_user(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url_rejected).status_code, 404)

    def test_approved_stays_public_without_actions(self):
        approved = _make_competition("Public Race", status=Competition.Status.APPROVED)
        resp = self.client.get(reverse("competition_detail", args=[approved.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.context["can_moderate"])

    def test_moderator_approves_from_detail_page(self):
        self.client.force_login(self.moderator)
        self.client.post(reverse("competition_approve", args=[self.pending.pk]), {"next": self.url_pending})
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.status, Competition.Status.APPROVED)

    def test_organizer_can_view_and_self_approve_own_pending(self):
        # An organizer who proposed an event (e.g. via the API, which lands it as pending) is also
        # a moderator, so they can open their own pending event and approve it themselves.
        org_author = _make_user("selforg@example.com", User.Role.ORGANIZER)
        comp = _make_competition("Self Pending", status=Competition.Status.PENDING_APPROVAL, submitted_by=org_author)
        self.client.force_login(org_author)
        resp = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.context["can_moderate"])
        self.client.post(reverse("competition_approve", args=[comp.pk]))
        comp.refresh_from_db()
        self.assertEqual(comp.status, Competition.Status.APPROVED)

    def test_moderation_queue_links_to_detail_page(self):
        self.client.force_login(self.moderator)
        html = self.client.get(reverse("calendar_moderate")).content.decode()
        self.assertIn(f'href="{self.url_pending}"', html)


class CompetitionIsRegistrationOpenTests(TestCase):
    def _make_open_comp(self, **kwargs):
        # Dated from the day the suite runs: a fixed date would drift into the past and, since an
        # event with no deadline closes once it is ridden, quietly turn every case below red.
        kwargs.setdefault("date_start", _event_today() + datetime.timedelta(days=30))
        comp = Competition.objects.create(
            title_ru="Open Race",
            status=Competition.Status.APPROVED,
            registration_enabled=True,
            **kwargs,
        )
        comp.registration_categories.create(name="All")
        return comp

    def test_open_when_enabled_and_approved(self):
        comp = self._make_open_comp()
        self.assertTrue(comp.is_registration_open())

    def test_closed_without_a_category(self):
        # (the maintainer, 2026-12-24); an entry made before the last category went may still be changed
        comp = self._make_open_comp()
        comp.registration_categories.update(is_deleted=True)
        self.assertFalse(comp.is_registration_open())
        self.assertTrue(comp.is_registration_open(ignore_limit=True))

    def test_closed_when_disabled(self):
        comp = self._make_open_comp()
        comp.registration_enabled = False
        self.assertFalse(comp.is_registration_open())

    def test_closed_when_not_approved(self):
        comp = self._make_open_comp()
        comp.status = Competition.Status.PENDING_APPROVAL
        self.assertFalse(comp.is_registration_open())

    def test_closed_when_deadline_passed(self):
        comp = self._make_open_comp()
        comp.registration_deadline = timezone.now() - datetime.timedelta(days=1)
        self.assertFalse(comp.is_registration_open())

    def test_closed_when_deadline_earlier_today(self):
        # The deadline is a datetime: registration closes once the time of day has passed.
        comp = self._make_open_comp()
        comp.registration_deadline = timezone.now() - datetime.timedelta(hours=1)
        self.assertFalse(comp.is_registration_open())

    def test_open_when_deadline_later_today(self):
        comp = self._make_open_comp()
        comp.registration_deadline = timezone.now() + datetime.timedelta(hours=1)
        self.assertTrue(comp.is_registration_open())

    def test_deadline_field_parses_datetime_local_value(self):
        # The form field accepts the <input type="datetime-local"> value and keeps the time.
        from calendar_app.forms import RegistrationSettingsForm

        value = RegistrationSettingsForm().fields["registration_deadline"].clean("2026-09-01T14:30")
        self.assertEqual((value.year, value.month, value.day, value.hour, value.minute), (2026, 9, 1, 14, 30))

    def test_closed_when_overall_limit_reached(self):
        comp = self._make_open_comp()
        comp.max_participants = 1
        comp.save()
        from registrations.models import CompetitionRegistration

        CompetitionRegistration.objects.create(
            competition=comp,
            first_name="A",
            last_name="B",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        self.assertFalse(comp.is_registration_open())


class CompetitionWithoutDeadlineTests(TestCase):
    """When nobody set a deadline, the race day itself is the deadline.

    Registration used to stay open for ever on such events: an entry could still be filed -- and
    edited -- years after the race was ridden.
    """

    def _race_on(self, day, **kwargs):
        comp = Competition.objects.create(
            title_ru="No Deadline Race",
            date_start=day,
            status=Competition.Status.APPROVED,
            registration_enabled=True,
            **kwargs,
        )
        comp.registration_categories.create(name="All")
        return comp

    def test_open_before_the_race(self):
        self.assertTrue(self._race_on(_event_today() + datetime.timedelta(days=1)).is_registration_open())

    def test_open_all_through_the_day_of_the_race(self):
        """A start can be in the evening, so the morning of the race is not too late."""
        self.assertTrue(self._race_on(_event_today()).is_registration_open())

    def test_closed_the_day_after(self):
        self.assertFalse(self._race_on(_event_today() - datetime.timedelta(days=1)).is_registration_open())

    def test_closed_years_after(self):
        self.assertFalse(self._race_on(datetime.date(2000, 1, 1)).is_registration_open())

    def test_a_stage_race_stays_open_until_its_last_day(self):
        comp = self._race_on(
            _event_today() - datetime.timedelta(days=2),
            date_end=_event_today(),
        )
        self.assertTrue(comp.is_registration_open())
        comp.date_end = _event_today() - datetime.timedelta(days=1)
        self.assertFalse(comp.is_registration_open())

    def test_an_explicit_deadline_still_decides_on_its_own(self):
        """An organizer who set a date meant it -- even one that outlives the race."""
        comp = self._race_on(
            _event_today() - datetime.timedelta(days=10),
            registration_deadline=timezone.now() + datetime.timedelta(days=5),
        )
        self.assertTrue(comp.is_registration_open())

    def test_the_owner_of_an_entry_loses_the_buttons_once_the_race_is_ridden(self):
        from accounts.models import User
        from registrations.models import CompetitionRegistration
        from registrations.views import can_self_edit

        rider = User.objects.create_user(username="late_rider", email="late@example.com", password="Pass1234!")
        comp = self._race_on(_event_today() - datetime.timedelta(days=1))
        reg = CompetitionRegistration.objects.create(
            competition=comp,
            user=rider,
            first_name="A",
            last_name="B",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        self.assertFalse(can_self_edit(rider, comp, reg))


class CompetitionQualifiedCountTests(TestCase):
    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Count Race",
            date_start=datetime.date(2026, 7, 1),
            status=Competition.Status.APPROVED,
            registration_enabled=True,
        )

    def _make_reg(self, **kwargs):
        from registrations.models import CompetitionRegistration

        return CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="A",
            last_name="B",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
            **kwargs,
        )

    def test_counts_non_rejected_by_default(self):
        self._make_reg()
        self._make_reg()
        self._make_reg(is_rejected=True)
        self.assertEqual(self.comp.qualified_count(), 2)

    def test_require_approval_filters_unapproved(self):
        self.comp.require_approval = True
        self.comp.save()
        self._make_reg(is_approved=True)
        self._make_reg(is_approved=False)
        self.assertEqual(self.comp.qualified_count(), 1)

    def test_require_payment_filters_unpaid(self):
        self.comp.require_payment = True
        self.comp.save()
        self._make_reg(is_paid=True)
        self._make_reg(is_paid=False)
        self.assertEqual(self.comp.qualified_count(), 1)

    def test_both_require_flags(self):
        self.comp.require_approval = True
        self.comp.require_payment = True
        self.comp.save()
        self._make_reg(is_approved=True, is_paid=True)
        self._make_reg(is_approved=True, is_paid=False)
        self._make_reg(is_approved=False, is_paid=True)
        self.assertEqual(self.comp.qualified_count(), 1)


class CompetitionIsLimitReachedTests(TestCase):
    def setUp(self):
        self.comp = Competition.objects.create(
            title_ru="Limit Race",
            date_start=datetime.date(2026, 7, 1),
            status=Competition.Status.APPROVED,
        )

    def test_not_reached_with_no_limit(self):
        self.assertFalse(self.comp.is_limit_reached())

    def test_not_reached_below_limit(self):
        self.comp.max_participants = 5
        self.comp.save()
        self.assertFalse(self.comp.is_limit_reached())

    def test_reached_at_limit(self):
        self.comp.max_participants = 1
        self.comp.save()
        from registrations.models import CompetitionRegistration

        CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="A",
            last_name="B",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
        )
        self.assertTrue(self.comp.is_limit_reached())

    def test_per_category_limit(self):
        from registrations.models import CompetitionRegistration, RegistrationCategory

        cat = RegistrationCategory.objects.create(competition=self.comp, name="Elite", max_participants=1)
        CompetitionRegistration.objects.create(
            competition=self.comp,
            first_name="A",
            last_name="B",
            birth_date=datetime.date(1990, 1, 1),
            gender="M",
            category=cat,
        )
        self.assertTrue(self.comp.is_limit_reached(category=cat))


class SubmitCompetitionRegistrationTests(TestCase):
    def setUp(self):
        self.participant = _make_user("p_reg@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("o_reg@example.com", User.Role.ORGANIZER)
        self.url = reverse("calendar_submit")

    def _reg_payload(self):
        return {
            "title_ru": "Reg Race",
            "date_start": "2026-09-01",
            "registration_enabled": "on",
            "registration_mode": "free",
            "birth_date_mode": "year",
            "categories_json": "[]",
        }

    def _categories(self, name):
        import json

        return json.dumps([{"name": name, "male": True, "female": True}])

    def test_a_birth_bound_the_mode_cannot_read_is_refused_by_name(self):
        from calendar_app.forms import RegistrationSettingsForm
        from registrations.models import RegistrationCategory

        cases = (
            ("year", "abc", 'Category "%(name)s": "%(value)s" is not a year.'),
            # A year typed, then the mode switched to dates: the page cannot show it, and it was lost.
            ("date", "2005", 'Category "%(name)s": "%(value)s" is not a date.'),
        )
        for mode, value, msgid in cases:
            with self.subTest(mode=mode):
                rows = json.dumps([{"name": "Juniors", "male": True, "female": True, "birth_from": value}])
                form = RegistrationSettingsForm(
                    data={**self._reg_payload(), "birth_date_mode": mode, "categories_json": rows}
                )
                self.assertFalse(form.is_valid())
                with translation_override("ru"):
                    expected = gettext(msgid) % {"name": "Juniors", "value": value}
                    self.assertEqual(form.errors["categories_json"], [expected])
        self.client.login(username="o_reg@example.com", password="password123")
        rows = json.dumps([{"name": "Juniors", "male": True, "female": True, "birth_from": "2005"}])
        response = self.client.post(
            self.url, {**self._reg_payload(), "birth_date_mode": "date", "categories_json": rows}
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(RegistrationCategory.objects.filter(name="Juniors").exists())

    def test_a_category_being_deleted_is_not_refused_for_its_bounds(self):
        from registrations.models import RegistrationCategory

        comp = _make_competition("Deleting", status=Competition.Status.APPROVED, submitted_by=self.organizer)
        category = RegistrationCategory.objects.create(competition=comp, name="Old")
        self.client.login(username="o_reg@example.com", password="password123")
        rows = json.dumps([{"id": category.pk, "name": "Old", "birth_from": "2005", "is_deleted": True}])
        response = self.client.post(
            reverse("competition_edit", args=[comp.pk]),
            {**self._reg_payload(), "title_ru": "Deleting", "birth_date_mode": "date", "categories_json": rows},
        )
        self.assertEqual(response.status_code, 302)
        category.refresh_from_db()
        self.assertTrue(category.is_deleted)

    def test_an_edited_categorys_name_loses_its_ends_as_a_new_ones_does(self):
        """ "Kids " and "Kids" were two groups to the timing programs."""
        from registrations.models import RegistrationCategory

        self.client.login(username="o_reg@example.com", password="password123")
        self.client.post(self.url, {**self._reg_payload(), "categories_json": self._categories("Juniors ")})
        category = RegistrationCategory.objects.get(name="Juniors")
        rows = json.dumps([{"id": category.pk, "name": "Kids ", "male": True, "female": True}])
        self.client.post(
            reverse("competition_edit", args=[category.competition_id]),
            {**self._reg_payload(), "categories_json": rows},
        )
        category.refresh_from_db()
        self.assertEqual(category.name, "Kids")

    def test_readable_birth_bounds_are_kept(self):
        from registrations.models import RegistrationCategory

        self.client.login(username="o_reg@example.com", password="password123")
        rows = json.dumps([{"name": "Juniors", "male": True, "female": True, "birth_from": "2005", "birth_to": "2008"}])
        self.client.post(self.url, {**self._reg_payload(), "categories_json": rows})
        category = RegistrationCategory.objects.get(name="Juniors")
        self.assertEqual(
            (category.birth_from, category.birth_to), (datetime.date(2005, 1, 1), datetime.date(2008, 12, 31))
        )

    def test_an_over_long_category_name_is_a_form_error_not_a_500(self):
        """The names arrive as a hidden JSON blob, so nothing measured them before the INSERT did."""
        from calendar_app.forms import RegistrationSettingsForm
        from registrations.models import RegistrationCategory

        limit = RegistrationCategory._meta.get_field("name").max_length
        form = RegistrationSettingsForm(
            data={"registration_enabled": "on", "categories_json": self._categories("x" * (limit + 1))}
        )
        self.assertFalse(form.is_valid())
        self.assertIn("categories_json", form.errors)

    def test_a_category_name_of_exactly_the_column_length_is_accepted(self):
        from calendar_app.forms import RegistrationSettingsForm
        from registrations.models import RegistrationCategory

        limit = RegistrationCategory._meta.get_field("name").max_length
        form = RegistrationSettingsForm(
            data={"registration_enabled": "on", "categories_json": self._categories("x" * limit)}
        )
        self.assertTrue(form.is_valid(), form.errors)

    def test_unparseable_categories_still_mean_no_categories(self):
        """Long-standing behaviour: junk in that hidden field is ignored, not turned into an error."""
        from calendar_app.forms import RegistrationSettingsForm

        form = RegistrationSettingsForm(data={"registration_enabled": "on", "categories_json": "{not json"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.get_categories(), [])

    def test_the_category_length_error_is_translated(self):
        from calendar_app.forms import RegistrationSettingsForm
        from registrations.models import RegistrationCategory

        limit = RegistrationCategory._meta.get_field("name").max_length
        for lang in ("ru", "kk", "en"):
            with self.subTest(lang=lang), translation_override(lang):
                form = RegistrationSettingsForm(
                    data={"registration_enabled": "on", "categories_json": self._categories("x" * (limit + 1))}
                )
                self.assertFalse(form.is_valid())
                expected = gettext("Category name is too long: at most %(limit_value)d characters.") % {
                    "limit_value": limit
                }
                self.assertIn(expected, str(form.errors["categories_json"]))

    def test_an_over_long_category_name_does_not_reach_the_database(self):
        """The whole point: posting the page must not turn into a server error."""
        from registrations.models import RegistrationCategory

        limit = RegistrationCategory._meta.get_field("name").max_length
        self.client.login(username="o_reg@example.com", password="password123")
        payload = self._reg_payload()
        payload["categories_json"] = self._categories("x" * (limit + 1))
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, 200)  # redisplayed with the error, not a 500
        self.assertFalse(RegistrationCategory.objects.filter(name__startswith="xxxx").exists())

    def test_participant_cannot_enable_registration(self):
        self.client.login(username="p_reg@example.com", password="password123")
        self.client.post(self.url, self._reg_payload())
        comp = Competition.objects.get(title_ru="Reg Race")
        self.assertFalse(comp.registration_enabled)

    def test_organizer_can_enable_registration(self):
        self.client.login(username="o_reg@example.com", password="password123")
        self.client.post(self.url, self._reg_payload())
        comp = Competition.objects.get(title_ru="Reg Race")
        self.assertTrue(comp.registration_enabled)

    def test_organizer_submit_locks_mode_on_first_enable(self):
        self.client.login(username="o_reg@example.com", password="password123")
        payload = self._reg_payload()
        payload["title_ru"] = "Lock Race"
        self.client.post(self.url, payload)
        comp = Competition.objects.get(title_ru="Lock Race")
        self.assertTrue(comp.registration_mode_locked)


class EditCompetitionViewTests(TestCase):
    def setUp(self):
        self.organizer = _make_user("edit_org@example.com", User.Role.ORGANIZER)
        self.other_org = _make_user("other_org@example.com", User.Role.ORGANIZER)
        self.participant = _make_user("edit_part@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition(
            "Editable Race",
            status=Competition.Status.APPROVED,
            submitted_by=self.organizer,
        )
        self.url = reverse("competition_edit", args=[self.comp.pk])

    def test_organizer_own_competition_can_access(self):
        self.client.login(username="edit_org@example.com", password="password123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_registration_deadline_prefilled_as_iso_under_ru_locale(self):
        # Regression: the registration_deadline input pre-fill was ru-localized, which
        # <input type=datetime-local> rejects. It must be ISO YYYY-MM-DDTHH:MM on the edit page.
        import re

        self.comp.registration_enabled = True
        self.comp.registration_deadline = timezone.make_aware(datetime.datetime(2026, 9, 1, 14, 30), self.comp.timezone)
        self.comp.save()
        self.client.login(username="edit_org@example.com", password="password123")
        resp = self.client.get(in_language(self.url, "ru"), HTTP_ACCEPT_LANGUAGE="ru")
        m = re.search(r'name="registration_deadline"[^>]*value="([^"]*)"', resp.content.decode())
        self.assertEqual(m.group(1), "2026-09-01T14:30")

    def test_participant_gets_403(self):
        self.client.login(username="edit_part@example.com", password="password123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_organizer_of_other_competition_gets_403(self):
        self.client.login(username="other_org@example.com", password="password123")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_edit_updates_title(self):
        self.client.login(username="edit_org@example.com", password="password123")
        self.client.post(
            self.url,
            {
                "title_ru": "Updated Title",
                "date_start": "2026-09-01",
                "registration_mode": "self_only",
                "birth_date_mode": "year",
                "categories_json": "[]",
            },
        )
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.title_ru, "Updated Title")

    def test_participant_author_edit_cannot_enable_registration(self):
        # A participant may edit their own submission (#200), but registration stays organizer-only.
        comp = _make_competition("Part Race", status=Competition.Status.REJECTED, submitted_by=self.participant)
        self.client.login(username="edit_part@example.com", password="password123")
        self.client.post(
            reverse("competition_edit", args=[comp.pk]),
            {
                "title_ru": "Edited by participant",
                "date_start": "2026-09-01",
                "registration_mode": "self_only",
                "birth_date_mode": "year",
                "categories_json": "[]",
                "registration_enabled": "1",  # must be ignored for a non-organizer
            },
        )
        comp.refresh_from_db()
        self.assertEqual(comp.title_ru, "Edited by participant")  # the author's edit is applied...
        self.assertFalse(comp.registration_enabled)  # ...but they cannot enable registration

    def test_edit_updates_disciplines(self):
        cat = DisciplineCategory.objects.create(name_ru="Road", order=1)
        d1 = Discipline.objects.create(name_ru="Road Race", category=cat, order=1)
        d2 = Discipline.objects.create(name_ru="Gravel", category=cat, order=2)
        self.comp.disciplines.set([d1])
        self.client.login(username="edit_org@example.com", password="password123")
        self.client.post(
            self.url,
            {
                "title_ru": "Editable Race",
                "date_start": "2026-09-01",
                "disciplines": [str(d1.pk), str(d2.pk)],
                "registration_mode": "self_only",
                "birth_date_mode": "year",
                "categories_json": "[]",
            },
        )
        self.comp.refresh_from_db()
        self.assertEqual(set(self.comp.disciplines.values_list("pk", flat=True)), {d1.pk, d2.pk})

    def test_edit_prefills_current_disciplines_as_checked(self):
        cat = DisciplineCategory.objects.create(name_ru="Road", order=1)
        d1 = Discipline.objects.create(name_ru="Road Race", category=cat, order=1)
        self.comp.disciplines.set([d1])
        self.client.login(username="edit_org@example.com", password="password123")
        resp = self.client.get(self.url)
        self.assertIn(d1.pk, resp.context["selected_disciplines"])

    def test_edit_preselects_saved_additional_info_mode(self):
        self.comp.additional_info_mode = "strava"
        self.comp.save()
        self.client.login(username="edit_org@example.com", password="password123")
        resp = self.client.get(self.url)
        self.assertContains(resp, '<option value="strava" selected>')

    def test_edit_saves_additional_info_mode(self):
        self.client.login(username="edit_org@example.com", password="password123")
        self.client.post(
            self.url,
            {
                "title_ru": "Editable Race",
                "date_start": "2026-09-01",
                "registration_enabled": "on",
                "registration_mode": "self_only",
                "birth_date_mode": "year",
                "additional_info_mode": "none",
                "categories_json": "[]",
            },
        )
        self.comp.refresh_from_db()
        self.assertFalse(self.comp.show_additional_info_field)

    def test_edit_reflects_show_additional_info_in_list_toggle(self):
        import re

        self.comp.registration_enabled = True
        self.client.login(username="edit_org@example.com", password="password123")

        self.comp.show_additional_info_in_list = False
        self.comp.save()
        html = self.client.get(self.url).content.decode()
        tag = re.search(r'<input[^>]*name="show_additional_info_in_list"[^>]*>', html)
        self.assertIsNotNone(tag)
        self.assertNotIn("checked", tag.group(0))  # off -> not pre-checked

        self.comp.show_additional_info_in_list = True
        self.comp.save()
        html = self.client.get(self.url).content.decode()
        tag = re.search(r'<input[^>]*name="show_additional_info_in_list"[^>]*>', html)
        self.assertIn("checked", tag.group(0))  # on -> pre-checked

    def test_mode_not_changed_when_locked(self):
        self.comp.registration_mode = "self_only"
        self.comp.registration_mode_locked = True
        self.comp.save()
        self.client.login(username="edit_org@example.com", password="password123")
        self.client.post(
            self.url,
            {
                "title_ru": "Editable Race",
                "date_start": "2026-09-01",
                "registration_enabled": "on",
                "registration_mode": "free",
                "birth_date_mode": "year",
                "categories_json": "[]",
            },
        )
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.registration_mode, "self_only")

    def test_an_edit_shown_again_keeps_a_categorys_birth_years(self):
        from registrations.models import RegistrationCategory

        self.comp.registration_enabled = True
        self.comp.registration_mode = "free"
        self.comp.birth_date_mode = "year"
        self.comp.save()
        category = RegistrationCategory.objects.create(
            competition=self.comp,
            name="Juniors",
            birth_from=datetime.date(2005, 1, 1),
            birth_to=datetime.date(2008, 12, 31),
        )
        self.client.login(username="edit_org@example.com", password="password123")
        data = {
            "title_ru": "",  # refused: an event needs a title
            "date_start": "2026-09-01",
            "registration_enabled": "on",
            "registration_mode": "free",
            "birth_date_mode": "year",
            "categories_json": "[]",
        }
        shown = self.client.post(self.url, data).context["categories_json"]
        self.assertEqual([(c["birth_from"], c["birth_to"]) for c in json.loads(shown)], [("2005", "2008")])

        self.client.post(self.url, {**data, "title_ru": "Editable Race", "categories_json": shown})
        category.refresh_from_db()
        self.assertEqual(
            (category.birth_from, category.birth_to), (datetime.date(2005, 1, 1), datetime.date(2008, 12, 31))
        )

    def test_a_deadline_after_the_event_is_refused_in_the_pages_language(self):
        self.client.login(username="edit_org@example.com", password="password123")
        data = {
            "title_ru": "Editable Race",
            "date_start": "2026-09-01",
            "registration_enabled": "on",
            "registration_mode": "free",
            "birth_date_mode": "year",
            "registration_deadline": "2026-09-02T10:00",
            "categories_json": "[]",
        }
        response = self.client.post(in_language(self.url, "ru"), data)
        with translation_override("ru"):
            expected = gettext("Registration deadline cannot be later than the competition date start.")
        self.assertNotIn("Registration deadline", expected)  # a Russian sentence, not the English source
        self.assertEqual(response.context["reg_form"].errors["registration_deadline"], [expected])
        self.assertContains(response, expected)  # on the page, beside the registration settings

    def test_categories_not_written_by_the_page_are_skipped_rather_than_failing(self):
        from registrations.models import RegistrationCategory

        self.client.login(username="edit_org@example.com", password="password123")
        data = {
            "title_ru": "Editable Race",
            "date_start": "2026-09-01",
            "registration_enabled": "on",
            "registration_mode": "free",
            "birth_date_mode": "year",
        }
        for forged in ('{"name": "Elite"}', "7", '[1, "Elite", null]'):
            with self.subTest(forged=forged):
                response = self.client.post(self.url, {**data, "categories_json": forged})
                self.assertEqual(response.status_code, 302)
        response = self.client.post(self.url, {**data, "categories_json": '[1, {"name": "Kept"}]'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            list(RegistrationCategory.objects.filter(competition=self.comp).values_list("name", flat=True)), ["Kept"]
        )

    def test_edit_saves_registration_deadline_with_time(self):
        self.client.login(username="edit_org@example.com", password="password123")
        self.client.post(
            self.url,
            {
                "title_ru": "Editable Race",
                "date_start": "2026-09-01",
                "registration_enabled": "on",
                "registration_mode": "free",
                "birth_date_mode": "year",
                "registration_deadline": "2026-09-01T14:30",
                "categories_json": "[]",
            },
        )
        self.comp.refresh_from_db()
        self.assertIsNotNone(self.comp.registration_deadline)
        local = timezone.localtime(self.comp.registration_deadline, self.comp.timezone)
        self.assertEqual((local.date(), local.hour, local.minute), (datetime.date(2026, 9, 1), 14, 30))


class CompetitionCommentTests(TestCase):
    def setUp(self):
        self.participant = _make_user("commenter@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("comp_owner@example.com", User.Role.ORGANIZER)
        self.other_participant = _make_user("other@example.com", User.Role.PARTICIPANT)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition(
            "Comment Race",
            status=Competition.Status.APPROVED,
            submitted_by=self.organizer,
        )
        self.add_url = reverse("competition_add_comment", args=[self.comp.pk])

    def _add_comment(self, user, body="Great race!"):
        self.client.login(username=user.email, password="password123")
        return self.client.post(self.add_url, {"body": body})

    def _make_comment(self, author=None, body="A comment"):
        return CompetitionComment.objects.create(
            competition=self.comp,
            author=author or self.participant,
            body=body,
        )

    def test_participant_can_post_comment(self):
        self._add_comment(self.participant)
        self.assertEqual(CompetitionComment.objects.count(), 1)

    def test_comment_has_correct_author_and_competition(self):
        self._add_comment(self.participant)
        comment = CompetitionComment.objects.get()
        self.assertEqual(comment.author, self.participant)
        self.assertEqual(comment.competition, self.comp)

    def test_unauthenticated_user_redirected(self):
        response = self.client.post(self.add_url, {"body": "Hi"})
        self.assertIn(response.status_code, (302, 403))
        self.assertEqual(CompetitionComment.objects.count(), 0)

    def test_guest_role_redirected_to_profile(self):
        _make_user("guest@example.com", User.Role.GUEST)
        self.client.login(username="guest@example.com", password="password123")
        response = self.client.post(self.add_url, {"body": "Hi"})
        self.assertRedirects(response, reverse("account_profile"))
        self.assertEqual(CompetitionComment.objects.count(), 0)

    def test_add_to_non_approved_competition_returns_404(self):
        pending = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)
        url = reverse("competition_add_comment", args=[pending.pk])
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.post(url, {"body": "Hi"})
        self.assertEqual(response.status_code, 404)

    def test_manager_can_delete_comment(self):
        comment = self._make_comment()
        delete_url = reverse("competition_delete_comment", args=[comment.pk])
        self.client.login(username=self.organizer.email, password="password123")
        self.client.post(delete_url)
        self.assertEqual(CompetitionComment.objects.count(), 0)

    def test_admin_can_delete_comment(self):
        comment = self._make_comment()
        delete_url = reverse("competition_delete_comment", args=[comment.pk])
        self.client.login(username=self.admin.email, password="password123")
        page = self.client.get(reverse("competition_detail", args=[comment.competition_id]))
        self.assertContains(page, f'action="{delete_url}" onsubmit="return confirm(')  # asked first
        self.client.post(delete_url)
        self.assertEqual(CompetitionComment.objects.count(), 0)

    def test_non_manager_cannot_delete_comment(self):
        comment = self._make_comment(author=self.other_participant)
        delete_url = reverse("competition_delete_comment", args=[comment.pk])
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.post(delete_url)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(CompetitionComment.objects.count(), 1)

    def test_unauthenticated_cannot_delete(self):
        comment = self._make_comment()
        delete_url = reverse("competition_delete_comment", args=[comment.pk])
        response = self.client.post(delete_url)
        self.assertIn(response.status_code, (302, 403))
        self.assertEqual(CompetitionComment.objects.count(), 1)

    def test_anonymous_detail_does_not_expose_author_email(self):
        self._make_comment(body="Hi")  # author has no name set
        response = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertNotContains(response, self.participant.email)

    def test_comment_placeholder_localized(self):
        from django.utils.translation import gettext, override

        from calendar_app.forms import AddCompetitionCommentForm

        for loc in ("ru", "kk", "en"):
            with self.subTest(locale=loc), override(loc):
                self.assertIn(gettext("Write a comment..."), str(AddCompetitionCommentForm()))

    def test_delete_nonexistent_comment_returns_404(self):
        delete_url = reverse("competition_delete_comment", args=[99999])
        self.client.login(username=self.organizer.email, password="password123")
        response = self.client.post(delete_url)
        self.assertEqual(response.status_code, 404)

    def test_comments_shown_on_detail_page(self):
        self._make_comment(body="Visible comment")
        response = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertContains(response, "Visible comment")

    def test_comment_newlines_preserved_on_detail_page(self):
        # The author's line breaks must survive to the output inside the pre-wrap container
        # (regression: HTML collapses raw newlines unless the comment-body class is applied).
        import re

        self._make_comment(body="line one\nline two")
        response = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        m = re.search(r'class="[^"]*comment-body[^"]*">(.*?)</p>', response.content.decode(), re.S)
        self.assertIsNotNone(m)
        self.assertIn("line one\nline two", m.group(1))


class CompetitionDirectionLocationLabelTests(TestCase):
    """Direction / country / region / city helper properties used by the list table."""

    def setUp(self):
        self.country = Location.add_root(name_ru="Kazakhstan", name_kk="Kazakhstan", name_en="Kazakhstan")
        self.region = self.country.add_child(name_ru="Almaty Region", name_kk="Almaty Region", name_en="Almaty Region")
        self.city = self.region.add_child(name_ru="Almaty", name_kk="Almaty", name_en="Almaty")
        self.venue = self.city.add_child(name_ru="Sokol", name_kk="Sokol", name_en="Sokol")
        self.category = DisciplineCategory.objects.create(name_ru="Road", name_en="Road")
        self.discipline = Discipline.objects.create(name_ru="Road Race", name_en="Road Race", category=self.category)

    def test_labels_for_venue_location(self):
        comp = _make_competition("Venue race", location=self.venue, disciplines=[self.discipline])
        self.assertEqual(comp.direction_label, "Road")
        self.assertEqual(comp.country_label, "Kazakhstan")
        self.assertEqual(comp.region_label, "Almaty Region")
        self.assertEqual(comp.city_label, "Almaty")

    def test_labels_for_city_location(self):
        comp = _make_competition("City race", location=self.city, disciplines=[self.discipline])
        self.assertEqual(comp.country_label, "Kazakhstan")
        self.assertEqual(comp.region_label, "Almaty Region")
        self.assertEqual(comp.city_label, "Almaty")

    def test_region_location_has_no_city(self):
        comp = _make_competition("Region race", location=self.region)
        self.assertEqual(comp.country_label, "Kazakhstan")
        self.assertEqual(comp.region_label, "Almaty Region")
        self.assertEqual(comp.city_label, "")

    def test_labels_empty_without_location_or_discipline(self):
        comp = _make_competition("Bare race")
        self.assertEqual(comp.country_label, "")
        self.assertEqual(comp.region_label, "")
        self.assertEqual(comp.city_label, "")
        self.assertEqual(comp.direction_label, "")


class CompetitionListColumnsViewTests(TestCase):
    def test_list_shows_direction_and_place_columns(self):
        country = Location.add_root(name_ru="Kazakhstan", name_kk="Kazakhstan", name_en="Kazakhstan")
        region = country.add_child(name_ru="Almaty Region", name_kk="Almaty Region", name_en="Almaty Region")
        city = region.add_child(name_ru="Almaty", name_kk="Almaty", name_en="Almaty")
        category = DisciplineCategory.objects.create(name_ru="Road", name_en="Road")
        discipline = Discipline.objects.create(name_ru="Road Race", name_en="Road Race", category=category)
        _make_competition(
            "Visible Race",
            location=city,
            disciplines=[discipline],
            # Today: the unfiltered list holds the rest of this month, which a few days ahead leaves
            # in the month's last days.
            date_start=timezone.localdate(),
        )
        response = self.client.get(in_language(reverse("calendar_list"), "en"), HTTP_ACCEPT_LANGUAGE="en")
        # Multi-valued columns are pluralized; single-valued ones stay singular.
        for header in ("Type", "Directions", "Disciplines", "Location"):
            self.assertContains(response, f"<th>{header}</th>")
        # The place is one column, from the start point out (issue #383)
        for header in ("Discipline", "Country", "Region", "City"):
            self.assertNotContains(response, f"<th>{header}</th>")
        self.assertContains(response, "Road")
        self.assertContains(
            response,
            '<span class="place-venue">Almaty</span><span class="place-sep">, </span>'
            '<span class="place-area">Almaty Region, Kazakhstan</span>',
        )


class MultiLocationFilterTests(TestCase):
    """Multi-select location filtering: union of descendants across selected nodes,
    with same-name nodes merged into one comma-joined value (issue #108)."""

    def setUp(self):
        # KZ > Almaty obl > Almaty > Venue A ; RU > Moscow obl > Moscow > Venue B
        self.kz = Location.add_root(name_ru="KZ", name_en="KZ")
        self.kz_obl = self.kz.add_child(name_ru="Almaty obl", name_en="Almaty obl")
        self.kz_city = self.kz_obl.add_child(name_ru="Almaty", name_en="Almaty")
        self.kz_venue = self.kz_city.add_child(name_ru="Venue A", name_en="Venue A")
        self.ru = Location.add_root(name_ru="RU", name_en="RU")
        self.ru_obl = self.ru.add_child(name_ru="Moscow obl", name_en="Moscow obl")
        self.ru_city = self.ru_obl.add_child(name_ru="Moscow", name_en="Moscow")
        self.ru_venue = self.ru_city.add_child(name_ru="Venue B", name_en="Venue B")
        self.comp_kz = _make_competition("KZ Race", location=self.kz_venue, date_start=datetime.date(2026, 7, 1))
        self.comp_ru = _make_competition("RU Race", location=self.ru_venue, date_start=datetime.date(2026, 7, 1))

    def test_helper_unions_descendants_of_multiple_ids(self):
        from calendar_app.views import _location_descendant_pks

        pks = _location_descendant_pks([self.kz.pk, self.ru.pk])
        self.assertIn(self.kz_venue.pk, pks)
        self.assertIn(self.ru_venue.pk, pks)

    def test_helper_splits_comma_joined_and_ignores_invalid(self):
        from calendar_app.views import _location_descendant_pks

        pks = _location_descendant_pks([f"{self.kz_obl.pk},{self.ru_obl.pk}", "not-an-int", ""])
        self.assertIn(self.kz_venue.pk, pks)
        self.assertIn(self.ru_venue.pk, pks)

    def test_events_api_filters_by_multiple_location_params(self):
        resp = self.client.get(reverse("calendar_events_api"), {"location": [self.kz.pk, self.ru.pk]})
        ids = {e["id"] for e in resp.json()}
        self.assertEqual(ids, {self.comp_kz.pk, self.comp_ru.pk})

    def test_events_api_single_country_excludes_other(self):
        resp = self.client.get(reverse("calendar_events_api"), {"location": [self.kz.pk]})
        ids = {e["id"] for e in resp.json()}
        self.assertEqual(ids, {self.comp_kz.pk})

    def test_events_api_comma_joined_value_filters_all_matching(self):
        # A merged same-name choice carries several ids as one comma-joined value.
        resp = self.client.get(reverse("calendar_events_api") + f"?location={self.kz_obl.pk},{self.ru_obl.pk}")
        ids = {e["id"] for e in resp.json()}
        self.assertEqual(ids, {self.comp_kz.pk, self.comp_ru.pk})

    def test_list_view_filters_by_multiple_locations(self):
        resp = self.client.get(
            reverse("calendar_list"),
            {"location": [self.kz.pk, self.ru.pk], "date_from": "2026-01-01", "date_to": "2026-12-31"},
        )
        self.assertContains(resp, "KZ Race")
        self.assertContains(resp, "RU Race")

    def test_list_view_single_location_excludes_other(self):
        resp = self.client.get(
            reverse("calendar_list"),
            {"location": [self.ru.pk], "date_from": "2026-01-01", "date_to": "2026-12-31"},
        )
        self.assertContains(resp, "RU Race")
        self.assertNotContains(resp, "KZ Race")

    def test_the_deepest_level_chosen_says_what_is_shown(self):
        # The filter keeps every level it ticked in the address; a country and a region of it mean
        # the region, as a city wins over its country, and a second country waits for its own.
        other_obl = self.kz.add_child(name_ru="Other obl", name_en="Other obl")
        elsewhere = other_obl.add_child(name_ru="Other", name_en="Other").add_child(name_ru="C", name_en="C")
        _make_competition("KZ Elsewhere", location=elsewhere, date_start=datetime.date(2026, 7, 1))

        def shown(*nodes):
            location = ",".join(str(node.pk) for node in nodes)
            return {e["title"] for e in self.client.get(reverse("calendar_events_api"), {"location": location}).json()}

        self.assertEqual(shown(self.kz, self.ru), {"KZ Race", "RU Race", "KZ Elsewhere"})
        self.assertEqual(shown(self.kz, self.ru, self.kz_obl), {"KZ Race"})
        self.assertEqual(shown(self.kz, self.ru, self.kz_obl, self.ru_obl), {"KZ Race", "RU Race"})

    def test_the_places_map_reads_the_deepest_level_too(self):
        from locations.models import filter_descendant_pks

        pks = filter_descendant_pks([f"{self.kz.pk},{self.ru.pk},{self.kz_obl.pk}"])
        self.assertIn(self.kz_venue.pk, pks)
        self.assertNotIn(self.ru_venue.pk, pks)
        self.assertNotIn(self.kz.pk, pks)


class MultiSelectIdFilterTests(TestCase):
    """Multi-select event-type / direction / discipline filtering (issue #108).

    Each filter accepts several ids via getlist; a value may be comma-joined (same-name
    nodes merged into one choice). Disciplines take priority over directions.
    """

    def setUp(self):
        self.race = EventType.objects.create(name_ru="Race", order=1)
        self.training = EventType.objects.create(name_ru="Training", order=2)
        self.festival = EventType.objects.create(name_ru="Festival", order=3)
        self.road = DisciplineCategory.objects.create(name_ru="Road", order=1)
        self.mtb = DisciplineCategory.objects.create(name_ru="MTB", order=2)
        self.run = DisciplineCategory.objects.create(name_ru="Run", order=3)
        self.road_disc = Discipline.objects.create(name_ru="Road Race", category=self.road, order=1)
        self.mtb_disc = Discipline.objects.create(name_ru="XCO", category=self.mtb, order=1)
        self.run_disc = Discipline.objects.create(name_ru="10k", category=self.run, order=1)
        # Same-name discipline under two categories -> merged choice carries both ids.
        self.road_relay = Discipline.objects.create(name_ru="Relay", category=self.road, order=2)
        self.mtb_relay = Discipline.objects.create(name_ru="Relay", category=self.mtb, order=2)
        d = datetime.date(2026, 9, 1)
        self.c_race_road = _make_competition(
            "Race Road", event_types=[self.race], disciplines=[self.road_disc], date_start=d
        )
        self.c_train_mtb = _make_competition(
            "Train MTB", event_types=[self.training], disciplines=[self.mtb_disc], date_start=d
        )
        self.c_fest_run = _make_competition(
            "Fest Run", event_types=[self.festival], disciplines=[self.run_disc], date_start=d
        )
        self.c_road_relay = _make_competition("Road Relay", disciplines=[self.road_relay], date_start=d)
        self.c_mtb_relay = _make_competition("MTB Relay", disciplines=[self.mtb_relay], date_start=d)

    def _api_titles(self, params):
        return {e["title"] for e in self.client.get(reverse("calendar_events_api"), params).json()}

    def _list(self, params):
        params = {**params, "date_from": "2026-09-01", "date_to": "2026-09-30"}
        return self.client.get(reverse("calendar_list"), params)

    def test_helper_parses_comma_joined_and_ignores_junk(self):
        from calendar_app.views import _parse_int_ids

        self.assertEqual(_parse_int_ids(["1,2", "3", "x", ""]), {1, 2, 3})

    def test_multiple_event_types(self):
        self.assertEqual(self._api_titles({"event_type": [self.race.pk, self.festival.pk]}), {"Race Road", "Fest Run"})

    def test_multiple_directions(self):
        titles = self._api_titles({"direction": [self.road.pk, self.mtb.pk]})
        self.assertEqual(titles, {"Race Road", "Train MTB", "Road Relay", "MTB Relay"})

    def test_multiple_disciplines(self):
        self.assertEqual(
            self._api_titles({"discipline": [self.road_disc.pk, self.run_disc.pk]}), {"Race Road", "Fest Run"}
        )

    def test_comma_joined_direction_value_filters_all(self):
        resp = self.client.get(reverse("calendar_events_api") + f"?direction={self.road.pk},{self.mtb.pk}")
        titles = {e["title"] for e in resp.json()}
        self.assertNotIn("Fest Run", titles)
        self.assertIn("Race Road", titles)
        self.assertIn("Train MTB", titles)

    def test_comma_joined_discipline_value_filters_merged_same_name(self):
        resp = self.client.get(reverse("calendar_events_api") + f"?discipline={self.road_relay.pk},{self.mtb_relay.pk}")
        self.assertEqual({e["title"] for e in resp.json()}, {"Road Relay", "MTB Relay"})

    def test_a_discipline_wins_over_a_direction_with_multi(self):
        # direction=[Road] and discipline=[XCO]: the XCO event only, on the calendar API and the list.
        self.assertEqual(
            self._api_titles({"direction": [self.road.pk], "discipline": [self.mtb_disc.pk]}),
            {"Train MTB"},
        )
        resp = self._list({"discipline_category": [self.road.pk], "discipline": [self.mtb_disc.pk]})
        self.assertContains(resp, "Train MTB")
        self.assertNotContains(resp, "Race Road")

    def test_invalid_value_is_ignored_not_emptied(self):
        titles = self._api_titles({"event_type": ["not-an-int"]})
        self.assertIn("Race Road", titles)
        self.assertIn("Train MTB", titles)

    def test_list_view_multiple_event_types(self):
        resp = self._list({"event_type": [self.race.pk, self.festival.pk]})
        self.assertContains(resp, "Race Road")
        self.assertContains(resp, "Fest Run")
        self.assertNotContains(resp, "Train MTB")

    def test_list_view_multiple_directions(self):
        resp = self._list({"discipline_category": [self.road.pk, self.run.pk]})
        self.assertContains(resp, "Race Road")
        self.assertContains(resp, "Fest Run")
        self.assertNotContains(resp, "Train MTB")

    def test_list_view_multiple_disciplines(self):
        resp = self._list({"discipline": [self.mtb_disc.pk, self.run_disc.pk]})
        self.assertContains(resp, "Train MTB")
        self.assertContains(resp, "Fest Run")
        self.assertNotContains(resp, "Race Road")


class MultiDisciplinePerCompetitionTests(TestCase):
    """A single competition can carry several disciplines (and thus directions); filters
    match if it has at least one selected discipline/direction (#multi-discipline)."""

    def setUp(self):
        self.road = DisciplineCategory.objects.create(name_ru="Road", name_en="Road", order=1)
        self.gravel = DisciplineCategory.objects.create(name_ru="Gravel", name_en="Gravel", order=2)
        self.mtb = DisciplineCategory.objects.create(name_ru="MTB", name_en="MTB", order=3)
        self.road_disc = Discipline.objects.create(name_ru="Road Race", name_en="Road Race", category=self.road)
        self.gravel_disc = Discipline.objects.create(name_ru="Gravel Race", name_en="Gravel Race", category=self.gravel)
        self.mtb_disc = Discipline.objects.create(name_ru="XCO", name_en="XCO", category=self.mtb)
        d = datetime.date(2026, 9, 1)
        # One event bound to two disciplines across two directions.
        self.multi = _make_competition(
            "Road+Gravel Fondo", disciplines=[self.road_disc, self.gravel_disc], date_start=d
        )
        self.mtb_only = _make_competition("MTB Marathon", disciplines=[self.mtb_disc], date_start=d)

    def _api_titles(self, params):
        return {e["title"] for e in self.client.get(reverse("calendar_events_api"), params).json()}

    def test_labels_join_all_disciplines_and_distinct_directions(self):
        self.assertEqual(self.multi.disciplines_label, "Road Race, Gravel Race")
        self.assertEqual(self.multi.direction_label, "Road, Gravel")

    def test_matches_when_any_discipline_selected(self):
        self.assertEqual(self._api_titles({"discipline": self.road_disc.pk}), {"Road+Gravel Fondo"})
        self.assertEqual(self._api_titles({"discipline": self.gravel_disc.pk}), {"Road+Gravel Fondo"})

    def test_matches_when_any_direction_selected(self):
        self.assertEqual(self._api_titles({"direction": self.road.pk}), {"Road+Gravel Fondo"})
        self.assertEqual(self._api_titles({"direction": self.gravel.pk}), {"Road+Gravel Fondo"})

    def test_not_matched_by_unrelated_discipline_or_direction(self):
        self.assertNotIn("Road+Gravel Fondo", self._api_titles({"discipline": self.mtb_disc.pk}))
        self.assertNotIn("Road+Gravel Fondo", self._api_titles({"direction": self.mtb.pk}))

    def test_multi_discipline_event_listed_once_per_filter(self):
        """The many-to-many join must be de-duplicated when several selected ids match."""
        titles = [
            e["title"]
            for e in self.client.get(
                reverse("calendar_events_api"),
                {"direction": [self.road.pk, self.gravel.pk]},
            ).json()
        ]
        self.assertEqual(titles.count("Road+Gravel Fondo"), 1)


class CompetitionAdminCategoryFilterTests(TestCase):
    """Wagtail admin: filtering by direction (category) must not duplicate a competition that has
    several disciplines of that category - the M2M-spanning filter needs distinct()."""

    def test_category_filter_dedups_multi_discipline_competition(self):
        from calendar_app.wagtail_hooks import CompetitionFilterSet

        cat = DisciplineCategory.objects.create(name_ru="Road")
        d1 = Discipline.objects.create(name_ru="Road Race", category=cat)
        d2 = Discipline.objects.create(name_ru="Crit", category=cat)
        comp = _make_competition("Two of one category", disciplines=[d1, d2])
        fs = CompetitionFilterSet(data={"disciplines__category": str(cat.pk)}, queryset=Competition.objects.all())
        ids = list(fs.qs.values_list("pk", flat=True))
        self.assertEqual(ids.count(comp.pk), 1)
        self.assertEqual(len(ids), len(set(ids)))

    def test_viewset_uses_the_deduping_filterset(self):
        from calendar_app.wagtail_hooks import CompetitionFilterSet, CompetitionViewSet

        self.assertIs(CompetitionViewSet.filterset_class, CompetitionFilterSet)


class CompetitionAdminListQueryTests(TestCase):
    """The Wagtail admin index queryset must prefetch the two labelled sets, so disciplines_label
    and event_type_label (both in list_display) do not issue one query per row."""

    def test_index_queryset_prefetches_the_sets_its_labels_walk(self):
        from calendar_app.wagtail_hooks import CompetitionViewSet

        cat = DisciplineCategory.objects.create(name_ru="Road")
        discs = [Discipline.objects.create(name_ru=f"D{i}", category=cat, order=i) for i in range(3)]
        for i in range(3):
            _make_competition(f"Row {i}", disciplines=discs)
        viewset = CompetitionViewSet()
        # 1 query for the competitions + 1 per prefetched set, regardless of row count (without
        # the prefetch each label would cost one query per row, i.e. 1 + 3 + 3 here).
        with self.assertNumQueries(3):
            rows = list(viewset.get_queryset(None))
            labels = [(c.disciplines_label, c.event_type_label) for c in rows]
        self.assertTrue(all(disciplines for disciplines, _types in labels))


class CalendarMapViewTests(TestCase):
    """Map view page + the 3-button calendar/list/map switcher (issue #107)."""

    def test_map_returns_200(self):
        self.assertEqual(self.client.get(reverse("calendar_map")).status_code, 200)

    def test_map_has_context(self):
        response = self.client.get(reverse("calendar_map"))
        for key in ("date_from", "date_to", "event_types_json", "categories_json", "disciplines_json"):
            self.assertIn(key, response.context)

    def test_map_has_three_view_switch_links(self):
        response = self.client.get(reverse("calendar_map"))
        for view_id in ("view-link-calendar", "view-link-list", "view-link-map"):
            self.assertContains(response, view_id)

    def test_list_and_calendar_pages_carry_the_switcher(self):
        for url_name in ("calendar", "calendar_list"):
            response = self.client.get(reverse(url_name))
            self.assertContains(response, "view-link-map")


class CalendarMapAPIViewTests(TestCase):
    """Map API: locations with coordinates that have competitions matching the filters."""

    def setUp(self):
        self.cat = DisciplineCategory.objects.create(name_ru="Road", order=1)
        self.disc = Discipline.objects.create(name_ru="Road Race", category=self.cat, order=1)
        self.event_type = EventType.objects.create(name_ru="Race", order=1)
        self.loc = Location.add_root(name_ru="Almaty", name_en="Almaty", lat="43.238949", lng="76.889709")
        self.loc_nocoords = Location.add_root(name_ru="NoCoords", name_en="NoCoords")
        self.comp = _make_competition(
            "Mapped Race",
            location=self.loc,
            disciplines=[self.disc],
            event_types=[self.event_type],
            date_start=datetime.date(2026, 7, 10),
        )
        _make_competition("Unmapped", location=self.loc_nocoords, date_start=datetime.date(2026, 7, 10))
        _make_competition("NoLoc", date_start=datetime.date(2026, 7, 10))
        _make_competition(
            "Pending",
            status=Competition.Status.PENDING_APPROVAL,
            location=self.loc,
            date_start=datetime.date(2026, 7, 10),
        )

    def _data(self, params=None):
        return self.client.get(reverse("calendar_map_api"), params or {}).json()

    def _group(self, data):
        return next(g for g in data if g["location_id"] == self.loc.pk)

    def test_only_locations_with_coords_and_approved_matches(self):
        data = self._data()
        ids = {g["location_id"] for g in data}
        self.assertIn(self.loc.pk, ids)
        self.assertNotIn(self.loc_nocoords.pk, ids)  # no coordinates
        titles = {c["title"] for c in self._group(data)["competitions"]}
        self.assertIn("Mapped Race", titles)
        self.assertNotIn("Pending", titles)  # not approved

    def test_marker_carries_coords_and_competition_link(self):
        group = self._group(self._data())
        self.assertAlmostEqual(group["lat"], 43.238949, places=5)
        self.assertAlmostEqual(group["lng"], 76.889709, places=5)
        comp = group["competitions"][0]
        self.assertIn(f"/ru/calendar/{self.comp.pk}/", comp["url"])
        self.assertEqual(comp["date_start"], "2026-07-10")

    def test_event_type_filter(self):
        other = EventType.objects.create(name_ru="Training", order=2)
        self.assertEqual(self._data({"event_type": other.pk}), [])
        self.assertTrue(self._data({"event_type": self.event_type.pk}))

    def test_direction_filter(self):
        self.assertTrue(self._data({"direction": self.cat.pk}))
        other = DisciplineCategory.objects.create(name_ru="MTB", order=2)
        self.assertEqual(self._data({"direction": other.pk}), [])

    def test_date_range_filter(self):
        self.assertEqual(self._data({"date_from": "2026-07-01", "date_to": "2026-07-05"}), [])
        self.assertTrue(self._data({"date_from": "2026-07-01", "date_to": "2026-07-31"}))

    def test_groups_multiple_competitions_at_one_location(self):
        _make_competition("Second Race", location=self.loc, date_start=datetime.date(2026, 7, 12))
        self.assertEqual(len(self._group(self._data())["competitions"]), 2)

    def test_hidden_competition_excluded_for_anonymous(self):
        _make_competition("Hidden Race", location=self.loc, is_hidden=True, date_start=datetime.date(2026, 7, 11))
        titles = {c["title"] for c in self._group(self._data())["competitions"]}
        self.assertNotIn("Hidden Race", titles)

    def test_favorite_filter(self):
        user = _make_user("mapfan@example.com", User.Role.PARTICIPANT)
        CompetitionFavorite.objects.create(user=user, competition=self.comp)
        _make_competition("Other Mapped", location=self.loc, date_start=datetime.date(2026, 7, 13))
        # Anonymous users have no favorites, so the filter yields nothing.
        self.assertEqual(self._data({"favorite": "1"}), [])
        # Signed in, only the favorited competition remains at the location.
        self.client.force_login(user)
        titles = {c["title"] for c in self._group(self._data({"favorite": "1"}))["competitions"]}
        self.assertEqual(titles, {"Mapped Race"})


class CalendarMapResolutionTests(TestCase):
    """A competition at a hidden/coordinate-less venue is shown on the calendar map at the
    nearest ancestor with coordinates, labelled with that ancestor's name (issue #113)."""

    def setUp(self):
        self.country = Location.add_root(name_ru="KZ", name_en="KZ", lat="48.000000", lng="68.000000")
        self.region = self.country.add_child(name_ru="Region", name_en="Region", lat="49.000000", lng="69.000000")
        self.city = self.region.add_child(name_ru="Almaty", name_en="Almaty", lat="43.200000", lng="76.900000")

    def _data(self, params=None):
        return self.client.get(reverse("calendar_map_api"), params or {}).json()

    def test_hidden_venue_resolves_to_city_not_its_own_coords(self):
        # The hidden venue carries its own (placeholder) coords; the marker must use the city's.
        other = self.city.add_child(
            name_ru="Other location", name_en="Other location", is_hidden=True, lat="11.111111", lng="22.222222"
        )
        _make_competition("Race", location=other, date_start=datetime.date(2026, 7, 10))
        data = self._data()
        self.assertEqual(len(data), 1)
        group = data[0]
        self.assertEqual(group["location_id"], self.city.pk)
        self.assertEqual(group["name"], "Almaty")
        self.assertAlmostEqual(group["lat"], 43.2, places=5)
        self.assertEqual({c["title"] for c in group["competitions"]}, {"Race"})

    def test_hidden_venue_falls_back_to_region_when_city_has_no_coords(self):
        city2 = self.region.add_child(name_ru="NoCoordCity", name_en="NoCoordCity")
        other = city2.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        _make_competition("R2", location=other, date_start=datetime.date(2026, 7, 10))
        groups = {g["location_id"]: g for g in self._data()}
        self.assertIn(self.region.pk, groups)
        self.assertNotIn(city2.pk, groups)
        self.assertEqual(groups[self.region.pk]["name"], "Region")

    def test_venue_with_own_coords_stays_at_venue(self):
        venue = self.city.add_child(name_ru="Velodrome", name_en="Velodrome", lat="43.300000", lng="77.000000")
        _make_competition("VRace", location=venue, date_start=datetime.date(2026, 7, 10))
        groups = {g["location_id"]: g for g in self._data()}
        self.assertIn(venue.pk, groups)
        self.assertAlmostEqual(groups[venue.pk]["lat"], 43.3, places=5)

    def test_multiple_hidden_venue_competitions_group_under_one_city_marker(self):
        other = self.city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        _make_competition("A", location=other, date_start=datetime.date(2026, 7, 10))
        _make_competition("B", location=other, date_start=datetime.date(2026, 7, 12))
        groups = {g["location_id"]: g for g in self._data()}
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[self.city.pk]["competitions"]), 2)

    def test_events_at_places_without_a_point_are_split_by_place_catch_all_first(self):
        # Made before the catch-all, so a lower id: the catch-all's events still come first.
        crossing = self.city.add_child(name_ru="Crossing", name_en="Crossing")
        catch_all = Location.get_or_create_other_location(self.city)
        _make_competition("Crossing late", location=crossing, date_start=datetime.date(2026, 7, 14))
        _make_competition("Crossing early", location=crossing, date_start=datetime.date(2026, 7, 10))
        _make_competition("Start unknown", location=catch_all, date_start=datetime.date(2026, 7, 12))
        (group,) = self._data()
        self.assertEqual(group["location_id"], self.city.pk)
        rows = [(c["place"], c["title"]) for c in group["competitions"]]
        self.assertEqual(
            rows,
            [
                (catch_all.name_ru, "Start unknown"),
                ("Crossing", "Crossing early"),
                ("Crossing", "Crossing late"),
            ],
        )

    def test_a_venue_with_its_own_point_names_no_place_in_its_own_pin(self):
        venue = self.city.add_child(name_ru="Velodrome", name_en="Velodrome", lat="43.300000", lng="77.000000")
        _make_competition("VRace", location=venue, date_start=datetime.date(2026, 7, 10))
        (group,) = self._data()
        self.assertIsNone(group["competitions"][0]["place"])

    def test_a_catch_all_drawn_at_its_region_says_which_city_it_belongs_to(self):
        town = self.region.add_child(name_ru="Town", name_en="Town")
        catch_all = Location.get_or_create_other_location(town)
        _make_competition("Town race", location=catch_all, date_start=datetime.date(2026, 7, 10))
        groups = {g["location_id"]: g for g in self._data()}
        self.assertEqual(groups[self.region.pk]["competitions"][0]["place"], f"{catch_all.name_ru} (Town)")

    def test_unresolvable_venue_is_skipped(self):
        country = Location.add_root(name_ru="NoWhere", name_en="NoWhere")
        region = country.add_child(name_ru="NR", name_en="NR")
        city = region.add_child(name_ru="NC", name_en="NC")
        other = city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        _make_competition("Ghost", location=other, date_start=datetime.date(2026, 7, 10))
        self.assertEqual(self._data(), [])

    def test_hidden_ancestor_with_coords_is_skipped(self):
        # A hidden city must never be a marker even if it carries coordinates: resolve up.
        hidden_city = self.region.add_child(
            name_ru="HiddenCity", name_en="HiddenCity", is_hidden=True, lat="50.000000", lng="50.000000"
        )
        other = hidden_city.add_child(name_ru="Other location", name_en="Other location", is_hidden=True)
        _make_competition("HRace", location=other, date_start=datetime.date(2026, 7, 10))
        groups = {g["location_id"]: g for g in self._data()}
        self.assertIn(self.region.pk, groups)
        self.assertNotIn(hidden_city.pk, groups)
        self.assertEqual(groups[self.region.pk]["name"], "Region")

    def test_deleted_location_competition_is_excluded(self):
        venue = self.city.add_child(name_ru="DeadVenue", name_en="DeadVenue", lat="43.300000", lng="77.000000")
        _make_competition("DeadRace", location=venue, date_start=datetime.date(2026, 7, 10))
        venue.is_deleted = True
        venue.save(update_fields=["is_deleted"])
        self.assertEqual(self._data(), [])


class LocationProposalInSubmitTests(TestCase):
    """Proposing a venue while submitting a competition (issue #111)."""

    def setUp(self):
        self.participant = _make_user("p_loc@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("o_loc@example.com", User.Role.ORGANIZER)
        self.country = Location.add_root(name_ru="KZ", name_en="KZ")
        self.region = self.country.add_child(name_ru="Region", name_en="Region")
        self.city = self.region.add_child(name_ru="City", name_en="City")

    def _payload(self, **kw):
        data = {
            "title_ru": "Race",
            "date_start": "2026-09-01",
            "new_venue_city": str(self.city.pk),
            "new_venue_name": "Proposed Venue",
        }
        data.update(kw)
        return data

    def test_participant_proposes_pending_venue_used_by_competition(self):
        self.client.force_login(self.participant)
        self.client.post(reverse("calendar_submit"), self._payload())
        comp = Competition.objects.get(title_ru="Race")
        self.assertIsNotNone(comp.location)
        self.assertEqual(comp.location.name_ru, "Proposed Venue")
        self.assertTrue(comp.location.is_pending)
        self.assertEqual(comp.location.proposal.submitted_by, self.participant)
        self.assertEqual(comp.status, Competition.Status.PENDING_APPROVAL)

    def test_organizer_proposed_venue_is_approved(self):
        self.client.force_login(self.organizer)
        self.client.post(reverse("calendar_submit"), self._payload(title_ru="OrgRace", new_venue_name="Org Venue"))
        comp = Competition.objects.get(title_ru="OrgRace")
        self.assertEqual(comp.location.name_ru, "Org Venue")
        self.assertFalse(comp.location.is_pending)

    def test_a_new_venue_takes_its_name_in_each_language(self):
        self.client.force_login(self.participant)
        self.client.post(
            reverse("calendar_submit"),
            self._payload(new_venue_name="Park RU", new_venue_name_kk="Park KK", new_venue_name_en="Park EN"),
        )
        venue = Competition.objects.get(title_ru="Race").location
        self.assertEqual((venue.name_ru, venue.name_kk, venue.name_en), ("Park RU", "Park KK", "Park EN"))

    def test_a_language_left_empty_stays_empty_and_reads_as_the_default(self):
        # Copying the Russian name in would hide that the translation is missing.
        self.client.force_login(self.participant)
        self.client.post(reverse("calendar_submit"), self._payload(new_venue_name="Park RU"))
        venue = Competition.objects.get(title_ru="Race").location
        self.assertEqual((venue.name_kk, venue.name_en), ("", ""))
        with translation_override("kk"):
            self.assertEqual(Location.objects.get(pk=venue.pk).name, "Park RU")

    def test_a_new_venue_named_only_in_another_language_asks_for_its_russian_name(self):
        self.client.force_login(self.participant)
        response = self.client.post(
            reverse("calendar_submit"), self._payload(new_venue_name="", new_venue_name_en="Park EN")
        )
        self.assertFalse(Competition.objects.filter(title_ru="Race").exists())
        with translation_override("ru"):
            refusal = gettext("The new venue needs its name in Russian.")
        self.assertIn(refusal, response.context["form"].non_field_errors())
        self.assertFalse(Location.objects.filter(name_en="Park EN").exists())

    def test_a_new_venue_s_point_is_on_the_globe_and_whole(self):
        self.client.force_login(self.participant)
        with translation_override("ru"):
            both = gettext("Give both the latitude and the longitude, or neither.")
        for point in ({"new_venue_lat": "999", "new_venue_lng": "10"}, {"new_venue_lat": "43.2"}):
            with self.subTest(point=point):
                response = self.client.post(reverse("calendar_submit"), self._payload(**point))
                self.assertFalse(Competition.objects.filter(title_ru="Race").exists())
                form = response.context["form"]
                if "new_venue_lng" not in point:
                    self.assertIn(both, form.non_field_errors())
                else:
                    self.assertIn("new_venue_lat", form.errors)
        self.assertFalse(Location.objects.filter(name_ru="Proposed Venue").exists())

    def test_approving_competition_auto_approves_location(self):
        self.client.force_login(self.participant)
        self.client.post(reverse("calendar_submit"), self._payload(new_venue_name="Auto Venue"))
        comp = Competition.objects.get(title_ru="Race")
        self.assertTrue(comp.location.is_pending)
        comp.approve(reviewer=self.organizer)
        comp.location.refresh_from_db()
        self.assertFalse(comp.location.is_pending)

    def test_existing_venue_used_when_no_proposal(self):
        venue = self.city.add_child(name_ru="Existing", name_en="Existing")
        self.client.force_login(self.participant)
        self.client.post(
            reverse("calendar_submit"),
            {"title_ru": "Plain", "date_start": "2026-09-01", "location": str(venue.pk)},
        )
        comp = Competition.objects.get(title_ru="Plain")
        self.assertEqual(comp.location.pk, venue.pk)

    def test_forged_post_cannot_use_other_users_pending_location(self):
        other = _make_user("forger_owner@example.com", User.Role.PARTICIPANT)
        pending = Location.propose_venue(self.city, "Other Pending", submitted_by=other)
        self.client.force_login(self.participant)
        resp = self.client.post(
            reverse("calendar_submit"),
            {"title_ru": "Forge", "date_start": "2026-09-01", "location": str(pending.pk)},
        )
        self.assertEqual(resp.status_code, 200)  # re-rendered with a form error
        self.assertFalse(Competition.objects.filter(title_ru="Forge").exists())

    def test_can_use_own_pending_location(self):
        pending = Location.propose_venue(self.city, "Mine", submitted_by=self.participant)
        self.client.force_login(self.participant)
        self.client.post(
            reverse("calendar_submit"),
            {"title_ru": "MineRace", "date_start": "2026-09-01", "location": str(pending.pk)},
        )
        self.assertEqual(Competition.objects.get(title_ru="MineRace").location_id, pending.pk)

    def test_forged_post_rejects_structural_location(self):
        # A competition must point at a venue, not a city/region/country (depth 3 here).
        self.client.force_login(self.participant)
        resp = self.client.post(
            reverse("calendar_submit"),
            {"title_ru": "Struct", "date_start": "2026-09-01", "location": str(self.city.pk)},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Competition.objects.filter(title_ru="Struct").exists())

    def test_forged_post_rejects_non_city_new_venue_parent(self):
        self.client.force_login(self.participant)
        resp = self.client.post(
            reverse("calendar_submit"),
            {
                "title_ru": "BadCity",
                "date_start": "2026-09-01",
                "new_venue_city": str(self.country.pk),  # depth 1, not a city
                "new_venue_name": "X",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Competition.objects.filter(title_ru="BadCity").exists())


class SubmitCompetitionScenariosTests(TestCase):
    """Dense coverage of competition creation - a core flow with many parameters. In
    particular submitting must never 500 when a city's venue paths have drifted from sort
    order, which used to crash the propose-a-new-venue path (#118)."""

    def setUp(self):
        self.participant = _make_user("p_sub@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("o_sub@example.com", User.Role.ORGANIZER)
        self.cat = DisciplineCategory.objects.create(name_ru="Road", order=1)
        self.disc = Discipline.objects.create(name_ru="Road Race", category=self.cat, order=1)
        self.event_type = EventType.objects.create(name_ru="Race", order=1)
        self.country = Location.add_root(name_ru="KZ", name_en="KZ")
        self.region = self.country.add_child(name_ru="Region", name_en="Region")
        self.city = self.region.add_child(name_ru="City", name_en="City")
        self.venue = self.city.add_child(name_ru="Velodrome", name_en="Velodrome", lat="43.200000", lng="76.900000")
        self.url = reverse("calendar_submit")

    def _payload(self, **kw):
        data = {"title_ru": "Race", "date_start": "2026-09-01"}
        data.update(kw)
        return data

    def _desync_city(self):
        """Rename the city's first venue so its path order no longer matches sort order."""
        first = self.city.get_children().order_by("path").first()
        first.name = first.name_ru = "ZZZ Renamed"
        first.save()
        self.city.refresh_from_db()

    # --- existing-venue selection ---
    def test_organizer_existing_venue_is_approved(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(self.url, self._payload(title_ru="V1", location=str(self.venue.pk)))
        self.assertEqual(resp.status_code, 302)
        comp = Competition.objects.get(title_ru="V1")
        self.assertEqual(comp.location.pk, self.venue.pk)
        self.assertEqual(comp.status, Competition.Status.APPROVED)

    def test_participant_existing_venue_is_pending(self):
        self.client.force_login(self.participant)
        self.client.post(self.url, self._payload(title_ru="V2", location=str(self.venue.pk)))
        self.assertEqual(Competition.objects.get(title_ru="V2").status, Competition.Status.PENDING_APPROVAL)

    def test_hidden_fallback_venue_is_accepted(self):
        hidden = Location.get_or_create_other_location(self.city)
        self.client.force_login(self.organizer)
        self.client.post(self.url, self._payload(title_ru="V3", location=str(hidden.pk)))
        self.assertEqual(Competition.objects.get(title_ru="V3").location.pk, hidden.pk)

    # --- propose a new venue ---
    def test_participant_proposes_pending_venue(self):
        self.client.force_login(self.participant)
        self.client.post(
            self.url, self._payload(title_ru="V4", new_venue_city=str(self.city.pk), new_venue_name="New Spot")
        )
        comp = Competition.objects.get(title_ru="V4")
        self.assertEqual(comp.location.name_ru, "New Spot")
        self.assertTrue(comp.location.is_pending)

    def test_organizer_proposes_approved_venue_with_coords(self):
        self.client.force_login(self.organizer)
        self.client.post(
            self.url,
            self._payload(
                title_ru="V5",
                new_venue_city=str(self.city.pk),
                new_venue_name="Org Spot",
                new_venue_lat="43.100000",
                new_venue_lng="76.800000",
            ),
        )
        comp = Competition.objects.get(title_ru="V5")
        self.assertFalse(comp.location.is_pending)
        self.assertEqual(str(comp.location.lat), "43.100000")

    # --- regression: a desynced city must not 500 ---
    def test_propose_new_venue_into_desynced_city_does_not_500(self):
        self._desync_city()
        self.client.force_login(self.participant)
        resp = self.client.post(
            self.url, self._payload(title_ru="V6", new_venue_city=str(self.city.pk), new_venue_name="After Rename")
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Competition.objects.filter(title_ru="V6").exists())

    def test_existing_venue_in_desynced_city_does_not_500(self):
        self._desync_city()
        self.client.force_login(self.organizer)
        resp = self.client.post(self.url, self._payload(title_ru="V7", location=str(self.venue.pk)))
        self.assertEqual(resp.status_code, 302)

    def test_propose_into_city_with_many_venues_does_not_500(self):
        for i in range(6):
            self.city.add_child(name_ru=f"v{i}", name_en=f"v{i}", sort_order=0)
        self._desync_city()
        self.client.force_login(self.organizer)
        resp = self.client.post(
            self.url, self._payload(title_ru="V8", new_venue_city=str(self.city.pk), new_venue_name="Crowded")
        )
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Competition.objects.filter(title_ru="V8").exists())

    def test_two_successive_proposals_into_same_city(self):
        self.client.force_login(self.organizer)
        self.client.post(
            self.url, self._payload(title_ru="V9a", new_venue_city=str(self.city.pk), new_venue_name="First")
        )
        self.client.post(
            self.url, self._payload(title_ru="V9b", new_venue_city=str(self.city.pk), new_venue_name="Second")
        )
        self.assertTrue(Competition.objects.filter(title_ru="V9a").exists())
        self.assertTrue(Competition.objects.filter(title_ru="V9b").exists())

    # --- varied parameters ---
    def test_full_details_with_date_end_discipline_and_urls(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(
            self.url,
            self._payload(
                title_ru="V10",
                title_en="V10en",
                date_start="2026-09-01",
                date_end="2026-09-03",
                disciplines=[str(self.disc.pk)],
                event_types=[str(self.event_type.pk)],
                description_ru="Some description",
                url_announcement="https://example.com/a",
                url_results="https://example.com/r",
                location=str(self.venue.pk),
            ),
        )
        self.assertEqual(resp.status_code, 302)
        comp = Competition.objects.get(title_ru="V10")
        self.assertEqual(comp.date_end, datetime.date(2026, 9, 3))
        self.assertEqual(list(comp.disciplines.values_list("pk", flat=True)), [self.disc.pk])
        self.assertEqual(list(comp.event_types.values_list("pk", flat=True)), [self.event_type.pk])

    def test_multiple_disciplines_are_saved(self):
        self.client.force_login(self.organizer)
        other = Discipline.objects.create(name_ru="Gravel", category=self.cat, order=2)
        resp = self.client.post(
            self.url,
            self._payload(
                title_ru="V-multi",
                disciplines=[str(self.disc.pk), str(other.pk)],
                location=str(self.venue.pk),
            ),
        )
        self.assertEqual(resp.status_code, 302)
        comp = Competition.objects.get(title_ru="V-multi")
        self.assertEqual(set(comp.disciplines.values_list("pk", flat=True)), {self.disc.pk, other.pk})

    def test_without_date_end(self):
        self.client.force_login(self.organizer)
        self.client.post(self.url, self._payload(title_ru="V11", location=str(self.venue.pk)))
        self.assertIsNone(Competition.objects.get(title_ru="V11").date_end)

    def test_missing_title_returns_form_not_500(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(self.url, self._payload(title_ru="", location=str(self.venue.pk)))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Competition.objects.filter(location=self.venue).exists())

    def test_missing_date_returns_form_not_500(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(self.url, {"title_ru": "NoDate", "location": str(self.venue.pk)})
        self.assertEqual(resp.status_code, 200)

    def test_end_before_start_returns_form_not_500(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(
            self.url,
            self._payload(title_ru="V12", date_start="2026-09-05", date_end="2026-09-01", location=str(self.venue.pk)),
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Competition.objects.filter(title_ru="V12").exists())

    def test_a_day_whose_year_can_only_be_a_slip_is_refused_under_its_field(self):
        """ "10 01 26" typed into the browser's date field is the year 0026: published, it stretched the year picker of
        the calendar to two thousand years; a day of the year 9999 broke the subscription."""
        self.client.force_login(self.organizer)
        ahead = timezone.localdate() + datetime.timedelta(days=4 * 366)
        for field in ("date_start", "date_end"):
            for slip in ("0026-01-10", "1899-12-31", "2206-05-01", "9999-12-31"):
                with self.subTest(field=field, slip=slip):
                    days = {"date_start": "0026-01-01" if slip < "1900" else str(ahead), field: slip}
                    resp = self.client.post(self.url, self._payload(title_ru="Slip", **days))
                    self.assertIn(field, resp.context["form"].errors)
        self.assertFalse(Competition.objects.filter(title_ru="Slip").exists())
        for day in ("2000-06-18", str(ahead)):  # old results are published too
            self.assertEqual(self.client.post(self.url, self._payload(title_ru=day, date_start=day)).status_code, 302)

    def test_new_venue_without_city_is_ignored_not_500(self):
        # A venue name with no city is silently ignored (no venue created), but must not 500.
        self.client.force_login(self.organizer)
        resp = self.client.post(self.url, self._payload(title_ru="V13", new_venue_name="Orphan"))
        self.assertIn(resp.status_code, (200, 302))
        self.assertFalse(Location.objects.filter(name_ru="Orphan").exists())


class LocationDataVisibilityTests(TestCase):
    """Pending locations are visible only to their proposer (issue #111)."""

    def setUp(self):
        self.user = _make_user("viz@example.com", User.Role.PARTICIPANT)
        self.other = _make_user("other_viz@example.com", User.Role.PARTICIPANT)
        country = Location.add_root(name_ru="KZ", name_en="KZ")
        region = country.add_child(name_ru="Region", name_en="Region")
        self.city = region.add_child(name_ru="City", name_en="City")
        self.approved = Location.propose_venue(self.city, "Approved Venue", submitted_by=self.user, approved=True)
        self.pending = Location.propose_venue(self.city, "Pending Venue", submitted_by=self.user)

    def test_approved_visible_without_user(self):
        from calendar_app.views import _get_locations_data

        pks = {loc["pk"] for loc in _get_locations_data()}
        self.assertIn(self.approved.pk, pks)
        self.assertNotIn(self.pending.pk, pks)

    def test_own_pending_visible_to_submitter(self):
        from calendar_app.views import _get_locations_data

        pks = {loc["pk"] for loc in _get_locations_data(self.user)}
        self.assertIn(self.pending.pk, pks)

    def test_pending_not_visible_to_other_user(self):
        from calendar_app.views import _get_locations_data

        pks = {loc["pk"] for loc in _get_locations_data(self.other)}
        self.assertNotIn(self.pending.pk, pks)


class ModerationPendingLocationsTests(TestCase):
    def setUp(self):
        self.admin = _make_user("modadmin@example.com", User.Role.ADMIN)
        self.organizer = _make_user("modorg@example.com", User.Role.ORGANIZER)
        country = Location.add_root(name_ru="KZ", name_en="KZ")
        region = country.add_child(name_ru="Region", name_en="Region")
        city = region.add_child(name_ru="City", name_en="City")
        self.pending = Location.propose_venue(city, "Pending Venue", submitted_by=self.organizer)

    def test_admin_sees_pending_locations(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("calendar_moderate"))
        self.assertIn("pending_locations", resp.context)
        self.assertIn(self.pending, list(resp.context["pending_locations"]))

    def test_organizer_does_not_see_pending_locations(self):
        self.client.force_login(self.organizer)
        resp = self.client.get(reverse("calendar_moderate"))
        self.assertIsNone(resp.context.get("pending_locations"))

    def test_rejecting_a_venue_and_a_city_ask_different_questions(self):
        region = self.pending.get_parent().get_parent()
        city = region.add_child(name_ru="Pending City", name_en="Pending City")
        LocationProposal.objects.create(location=city, submitted_by=self.organizer)
        self.client.force_login(self.admin)
        page = self.client.get(in_language(reverse("calendar_moderate"), "en")).content.decode()

        def question(location):
            action = in_language(reverse("location_reject", args=[location.pk]), "en")
            return re.search(rf'action="{action}"[^>]*onsubmit="([^"]*)"', page).group(1)

        self.assertIn("Reject this venue?", question(self.pending))
        self.assertIn("Reject this place?", question(city))


class CompetitionRichDescriptionTests(TestCase):
    def setUp(self):
        self.organizer = _make_user("rt_org@example.com", User.Role.ORGANIZER)

    def test_vendored_quill_ships_its_license(self):
        # Quill is BSD-3-Clause; vendoring it requires shipping its license/notice.
        from pathlib import Path

        from django.contrib.staticfiles import finders

        path = finders.find("calendar_app/vendor/quill/LICENSE")
        self.assertIsNotNone(path, "vendored Quill LICENSE is missing")
        text = Path(path).read_text(encoding="utf-8")
        self.assertIn("BSD 3-Clause", text)
        self.assertIn("Quill", text)

    def test_submit_page_ships_local_quill_editor(self):
        self.client.force_login(self.organizer)
        resp = self.client.get(reverse("calendar_submit"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "vendor/quill/quill.snow.css")
        self.assertContains(resp, "vendor/quill/quill.min.js")
        self.assertNotContains(resp, "cdn.quilljs.com")  # vendored locally, not a CDN
        for loc in ("ru", "kk", "en"):
            self.assertContains(resp, f'id="quill-desc-{loc}"')
            self.assertContains(resp, f'id="init-desc-{loc}"')

    def test_edit_page_ships_local_quill_editor(self):
        comp = _make_competition(title="Editable", description_ru="<p>hi</p>", submitted_by=self.organizer)
        self.client.force_login(self.organizer)
        resp = self.client.get(reverse("competition_edit", args=[comp.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "vendor/quill/quill.min.js")
        self.assertContains(resp, 'id="quill-desc-ru"')

    def test_submit_sanitizes_description(self):
        self.client.force_login(self.organizer)
        html = (
            "<p>Hi <strong>x</strong></p>"
            '<a href="https://x.com">l</a>'
            '<img src="https://x.com/i.png" alt="a">'
            "<script>alert(1)</script>"
        )
        self.client.post(
            reverse("calendar_submit"),
            {"title_ru": "RT Race", "date_start": "2026-09-01", "description_ru": html},
        )
        comp = Competition.objects.get(title_ru="RT Race")
        self.assertIn("<strong>x</strong>", comp.description_ru)
        self.assertIn('href="https://x.com"', comp.description_ru)
        self.assertIn('target="_blank"', comp.description_ru)
        self.assertIn("<img", comp.description_ru)  # images allowed for competitions
        self.assertNotIn("<script", comp.description_ru)

    def test_detail_renders_description_as_html(self):
        # Competition.save() sanitizes (which also normalises <a> attribute order).
        comp = _make_competition(
            title="RT Detail",
            description_ru='<p>see <a href="https://x.com">link</a></p>',
        )
        resp = self.client.get(reverse("competition_detail", args=[comp.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '<a href="https://x.com" rel="noopener" target="_blank">link</a>')
        self.assertNotContains(resp, "&lt;p&gt;")  # rendered as HTML, not escaped

    def test_submit_rejects_oversized_description(self):
        from cycling_site.richtext import MAX_RICH_TEXT_LENGTH

        self.client.force_login(self.organizer)
        resp = self.client.post(
            reverse("calendar_submit"),
            {
                "title_ru": "Too Big",
                "date_start": "2026-09-01",
                "description_ru": "a" * (MAX_RICH_TEXT_LENGTH + 1),
            },
        )
        self.assertEqual(resp.status_code, 200)  # re-rendered with errors, not redirected
        self.assertFalse(Competition.objects.filter(title_ru="Too Big").exists())

    def test_a_language_left_empty_in_the_editor_falls_back_to_the_one_written(self):
        comp = Competition.objects.create(
            title_ru="Rus",
            date_start=datetime.date.today() + datetime.timedelta(days=5),
            status=Competition.Status.APPROVED,
            description_ru="<p>Written</p>",
            description_kk="<p><br></p>",
            description_en="<p><br/></p>",
        )
        comp.refresh_from_db()
        self.assertEqual((comp.description_kk, comp.description_en), ("", ""))
        for language in ("kk", "en"):
            self.assertContains(self.client.get(in_language(comp.get_absolute_url(), language)), "<p>Written</p>")

    def test_model_save_sanitizes_description(self):
        # Sanitization is centralized in Competition.save(), so every write path -- including
        # Django admin and the Wagtail snippet, which both persist via the model -- is covered.
        comp = Competition.objects.create(
            title_ru="Model Save",
            date_start=datetime.date(2026, 9, 1),
            description_ru="<p>ok</p><script>alert(1)</script>",
            description_en='<a href="javascript:alert(1)">x</a>',
        )
        comp.refresh_from_db()
        self.assertIn("<p>ok</p>", comp.description_ru)
        self.assertNotIn("<script", comp.description_ru)
        self.assertNotIn("javascript:", comp.description_en)

    def test_save_does_not_leak_translation_across_active_locales(self):
        # Regression: save() must not copy one language's body into an empty translation
        # under a non-default active UI locale (modeltranslation canonical-fallback footgun).
        from django.utils import translation

        for active in ("ru", "kk", "en"):
            with translation.override(active):
                comp = Competition.objects.create(
                    title_ru=f"Iso {active}",
                    date_start=datetime.date(2026, 9, 1),
                    description_ru="<p>RU body</p><script>x</script>",
                )
            comp.refresh_from_db()
            self.assertIn("<p>RU body</p>", comp.description_ru)
            self.assertNotIn("<script", comp.description_ru)
            self.assertFalse(comp.description_kk, f"kk leaked under active={active}")
            self.assertFalse(comp.description_en, f"en leaked under active={active}")
            self.assertNotIn("<script", comp.__dict__.get("description") or "")

    def test_admin_save_model_sanitizes_description(self):
        from django.contrib.admin.sites import AdminSite

        from calendar_app.admin import CompetitionAdmin

        obj = Competition(
            title_ru="Admin Race",
            date_start=datetime.date(2026, 9, 1),
            description_ru="<p>fine</p><script>alert(1)</script>",
        )
        CompetitionAdmin(Competition, AdminSite()).save_model(None, obj, None, False)
        obj.refresh_from_db()
        self.assertIn("<p>fine</p>", obj.description_ru)
        self.assertNotIn("<script", obj.description_ru)

    def test_migration_converts_plaintext_descriptions(self):
        import importlib

        from django.apps import apps as django_apps

        # Plant the historical value with .update() to bypass Competition.save()'s
        # sanitizer -- the migration runs against rows written before that sanitizer
        # existed. Use a non-default locale: the canonical ``description`` is a
        # modeltranslation alias for the default language (ru) on the real model, so
        # iterating both would convert ru twice here. In a real migration the historical
        # model has independent columns, so each is converted exactly once.
        comp = _make_competition(title="Mig")
        Competition.objects.filter(pk=comp.pk).update(description_en="Plain text https://x.com line")
        mig = importlib.import_module("calendar_app.migrations.0013_descriptions_to_html")
        mig.descriptions_to_html(django_apps, None)
        comp.refresh_from_db()
        self.assertIn('href="https://x.com"', comp.description_en)
        self.assertIn("<p>", comp.description_en)

    def test_migration_escapes_html_no_passthrough(self):
        # Historical values that happen to contain HTML must be escaped, never passed
        # through raw (which would become stored XSS once rendered with |safe). Plant the
        # raw value with .update() to bypass the save()-time sanitizer (see above).
        import importlib

        from django.apps import apps as django_apps

        comp = _make_competition(title="Mig2")
        Competition.objects.filter(pk=comp.pk).update(description_en="<script>alert(1)</script>")
        mig = importlib.import_module("calendar_app.migrations.0013_descriptions_to_html")
        mig.descriptions_to_html(django_apps, None)
        comp.refresh_from_db()
        self.assertNotIn("<script>", comp.description_en)
        self.assertIn("&lt;script&gt;", comp.description_en)


class StoredRichTextCommentsMigrationTests(TestCase):
    """Rich text saved before the sanitizer dropped comments and CDATA loses them once (migration 0044)."""

    def setUp(self):
        import importlib

        from django.db import connection
        from django.db.migrations.loader import MigrationLoader

        name = "0044_drop_comments_and_cdata_from_rich_text"
        # The models as the migration meets them: plain columns, with no save()-time sanitizer and no
        # modeltranslation alias in place of "description" or "body".
        self.apps = MigrationLoader(connection).project_state(("calendar_app", name)).apps
        self.migration = importlib.import_module(f"calendar_app.migrations.{name}")

    def test_a_handler_hidden_in_a_comment_or_cdata_is_dropped_from_stored_rich_text(self):
        from home.models import HomeCard
        from knowledge.models import KnowledgeArticle
        from news.models import NewsArticle

        payloads = (
            "<p>kept</p><![CDATA[><img src=x onerror=alert(1)>]]>",
            "<p>kept</p><!--><img src=x onerror=alert(1)>-->",
            # An older html.parser (3.13.0's) stored "<![if x>y <img ...>]>" as a declaration, which bs4
            # writes with "<?".
            "<p>kept</p><?if x>y <img src=x onerror=alert(1)>?>",
        )
        # Every column the migration is to clean, written out rather than read from it.
        rows = {
            ("calendar_app", "Competition", _make_competition(title="Old").pk): (
                "description",
                "description_ru",
                "description_kk",
                "description_en",
            ),
            ("news", "NewsArticle", NewsArticle.objects.create(title_ru="Old").pk): (
                "body",
                "body_ru",
                "body_kk",
                "body_en",
            ),
            ("knowledge", "KnowledgeArticle", KnowledgeArticle.objects.create(title="Old", locale="ru").pk): ("body",),
            ("home", "HomeCard", HomeCard.objects.create(title_ru="Old").pk): ("body", "body_ru", "body_kk", "body_en"),
        }
        columns = [(row, field) for row, fields in rows.items() for field in fields]
        for n, ((app_label, model_name, pk), field) in enumerate(columns):
            self.apps.get_model(app_label, model_name).objects.filter(pk=pk).update(**{field: payloads[n % 3]})

        self.migration.drop_comments_and_cdata(self.apps, None)

        for (app_label, model_name, pk), field in columns:
            value = getattr(self.apps.get_model(app_label, model_name).objects.get(pk=pk), field)
            with self.subTest(model=model_name, field=field):
                self.assertNotIn("onerror", value)
                self.assertTrue(value.startswith("<p>kept</p>"))

    def test_a_stored_text_holding_no_comment_keeps_its_bytes(self):
        from cycling_site.sanitize import sanitize_rich_html

        # An older save wrote the quotes and the link's rel otherwise than the sanitizer does now.
        older = (
            '<p>&quot;Tau&quot; <a target="_blank" rel="noopener noreferrer nofollow" href="https://t.me/x">x</a></p>'
        )
        self.assertNotEqual(sanitize_rich_html(older, allow_img=True), older)
        competition = self.apps.get_model("calendar_app", "Competition")
        pk = _make_competition(title="Older").pk
        competition.objects.filter(pk=pk).update(description_en=older)

        self.migration.drop_comments_and_cdata(self.apps, None)

        self.assertEqual(competition.objects.get(pk=pk).description_en, older)


class LocationsDataOrderingTests(TestCase):
    """_get_locations_data feeds the cascade filters, so hidden / coordinate-less nodes must
    come last in its output (the filters preserve this order when building options)."""

    def test_get_locations_data_orders_hidden_and_coordless_last(self):
        from calendar_app.views import _get_locations_data

        Location.add_root(name="A", name_ru="A", name_en="A", lat="43.000000", lng="76.000000")
        Location.add_root(name="Hidden", name_ru="Hidden", is_hidden=True, lat="44.0", lng="77.0")
        Location.add_root(name="NoCoords", name_ru="NoCoords", name_en="NoCoords")
        created = {"A", "NoCoords", "Hidden"}
        names = [r["name_ru"] for r in _get_locations_data() if r["name_ru"] in created]
        self.assertEqual(names, ["A", "NoCoords", "Hidden"])


class CompetitionDisciplinesMigrationTests(TestCase):
    """0014 turned the single discipline FK into the disciplines set, and must refuse to reverse
    when collapsing several disciplines back into one column would drop data.

    What can still be exercised is the refusal, and only that. The forward copy reads
    ``competition.discipline_id``, a column 0014 itself removed, so it cannot run against today's
    models at all -- and driving it through MigrationExecutor instead is what this file has twice
    had to stop doing: rolling an app back and forward in-process truncates every table, seeded
    rows included, and whatever runs next on the same xdist worker starts from an emptied database.
    That cost the locations concurrency tests on CI while passing everywhere else.

    The guard below runs before the reverse touches that column, so it is reachable; the copy
    itself is left to the migration's own history.
    """

    APP = "calendar_app"

    def _reverse(self):
        import importlib

        from django.apps import apps

        module = importlib.import_module(f"{self.APP}.migrations.0014_competition_disciplines")
        module.copy_disciplines_to_discipline(apps, None)

    def test_reversing_is_refused_when_a_competition_has_several_disciplines(self):
        category = DisciplineCategory.objects.create(name="Road")
        first = Discipline.objects.create(name="Road Race", category=category)
        second = Discipline.objects.create(name="Gravel", category=category)
        comp = _make_competition("Two disciplines", disciplines=[first, second])
        with self.assertRaises(RuntimeError) as caught:
            self._reverse()
        self.assertIn(str(comp.pk), str(caught.exception))

    def test_the_refusal_names_every_competition_that_would_lose_a_discipline(self):
        """A reviewer needs to know which races to look at, not just that something was wrong."""
        category = DisciplineCategory.objects.create(name="Road")
        pair = [
            Discipline.objects.create(name="Road Race", category=category),
            Discipline.objects.create(name="Gravel", category=category),
        ]
        first = _make_competition("First", disciplines=pair)
        second = _make_competition("Second", disciplines=pair)
        _make_competition("Only one", disciplines=pair[:1])
        with self.assertRaises(RuntimeError) as caught:
            self._reverse()
        message = str(caught.exception)
        self.assertIn(str(first.pk), message)
        self.assertIn(str(second.pk), message)


class OtherAndMtbDisciplineMigrationTests(TestCase):
    """0016 qualifies each generic "Other" discipline with its direction and adds the two missing
    Mountain Bike formats. Assertions use ASCII (name_en) so the test file stays non-Cyrillic.

    The migration functions are called against the real registry rather than driven through
    MigrationExecutor -- see RegistrationDeadlineMigrationTests for why that matters on CI.
    """

    APP = "calendar_app"
    MTB_FORMATS = ("Individual Time Trial (MTB)", "Hill Climb (MTB)")

    def _migration(self):
        import importlib

        return importlib.import_module(f"{self.APP}.migrations.0016_qualify_other_and_add_mtb_disciplines")

    def _registry(self):
        from django.apps import apps

        return apps

    def _mtb(self):
        return DisciplineCategory.objects.get(name_en="Mountain Bike")

    def test_a_generic_discipline_takes_its_direction_in_every_locale(self):
        cat = DisciplineCategory.objects.create(
            name="DirRU", name_ru="DirRU", name_kk="DirKK", name_en="DirEN", order=99
        )
        generic = Discipline.objects.create(
            name="GenRU", name_ru="GenRU", name_kk="GenKK", name_en="Other", category=cat, order=99
        )
        self._migration().qualify_other_disciplines(self._registry(), None)
        generic.refresh_from_db()
        self.assertEqual(generic.name_en, "Other (DirEN)")
        self.assertEqual(generic.name_ru, "GenRU (DirRU)")
        self.assertEqual(generic.name_kk, "GenKK (DirKK)")
        self.assertEqual(generic.name, "GenRU (DirRU)", "the base column follows the Russian name")
        self.assertFalse(Discipline.objects.filter(name_en="Other").exists(), "no bare generic name may survive")

    def test_the_mountain_bike_formats_are_there_in_every_locale(self):
        for name_en in self.MTB_FORMATS:
            with self.subTest(name=name_en):
                discipline = Discipline.objects.filter(name_en=name_en, category__name_en="Mountain Bike").first()
                self.assertIsNotNone(discipline, f"migration 0016 should have added {name_en}")
                self.assertTrue(discipline.name_ru and discipline.name_kk, f"{name_en} misses a locale")

    def test_adding_them_again_creates_no_second_copy(self):
        """Migrations get replayed on restored backups, so a second run must be a no-op."""
        self._migration().add_mtb_disciplines(self._registry(), None)
        for name_en in self.MTB_FORMATS:
            with self.subTest(name=name_en):
                self.assertEqual(
                    Discipline.objects.filter(name_en=name_en, category__name_en="Mountain Bike").count(), 1
                )

    def test_removing_them_is_refused_while_a_competition_uses_one(self):
        """A rollback must never silently drop a discipline a race is filed under."""
        itt = Discipline.objects.get(name_en="Individual Time Trial (MTB)", category__name_en="Mountain Bike")
        comp = _make_competition("Race", disciplines=[itt])
        with self.assertRaises(RuntimeError):
            self._migration().remove_mtb_disciplines(self._registry(), None)
        self.assertTrue(Discipline.objects.filter(pk=itt.pk).exists())
        self.assertEqual(list(comp.disciplines.values_list("pk", flat=True)), [itt.pk])

    def test_removing_them_is_allowed_while_nothing_uses_them(self):
        self._migration().remove_mtb_disciplines(self._registry(), None)
        self.assertFalse(
            Discipline.objects.filter(category__name_en="Mountain Bike", name_en__in=self.MTB_FORMATS).exists()
        )

    def test_the_reverse_leaves_a_discipline_added_afterwards_untouched(self):
        """It strips only the names its own forward step produced, matched category and all."""
        custom = Discipline.objects.create(
            name="Other (Custom)",
            name_ru="Other (Custom)",
            name_kk="Other (Custom)",
            name_en="Other (Custom)",
            category=self._mtb(),
            order=80,
        )
        self._migration().strip_direction_suffix(self._registry(), None)
        custom.refresh_from_db()
        self.assertEqual(custom.name_en, "Other (Custom)")

    def test_the_reverse_does_strip_what_the_forward_step_wrote(self):
        """The pair has to round-trip, or the guard above would be passing for the wrong reason."""
        cat = DisciplineCategory.objects.create(
            name="DirRU", name_ru="DirRU", name_kk="DirKK", name_en="DirEN", order=98
        )
        generic = Discipline.objects.create(
            name="GenRU", name_ru="GenRU", name_kk="GenKK", name_en="Other", category=cat, order=98
        )
        migration = self._migration()
        migration.qualify_other_disciplines(self._registry(), None)
        migration.strip_direction_suffix(self._registry(), None)
        generic.refresh_from_db()
        self.assertEqual(generic.name_en, "Other")
        self.assertEqual(generic.name_ru, "GenRU")


class RegistrationDeadlineMigrationTests(TestCase):
    """0018 shifts legacy date-only (midnight) deadlines to end-of-day so registration stays
    open for the whole deadline day, preserving the old DateField semantics.

    The migration function is called against the real registry rather than driven through
    MigrationExecutor. Rolling an app back and forward in-process truncates every table, seeded
    rows included, and whatever runs next on the same xdist worker then starts from a database
    that has been emptied -- which is how this suite kept breaking the locations concurrency tests
    on CI while passing on every machine with more cores. A TestCase wraps each test in a
    transaction, so the writes below are rolled back and nothing leaks to the next test.
    """

    APP = "calendar_app"

    def _forward(self):
        import importlib

        from django.apps import apps

        importlib.import_module(f"{self.APP}.migrations.0018_shift_date_deadlines_to_end_of_day")._forward(apps, None)

    def test_forward_shifts_legacy_midnight_deadline_to_end_of_day(self):
        # The migration reckoned the old date-only deadlines in Asia/Almaty (UTC+5): midnight UTC on
        # the 1st was the 1st there, so registration stays open until 23:59:59 that day.
        midnight_utc = datetime.datetime(2026, 9, 1, tzinfo=datetime.UTC)
        comp = _make_competition("Midnight", registration_deadline=midnight_utc)
        self._forward()
        comp.refresh_from_db()
        self.assertEqual(comp.registration_deadline, datetime.datetime(2026, 9, 1, 18, 59, 59, tzinfo=datetime.UTC))

    def test_forward_leaves_real_time_deadline_untouched(self):
        afternoon = datetime.datetime(2026, 9, 1, 14, 30, tzinfo=datetime.UTC)
        comp = _make_competition("Afternoon", registration_deadline=afternoon)
        self._forward()
        comp.refresh_from_db()
        self.assertEqual(comp.registration_deadline, afternoon)

    def test_forward_leaves_a_competition_without_a_deadline_alone(self):
        comp = _make_competition("No deadline")
        self._forward()
        comp.refresh_from_db()
        self.assertIsNone(comp.registration_deadline)

    def test_running_it_twice_shifts_nothing_further(self):
        """Migrations get replayed on restored backups, so a second run must be a no-op."""
        comp = _make_competition("Midnight", registration_deadline=datetime.datetime(2026, 9, 1, tzinfo=datetime.UTC))
        self._forward()
        comp.refresh_from_db()
        once = comp.registration_deadline
        self._forward()
        comp.refresh_from_db()
        self.assertEqual(comp.registration_deadline, once)


class UploadTokenManagementTests(TestCase):
    """Regenerate/delete of a competition's timing upload token (issue: revoke a leaked token)."""

    def setUp(self):
        self.owner = _make_user("tok_owner@example.com", User.Role.OWNER)
        self.admin = _make_user("tok_admin@example.com", User.Role.ADMIN)
        self.organizer = _make_user("tok_org@example.com", User.Role.ORGANIZER)
        self.other_org = _make_user("tok_other@example.com", User.Role.ORGANIZER)
        self.participant = _make_user("tok_part@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition("Token Race", status=Competition.Status.APPROVED, submitted_by=self.organizer)
        self.regen_url = reverse("competition_regenerate_token", args=[self.comp.pk])
        self.del_url = reverse("competition_delete_token", args=[self.comp.pk])
        self.detail_url = reverse("competition_detail", args=[self.comp.pk])

    def test_submitter_can_regenerate(self):
        old = self.comp.upload_token
        self.client.force_login(self.organizer)
        resp = self.client.post(self.regen_url)
        self.assertRedirects(resp, self.detail_url)
        self.comp.refresh_from_db()
        self.assertIsNotNone(self.comp.upload_token)
        self.assertNotEqual(self.comp.upload_token, old)

    def test_submitter_can_delete(self):
        self.client.force_login(self.organizer)
        resp = self.client.post(self.del_url)
        self.assertRedirects(resp, self.detail_url)
        self.comp.refresh_from_db()
        self.assertIsNone(self.comp.upload_token)

    def test_admin_and_owner_can_regenerate(self):
        for user in (self.admin, self.owner):
            old = Competition.objects.get(pk=self.comp.pk).upload_token
            self.client.force_login(user)
            self.client.post(self.regen_url)
            new = Competition.objects.get(pk=self.comp.pk).upload_token
            self.assertIsNotNone(new)
            self.assertNotEqual(new, old)

    def test_other_organizer_forbidden(self):
        old = self.comp.upload_token
        self.client.force_login(self.other_org)
        self.assertEqual(self.client.post(self.regen_url).status_code, 403)
        self.assertEqual(self.client.post(self.del_url).status_code, 403)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.upload_token, old)

    def test_participant_forbidden(self):
        self.client.force_login(self.participant)
        self.assertEqual(self.client.post(self.regen_url).status_code, 403)
        self.assertEqual(self.client.post(self.del_url).status_code, 403)

    def test_anonymous_redirected_to_login(self):
        resp = self.client.post(self.regen_url)
        self.assertEqual(resp.status_code, 302)
        self.assertIn("login", resp["Location"])
        self.comp.refresh_from_db()
        self.assertIsNotNone(self.comp.upload_token)

    def test_deleted_token_revokes_api_access(self):
        old = str(self.comp.upload_token)
        self.client.force_login(self.organizer)
        self.client.post(self.del_url)
        resp = self.client.post(
            "/api/v1/protocols/delete/",
            {"competition_token": old, "protocol_type": "absolute"},
        )
        self.assertEqual(resp.status_code, 401)

    def test_regenerate_after_delete_mints_new_token(self):
        self.client.force_login(self.organizer)
        self.client.post(self.del_url)
        self.client.post(self.regen_url)
        self.comp.refresh_from_db()
        self.assertIsNotNone(self.comp.upload_token)

    def test_buttons_shown_to_manager_hidden_from_participant(self):
        self.client.force_login(self.organizer)
        html = self.client.get(self.detail_url).content.decode()
        self.assertIn(self.regen_url, html)
        self.assertIn(self.del_url, html)
        self.client.force_login(self.participant)
        html2 = self.client.get(self.detail_url).content.decode()
        self.assertNotIn(self.regen_url, html2)
        self.assertNotIn(self.del_url, html2)


class FavoriteTests(TestCase):
    def setUp(self):
        self.user = _make_user("fan@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition("Fav Race", status=Competition.Status.APPROVED)
        self.comp2 = _make_competition("Other Race", status=Competition.Status.APPROVED)
        self.toggle_url = reverse("competition_toggle_favorite", args=[self.comp.pk])

    def test_favorite_unique_per_user_and_competition(self):
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CompetitionFavorite.objects.create(user=self.user, competition=self.comp)

    def test_toggle_requires_login(self):
        response = self.client.post(self.toggle_url)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(CompetitionFavorite.objects.filter(competition=self.comp).exists())

    def test_toggle_adds_then_removes(self):
        self.client.force_login(self.user)
        first = self.client.post(self.toggle_url, headers={"x-requested-with": "XMLHttpRequest"})
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.json()["favorited"])
        self.assertTrue(CompetitionFavorite.objects.filter(user=self.user, competition=self.comp).exists())
        second = self.client.post(self.toggle_url, headers={"x-requested-with": "XMLHttpRequest"})
        self.assertFalse(second.json()["favorited"])
        self.assertFalse(CompetitionFavorite.objects.filter(user=self.user, competition=self.comp).exists())

    def test_toggle_without_ajax_redirects_to_detail(self):
        self.client.force_login(self.user)
        response = self.client.post(self.toggle_url)
        self.assertRedirects(response, reverse("competition_detail", args=[self.comp.pk]))

    def test_toggle_hidden_competition_is_404_for_non_manager(self):
        hidden = _make_competition("Hidden Race", status=Competition.Status.APPROVED, is_hidden=True)
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("competition_toggle_favorite", args=[hidden.pk]),
            headers={"x-requested-with": "XMLHttpRequest"},
        )
        self.assertEqual(response.status_code, 404)

    def test_detail_context_reflects_favorite_state(self):
        self.client.force_login(self.user)
        detail_url = reverse("competition_detail", args=[self.comp.pk])
        self.assertFalse(self.client.get(detail_url).context["is_favorited"])
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp)
        response = self.client.get(detail_url)
        self.assertTrue(response.context["is_favorited"])
        self.assertContains(response, 'id="favorite-form"')

    def test_detail_has_no_star_for_anonymous(self):
        response = self.client.get(reverse("competition_detail", args=[self.comp.pk]))
        self.assertFalse(response.context["is_favorited"])
        self.assertNotContains(response, 'id="favorite-form"')
        self.assertNotContains(response, 'id="favorite-count"')

    def test_the_star_shows_how_many_members_have_the_event_in_favorites(self):
        for email in ("one@example.com", "two@example.com"):
            CompetitionFavorite.objects.create(user=_make_user(email, User.Role.PARTICIPANT), competition=self.comp)
        # The reader's own star counts; one on another event does not.
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp)
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp2)
        self.client.force_login(self.user)
        response = self.client.get(in_language(reverse("competition_detail", args=[self.comp.pk]), "ru"))
        self.assertContains(response, '<span id="favorite-count">3</span>')
        with translation_override("ru"):
            hidden = gettext("In favorites")
        # What a screen reader hears right before the number, and again when a click changes it (WCAG 4.1.3).
        status = '<span class="small favorite-count-line" role="status">'
        self.assertContains(
            response, f'{status}<span class="visually-hidden">{hidden}: </span><span id="favorite-count">'
        )

    def test_toggle_answers_with_how_many_members_have_the_event_in_favorites_now(self):
        CompetitionFavorite.objects.create(
            user=_make_user("other@example.com", User.Role.PARTICIPANT), competition=self.comp
        )
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp2)  # another event: not counted
        self.client.force_login(self.user)
        ajax = {"x-requested-with": "XMLHttpRequest"}
        self.assertEqual(self.client.post(self.toggle_url, headers=ajax).json(), {"favorited": True, "count": 2})
        self.assertEqual(self.client.post(self.toggle_url, headers=ajax).json(), {"favorited": False, "count": 1})

    def test_calendar_feed_flags_and_filters_favorites(self):
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp)
        self.client.force_login(self.user)
        events = {e["title"]: e for e in self.client.get(reverse("calendar_events_api")).json()}
        self.assertTrue(events["Fav Race"]["extendedProps"]["favorite"])
        self.assertFalse(events["Other Race"]["extendedProps"]["favorite"])
        only = self.client.get(reverse("calendar_events_api"), {"favorite": "1"}).json()
        self.assertEqual([e["title"] for e in only], ["Fav Race"])

    def test_calendar_feed_favorite_filter_is_empty_for_anonymous(self):
        response = self.client.get(reverse("calendar_events_api"), {"favorite": "1"})
        self.assertEqual(response.json(), [])

    def test_list_view_filters_favorites_and_exposes_ids(self):
        CompetitionFavorite.objects.create(user=self.user, competition=self.comp)
        self.client.force_login(self.user)
        response = self.client.get(
            reverse("calendar_list"),
            {"favorite": "1", "date_from": "2026-01-01", "date_to": "2026-12-31"},
        )
        self.assertEqual([c.title for c in response.context["competitions"]], ["Fav Race"])
        self.assertIn(self.comp.pk, response.context["favorited_ids"])
        self.assertTrue(response.context["only_favorite"])


class ResubmitCompetitionViewTests(TestCase):
    """A participant author can resubmit / edit / delete their own rejected competition (#200)."""

    def setUp(self):
        self.author = _make_user("author@example.com", User.Role.PARTICIPANT)
        self.stranger = _make_user("stranger@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition(
            status=Competition.Status.REJECTED,
            submitted_by=self.author,
            rejection_reason="Fix it",
            # still to come: one that is over is deleted by an admin alone (tests/test_deleting_events_over.py)
            date_start=datetime.date.today() + datetime.timedelta(days=30),
        )

    def test_author_resubmits_rejected_to_pending(self):
        self.client.force_login(self.author)
        response = self.client.post(reverse("competition_resubmit", args=[self.comp.pk]))
        self.assertEqual(response.status_code, 302)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.PENDING_APPROVAL)

    def test_detail_page_shows_resubmit_button_and_history_to_author(self):
        comp = _make_competition(status=Competition.Status.PENDING_APPROVAL, submitted_by=self.author)
        reviewer = _make_user("resub_rev@example.com", User.Role.ORGANIZER)
        comp.reject(reviewer=reviewer, reason="Fix the date")  # records a rejection history row
        self.client.force_login(self.author)
        html = self.client.get(reverse("competition_detail", args=[comp.pk])).content.decode()
        self.assertIn(f"/{comp.pk}/resubmit/", html)  # the Resubmit-for-review form is shown
        self.assertIn("Fix the date", html)  # the reason appears in the rejection history

    def test_the_way_back_to_review_stands_with_the_reasons_above_edit_and_clone(self):
        """The rejection, its reason and Resubmit first under the title, Edit and Clone after them (issue #611):
        with Edit moved up and Resubmit left at the page's foot, an author who had fixed the event looked for the
        way back to review -- an edit alone leaves it rejected."""
        self.client.force_login(self.author)
        html = self.client.get(reverse("competition_detail", args=[self.comp.pk])).content.decode()
        resubmit = f'/{self.comp.pk}/resubmit/"'
        self.assertEqual(html.count(resubmit), 1)
        self.assertLess(html.index("Fix it"), html.index(resubmit))
        self.assertLess(html.index(resubmit), html.index('id="event-manage"'))

    def test_participant_author_can_edit_and_delete_own(self):
        self.client.force_login(self.author)
        self.assertEqual(self.client.get(reverse("competition_edit", args=[self.comp.pk])).status_code, 200)
        self.assertEqual(self.client.post(reverse("competition_delete", args=[self.comp.pk])).status_code, 302)
        self.comp.refresh_from_db()
        self.assertTrue(self.comp.is_deleted)

    def test_stranger_cannot_resubmit(self):
        self.client.force_login(self.stranger)
        response = self.client.post(reverse("competition_resubmit", args=[self.comp.pk]))
        self.assertEqual(response.status_code, 404)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.REJECTED)

    def test_resubmit_non_rejected_leaves_status(self):
        Competition.objects.filter(pk=self.comp.pk).update(status=Competition.Status.APPROVED)
        self.client.force_login(self.author)
        self.client.post(reverse("competition_resubmit", args=[self.comp.pk]))
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.status, Competition.Status.APPROVED)


class RejectFormAsteriskTests(TestCase):
    def test_detail_reject_form_marks_required_reason(self):
        moderator = _make_user("mod_ast@example.com", User.Role.ADMIN)
        comp = _make_competition(status=Competition.Status.PENDING_APPROVAL)
        self.client.force_login(moderator)
        resp = self.client.get(
            in_language(reverse("competition_detail", args=[comp.pk]), "en"), HTTP_ACCEPT_LANGUAGE="en"
        )
        self.assertContains(resp, "Rejection reason *")

    def test_moderation_queue_reject_form_marks_required_reason(self):
        moderator = _make_user("mod_ast2@example.com", User.Role.ORGANIZER)
        _make_competition("Pending For Asterisk", status=Competition.Status.PENDING_APPROVAL)
        self.client.force_login(moderator)
        resp = self.client.get(in_language(reverse("calendar_moderate"), "en"), HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(resp, "Rejection reason *")


def _query_ids(url, name) -> set[int]:
    """The ids an address carries under ``name``, each value one id or several comma-joined."""
    from urllib.parse import parse_qs, urlsplit

    return {int(pk) for value in parse_qs(urlsplit(url).query).get(name, []) for pk in value.split(",")}


class DefaultFilterRedirectTests(TestCase):
    """Opening the calendar/list/map fresh applies the user's saved preferences (issue #229)."""

    def setUp(self):
        self.user = _make_user("prefs@example.com", User.Role.PARTICIPANT)
        self.cat = DisciplineCategory.objects.create(name_ru="Road Cycling")
        self.country = Location.add_root(name="KZ", name_ru="KZ")

    def test_anonymous_visitor_is_not_redirected(self):
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 200)

    def test_authenticated_without_preferences_is_not_redirected(self):
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 200)

    def test_fresh_visit_redirects_with_saved_preference_params(self):
        self.user.preferred_directions.add(self.cat)
        self.user.preferred_locations.add(self.country)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(_query_ids(resp.url, "discipline_category"), {self.cat.pk})
        self.assertEqual(_query_ids(resp.url, "location"), {self.country.pk})

    def test_an_explicit_query_string_is_left_untouched(self):
        self.user.preferred_directions.add(self.cat)
        self.client.force_login(self.user)
        # Any param present (even the cleared filter's date range) means the visit is not fresh.
        resp = self.client.get(reverse("calendar"), {"location": str(self.country.pk)})
        self.assertEqual(resp.status_code, 200)

    def test_list_and_map_redirect_too(self):
        self.user.preferred_directions.add(self.cat)
        self.client.force_login(self.user)
        for name in ("calendar_list", "calendar_map"):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, name)
            self.assertEqual(_query_ids(resp.url, "discipline_category"), {self.cat.pk})

    def test_reset_marker_escapes_the_default_redirect(self):
        # The list "Reset" link carries ?reset=1 so a user with saved prefs can reach the
        # unfiltered view instead of bouncing straight back to their defaults.
        self.user.preferred_directions.add(self.cat)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar_list"), {"reset": "1"})
        self.assertEqual(resp.status_code, 200)

    def test_same_name_disciplines_across_categories_round_trip_consistently(self):
        # "ITT" exists under two directions; the widget merges them into one checkbox. The redirect
        # must emit the whole merged group and cover both categories, so list and calendar agree.
        cat2 = DisciplineCategory.objects.create(name_ru="MTB")
        road_itt = Discipline.objects.create(name_ru="ITT", category=self.cat)
        mtb_itt = Discipline.objects.create(name_ru="ITT", category=cat2)
        self.user.preferred_directions.add(cat2)  # whole MTB direction
        self.user.preferred_disciplines.add(road_itt)  # only one of the merged pair
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(_query_ids(resp.url, "discipline_category"), {cat2.pk})  # ticked, though the disciplines win
        self.assertEqual(_query_ids(resp.url, "discipline"), {road_itt.pk, mtb_itt.pk})

    def test_a_direction_goes_along_with_its_discipline_which_wins(self):
        # The saved direction travels so the page shows it ticked, exactly as a hand-picked filter
        # does; the discipline wins on every page, so the list and the calendar agree.
        disc = Discipline.objects.create(name_ru="ITT", category=self.cat)
        self.user.preferred_directions.add(self.cat)
        self.user.preferred_disciplines.add(disc)
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(_query_ids(resp.url, "discipline_category"), {self.cat.pk})
        self.assertEqual(_query_ids(resp.url, "discipline"), {disc.pk})

    def test_hundreds_of_saved_places_open_the_calendar_within_the_request_line_the_server_accepts(self):
        # (the maintainer, 2026-12-04) a member who ticked countries, regions and every city of them in the profile
        # was sent to a 4.6 KB address, one parameter per place: "Request Line is too large (4604 > 4094)" before any
        # page. The places go as the page's own filter sends them: comma-joined, a level whole under the one above
        # left out -- both regions of the country say no more than the country, every city of them no more than they
        regions = [self.country.add_child(name_ru=f"Region {k}") for k in range(2)]
        cities = [region.add_child(name_ru=f"City {k}") for region in regions for k in range(300)]
        self.user.preferred_locations.set([self.country, *regions, *cities])
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(_query_ids(resp.url, "location"), {self.country.pk})
        # 99 of the cities, within the places limit (place_filter): they are the filter, each a few characters
        self.user.preferred_locations.set([self.country, *regions, *cities[:99]])
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(_query_ids(resp.url, "location"), {self.country.pk, *(c.pk for c in cities[:99])})
        self.assertLess(len(f"GET {resp.url} HTTP/1.1"), 4094)
        self.assertNotIn("location=", resp.url.split("location=", 1)[1])  # one parameter for them all

    def test_every_place_is_read_only_where_a_level_may_be_whole(self):
        # (review, 2026-12-04) every fresh visit read every place there is, a member's with no places saved too
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from calendar_app.views import _user_filter_default_params

        region = self.country.add_child(name_ru="Region")

        def tree_reads():
            with CaptureQueriesContext(connection) as ctx:
                _user_filter_default_params(self.user)
            # places read with their place in the tree, not picked out by their ids
            selected = [q["sql"] for q in ctx.captured_queries if '"is_hidden"' in q["sql"].split(" FROM ")[0]]
            return [sql for sql in selected if " IN (" not in sql]

        self.assertEqual(tree_reads(), [])  # no places saved
        self.user.preferred_locations.set([region])
        self.assertEqual(tree_reads(), [])  # one level: its own places alone
        self.user.preferred_locations.set([self.country, region])
        self.assertEqual(len(tree_reads()), 1)  # is the region all the country offers?

    def test_a_place_of_the_member_s_own_under_review_keeps_no_level_from_folding(self):
        # (review, 2026-12-05) the pickers offer the public places alone: a city the member proposed, still under
        # review, kept the region's cities they had all ticked from folding into the country
        region = self.country.add_child(name_ru="Region")
        cities = [region.add_child(name_ru=f"City {k}") for k in range(3)]
        proposed = region.add_child(name_ru="Proposed")
        LocationProposal.objects.create(
            location=proposed, submitted_by=self.user, status=LocationProposal.Status.PENDING_APPROVAL
        )
        self.user.preferred_locations.set([self.country, region, *cities])
        self.client.force_login(self.user)
        resp = self.client.get(reverse("calendar"))
        self.assertEqual(_query_ids(resp.url, "location"), {self.country.pk})


class ReportCompetitionViewTests(TestCase):
    """A confirmed user can flag a public event; it surfaces for admins without being hidden (#233)."""

    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.other = _make_user("other@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition("Reportable", status=Competition.Status.APPROVED)
        self.report_url = reverse("competition_report", args=[self.comp.pk])
        self.detail_url = reverse("competition_detail", args=[self.comp.pk])

    def _report(self, user, reason=""):
        self.client.login(username=user.email, password="password123")
        return self.client.post(self.report_url, {"reason": reason})

    def test_participant_can_report_with_reason(self):
        response = self._report(self.participant, reason="Wrong date")
        self.assertRedirects(response, self.detail_url)
        report = CompetitionReport.objects.get()
        self.assertEqual(report.competition, self.comp)
        self.assertEqual(report.reported_by, self.participant)
        self.assertEqual(report.reason, "Wrong date")
        self.assertFalse(report.resolved)

    def test_reason_is_optional(self):
        response = self._report(self.participant)
        self.assertRedirects(response, self.detail_url)
        self.assertEqual(CompetitionReport.objects.count(), 1)
        self.assertEqual(CompetitionReport.objects.get().reason, "")

    def test_unauthenticated_user_redirected_and_no_report(self):
        response = self.client.post(self.report_url, {"reason": "x"})
        self.assertIn(response.status_code, (302, 403))
        self.assertEqual(CompetitionReport.objects.count(), 0)

    def test_guest_role_redirected_to_profile(self):
        guest = _make_user("guest@example.com", User.Role.GUEST)
        response = self._report(guest, reason="x")
        self.assertRedirects(response, reverse("account_profile"))
        self.assertEqual(CompetitionReport.objects.count(), 0)

    def test_duplicate_open_report_is_ignored(self):
        self._report(self.participant, reason="first")
        response = self._report(self.participant, reason="second")
        self.assertRedirects(response, self.detail_url)
        # Still one open report, and its reason is the first one (the second was not created).
        self.assertEqual(CompetitionReport.objects.filter(reported_by=self.participant).count(), 1)
        self.assertEqual(CompetitionReport.objects.get(reported_by=self.participant).reason, "first")

    def test_two_different_users_each_get_a_report(self):
        self._report(self.participant, reason="a")
        self._report(self.other, reason="b")
        self.assertEqual(CompetitionReport.objects.filter(competition=self.comp, resolved=False).count(), 2)

    def test_reporting_again_after_dismissal_is_allowed(self):
        self._report(self.participant, reason="first")
        CompetitionReport.objects.filter(competition=self.comp).update(resolved=True)
        response = self._report(self.participant, reason="again")
        self.assertRedirects(response, self.detail_url)
        self.assertEqual(CompetitionReport.objects.filter(competition=self.comp, resolved=False).count(), 1)

    def test_cannot_report_pending_event(self):
        pending = _make_competition("Pending", status=Competition.Status.PENDING_APPROVAL)
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.post(reverse("competition_report", args=[pending.pk]), {"reason": "x"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CompetitionReport.objects.count(), 0)

    def test_cannot_report_hidden_event(self):
        hidden = _make_competition("Hidden", status=Competition.Status.APPROVED, is_hidden=True)
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.post(reverse("competition_report", args=[hidden.pk]), {"reason": "x"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CompetitionReport.objects.count(), 0)

    def test_reported_event_stays_publicly_visible(self):
        self._report(self.participant, reason="x")
        self.client.logout()
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, 200)

    def test_open_report_unique_constraint(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant)


class DismissReportsViewTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition("Reported", status=Competition.Status.APPROVED)
        self.report = CompetitionReport.objects.create(
            competition=self.comp, reported_by=self.participant, reason="check me"
        )
        self.dismiss_url = reverse("competition_dismiss_reports", args=[self.comp.pk])

    def test_admin_dismisses_all_open_reports(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.organizer, reason="also")
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.post(self.dismiss_url)
        self.assertRedirects(response, reverse("calendar_moderate"))
        self.assertEqual(CompetitionReport.objects.filter(competition=self.comp, resolved=False).count(), 0)
        self.report.refresh_from_db()
        self.assertTrue(self.report.resolved)
        self.assertEqual(self.report.resolved_by, self.admin)
        self.assertIsNotNone(self.report.resolved_at)

    def test_organizer_cannot_dismiss(self):
        self.client.login(username=self.organizer.email, password="password123")
        response = self.client.post(self.dismiss_url)
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertFalse(self.report.resolved)

    def test_participant_cannot_dismiss(self):
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.post(self.dismiss_url)
        self.assertEqual(response.status_code, 403)
        self.report.refresh_from_db()
        self.assertFalse(self.report.resolved)

    def test_dismiss_honours_safe_next(self):
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.post(self.dismiss_url, {"next": self.detail_path()})
        self.assertRedirects(response, self.detail_path())

    def detail_path(self):
        return reverse("competition_detail", args=[self.comp.pk])


class ReportModerationQueueTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.organizer = _make_user("organizer@example.com", User.Role.ORGANIZER)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition("Reported", status=Competition.Status.APPROVED)
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant, reason="r")

    def test_admin_sees_reported_event_in_queue(self):
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertIn(self.comp, list(response.context["reported_competitions"]))
        dismiss_url = reverse("competition_dismiss_reports", args=[self.comp.pk])
        self.assertContains(response, dismiss_url)

    def test_reported_section_hidden_from_organizer(self):
        self.client.login(username=self.organizer.email, password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertIsNone(response.context.get("reported_competitions"))
        # The section must not render even though the context var is simply absent (issue #233).
        dismiss_url = reverse("competition_dismiss_reports", args=[self.comp.pk])
        self.assertNotContains(response, dismiss_url)

    def test_resolved_report_leaves_the_queue(self):
        CompetitionReport.objects.filter(competition=self.comp).update(resolved=True)
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        self.assertNotIn(self.comp, list(response.context["reported_competitions"]))

    def test_event_with_two_reports_appears_once(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.organizer, reason="r2")
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.get(reverse("calendar_moderate"))
        reported = list(response.context["reported_competitions"])
        self.assertEqual(reported.count(self.comp), 1)


class ReportDetailContextTests(TestCase):
    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition("Reportable", status=Competition.Status.APPROVED)
        self.detail_url = reverse("competition_detail", args=[self.comp.pk])

    def test_participant_sees_report_button(self):
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.get(self.detail_url)
        self.assertTrue(response.context["can_report"])
        self.assertIsNotNone(response.context["report_form"])
        self.assertFalse(response.context["already_reported"])

    def test_guest_cannot_report(self):
        guest = _make_user("guest@example.com", User.Role.GUEST)
        self.client.login(username=guest.email, password="password123")
        response = self.client.get(self.detail_url)
        self.assertFalse(response.context["can_report"])

    def test_already_reported_flag_after_reporting(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant)
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.get(self.detail_url)
        self.assertTrue(response.context["already_reported"])

    def test_admin_sees_open_reports_and_can_dismiss(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant, reason="why")
        self.client.login(username=self.admin.email, password="password123")
        response = self.client.get(self.detail_url)
        self.assertEqual(len(response.context["open_reports"]), 1)
        self.assertTrue(response.context["can_dismiss_reports"])

    def test_participant_does_not_see_open_reports(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant, reason="why")
        self.client.login(username=self.participant.email, password="password123")
        response = self.client.get(self.detail_url)
        self.assertEqual(response.context["open_reports"], [])
        self.assertFalse(response.context["can_dismiss_reports"])


class TemplateCommentLeakTests(TestCase):
    """Regression: developer template comments must never render as literal text.

    The #233 detail-page comments were written as multi-line ``{# ... #}``, which Django does not
    recognise as comments (its tokenizer is single-line), so the notes leaked onto every event page.
    These assertions render the affected pages in each relevant role and fail if a raw comment
    delimiter -- or the tell-tale "issue #233" note -- reaches the output.
    """

    def setUp(self):
        self.participant = _make_user("participant@example.com", User.Role.PARTICIPANT)
        self.admin = _make_user("admin@example.com", User.Role.ADMIN)
        self.comp = _make_competition("Leak Check", status=Competition.Status.APPROVED)

    def _assert_no_comment_leak(self, response):
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "{#")
        self.assertNotContains(response, "#}")
        self.assertNotContains(response, "issue #233")

    def test_detail_page_anonymous_has_no_comment_leak(self):
        self._assert_no_comment_leak(self.client.get(reverse("competition_detail", args=[self.comp.pk])))

    def test_detail_page_participant_has_no_comment_leak(self):
        self.client.login(username=self.participant.email, password="password123")
        self._assert_no_comment_leak(self.client.get(reverse("competition_detail", args=[self.comp.pk])))

    def test_detail_page_admin_with_report_has_no_comment_leak(self):
        # Renders the open-report banner branch too, which carried one of the leaked comments.
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant, reason="x")
        self.client.login(username=self.admin.email, password="password123")
        self._assert_no_comment_leak(self.client.get(reverse("competition_detail", args=[self.comp.pk])))

    def test_moderation_page_has_no_comment_leak(self):
        CompetitionReport.objects.create(competition=self.comp, reported_by=self.participant, reason="x")
        self.client.login(username=self.admin.email, password="password123")
        self._assert_no_comment_leak(self.client.get(reverse("calendar_moderate")))


class HikingMigrationTests(TestCase):
    """0026 seeds the hiking category the Telegram agent's mountain outings land in; 0027 renames
    the leisure event type that used to call every outing a ride.

    The migration functions are called directly against the real app registry, rather than driven
    through MigrationExecutor: rolling the app back and forward in-process truncates every table,
    seeded rows included, and the tests that run afterwards then inherit a database missing what
    their own migrations put there. That cost the locations concurrency tests on CI while passing
    everywhere locally. A TestCase wraps each of these in a transaction, so the writes below are
    rolled back and nothing leaks to the next test. Assertions use ASCII (name_en) so this file
    stays non-Cyrillic.
    """

    APP = "calendar_app"

    def _migration(self, name):
        import importlib

        return importlib.import_module(f"{self.APP}.migrations.{name}")

    def _hiking(self):
        from django.apps import apps as registry

        return registry.get_model(self.APP, "DisciplineCategory").objects.filter(name_en="Hiking")

    def test_the_category_is_seeded_in_every_locale(self):
        category = self._hiking().first()
        self.assertIsNotNone(category, "migration 0026 should have seeded it")
        self.assertTrue(category.name_ru and category.name_kk, "the category needs all three locales")
        disciplines = Discipline.objects.filter(category=category)
        self.assertEqual(
            {d.name_en for d in disciplines},
            {"Day Hike", "Multi-Day Trek", "Summit Hike", "Other (Hiking)"},
        )
        for discipline in disciplines:
            self.assertTrue(discipline.name_ru and discipline.name_kk, f"{discipline.name_en} misses a locale")

    def test_seeding_again_duplicates_nothing(self):
        """Migrations get replayed on restored backups, so a second run must be a no-op."""
        from django.apps import apps as registry

        self._migration("0026_add_hiking_category").add_hiking(registry, None)
        self.assertEqual(self._hiking().count(), 1)
        self.assertEqual(Discipline.objects.filter(category__name_en="Hiking").count(), 4)

    def test_the_reverse_refuses_to_drop_a_discipline_a_competition_uses(self):
        """This guard is the only thing between a rollback and a competition losing its discipline."""
        from django.apps import apps as registry

        hike = Discipline.objects.get(name_en="Day Hike", category__name_en="Hiking")
        competition = Competition.objects.create(title="Hike", date_start=datetime.date(2026, 8, 8))
        competition.disciplines.add(hike)
        with self.assertRaises(RuntimeError):
            self._migration("0026_add_hiking_category").remove_hiking(registry, None)
        # The refused rollback left both the discipline and the competition link intact.
        self.assertTrue(Discipline.objects.filter(pk=hike.pk).exists())
        self.assertEqual(list(competition.disciplines.values_list("pk", flat=True)), [hike.pk])

    def test_the_reverse_removes_the_category_when_nothing_uses_it(self):
        from django.apps import apps as registry

        self._migration("0026_add_hiking_category").remove_hiking(registry, None)
        self.assertFalse(self._hiking().exists())
        self.assertFalse(Discipline.objects.filter(name_en="Day Hike").exists())

    def test_the_leisure_type_no_longer_says_ride_in_english(self):
        leisure = EventType.objects.filter(name_en="Training / Leisure Outing").first()
        self.assertIsNotNone(leisure, "migration 0027 should have renamed it")
        self.assertFalse(EventType.objects.filter(name_en="Training / Leisure Ride").exists())
        # The Russian and Kazakh names never said "ride", so the rename must not have touched them.
        self.assertTrue(leisure.name_ru and leisure.name_kk)
        self.assertEqual(leisure.name, leisure.name_ru)

    def test_the_rename_is_reversible_and_touches_english_only(self):
        from django.apps import apps as registry

        rename = self._migration("0027_rename_leisure_ride_event_type")
        before = EventType.objects.get(name_en="Training / Leisure Outing")
        rename.rename_back(registry, None)
        restored = EventType.objects.get(pk=before.pk)
        self.assertEqual(restored.name_en, "Training / Leisure Ride")
        self.assertEqual(
            (restored.name, restored.name_ru, restored.name_kk), (before.name, before.name_ru, before.name_kk)
        )
        rename.rename_forward(registry, None)
        self.assertEqual(EventType.objects.get(pk=before.pk).name_en, "Training / Leisure Outing")


@override_settings(MAP_LINK_SERVICES=["2gis", "yandex", "google", "apple", "osm"])
class CompetitionDetailMapLinksTests(TestCase):
    """The "open the start in ..." links on the event page (locations.maps).

    They are offered only for a venue's own point, because they are made to be forwarded: a link
    that silently resolves to a city centre sends someone to the wrong place.
    """

    def setUp(self):
        from decimal import Decimal

        from locations.models import Location, LocationFallback

        country = Location.add_root(name="KZ", name_ru="KZ")
        region = country.add_child(name="Almaty region", name_ru="Almaty region")
        self.city = region.add_child(name="Almaty", name_ru="Almaty", lat=Decimal("43.2220"), lng=Decimal("76.8512"))
        self.venue = self.city.add_child(
            name="Abaya 47", name_ru="Abaya 47", lat=Decimal("43.238949"), lng=Decimal("76.889709")
        )
        self.blank_venue = self.city.add_child(name="Somewhere", name_ru="Somewhere")
        self.catch_all = self.city.add_child(
            # Left visible on purpose: being the city's catch-all must disqualify it by itself.
            name="Other location",
            name_ru="Other location",
            lat=self.city.lat,
            lng=self.city.lng,
            is_hidden=False,
        )
        LocationFallback.objects.create(city=self.city, location=self.catch_all)

    def _page(self, location, language="ru"):
        comp = _make_competition("With a place", status=Competition.Status.APPROVED)
        comp.location = location
        comp.save(update_fields=["location"])
        return self.client.get(in_language(reverse("competition_detail", args=[comp.pk]), language))

    def test_a_real_venue_offers_every_service(self):
        body = self._page(self.venue).content.decode()
        self.assertIn("2gis.com/geo/76.889709,43.238949", body)
        self.assertIn("yandex.ru/maps/?ll=76.889709,43.238949", body)
        self.assertIn("pt=76.889709,43.238949", body)
        self.assertIn("google.com/maps/search/?api=1&amp;query=43.238949,76.889709", body)
        self.assertIn("maps.apple.com/?ll=43.238949,76.889709", body)

    def test_the_apple_pin_is_captioned_with_the_place_not_its_whole_address_path(self):
        """Apple prints q= over the pin; the country-region-city path would be a wall of text."""
        body = self._page(self.venue).content.decode()
        self.assertIn("q=Abaya%2047", body)
        self.assertNotIn("Almaty%20region", body)
        self.assertIn("openstreetmap.org/?mlat=43.238949", body)

    def test_links_open_in_a_new_tab_without_handing_over_the_page(self):
        body = self._page(self.venue).content.decode()
        self.assertIn('rel="noopener noreferrer"', body)

    def test_every_service_sits_in_one_menu_named_by_its_button(self):
        """However many services the deployment offers, the page shows one button (#335); the menu it
        opens is named by that button, so a screen reader never meets bare brand names alone."""
        body = self._page(self.venue).content.decode()
        start = body.index('id="map-links"')
        menu = body[start : body.index("</ul>", start)]
        self.assertEqual(menu.count('data-bs-toggle="dropdown"'), 1)
        self.assertIn('aria-labelledby="map-links-toggle"', menu)
        self.assertEqual(menu.count('class="dropdown-item"'), 5)
        self.assertIn('id="map-link-2gis"', menu)

    def test_a_venue_without_a_point_offers_no_links_at_all(self):
        body = self._page(self.blank_venue).content.decode()
        for host in ("2gis.com", "yandex.ru/maps", "maps.apple.com", "openstreetmap.org/?mlat"):
            self.assertNotIn(host, body, host)

    def test_the_citys_catch_all_offers_no_links_though_the_map_still_has_a_pin(self):
        """The page still draws a marker from the city point -- but nothing is offered to forward."""
        response = self._page(self.catch_all)
        body = response.content.decode()
        self.assertEqual(response.context["map_links"], [])
        self.assertNotIn("2gis.com", body)
        self.assertIn("competition-map", body)

    # The wording the maintainer chose, spelled in escapes because the sources are ASCII-only.
    # Transliterated: "Ssylka na tochku starta" (ru), "Start nuktesine silteme" (kk) --
    # "a link to the start point". The catalogues carry the real text.
    HEADING_RU = (
        "\u0421\u0441\u044b\u043b\u043a\u0430 \u043d\u0430 \u0442\u043e\u0447\u043a\u0443 \u0441"
        "\u0442\u0430\u0440\u0442\u0430"
    )
    HEADING_KK = (
        "\u0421\u0442\u0430\u0440\u0442 \u043d\u04af\u043a\u0442\u0435\u0441\u0456\u043d\u0435 "
        "\u0441\u0456\u043b\u0442\u0435\u043c\u0435"
    )

    def test_the_button_reads_as_a_link_to_the_start_point(self):
        """The wording is a deliberate choice, so it is pinned rather than left to drift."""
        body = self._page(self.venue).content.decode()
        self.assertIn(f">{self.HEADING_RU}</button>", body)

    def test_the_heading_is_translated_in_every_site_language(self):
        expected = {"ru": self.HEADING_RU, "kk": self.HEADING_KK, "en": "Link to the start point"}
        for code, text in expected.items():
            with self.subTest(locale=code):
                body = self._page(self.venue, code).content.decode()
                self.assertIn(text, body)

    def test_an_event_with_no_location_renders_without_links(self):
        response = self._page(None)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["map_links"], [])


class ProfessionalRaceEventTypeTests(TestCase):
    """0028 names the elite start, so a reader can tell it from the amateur ones.

    The migration function is called against the real registry rather than driven through
    MigrationExecutor: rolling the app back in-process truncates every table, seeded rows included,
    and whatever runs next on the same worker then starts from an empty database. A TestCase wraps
    each of these in a transaction, so nothing leaks.
    """

    APP = "calendar_app"
    NAME_EN = "Professional Race"

    def _migration(self):
        import importlib

        return importlib.import_module(f"{self.APP}.migrations.0028_add_professional_race_event_type")

    def _registry(self):
        from django.apps import apps

        return apps

    def test_the_type_is_seeded_in_every_locale(self):
        event_type = EventType.objects.filter(name_en=self.NAME_EN).first()
        self.assertIsNotNone(event_type, "migration 0028 should have seeded it")
        self.assertTrue(event_type.name_ru, "the Russian name is what the site shows by default")
        self.assertTrue(event_type.name_kk, "the Kazakh tab would fall back to Russian without it")
        self.assertEqual(event_type.name, event_type.name_ru, "the base column carries the Russian text")

    def test_it_is_listed_after_the_types_that_were_already_there(self):
        """``order`` defaults to 0, which would put the newest type ahead of the plain race."""
        listed = list(EventType.objects.values_list("name_en", flat=True))
        later = {"Virtual Ride", "Lecture / Seminar", "Workshop"}  # added after it by 0042 and 0043, listed after it
        self.assertEqual([name for name in listed if name not in later][-1], self.NAME_EN)
        self.assertLess(listed.index("Race"), listed.index(self.NAME_EN))
        self.assertLess(listed.index(self.NAME_EN), listed.index("Virtual Ride"))

    def test_it_sits_beside_the_types_that_were_already_there(self):
        """It is one more type, not a replacement: the amateur ones stay exactly as they were."""
        names = set(EventType.objects.values_list("name_en", flat=True))
        self.assertIn(self.NAME_EN, names)
        self.assertIn("Race", names)
        self.assertIn("Kids Race", names)

    def test_seeding_again_adds_no_second_copy(self):
        """Migrations get replayed on restored backups, so a second run must be a no-op."""
        self._migration().add_professional_race(self._registry(), None)
        self.assertEqual(EventType.objects.filter(name_en=self.NAME_EN).count(), 1)

    def test_its_reverse_reads_the_column_that_exists_when_it_runs(self):
        """0028 is reversed only after 0029 has put the single-type column back, so its guard is
        written against that column rather than against the set 0029 introduces. Calling it here,
        where the column is gone, is not the order it ever runs in -- what is checked instead is
        that the guard names the field its own historical model has."""
        import inspect

        source = inspect.getsource(self._migration().remove_professional_race)
        self.assertIn("event_type=", source)
        self.assertNotIn("event_types", source)


class SeveralEventTypesReverseMigrationTests(TestCase):
    """0029 must refuse to collapse a set of types back into one column when that would lose one."""

    def _migration(self):
        import importlib

        return importlib.import_module("calendar_app.migrations.0029_competition_event_types")

    def _registry(self):
        from django.apps import apps

        return apps

    def test_reversing_is_refused_when_an_event_carries_several_types(self):
        race = EventType.objects.get(name_en="Race")
        kids = EventType.objects.get(name_en="Kids Race")
        comp = _make_competition("Race with a kids race", event_types=[race, kids])
        with self.assertRaises(RuntimeError) as caught:
            self._migration().copy_event_types_to_event_type(self._registry(), None)
        self.assertIn(str(comp.pk), str(caught.exception))


class SeveralEventTypesPerCompetitionTests(TestCase):
    """A start is often more than one thing at once, so an event carries a set of types.

    A race with a kids race inside it, or an open mass start that also holds a professional field,
    used to have to be filed as two events or as neither. Nothing requires more than one type.
    """

    def setUp(self):
        self.race = EventType.objects.get(name_en="Race")
        self.kids = EventType.objects.get(name_en="Kids Race")
        self.professional = EventType.objects.get(name_en="Professional Race")

    def test_an_event_can_hold_more_than_one_type(self):
        comp = _make_competition("Family race", event_types=[self.race, self.kids])
        self.assertEqual(set(comp.event_types.values_list("name_en", flat=True)), {"Race", "Kids Race"})

    def test_the_label_names_every_type_it_holds(self):
        comp = _make_competition("Open start", event_types=[self.race, self.professional])
        label = comp.event_type_label
        self.assertIn(self.race.name, label)
        self.assertIn(self.professional.name, label)

    def test_an_event_with_no_type_has_an_empty_label(self):
        """The type stays optional: plenty of announcements never say what kind of start it is."""
        self.assertEqual(_make_competition("Unclassified").event_type_label, "")

    def test_the_label_is_translated_like_the_type_itself(self):
        comp = _make_competition("Elite start", event_types=[self.professional])
        for lang in ("ru", "kk", "en"):
            with self.subTest(lang=lang), translation_override(lang):
                comp.refresh_from_db()
                expected = EventType.objects.get(pk=self.professional.pk).name
                self.assertEqual(comp.event_type_label, expected)


class SeveralEventTypesFormTests(TestCase):
    """The submit form takes a set, and says so -- a multi-select gives no hint by itself."""

    def setUp(self):
        self.user = _make_user("types-form@example.com", User.Role.PARTICIPANT)
        self.race = EventType.objects.get(name_en="Race")
        self.kids = EventType.objects.get(name_en="Kids Race")

    def test_the_form_accepts_several_types(self):
        from calendar_app.forms import SubmitCompetitionForm

        form = SubmitCompetitionForm(
            data={
                "title_ru": "Family race",
                "date_start": "2026-09-01",
                "event_types": [str(self.race.pk), str(self.kids.pk)],
            },
            user=self.user,
        )
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual({e.pk for e in form.cleaned_data["event_types"]}, {self.race.pk, self.kids.pk})

    def test_the_type_stays_optional(self):
        """Plenty of announcements never say what kind of start it is."""
        from calendar_app.forms import SubmitCompetitionForm

        form = SubmitCompetitionForm(data={"title_ru": "Unclassified", "date_start": "2026-09-01"}, user=self.user)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(list(form.cleaned_data["event_types"]), [])

    def test_the_page_tells_the_reader_several_may_be_chosen(self):
        """A <select multiple> looks like a single-choice list until something says otherwise."""
        self.client.login(username="types-form@example.com", password="password123")
        body = self.client.get(reverse("calendar_submit")).content.decode()
        self.assertIn("multiple", body)
        with translation_override("en"):
            expected = gettext("Choose one or more types - an event can be a race and a kids race at once.")
        self.assertIn(
            expected,
            self.client.get(in_language(reverse("calendar_submit"), "en"), HTTP_ACCEPT_LANGUAGE="en").content.decode(),
        )

    def test_the_hint_is_translated(self):
        source = "Choose one or more types - an event can be a race and a kids race at once."
        for lang in ("ru", "kk"):
            with self.subTest(lang=lang), translation_override(lang):
                self.assertNotEqual(gettext(source), source, f"untranslated for {lang}")


class EditKeepsSeveralEventTypesTests(TestCase):
    """Editing an event must save its types, not only the ones chosen when it was submitted.

    The submit and edit views set the many-to-many fields in two separate places; a change made in
    one and not the other leaves editing an event quietly clearing what it carries.
    """

    def setUp(self):
        self.organizer = _make_user("edit-types@example.com", User.Role.ORGANIZER)
        self.race = EventType.objects.get(name_en="Race")
        self.kids = EventType.objects.get(name_en="Kids Race")
        self.professional = EventType.objects.get(name_en="Professional Race")
        self.comp = _make_competition("Editable", submitted_by=self.organizer, event_types=[self.race])
        self.client.login(username="edit-types@example.com", password="password123")

    def _post(self, **extra):
        payload = {"title_ru": "Editable", "date_start": "2026-09-01"}
        payload.update(extra)
        return self.client.post(reverse("competition_edit", args=[self.comp.pk]), payload)

    def test_editing_saves_a_newly_chosen_set(self):
        self._post(event_types=[str(self.race.pk), str(self.kids.pk)])
        self.comp.refresh_from_db()
        self.assertEqual(set(self.comp.event_types.values_list("pk", flat=True)), {self.race.pk, self.kids.pk})

    def test_editing_can_replace_the_set(self):
        self._post(event_types=[str(self.professional.pk)])
        self.comp.refresh_from_db()
        self.assertEqual(list(self.comp.event_types.values_list("pk", flat=True)), [self.professional.pk])

    def test_the_edit_form_arrives_with_the_current_set_chosen(self):
        self.comp.event_types.set([self.race, self.kids])
        response = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        chosen = {int(pk) for pk in response.context["form"]["event_types"].value()}
        self.assertEqual(chosen, {self.race.pk, self.kids.pk})


class SeveralEventTypesFilterTests(TestCase):
    """Filtering by type matches an event that carries it among others, and never doubles a row."""

    def setUp(self):
        self.race = EventType.objects.get(name_en="Race")
        self.kids = EventType.objects.get(name_en="Kids Race")
        self.professional = EventType.objects.get(name_en="Professional Race")
        # The list shows the rest of this month, so these sit on today rather than on the helper's
        # default date.
        soon = timezone.localdate()
        self.both = _make_competition("Race with a kids race", date_start=soon, event_types=[self.race, self.kids])
        self.plain = _make_competition("Plain race", date_start=soon, event_types=[self.race])
        self.elite = _make_competition("Elite only", date_start=soon, event_types=[self.professional])

    def _titles(self, **params):
        response = self.client.get(reverse("calendar_list"), params)
        return {c.title_ru for c in response.context["competitions"]}

    def test_a_type_finds_an_event_that_also_carries_another(self):
        self.assertEqual(self._titles(event_type=self.kids.pk), {"Race with a kids race"})

    def test_an_event_appears_once_when_several_of_its_types_are_selected(self):
        """The join can repeat a row; a reader must not see one race twice."""
        response = self.client.get(reverse("calendar_list") + f"?event_type={self.race.pk}&event_type={self.kids.pk}")
        titles = [c.title_ru for c in response.context["competitions"]]
        self.assertEqual(titles.count("Race with a kids race"), 1)
        self.assertIn("Plain race", titles)

    def test_selecting_the_professional_type_leaves_the_amateur_starts_out(self):
        self.assertEqual(self._titles(event_type=self.professional.pk), {"Elite only"})

    def test_no_type_selected_still_shows_everything(self):
        self.assertEqual(self._titles(), {"Race with a kids race", "Plain race", "Elite only"})


class CompetitionMaterialsOnEventPageTests(TestCase):
    """The coverage links, as a reader of the event page meets them."""

    def setUp(self):
        self.comp = _make_competition("Race with photos")

    def _page(self, language="en"):
        response = self.client.get(
            in_language(reverse("competition_detail", args=[self.comp.pk]), language), HTTP_ACCEPT_LANGUAGE=language
        )
        return response.content.decode()

    def test_an_event_with_no_materials_has_no_section(self):
        self.assertNotIn("Additional materials", self._page())

    def test_each_material_becomes_a_button_carrying_its_own_name(self):
        CompetitionMaterial.objects.create(
            competition=self.comp, title="Photos by Ivan", url="https://photos.example/album"
        )
        page = self._page()
        self.assertIn("Additional materials", page)
        self.assertIn("Photos by Ivan", page)
        self.assertIn("https://photos.example/album", page)

    def test_a_material_opens_in_a_new_tab(self):
        """The reader is on the event page for a reason; a gallery must not replace it."""
        import re

        CompetitionMaterial.objects.create(competition=self.comp, title="Drone edit", url="https://video.example/1")
        anchor = re.search(r'<a\b[^>]*href="https://video\.example/1"[^>]*>', self._page())
        self.assertIsNotNone(anchor)
        self.assertIn('target="_blank"', anchor.group(0))
        self.assertIn('rel="noopener"', anchor.group(0))

    def test_materials_keep_the_order_they_were_arranged_in(self):
        CompetitionMaterial.objects.create(competition=self.comp, title="Second", url="https://e.example/2", order=1)
        CompetitionMaterial.objects.create(competition=self.comp, title="First", url="https://e.example/1", order=0)
        page = self._page()
        self.assertLess(page.index("First"), page.index("Second"))

    def test_the_section_comes_after_the_protocols(self):
        from django.core.files.base import ContentFile

        from protocols.models import Protocol

        protocol = Protocol.objects.create(competition=self.comp, protocol_type=Protocol.ProtocolType.ABSOLUTE)
        protocol.html_file.save("results.html", ContentFile(b"<html></html>"), save=True)
        CompetitionMaterial.objects.create(competition=self.comp, title="Photos", url="https://photos.example/a")
        page = self._page()
        self.assertLess(page.index("Protocols"), page.index("Additional materials"))

    def test_the_heading_is_translated_in_every_locale(self):
        """A string left untranslated -- or marked fuzzy, which gettext ignores -- reads as English."""
        CompetitionMaterial.objects.create(competition=self.comp, title="Photos", url="https://photos.example/a")
        for language in ("ru", "kk"):
            with self.subTest(language=language), translation_override(language):
                heading = gettext("Additional materials")
                self.assertNotEqual(heading, "Additional materials")
                self.assertIn(heading, self._page(language))

    def test_a_name_with_markup_in_it_is_escaped(self):
        """The name is written by an organizer, so the page must not take it as HTML."""
        CompetitionMaterial.objects.create(
            competition=self.comp, title="<script>alert(1)</script>", url="https://e.example/x"
        )
        self.assertNotIn("<script>alert(1)</script>", self._page())


class EditCompetitionMaterialsTests(TestCase):
    """Adding, changing and removing the links from the event's edit page."""

    def setUp(self):
        # A plain participant who submitted the event: the least-privileged person allowed to edit
        # it, so the materials must be within reach of exactly this account.
        self.author = _make_user("materials-author@example.com", User.Role.PARTICIPANT)
        self.comp = _make_competition("Editable race", submitted_by=self.author)
        self.client.login(username="materials-author@example.com", password="password123")

    def _payload(self, rows, *, total=None, initial=0, **extra):
        payload = {
            "title_ru": "Editable race",
            "date_start": "2026-09-01",
            "materials-TOTAL_FORMS": str(total if total is not None else len(rows)),
            "materials-INITIAL_FORMS": str(initial),
            "materials-MIN_NUM_FORMS": "0",
            "materials-MAX_NUM_FORMS": "1000",
        }
        for index, row in enumerate(rows):
            for field, value in row.items():
                payload[f"materials-{index}-{field}"] = value
        payload.update(extra)
        return payload

    def _post(self, rows, **kwargs):
        return self.client.post(reverse("competition_edit", args=[self.comp.pk]), self._payload(rows, **kwargs))

    def _materials(self):
        return list(self.comp.materials.values_list("title", "url", "order"))

    def test_the_author_can_add_a_material(self):
        response = self._post([{"title": "Photos", "url": "https://photos.example/a"}])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._materials(), [("Photos", "https://photos.example/a", 0)])

    def test_a_manager_who_did_not_submit_the_event_can_add_one_too(self):
        _make_user("materials-admin@example.com", User.Role.ADMIN)
        self.client.login(username="materials-admin@example.com", password="password123")
        self._post([{"title": "Video", "url": "https://video.example/a"}])
        self.assertEqual(self._materials(), [("Video", "https://video.example/a", 0)])

    def test_a_stranger_cannot_add_one(self):
        _make_user("materials-stranger@example.com", User.Role.PARTICIPANT)
        self.client.login(username="materials-stranger@example.com", password="password123")
        response = self._post([{"title": "Photos", "url": "https://photos.example/a"}])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self._materials(), [])

    def test_a_row_with_a_name_and_no_link_is_refused(self):
        response = self._post([{"title": "Photos", "url": ""}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._materials(), [])
        self.assertTrue(response.context["material_formset"].errors[0]["url"])

    def test_a_row_with_a_link_and_no_name_is_refused(self):
        response = self._post([{"title": "", "url": "https://photos.example/a"}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._materials(), [])
        self.assertTrue(response.context["material_formset"].errors[0]["title"])

    def test_a_half_filled_row_does_not_lose_the_rest_of_the_edit(self):
        """The event keeps what it had: a refused row must not save half an edit either."""
        self._post([{"title": "Photos", "url": ""}], title_ru="Renamed race")
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.title_ru, "Editable race")

    def test_a_row_left_untouched_is_ignored(self):
        response = self._post([{"title": "", "url": ""}])
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._materials(), [])

    def test_a_link_past_the_column_is_a_field_error_not_a_crash(self):
        long_url = "https://photos.example/" + "a" * 300
        response = self._post([{"title": "Photos", "url": long_url}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._materials(), [])
        self.assertTrue(response.context["material_formset"].errors[0]["url"])

    def test_a_name_of_only_spaces_is_refused(self):
        """Spaces are not a name: the button they would caption reads as blank."""
        response = self._post([{"title": "   ", "url": "https://photos.example/a"}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._materials(), [])
        self.assertTrue(response.context["material_formset"].errors[0]["title"])

    def test_a_script_url_is_refused(self):
        """The name and the link both come from a form; the link must not be able to run code."""
        response = self._post([{"title": "Photos", "url": "javascript:alert(1)"}])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._materials(), [])
        self.assertTrue(response.context["material_formset"].errors[0]["url"])

    def test_several_materials_are_numbered_in_the_order_they_were_posted(self):
        self._post(
            [
                {"title": "First", "url": "https://e.example/1"},
                {"title": "Second", "url": "https://e.example/2"},
            ]
        )
        self.assertEqual(
            self._materials(),
            [("First", "https://e.example/1", 0), ("Second", "https://e.example/2", 1)],
        )

    def test_an_existing_material_can_be_renamed(self):
        material = CompetitionMaterial.objects.create(
            competition=self.comp, title="Photos", url="https://photos.example/a"
        )
        self._post(
            [{"id": str(material.pk), "title": "Photos by Ivan", "url": "https://photos.example/a"}],
            initial=1,
        )
        self.assertEqual(self._materials(), [("Photos by Ivan", "https://photos.example/a", 0)])

    def test_removing_a_material_deletes_it(self):
        material = CompetitionMaterial.objects.create(
            competition=self.comp, title="Photos", url="https://photos.example/a"
        )
        self._post(
            [{"id": str(material.pk), "title": "Photos", "url": "https://photos.example/a", "DELETE": "on"}],
            initial=1,
        )
        self.assertEqual(self._materials(), [])

    def test_removing_the_first_of_three_closes_the_gap_in_the_order(self):
        """Positions are rewritten on save, so a deletion must not leave a hole behind it."""
        kept_before, removed, kept_after = (
            CompetitionMaterial.objects.create(
                competition=self.comp, title=title, url=f"https://e.example/{order}", order=order
            )
            for order, title in ((0, "First"), (1, "Second"), (2, "Third"))
        )
        self._post(
            [
                {"id": str(kept_before.pk), "title": "First", "url": "https://e.example/0"},
                {"id": str(removed.pk), "title": "Second", "url": "https://e.example/1", "DELETE": "on"},
                {"id": str(kept_after.pk), "title": "Third", "url": "https://e.example/2"},
            ],
            initial=3,
        )
        self.assertEqual(
            self._materials(),
            [("First", "https://e.example/0", 0), ("Third", "https://e.example/2", 1)],
        )

    def test_a_gap_in_the_posted_rows_is_not_a_missing_material(self):
        """The remove button drops a fresh row from the page without renumbering the ones left."""
        response = self._post(
            [{"title": "Kept", "url": "https://e.example/kept"}],
            total=3,
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self._materials(), [("Kept", "https://e.example/kept", 0)])

    def test_the_edit_page_arrives_with_the_current_materials(self):
        CompetitionMaterial.objects.create(competition=self.comp, title="Photos", url="https://photos.example/a")
        response = self.client.get(reverse("competition_edit", args=[self.comp.pk]))
        page = response.content.decode()
        self.assertIn("Photos", page)
        self.assertIn("https://photos.example/a", page)
        # One saved row plus the blank one waiting to be filled.
        self.assertEqual(response.context["material_formset"].total_form_count(), 2)

    def test_a_post_that_says_nothing_about_materials_leaves_them_alone(self):
        """An edit that carries no formset is not an edit of the links -- it must not refuse or wipe."""
        CompetitionMaterial.objects.create(competition=self.comp, title="Photos", url="https://photos.example/a")
        response = self.client.post(
            reverse("competition_edit", args=[self.comp.pk]),
            {"title_ru": "Editable race", "description_ru": "<p>New words</p>", "date_start": "2026-09-01"},
        )
        self.assertEqual(response.status_code, 302)
        self.comp.refresh_from_db()
        self.assertEqual(self.comp.description_ru, "<p>New words</p>")
        self.assertEqual(self._materials(), [("Photos", "https://photos.example/a", 0)])


class CompetitionAbsoluteUrlTests(TestCase):
    """A competition has to be able to say where it lives: the sitemap asks it, and so does
    anything that holds one and wants to link to it without knowing the URL layout."""

    def test_it_points_at_its_own_detail_page(self):
        comp = _make_competition("Addressable")
        self.assertEqual(comp.get_absolute_url(), reverse("competition_detail", args=[comp.pk]))

    def test_the_address_actually_serves_the_competition(self):
        comp = _make_competition("Addressable")
        response = self.client.get(comp.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["competition"].pk, comp.pk)


class LectureAndWorkshopTypesTests(TestCase):
    """0043: events where people gather to listen and watch -- a lecture or seminar, a workshop -- have their types."""

    MIGRATION = "calendar_app.migrations.0043_add_lecture_and_workshop_event_types"

    NAMES = ("Lecture / Seminar", "Workshop")

    def test_each_is_seeded_in_every_language_after_the_types_before_it(self):
        virtual = EventType.objects.get(name_en="Virtual Ride")
        for name in self.NAMES:
            event_type = EventType.objects.get(name_en=name)
            self.assertTrue(event_type.name_ru and event_type.name_kk, name)
            self.assertEqual(event_type.name, event_type.name_ru, name)
            self.assertGreater(event_type.order, virtual.order, name)

    def test_seeding_again_adds_no_second_copy(self):
        import importlib

        from django.apps import apps

        importlib.import_module(self.MIGRATION).add_talks(apps, None)
        for name in self.NAMES:
            self.assertEqual(EventType.objects.filter(name_en=name).count(), 1, name)

    def test_it_is_not_removed_while_an_event_is_marked_with_it(self):
        import importlib

        from django.apps import apps

        workshop = EventType.objects.get(name_en="Workshop")
        _make_competition("Wheel truing workshop", event_types=[workshop])
        with self.assertRaises(RuntimeError):
            importlib.import_module(self.MIGRATION).remove_talks(apps, None)
