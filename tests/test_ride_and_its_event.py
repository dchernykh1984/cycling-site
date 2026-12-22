"""A virtual ride and its calendar event are one pair (specs/716-invite-only-virtual-rides): a ride that took place is
not cancelled, a cancelled one is nobody's, an event deleted cancels its rides and the last ride cancelled deletes its
event -- asked first --, and the link between them is set once."""

import uuid
from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone

from accounts.models import User
from registrations.tests import make_open_competition, make_user
from trainer.models import GroupRide

API = "/api/v1/virtual-ride"


def _member(username, role=User.Role.PARTICIPANT):
    return make_user(username, role=role, first_name=username.title(), last_name="Rider")


class PairTestCase(TestCase):
    def setUp(self):
        self.host = _member("host", User.Role.ORGANIZER)
        self.rider = _member("rider")

    def client_of(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def gather(self, user=None, hours=2, **over) -> int:
        start = (timezone.now() + timedelta(hours=hours)).isoformat()
        payload = {"route": "granfondo", "route_name": "Granfondo 2026", "start_at": start, "kind": "ride", **over}
        made = self.client_of(user or self.host).post(f"{API}/groups", payload, content_type="application/json")
        self.assertEqual(made.status_code, 201, made.content)
        return made.json()["id"]

    def cancel(self, ride: int, user=None, **query):
        asked = "?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else ""
        return self.client_of(user or self.host).post(f"{API}/groups/{ride}/cancel{asked}")


class StartedTests(PairTestCase):
    def test_a_ride_that_has_started_is_not_cancelled(self):
        ride = self.gather()
        GroupRide.objects.filter(pk=ride).update(start_at=timezone.now() - timedelta(minutes=1))
        answer = self.cancel(ride)
        self.assertEqual(answer.status_code, 409, answer.content)
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)

    def test_one_still_to_start_is(self):
        ride = self.gather()
        self.assertEqual(self.cancel(ride).status_code, 200)
        self.assertTrue(GroupRide.objects.get(pk=ride).cancelled)


class CancelledTests(PairTestCase):
    def test_a_cancelled_ride_is_nobody_s_its_host_s_neither(self):
        ride = self.gather()
        self.assertEqual(self.client_of(self.rider).post(f"{API}/groups/{ride}/join").status_code, 200)
        self.assertEqual(self.cancel(ride).status_code, 200)
        for user in (self.host, self.rider, _member("stranger")):
            client = self.client_of(user)
            for answer in (
                client.get(f"{API}/groups/{ride}"),
                client.get(f"{API}/groups/{ride}/results"),
                client.post(f"{API}/groups/{ride}/join"),
                client.post(f"{API}/groups/{ride}/leave"),
                client.post(f"{API}/groups/{ride}/cancel"),
            ):
                self.assertEqual(answer.status_code, 404, (user.username, answer.content))


class DeletedEventTests(PairTestCase):
    def test_deleting_an_event_cancels_its_rides(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        race = self.gather(kind="race", competition_id=event.pk, hours=4)
        other = self.gather(hours=6)  # no event of this one's: it rides on
        self.host.api_token = uuid.uuid4()
        self.host.save(update_fields=["api_token"])
        answer = Client().delete(f"/api/v1/competitions/{event.pk}", HTTP_AUTHORIZATION=f"Bearer {self.host.api_token}")
        self.assertIn(answer.status_code, (200, 204), answer.content)
        cancelled = set(GroupRide.objects.filter(cancelled=True).values_list("pk", flat=True))
        self.assertEqual(cancelled, {ride, race})
        self.assertNotIn(other, cancelled)
