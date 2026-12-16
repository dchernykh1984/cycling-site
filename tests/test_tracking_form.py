"""The event form's "Timing by tracks" box and the assistant's question (issue #447, R18, FR-004, US8)."""

import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext, override

from accounts.models import User
from assistant import fields
from assistant.prompt import describe_form, taxonomy
from calendar_app.models import Competition, Discipline, DisciplineCategory
from tests.language_urls import in_language
from tracking.models import EventTracking


class FormBoxTest(TestCase):
    def setUp(self):
        self.organizer = User.objects.create_user(
            username="org", email="org@example.com", password="pw", role=User.Role.ORGANIZER
        )
        self.client.force_login(self.organizer)
        self.event = Competition.objects.create(
            title_ru="Brevet",
            date_start=datetime.date(2027, 7, 1),
            submitted_by=self.organizer,
            status=Competition.Status.APPROVED,
        )
        self.edit = in_language(reverse("competition_edit", args=[self.event.pk]), "en")

    def _save(self, **fields):
        data = {"title_ru": self.event.title_ru, "date_start": self.event.date_start.isoformat(), **fields}
        return self.client.post(self.edit, data)

    def test_the_organizers_form_switches_timing_by_tracks_on_and_off(self):
        self.assertContains(self.client.get(self.edit), 'name="timing_by_tracks"')
        self.assertEqual(self._save(timing_by_tracks="on").status_code, 302)
        self.assertTrue(EventTracking.objects.get(competition=self.event).enabled)
        self.assertContains(self.client.get(self.edit), 'id="timing_by_tracks"')
        self._save()
        self.assertFalse(EventTracking.objects.get(competition=self.event).enabled)

    def test_the_box_says_where_its_settings_are_and_an_edited_event_links_them(self):
        """Under the box (the maintainer, 2026-12-16): an event being edited links its settings page; a new one, not
        saved yet, says where they will be -- at the bottom of the event's page, under its timing token."""
        settings_page = in_language(reverse("tracking_settings", args=[self.event.pk]), "en")
        edited = self.client.get(self.edit)
        # in a tab of its own: the form's edits not saved yet stay
        self.assertContains(edited, f'<a href="{settings_page}" target="_blank" rel="noopener">Timing by tracks</a>')
        self.assertContains(edited, 'under "Timing system token"')
        new = self.client.get(in_language(reverse("calendar_submit"), "en") + "?new=1")
        self.assertContains(new, "Once it is saved, its gates and who sees the riders are set at the bottom")
        self.assertNotContains(new, "/tracking/")
        with override("ru"):
            russian = self.client.get(in_language(reverse("competition_edit", args=[self.event.pk]), "ru"))
            self.assertContains(russian, gettext("Timing system token"))

    def test_an_event_never_switched_on_gets_no_row(self):
        self._save()
        self.assertFalse(EventTracking.objects.exists())

    def test_a_participants_form_has_no_box(self):
        member = User.objects.create_user(
            username="m", email="m@example.com", password="pw", role=User.Role.PARTICIPANT
        )
        own = Competition.objects.create(
            title_ru="Ride",
            date_start=datetime.date(2027, 7, 1),
            submitted_by=member,
            status=Competition.Status.PENDING_APPROVAL,
        )
        self.client.force_login(member)
        page = self.client.get(in_language(reverse("competition_edit", args=[own.pk]), "en"))
        self.assertNotContains(page, 'name="timing_by_tracks"')


class AssistantQuestionTest(TestCase):
    def test_the_assistant_ticks_the_box_and_nothing_else_passes_for_it(self):
        def check(answer):
            return fields.check(answer, current={}, texts=[], rows=[]).set

        self.assertTrue(check({"timing_by_tracks": True})["timing_by_tracks"])
        self.assertNotIn("timing_by_tracks", check({"timing_by_tracks": "yes"}))

    def test_the_assistant_reads_the_box_and_the_disciplines_that_offer_it(self):
        self.assertTrue(describe_form({"timing_by_tracks": True})["timing_by_tracks"])
        category = DisciplineCategory.objects.create(name="Outdoor")
        Discipline.objects.create(name="Adventure race", category=category, suggests_tracking=True)
        Discipline.objects.create(name="Criterium", category=category)
        lines = taxonomy().splitlines()
        self.assertTrue(any("Adventure race" in line and "offers timing by tracks" in line for line in lines))
        self.assertFalse(any("Criterium" in line and "offers timing by tracks" in line for line in lines))
