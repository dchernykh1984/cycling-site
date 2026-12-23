"""Whom a member riding on the virtual ride may watch through their eyes (specs/715-watching-riders): the site says it
of each rider /presence gives -- an admin and up any of them, anyone else the riders of a ride or race they host or
that an event of theirs holds."""

import json
from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone

from accounts.models import User
from calendar_app.models import Competition
from locations.models import Location
from tests.test_virtual_ride_api import API, MemberClientMixin, _user
from tests.test_virtual_ride_app_tokens import _token
from trainer import protocol
from trainer.models import GroupRide

RIDE = {"status": "ride", "route": "center", "distance_m": 100, "speed_ms": 8}


class _Riding(MemberClientMixin, TestCase):
    """A ride's host and its rider, and a free rider beside them, on one route."""

    def setUp(self):
        self.host, self.rider, self.free = _user("host"), _user("rider"), _user("free")
        self.ride = GroupRide.objects.create(
            route="center", host=self.host, start_at=timezone.now() - timedelta(minutes=1), kind=GroupRide.Kind.RIDE
        )
        for member in (self.host, self.rider):
            self.ride.memberships.create(user=member)
        self.ride_as(self.rider, mode="free", group_id=self.ride.pk)
        self.ride_as(self.free, mode="free")

    def ride_as(self, user, **state):
        answer = self.post(self.member(user), "/presence", {**RIDE, **state})
        self.assertEqual(answer.status_code, 200)
        return answer.json()["riders"]

    def watchable(self, user, **state):
        """The riders ``user`` sees, each with whether they may watch them."""
        return {r["user_id"]: r["watchable"] for r in self.ride_as(user, **state)}

    def event(self, author, **fields):
        country = Location.add_root(name_ru="Testland", name_en="Testland")
        return Competition.objects.create(
            title_ru="Ride",
            status=Competition.Status.APPROVED,
            date_start=timezone.localdate(),
            location=country.add_child(name_ru="Town", name_en="Town"),
            submitted_by=author,
            **fields,
        )


