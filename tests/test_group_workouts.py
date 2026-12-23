"""A workout together (specs/723-group-workouts): a third kind of group, gathered in Workout, everyone riding their own
workout; it rides the road as a ride together does, and is given only to a page or app that knows it."""

import json
from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone, translation

from accounts.models import User
from api.endpoints.virtual_ride import GroupKind
from api.router import api
from calendar_app.models import Competition, CompetitionInvite
from registrations.tests import make_competition, make_open_competition, make_user
from tests.test_virtual_ride_api import _ride
from trainer import protocol, records
from trainer.models import GroupRide, GroupRideMember, VirtualRide
from training.models import FtpValue, ReadyWorkout, Workout

API = "/api/v1/virtual-ride"
KNOWS = f"?protocol={protocol.WORKOUTS_TOGETHER}"
# a ramp test's one step, as #712's tests write it
RAMP = [{"kind": "power", "min": 1, "w": 100}]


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


SHARES = [{"kind": "power", "min": 10, "pct": 50}, {"kind": "power", "min": 5, "pct": 100}]


class WorkoutForAllTests(GroupWorkoutTestCase):
    """The creator's one workout for all (the maintainer, 2026-12-23): a copy as gathered, each rider riding it by their
    own FTP; one with none is told so, and may type theirs."""

    def _own(self, steps=SHARES, name="Sweet spot"):
        return Workout.objects.create(owner=self.host, name=name, steps=steps)

    def _ftp(self, user, watts):
        FtpValue.objects.create(user=user, day=timezone.localdate(), watts=watts, kind=FtpValue.Kind.ACCEPTED)

    def test_each_rider_is_given_it_in_their_own_watts(self):
        group = self.gather(workout_id=self._own().pk).json()["id"]
        self._ftp(self.friend, 200)
        card = self.client_of(self.friend).get(f"{API}/groups/{group}{KNOWS}").json()["workout"]
        self.assertEqual((card["name"], card["needs_ftp"], card["in_watts"]), ("Sweet spot", False, False))
        self.assertEqual([step["w"] for step in card["steps"]], [100, 200])

    def test_a_rider_with_no_ftp_is_told_it_needs_one(self):
        group = self.gather(workout_id=self._own().pk).json()["id"]
        card = self.client_of(self.stranger).get(f"{API}/groups/{group}{KNOWS}").json()["workout"]
        self.assertTrue(card["needs_ftp"])

    def test_one_in_watts_says_so(self):
        workout = self._own(steps=[{"kind": "power", "min": 10, "w": 180}])
        card = self.gather(workout_id=workout.pk).json()["workout"]
        self.assertTrue(card["in_watts"])

    def test_its_copy_stays_as_gathered_whatever_its_creator_changes_afterwards(self):
        workout = self._own()
        group = self.gather(workout_id=workout.pk).json()["id"]
        Workout.objects.filter(pk=workout.pk).update(name="Changed", steps=[{"kind": "free", "min": 1}])
        workout.delete()
        self.assertEqual(GroupRide.objects.get(pk=group).workout["name"], "Sweet spot")

    def test_a_ready_workout_is_named_in_the_page_s_language(self):
        ready = ReadyWorkout.objects.create(
            group=ReadyWorkout.Group.BASE, name_ru="Tempo RU", name_kk="Tempo KK", name_en="Tempo", steps=SHARES
        )
        group = self.gather(ready_id=ready.pk).json()["id"]
        card = self.client_of(self.friend).get(f"{API}/groups/{group}{KNOWS}", HTTP_X_PAGE_LANGUAGE="en").json()
        self.assertEqual(card["workout"]["name"], "Tempo")

    def test_it_is_a_workout_together_s_one_of_the_creator_s_own_or_a_ready_one(self):
        self.assertEqual(self.gather(kind="ride", workout_id=self._own().pk).status_code, 422)
        theirs = Workout.objects.create(owner=self.friend, name="Theirs", steps=SHARES)
        self.assertEqual(self.gather(workout_id=theirs.pk).status_code, 404)

    def test_it_names_what_it_was_copied_from_for_a_repeat(self):
        own = self._own()
        self.assertEqual(self.gather(workout_id=own.pk).json()["workout"]["workout_id"], own.pk)
        ready = ReadyWorkout.objects.create(group=ReadyWorkout.Group.BASE, name="Tempo", steps=SHARES)
        later = (timezone.now() + timedelta(hours=5)).isoformat()  # one group of a member's within an hour
        card = self.gather(ready_id=ready.pk, start_at=later).json()["workout"]
        self.assertEqual((card["workout_id"], card["ready_id"]), (None, ready.pk))

    def test_each_rides_their_own_when_none_is_set(self):
        self.assertIsNone(self.gather().json()["workout"])


