"""Who rides with whom, and for how long a ride takes riders: a ride together and the free riders on its route see
one another, a race keeps to itself; a latecomer joins until none of its riders has ridden it for two hours, and
never after the day after its start, as its Discord room."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.test import TestCase, override_settings
from django.utils import timezone

from tests.test_virtual_ride_api import API, MemberClientMixin, _user
from trainer import live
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

    def test_riding_keeps_a_ride_open_marked_at_most_once_a_minute(self):
        self.ride_as(self.host, mode="race", group_id=self.ride.pk)
        self.ride.refresh_from_db()
        marked = self.ride.last_active_at
        self.assertIsNotNone(marked)
        self.ride_as(self.host, mode="race", group_id=self.ride.pk)
        self.ride.refresh_from_db()
        self.assertEqual(self.ride.last_active_at, marked)


class OpenTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.host, self.late = _user("host"), _user("late")

    def group(self, started, ridden=None):
        now = timezone.now()
        return GroupRide.objects.create(
            route="center",
            host=self.host,
            kind=GroupRide.Kind.RIDE,
            start_at=now - started,
            last_active_at=now - ridden if ridden is not None else None,
        )

    def join(self, group):
        return self.post(self.member(self.late), f"/groups/{group.pk}/join")

    def test_a_latecomer_joins_while_its_riders_ride_it(self):
        for started, ridden, opened in (
            (timedelta(seconds=5), None, True),  # just started
            (timedelta(hours=3), timedelta(minutes=10), True),  # long under way, ridden lately
            (timedelta(hours=3), None, False),  # nobody rode it for hours
            (timedelta(hours=5), timedelta(hours=2, minutes=1), False),  # its last rider gone two hours ago
            (timedelta(days=2, hours=1), timedelta(minutes=1), False),  # the day after its start is over
        ):
            with self.subTest(started=str(started), ridden=str(ridden)):
                group = self.group(started, ridden)
                self.assertIs(live.is_open(group), opened)
                self.assertEqual(self.join(group).status_code, 200 if opened else 409)
                listed = [g["id"] for g in self.member(self.late).get(f"{API}/groups").json()]
                self.assertIs(group.pk in listed, opened)

    @override_settings(TIME_ZONE="Asia/Almaty")
    def test_it_takes_riders_on_the_day_of_its_start_and_the_day_after_as_its_discord_room_lasts(self):
        zone = ZoneInfo("Asia/Almaty")
        start = datetime(2026, 11, 28, 23, 0, tzinfo=zone)
        group = GroupRide.objects.create(route="center", host=self.host, kind=GroupRide.Kind.RIDE, start_at=start)
        for now, opened in (
            (datetime(2026, 11, 29, 23, 59, tzinfo=zone), True),  # the day after, to its end
            (datetime(2026, 11, 30, 0, 1, tzinfo=zone), False),  # past it, ridden or not
        ):
            with self.subTest(now=now.isoformat()):
                GroupRide.objects.filter(pk=group.pk).update(last_active_at=now - timedelta(minutes=1))
                self.assertIs(live.is_open(group, now), opened)
                self.assertIs(group.pk in [g.pk for g in live.open_groups(now)], opened)


class GatheringTests(MemberClientMixin, TestCase):
    def test_categories_riding_apart_start_together(self):
        apart = self.post(
            self.member(_user("host")),
            "/groups",
            {"route": "center", "group_gap_s": 120, "draft_between_groups": False},
        )
        self.assertEqual((apart.json()["group_gap_s"], apart.json()["draft_between_groups"]), (0, False))

    def test_a_time_trial_may_show_its_others_as_ghosts(self):
        ghosts = self.post(
            self.member(_user("timer")), "/groups", {"route": "center", "mode": "itt", "show_ghosts": True}
        )
        self.assertIs(ghosts.json()["show_ghosts"], True)
        self.assertIs(GroupRide.objects.get(pk=ghosts.json()["id"]).show_ghosts, True)
        massed = self.post(self.member(_user("massed")), "/groups", {"route": "center", "show_ghosts": True})
        self.assertIs(massed.json()["show_ghosts"], False)