class WatchingTests(_Riding):
    def test_the_host_of_a_ride_watches_its_riders_and_not_a_free_rider_beside_them(self):
        seen = self.watchable(self.host, mode="free", group_id=self.ride.pk)
        self.assertEqual(seen, {self.rider.pk: True, self.free.pk: False})

    def test_a_member_who_hosts_nothing_watches_nobody(self):
        self.assertEqual(self.watchable(self.free, mode="free"), {self.rider.pk: False})

    def test_the_author_of_the_event_whose_page_opens_the_ride_watches_its_riders(self):
        author = _user("author")
        Competition.objects.filter(pk=self.event(author).pk).update(virtual_ride=self.ride.pk)
        # riding free on its route, where an open ride's riders ride too
        self.assertEqual(self.watchable(author, mode="free"), {self.rider.pk: True, self.free.pk: False})

    def test_the_author_of_the_event_a_race_is_raced_for_watches_its_riders(self):
        author, racer = _user("author", role=User.Role.ORGANIZER), _user("racer")
        race = GroupRide.objects.create(
            route="center",
            host=self.host,
            start_at=timezone.now() - timedelta(minutes=1),
            competition=self.event(author),
        )
        for member in (author, racer):
            race.memberships.create(user=member)
        self.ride_as(racer, mode="race", group_id=race.pk)
        # a race's riders see their race alone: its author rides in it to see them
        self.assertEqual(self.watchable(author, mode="race", group_id=race.pk), {racer.pk: True})

    def test_a_deleted_event_s_author_watches_none_of_its_ride(self):
        """Built directly: deleting an event cancels its rides (trainer/pairs.py), its riders riding none of them."""
        author = _user("author")
        event = self.event(author)
        Competition.objects.filter(pk=event.pk).update(virtual_ride=self.ride.pk, is_deleted=True)
        self.assertEqual(self.watchable(author, mode="free"), {self.rider.pk: False, self.free.pk: False})

    def test_an_admin_watches_anyone_beside_them_and_a_participant_not_the_admin(self):
        admin = _user("admin", role=User.Role.ADMIN)
        self.assertEqual(self.watchable(admin, mode="free"), {self.rider.pk: True, self.free.pk: True})
        self.assertEqual(self.watchable(self.free, mode="free")[admin.pk], False)

    def test_through_the_desktop_app_an_admin_watches_as_a_participant(self):
        admin = _user("admin", role=User.Role.ADMIN)
        token, _row = _token(admin)
        answer = Client().post(
            f"{API}/presence",
            json.dumps({**RIDE, "mode": "free"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
        )
        self.assertEqual(answer.status_code, 200)
        seen = {r["user_id"]: r["watchable"] for r in answer.json()["riders"]}
        self.assertEqual(seen, {self.rider.pk: False, self.free.pk: False})

    def test_a_workout_together_s_host_watches_its_riders_as_a_coach_would(self):
        """A workout together rides the road as a ride together does (specs/723-group-workouts): its host -- the coach
        who gathered it -- watches its riders, each on their own workout (tmp tasks: the coach watching them)."""
        coach, trainee = _user("coach"), _user("trainee")
        workout = GroupRide.objects.create(
            route="center", host=coach, start_at=timezone.now() - timedelta(minutes=1), kind=GroupRide.Kind.PLAN
        )
        for member in (coach, trainee):
            workout.memberships.create(user=member)
        knows = f"/presence?protocol={protocol.CURRENT}"
        state = {**RIDE, "mode": "plan", "group_id": workout.pk}
        self.assertEqual(self.post(self.member(trainee), knows, state).status_code, 200)
        riders = self.post(self.member(coach), knows, state).json()["riders"]
        self.assertEqual({r["user_id"]: r["watchable"] for r in riders}[trainee.pk], True)

    def test_a_ride_s_rider_whose_page_went_off_is_never_watched(self):
        self.ride.memberships.filter(user=self.rider).update(seen_at=timezone.now(), distance_m=100)
        self.rider.live_ride.delete()
        riders = self.ride_as(self.host, mode="free", group_id=self.ride.pk)
        grey = [r for r in riders if r["user_id"] == self.rider.pk]
        self.assertEqual([(r["away"], r["watchable"]) for r in grey], [(True, False)])


# what the rider's page sends of its HUD (specs/715-watching-riders): a workout's fifth step of nine, its power held by
# the trainer
HUD = {
    "ride_s": 754.2,
    "gain_m": 81,
    "hr_zone": 3,
    "hr_strap": True,
    "gear": [2, 50, 6, 17],
    "lock": "shut",
    "hold": "act-ok",
    "avg_w": 187,
    "plan": {
        "named": True,
        "i": 4,
        "n": 9,
        "base": 1,
        "steps": [{"min": 5, "w": 150, "role": "warmup"}, {"min": 1, "w": 300, "cad": 95, "name": "Sprint"}],
        "target_w": 300,
        "left_s": 31.5,
        "st": 28.5,
        "started": True,
        "erg": True,
        "remaining_s": 900,
        "progress": 0.4,
        "zone_pct": 80,
        "aims": True,
        "avg_cad": 93,
    },
}


class WatchedHudTests(_Riding):
    """What a rider's HUD shows beyond the riders table's figures goes to a member who may watch them alone, the
    pulse's zone only where the pulse goes too (the maintainer, 2026-12-23)."""

    def setUp(self):
        super().setUp()
        self.ride_as(self.rider, mode="free", group_id=self.ride.pk, heart_rate_bpm=150, watch=HUD)

    def seen(self, user, **state):
        return {r["user_id"]: r for r in self.ride_as(user, **state)}

    def test_the_host_who_may_watch_gets_the_rider_s_hud_and_a_free_rider_beside_them_none(self):
        host_sees = self.seen(self.host, mode="free", group_id=self.ride.pk, watching=self.rider.pk)[self.rider.pk][
            "watch"
        ]
        self.assertEqual(
            [host_sees[k] for k in ("ride_s", "gain_m", "gear", "lock", "lock_w", "hold", "avg_w")],
            [754.2, 81, [2, 50, 6, 17], "shut", None, "act-ok", 187],
        )
        plan = host_sees["plan"]
        self.assertEqual(
            [plan[k] for k in ("i", "n", "base", "target_w", "left_s", "avg_cad")], [4, 9, 1, 300, 31.5, 93]
        )
        self.assertEqual([(s["w"], s["name"]) for s in plan["steps"]], [(150, ""), (300, "Sprint")])
        self.assertIsNone(self.seen(self.free, mode="free", watching=self.rider.pk)[self.rider.pk]["watch"])

    def test_the_pulse_s_zone_and_its_strap_go_where_the_pulse_goes(self):
        # the host of a ride no event holds watches its rider, but sees no pulse, nor its zone
        host_sees = self.seen(self.host, mode="free", group_id=self.ride.pk, watching=self.rider.pk)[self.rider.pk]
        self.assertEqual(
            [host_sees["heart_rate_bpm"], host_sees["watch"]["hr_zone"], host_sees["watch"]["hr_strap"]],
            [None, None, False],
        )
        # the author of the event that holds the ride, riding in it, gets both
        author = _user("author")
        Competition.objects.filter(pk=self.event(author).pk).update(virtual_ride=self.ride.pk)
        self.ride.memberships.create(user=author)
        author_sees = self.seen(author, mode="free", group_id=self.ride.pk, watching=self.rider.pk)[self.rider.pk]
        self.assertEqual(
            [author_sees["heart_rate_bpm"], author_sees["watch"]["hr_zone"], author_sees["watch"]["hr_strap"]],
            [150, 3, True],
        )

    def test_a_hud_the_site_cannot_take_is_dropped_and_the_presence_kept(self):
        many = {**HUD, "plan": {**HUD["plan"], "steps": [{"min": 1, "w": 200}] * 13}}
        self.ride_as(self.rider, mode="free", group_id=self.ride.pk, distance_m=150, watch=many)
        host_sees = self.seen(self.host, mode="free", group_id=self.ride.pk, watching=self.rider.pk)[self.rider.pk]
        self.assertEqual((host_sees["distance_m"], host_sees["watch"]), (150, None))

    def test_a_page_that_sends_no_hud_leaves_none_from_before(self):
        self.ride_as(self.rider, mode="free", group_id=self.ride.pk)
        self.assertIsNone(
            self.seen(self.host, mode="free", group_id=self.ride.pk, watching=self.rider.pk)[self.rider.pk]["watch"]
        )

    def test_only_the_rider_the_member_watches_comes_with_their_hud(self):
        """Review of #715, cycle 5: a coach of a workout of twenty got every rider's HUD each second, watching one."""
        self.ride_as(self.free, mode="free", watch=HUD)
        admin = _user("admin", role=User.Role.ADMIN)
        seen = self.seen(admin, mode="free", watching=self.rider.pk)
        self.assertEqual((seen[self.rider.pk]["watch"]["ride_s"], seen[self.free.pk]["watch"]), (754.2, None))
        # watching nobody, the host gets the HUD of none of the riders they may watch
        self.assertIsNone(self.seen(self.host, mode="free", group_id=self.ride.pk)[self.rider.pk]["watch"])