class SavedForAllTests(GroupWorkoutTestCase):
    """A ride on a workout for all counts as its workout ridden alone counts (spec 723): linked to the ready one, the
    creator's own for the creator, and an FTP test proposing everyone's FTP."""

    def saved(self, user, group):
        if user != self.host:
            joined = self.client_of(user).post(f"{API}/groups/{group}/join{KNOWS}", content_type="application/json")
            self.assertEqual(joined.status_code, 200, joined.content)
        answer = self.client_of(user).post(
            f"{API}/rides",
            json.dumps(_ride(kind="plan", group_id=group, peak_1m_w=380)),
            content_type="application/json",
        )
        self.assertEqual(answer.status_code, 201, answer.content)
        return answer.json(), VirtualRide.objects.get(pk=answer.json()["ride"]["id"])

    def test_a_ready_ftp_test_ridden_together_proposes_each_rider_s_ftp(self):
        ramp = ReadyWorkout.objects.create(group="ftp_test", name="Ramp", test_rule="ramp_1m_75", steps=RAMP)
        answer, ride = self.saved(self.friend, self.gather(ready_id=ramp.pk).json()["id"])
        self.assertEqual(ride.ready_workout, ramp)
        self.assertEqual(answer["ftp_test"], {"watts": 285, "proposed": True, "why": None})

    def test_the_creator_s_own_test_proposes_everyone_s_ftp_and_is_linked_to_the_creator_s_ride_alone(self):
        own = Workout.objects.create(owner=self.host, name="My ramp", test_rule="ramp_1m_75", steps=RAMP)
        group = self.gather(workout_id=own.pk).json()["id"]
        answer, ride = self.saved(self.friend, group)
        self.assertIsNone(ride.workout)
        self.assertEqual(answer["ftp_test"]["watts"], 285)
        self.assertEqual(self.saved(self.host, group)[1].workout, own)

    def test_a_rider_who_left_and_sends_their_ride_again_is_answered_the_same_test(self):
        # left before the save, the ride keeps no group, the creator's own workout none of theirs: its resend found no
        # rule and said no test, though the first save proposed one (review, cycle 6)
        own = Workout.objects.create(owner=self.host, name="My ramp", test_rule="ramp_1m_75", steps=RAMP)
        group = self.gather(workout_id=own.pk).json()["id"]
        self.client_of(self.friend).post(f"{API}/groups/{group}/join{KNOWS}", content_type="application/json")
        GroupRideMember.objects.filter(group_id=group, user=self.friend).update(left_at=timezone.now())
        body = json.dumps(_ride(kind="plan", group_id=group, peak_1m_w=380, client_id="ride-left-0001"))
        rider = self.client_of(self.friend)
        first = rider.post(f"{API}/rides", body, content_type="application/json").json()
        again = rider.post(f"{API}/rides", body, content_type="application/json").json()
        self.assertIsNone(VirtualRide.objects.get(pk=first["ride"]["id"]).group)
        self.assertEqual((first["ftp_test"]["watts"], again["ftp_test"]), (285, first["ftp_test"]))


class TypedFtpTests(GroupWorkoutTestCase):
    def test_a_rider_types_their_ftp_and_rides_with_it(self):
        answer = self.client_of(self.friend).post(
            f"{API}/training/ftp", {"ftp_w": 210}, content_type="application/json"
        )
        self.assertEqual(answer.status_code, 200, answer.content)
        kept = FtpValue.objects.get(user=self.friend)
        self.assertEqual((kept.watts, kept.kind, kept.source), (210, FtpValue.Kind.ACCEPTED, "typed"))
        self.assertEqual(self.client_of(self.friend).get(f"{API}/training/ftp").json()["ftp_w"], 210)

    def test_one_kept_is_never_replaced_by_a_typed_one(self):
        for kind in (FtpValue.Kind.ACCEPTED, FtpValue.Kind.SERVICE):
            FtpValue.objects.all().delete()
            FtpValue.objects.create(user=self.friend, day=timezone.localdate(), watts=250, kind=kind)
            answer = self.client_of(self.friend).post(
                f"{API}/training/ftp", {"ftp_w": 120}, content_type="application/json"
            )
            self.assertEqual(answer.status_code, 409, kind)
            self.assertFalse(FtpValue.objects.filter(user=self.friend, source="typed").exists())

    def test_one_out_of_bounds_is_refused(self):
        for watts in (0, 5000):
            answer = self.client_of(self.friend).post(
                f"{API}/training/ftp", {"ftp_w": watts}, content_type="application/json"
            )
            self.assertEqual(answer.status_code, 422)
