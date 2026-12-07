"""Where the author of a new event lands once the form is saved (issue #611).

On the page of the event just made rather than in the calendar, where its author would look for it among the
others: a published one is shared from there straight away; one waiting for review says that it waits.
"""

import datetime

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from calendar_app.models import Competition
from tests.language_urls import in_language

START = (datetime.date.today() + datetime.timedelta(days=7)).isoformat()


class EventPageAfterSavingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.organizer = User.objects.create_user(
            username="organizer", email="o@example.com", password="Pass1234!", role=User.Role.ORGANIZER
        )
        cls.participant = User.objects.create_user(
            username="participant", email="p@example.com", password="Pass1234!", role=User.Role.PARTICIPANT
        )

    def _save(self, user, language="en"):
        self.client.force_login(user)
        return self.client.post(
            in_language(reverse("calendar_submit"), language), {"title_ru": "Saturday ride", "date_start": START}
        )

    def test_an_organizer_lands_on_the_event_they_published(self):
        response = self._save(self.organizer)
        event = Competition.objects.get(title_ru="Saturday ride")
        self.assertEqual(event.status, Competition.Status.APPROVED)
        self.assertRedirects(response, in_language(event.get_absolute_url(), "en"))

    def test_a_participant_lands_on_their_event_waiting_for_review(self):
        response = self._save(self.participant)
        event = Competition.objects.get(title_ru="Saturday ride")
        self.assertEqual(event.status, Competition.Status.PENDING_APPROVAL)
        self.assertRedirects(response, in_language(event.get_absolute_url(), "en"), fetch_redirect_response=False)
        page = self.client.get(response["Location"])
        self.assertEqual(page.status_code, 200)
        # the wait said first, under the title, then what its author may do about it
        html = page.content.decode()
        self.assertLess(html.index("Awaiting moderation."), html.index('id="event-manage"'))

    def test_the_event_opens_in_the_language_the_form_was_saved_in(self):
        response = self._save(self.organizer, language="kk")
        event = Competition.objects.get(title_ru="Saturday ride")
        self.assertEqual(response["Location"], in_language(event.get_absolute_url(), "kk"))

    def test_a_form_sent_back_with_a_mistake_stays_on_the_form(self):
        self.client.force_login(self.organizer)
        response = self.client.post(in_language(reverse("calendar_submit"), "en"), {"date_start": START})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Competition.objects.exists())
