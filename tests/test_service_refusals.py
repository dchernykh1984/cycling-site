"""A service outside that does not answer -- Strava, intervals.icu -- is no failure of the site's: an operation that
reads from one or writes a workout there answers 503 with why, the log keeps those words, and no admin is mailed. A
Strava segment refused once mailed them "Bad Gateway" with no word of why, and the log had none either (2026-12-31).
A ride on its way to one is `test_services_sending.py`'s."""

from unittest import mock

import requests
from django.test import TestCase, override_settings
from django.utils import timezone

from cycling_site.logconfig import SkipUnavailableResponses
from tests.test_virtual_ride_api import _user
from tests.test_virtual_ride_intervals import _connected
from tests.test_virtual_ride_strava import EVERYTHING, STRAVA_ON, _connect
from training.models import Workout


@override_settings(SOCIALACCOUNT_PROVIDERS=STRAVA_ON)
class ServiceRefusalTests(TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client.force_login(self.user)
        strava = _connect(self.user)
        strava.scope = EVERYTHING
        strava.save()
        _connected(self.user)

    def test_a_service_that_does_not_answer_is_a_503_logged_with_why_and_mailed_to_nobody(self):
        steps = [{"kind": "power", "min": 30, "w": 150}]
        workout = Workout.objects.create(
            owner=self.user, author=self.user, name="Mine", date=timezone.localdate(), steps=steps
        )
        doors = [
            ("get", "virtual-ride/strava/segments"),
            ("get", "virtual-ride/strava/segments/101"),
            ("get", "virtual-ride/intervals/workouts"),
            ("get", "virtual-ride/intervals/workouts/5"),
            ("post", "training/sync/week"),
            ("post", f"training/sync/year/{timezone.localdate().year}"),
            ("get", "training/intervals/workouts"),
            ("get", "training/intervals/workouts/5"),
            ("post", "training/intervals/fetch/5"),
            ("post", f"training/workouts/{workout.pk}/intervals"),
        ]
        for method, door in doors:
            with (
                self.subTest(door),
                mock.patch("requests.request", side_effect=requests.ConnectTimeout("no answer")) as asked,
                self.assertLogs("django.request", "ERROR") as logged,
            ):
                answer = getattr(self.client, method)(f"/api/v1/{door}")
                (record,) = logged.records
                self.assertTrue(asked.called)
                self.assertEqual(answer.status_code, 503)
                self.assertFalse(SkipUnavailableResponses().filter(record), "mailed to the admins")
                self.assertIn("ConnectTimeout", answer.json()["detail"])
                self.assertTrue(record.getMessage().endswith(f"/api/v1/{door}: {answer.json()['detail']}"), record.msg)
