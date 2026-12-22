"""A workout together (specs/723-group-workouts): a third kind of group, gathered in Workout, everyone riding their own
workout; it rides the road as a ride together does, and is given only to a page or app that knows it."""

from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone, translation

from accounts.models import User
from api.endpoints.virtual_ride import GroupKind
from api.router import api
from calendar_app.models import Competition, CompetitionInvite
from registrations.tests import make_competition, make_open_competition, make_user
from trainer import protocol, records
from trainer.models import GroupRide, VirtualRide

API = "/api/v1/virtual-ride"
KNOWS = f"?protocol={protocol.WORKOUTS_TOGETHER}"


def _member(username, role=User.Role.PARTICIPANT):
    return make_user(username, role=role, first_name=username.title(), last_name="Rider")


class GroupWorkoutTestCase(TestCase):
    def setUp(self):
        self.host = _member("host", User.Role.ORGANIZER)
        self.friend = _member("friend")
        self.stranger = _member("stranger")

    def client_of(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def gather(self, **over):
        start = (timezone.now() + timedelta(hours=2)).isoformat()
        payload = {"route": "granfondo", "route_name": "Granfondo 2026", "start_at": start, "kind": "plan", **over}
        return self.client_of(self.host).post(f"{API}/groups", payload, content_type="application/json")

    def riding(self, user, group: int | None, mode: str) -> set[int]:
        """Whom the member sees on the road, their page riding ``group`` (none: alone) in ``mode``."""
        state = {"status": "ride", "route": "granfondo", "mode": mode, "group_id": group, "distance_m": 10}
        answer = self.client_of(user).post(f"{API}/presence{KNOWS}", state, content_type="application/json")
        self.assertEqual(answer.status_code, 200, answer.content)
        return {r["user_id"] for r in answer.json()["riders"]}


class GatheringTests(GroupWorkoutTestCase):
    def test_it_is_a_third_kind_of_group(self):
        made = self.gather()
        self.assertEqual(made.status_code, 201, made.content)
        self.assertEqual(made.json()["kind"], "plan")

    def test_it_has_no_event_of_its_own_and_no_time_trial(self):
        event = make_open_competition(submitted_by=self.host)
        self.assertEqual(self.gather(competition_id=event.pk).status_code, 422)
        self.assertEqual(self.gather(mode="itt").status_code, 422)

    def test_it_has_no_finish_nor_checkpoints(self):
        # each rider's workout ends it (review, cycle 1: a finish kept from a free ride or a race went with it)
        self.assertEqual(self.gather(finish_m=3000).status_code, 422)
        self.assertEqual(self.gather(controls=[1000]).status_code, 422)
        self.assertEqual(self.gather(kind="ride", finish_m=3000).status_code, 201)


class KnownToTests(GroupWorkoutTestCase):
    """A page or app on the protocol before it would take a workout together for a race: it is not given one."""

    def test_its_lists_and_link_leave_it_out_for_a_page_that_names_no_protocol(self):
        group = self.gather().json()["id"]
        friend = self.client_of(self.friend)
        self.assertEqual(friend.get(f"{API}/groups/{group}").status_code, 404)
        self.assertEqual(friend.get(f"{API}/groups/{group}{KNOWS}").status_code, 200)
        self.assertNotIn(group, {g["id"] for g in friend.get(f"{API}/groups").json()})
        self.assertIn(group, {g["id"] for g in friend.get(f"{API}/groups{KNOWS}").json()})
        lobby = {"status": "lobby"}
        old = friend.post(f"{API}/presence", lobby, content_type="application/json").json()["groups"]
        new = friend.post(f"{API}/presence{KNOWS}", lobby, content_type="application/json").json()["groups"]
        self.assertNotIn(group, {g["id"] for g in old})
        self.assertIn(group, {g["id"] for g in new})

    def test_its_riders_are_named_riding_a_workout_to_a_page_that_names_no_protocol(self):
        # an app before it read their group as a group race (review, cycle 1)
        group = self.gather().json()["id"]
        self.assertEqual(self.client_of(self.friend).post(f"{API}/groups/{group}/join").status_code, 200)
        self.riding(self.friend, group, "plan")
        lobby = {"status": "lobby"}

        def told(suffix):
            online = self.client_of(self.stranger).post(
                f"{API}/presence{suffix}", lobby, content_type="application/json"
            )
            rider = next(r for r in online.json()["online"] if r["user_id"] == self.friend.pk)
            return rider["mode"], rider["group_id"], rider["group_kind"]

        self.assertEqual(told(""), ("plan", None, None))
        self.assertEqual(told(KNOWS), ("plan", group, "plan"))

    def test_a_ride_together_and_a_race_are_given_to_every_page_as_before(self):
        ride = self.gather(kind="ride").json()["id"]
        self.assertIn(ride, {g["id"] for g in self.client_of(self.friend).get(f"{API}/groups").json()})


class RoadTests(GroupWorkoutTestCase):
    def test_it_rides_with_the_free_riders_on_its_route(self):
        group = self.gather().json()["id"]
        self.assertEqual(self.client_of(self.friend).post(f"{API}/groups/{group}/join").status_code, 200)
        self.riding(self.friend, group, "plan")
        self.riding(self.stranger, None, "free")
        self.assertEqual(self.riding(self.stranger, None, "free"), {self.friend.pk})
        self.assertEqual(self.riding(self.friend, group, "plan"), {self.stranger.pk})

    def test_one_an_invite_only_event_opens_rides_apart(self):
        group = self.gather().json()["id"]
        event = make_competition(submitted_by=self.host, invite_only=True)
        Competition.objects.filter(pk=event.pk).update(virtual_ride=group)
        CompetitionInvite.objects.create(competition=event, user=self.friend)
        self.assertEqual(self.client_of(self.friend).post(f"{API}/groups/{group}/join").status_code, 200)
        self.riding(self.friend, group, "plan")
        self.riding(self.stranger, None, "free")
        self.assertEqual(self.riding(self.stranger, None, "free"), set())
        self.assertEqual(self.riding(self.friend, group, "plan"), set())


class SavedTests(GroupWorkoutTestCase):
    def test_its_riders_have_no_places_and_their_rides_are_named_a_workout_together(self):
        group = GroupRide.objects.get(pk=self.gather().json()["id"])
        for user, seconds in ((self.host, 1800), (self.friend, 1700)):
            VirtualRide.objects.create(
                user=user,
                route="granfondo",
                kind=VirtualRide.Kind.PLAN,
                group=group,
                duration_s=seconds,
                distance_m=20000,
                place=1,
                field_size=2,
            )
        records.rank_group(group)
        self.assertEqual(set(group.rides.values_list("place", "field_size")), {(None, None)})
        with translation.override("en"):
            self.assertEqual(group.rides.first().kind_label, "Workout together")


class DescribedTests(TestCase):
    def test_the_api_tells_a_group_s_own_kinds(self):
        # a ride's kinds stood for a group's in the description, both enums named "Kind", and the protocol's pin
        # (trainer/protocol.py) did not see a kind added
        self.assertEqual({kind.value for kind in GroupKind}, set(GroupRide.Kind.values))
        schemas = api.get_openapi_schema()["components"]["schemas"]
        ref = schemas["GroupOut"]["properties"]["kind"]["allOf"][0]["$ref"].rsplit("/", 1)[-1]
        self.assertEqual(set(schemas[ref]["enum"]), set(GroupRide.Kind.values))
