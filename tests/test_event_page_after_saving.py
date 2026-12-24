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

    def test_a_second_event_of_theirs_that_day_is_named_with_a_word_on_a_double(self):
        # "Back" and "Save" again made one more, and nothing said so (the maintainer, 2026-12-24)
        said = "You already have an event on that day: "
        self.assertNotContains(self.client.get(self._save(self.organizer)["Location"]), said)
        first = Competition.objects.get()
        page = self.client.get(self._save(self.organizer)["Location"])
        self.assertContains(page, said)
        self.assertContains(page, f'<a class="alert-link" href="{in_language(first.get_absolute_url(), "en")}">')
        self._save(self.participant)  # another member's event of that day is no double of theirs
        self.assertNotContains(self.client.get(self._save(self.participant)["Location"]), first.get_absolute_url())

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
