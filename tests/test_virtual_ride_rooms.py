"""Who rides with whom: a ride together and the free riders on its route see one another, a race keeps to itself."""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from tests.test_virtual_ride_api import MemberClientMixin, _user
from trainer.models import GroupRide

RIDE = {"status": "ride", "route": "center", "distance_m": 100, "speed_ms": 8}


class SeeingTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.host, self.free, self.racer, self.other = (_user(n) for n in ("host", "free", "racer", "other"))
        start = timezone.now() - timedelta(minutes=1)
        self.ride = GroupRide.objects.create(route="center", host=self.host, start_at=start, kind=GroupRide.Kind.RIDE)
        self.race = GroupRide.objects.create(route="center", host=self.racer, start_at=start)
        self.ride.memberships.create(user=self.host)
        self.race.memberships.create(user=self.racer)
        self.race.memberships.create(user=self.other)

    def ride_as(self, user, **state):
        return self.post(self.member(user), "/presence", {**RIDE, **state}).json()["riders"]

    def seen(self, user, **state):
        return sorted(r["user_id"] for r in self.ride_as(user, **state))

    def test_a_ride_together_and_the_free_riders_on_its_route_see_one_another_and_a_race_keeps_to_itself(self):
        self.ride_as(self.host, mode="race", group_id=self.ride.pk)
        self.ride_as(self.free, mode="free")
        self.ride_as(self.racer, mode="race", group_id=self.race.pk)
        self.ride_as(self.other, mode="race", group_id=self.race.pk)
        self.assertEqual(self.seen(self.host, mode="race", group_id=self.ride.pk), [self.free.pk])
        self.assertEqual(self.seen(self.free, mode="free"), [self.host.pk])
        self.assertEqual(self.seen(self.racer, mode="race", group_id=self.race.pk), [self.other.pk])
