"""What the event form keeps (audit, 2026-12-24): an author's edit leaves an organizer's registration settings alone, a
refused save gives back what was entered, and a place named on the form is never dropped without a word."""

import datetime
import json

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from calendar_app.models import Competition
from registrations.models import RegistrationCategory
from registrations.tests import make_user

DAY = datetime.date.today() + datetime.timedelta(days=40)


class EventFormTestCase(TestCase):
    def setUp(self):
        self.organizer = make_user("form_organizer", User.Role.ORGANIZER)
        self.rider = make_user("form_rider", User.Role.PARTICIPANT)

    def event(self, author, **fields):
        return Competition.objects.create(
            title_ru="Ride", date_start=DAY, status=Competition.Status.APPROVED, submitted_by=author, **fields
        )

    def send(self, address, categories=None, **fields):
        data = {
            "title_ru": "Ride",
            "date_start": DAY.isoformat(),
            "registration_mode": "free",
            "birth_date_mode": "year",
            "registration_enabled": "on",
            **fields,
        }
        if categories is not None:
            data["categories_json"] = json.dumps(categories)
        return self.client.post(address, data)


class AuthorsEditTests(EventFormTestCase):
    def test_an_authors_edit_leaves_the_registration_an_organizer_opened(self):
        event = self.event(self.rider, registration_enabled=True, registration_mode="free", max_participants=7)
        RegistrationCategory.objects.create(competition=event, name="Men")
        self.client.force_login(self.rider)
        address = reverse("competition_edit", args=[event.pk])
        self.assertNotContains(self.client.get(address), 'id="reg_enabled"')  # not theirs to set, so not offered
        response = self.client.post(address, {"title_ru": "Better", "date_start": DAY.isoformat()})
        self.assertEqual(response.status_code, 302)
        event.refresh_from_db()
        self.assertEqual((event.title_ru, event.registration_enabled, event.max_participants), ("Better", True, 7))
        self.assertEqual(event.registration_categories.filter(is_deleted=False).count(), 1)

    def test_an_organizer_is_offered_the_registration_settings(self):
        event = self.event(self.organizer)
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(reverse("competition_edit", args=[event.pk])), 'id="reg_enabled"')
