"""Leaving a group race or ride by hand (the maintainer, 2026-12-07): a race left after the rider's own start is over
for them -- as telling its judges "I'm done": did not finish, their bib and crossings kept, no way back into it; before
their own start, and from a ride together, they may come back, a ride together taking them from its start."""

from datetime import timedelta

from django.test import Client, TestCase
from django.utils import timezone

from accounts.models import User
from protocols.models import FinishTimesUpload, StartListUpload
from registrations.tests import make_user
from tests.test_virtual_race import RaceTestCase
from tests.test_virtual_ride_api import _ride
from trainer import live, race
from trainer.models import GroupRide, GroupRideMember, LiveRider, VirtualRide

API = "/api/v1/virtual-ride"


def _member(username):
    return make_user(username, role=User.Role.PARTICIPANT, first_name=username.title(), last_name="Rider")


def _client_of(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


class LeavingTests(TestCase):
    def setUp(self):
        self.host = _member("host")
        self.anna = _member("anna")

    def group(self, kind=GroupRide.Kind.RACE, started_s_ago=300, **fields):
        group = GroupRide.objects.create(
            route="center",
            route_name="Center loop",
            kind=kind,
            host=self.host,
            start_at=timezone.now() - timedelta(seconds=started_s_ago),
            **fields,
        )
        GroupRideMember.objects.create(group=group, user=self.host, seen_at=timezone.now(), distance_m=900)
        return group

    def rode(self, group, user):
        """The rider's page seen on the group's road (live.keep_place)."""
        return GroupRideMember.objects.create(group=group, user=user, seen_at=timezone.now(), distance_m=1200)

    def leave(self, user, group):
        return _client_of(user).post(f"{API}/groups/{group.pk}/leave")

    def join(self, user, group):
        return _client_of(user).post(f"{API}/groups/{group.pk}/join")

    def test_a_race_left_after_the_riders_start_is_over_for_them(self):
        group = self.group()
        self.rode(group, self.anna)
        self.assertTrue(_client_of(self.anna).get(f"{API}/groups/{group.pk}").json()["abandons"])  # the page asks
        answer = self.leave(self.anna, group).json()
        self.assertTrue(answer["left"])
        self.assertIsNone(answer["resume_m"])  # nowhere to come back to
        self.assertIsNotNone(GroupRideMember.objects.get(group=group, user=self.anna).left_at)  # kept, marked left
        self.assertEqual(self.join(self.anna, group).status_code, 409)
        self.assertTrue(_client_of(self.anna).get(f"{API}/groups/{group.pk}").json()["left"])
        self.assertFalse(_client_of(self.anna).get(f"{API}/groups/{group.pk}").json()["abandons"])  # nothing to leave

    def test_leaving_a_race_again_does_not_free_the_rider_to_join_it(self):
        group = self.group()
        self.rode(group, self.anna)
        self.leave(self.anna, group)
        self.assertTrue(self.leave(self.anna, group).json()["left"])
        self.assertTrue(GroupRideMember.objects.filter(group=group, user=self.anna, left_at__isnull=False).exists())
        self.assertEqual(self.join(self.anna, group).status_code, 409)

    def test_a_rider_who_left_moves_on_in_it_no_more_and_takes_no_place_in_it(self):
        group = self.group()
        member = self.rode(group, self.anna)
        self.leave(self.anna, group)
        riding = {"status": "ride", "route": "center", "group_id": group.pk, "distance_m": 5000}
        _client_of(self.anna).post(f"{API}/presence", riding, content_type="application/json")
        member.refresh_from_db()
        self.assertEqual(member.distance_m, 1200)  # a page still riding it moves them on no more
        self.assertIsNone(LiveRider.objects.get(user=self.anna).group_id)
        saved = _client_of(self.anna).post(f"{API}/rides", _ride(group_id=group.pk), content_type="application/json")
        self.assertEqual(saved.status_code, 201)
        self.assertIsNone(VirtualRide.objects.get(user=self.anna).group_id)  # their own ride, out of its places

    def test_a_race_saved_as_ones_own_ride_and_then_left_is_left_for_good(self):
        """The page's order on Save: the ride kept as the rider's own, out of the group, then the race left."""
        group = self.group()
        self.rode(group, self.anna)
        _client_of(self.anna).post(f"{API}/rides", _ride(finish_m=1200), content_type="application/json")
        self.assertTrue(self.leave(self.anna, group).json()["left"])

    def test_a_host_who_leaves_their_race_for_good_still_hosts_it(self):
        group = self.group()  # its host rode it past its start
        self.rode(group, self.anna)
        self.assertTrue(self.leave(self.host, group).json()["left"])
        group.refresh_from_db()
        self.assertEqual((group.host_id, group.cancelled), (self.host.pk, False))

    def test_a_ride_saved_after_leaving_keeps_the_races_wind_and_start(self):
        group = self.group(wind_ms=8.0, wind_from_deg=90, start_m=500)
        self.rode(group, self.anna)
        self.leave(self.anna, group)
        ride = _ride(group_id=group.pk, wind_ms=0, wind_from_deg=0, start_m=0, finish_m=2400)
        _client_of(self.anna).post(f"{API}/rides", ride, content_type="application/json")
        saved = VirtualRide.objects.get(user=self.anna)
        got = (saved.group_id, saved.wind_ms, saved.wind_from_deg, saved.start_m, saved.finish_m)
        self.assertEqual(got, (None, 8.0, 90, 500, 2400))  # ended where they left it, not at the race's finish

    def test_a_rider_who_left_is_off_the_others_road_at_once(self):
        group = self.group()
        self.rode(group, self.anna)
        LiveRider.objects.create(user=self.anna, status=LiveRider.Status.RIDE, route="center", group=group)
        self.leave(self.anna, group)
        self.assertIsNone(LiveRider.objects.get(user=self.anna).group_id)

    def test_the_others_do_not_see_a_rider_who_left_stood_on_the_road(self):
        group = self.group()
        self.rode(group, self.anna)
        host = LiveRider.objects.create(user=self.host, status=LiveRider.Status.RIDE, route="center", group=group)
        self.assertEqual([m.user_id for m in live.away_beside(host)], [self.anna.pk])  # gone off: grey on the road
        self.leave(self.anna, group)
        self.assertEqual(live.away_beside(host), [])

    def test_a_host_who_leaves_hands_the_race_to_a_rider_still_in_it(self):
        group = self.group()
        GroupRideMember.objects.filter(group=group, user=self.host).update(seen_at=None)  # the host never rode it
        self.rode(group, self.anna)
        self.leave(self.anna, group)  # anna joined first, and left it for good
        bob = _member("bob")
        self.rode(group, bob)
        self.leave(self.host, group)
        group.refresh_from_db()
        self.assertEqual((group.host_id, group.cancelled), (bob.pk, False))

    def test_a_host_who_leaves_a_started_race_only_riders_who_left_are_in_leaves_it_be(self):
        # a race that has started is not cancelled: what was ridden in it stays (specs/716-invite-only-virtual-rides)
        group = self.group()
        GroupRideMember.objects.filter(group=group, user=self.host).update(seen_at=None)
        self.rode(group, self.anna)
        self.leave(self.anna, group)
        self.leave(self.host, group)
        group.refresh_from_db()
        self.assertFalse(group.cancelled)

    def test_leaving_before_ones_own_start_lets_one_back(self):
        group = self.group(started_s_ago=-120)  # it starts in two minutes, the rider on its line counting down
        self.rode(group, self.anna)
        self.assertFalse(self.leave(self.anna, group).json()["left"])
        self.assertFalse(GroupRideMember.objects.filter(group=group, user=self.anna).exists())
        self.assertEqual(self.join(self.anna, group).status_code, 200)

    def test_a_rider_past_its_line_finished_it_and_leaves_as_before(self):
        group = self.group()
        self.rode(group, self.anna)
        GroupRideMember.objects.filter(group=group, user=self.anna).update(finished_s=612.4)
        self.assertFalse(self.leave(self.anna, group).json()["left"])
        self.assertFalse(GroupRideMember.objects.filter(group=group, user=self.anna).exists())

    def test_a_rider_who_stood_on_its_line_and_went_back_before_the_start_leaves_as_before(self):
        group = self.group()
        GroupRideMember.objects.create(  # seen on its line a minute before its start, then gone back to the menu
            group=group, user=self.anna, seen_at=group.start_at - timedelta(minutes=1), distance_m=1000
        )
        self.assertFalse(_client_of(self.anna).get(f"{API}/groups/{group.pk}").json()["abandons"])
        self.assertFalse(self.leave(self.anna, group).json()["left"])
        self.assertEqual(self.join(self.anna, group).status_code, 200)

    def test_a_race_never_ridden_is_left_as_before(self):
        group = self.group()
        GroupRideMember.objects.create(group=group, user=self.anna)  # joined, never seen on its road
        self.leave(self.anna, group)
        self.assertFalse(GroupRideMember.objects.filter(group=group, user=self.anna).exists())

    def test_a_ride_together_left_takes_one_back_from_its_start(self):
        group = self.group(kind=GroupRide.Kind.RIDE)
        self.rode(group, self.anna)
        self.leave(self.anna, group)
        self.assertFalse(GroupRideMember.objects.filter(group=group, user=self.anna).exists())
        back = self.join(self.anna, group)
        self.assertEqual(back.status_code, 200)
        self.assertIsNone(back.json()["resume_m"])  # from its start, as a latecomer

    def test_a_time_trial_left_after_ones_own_start_is_left_not_refused(self):
        group = self.group(mode=GroupRide.Mode.ITT, itt_interval_s=30)
        self.rode(group, self.anna)  # second in its order: started 30 s after it, minutes ago
        self.assertTrue(self.leave(self.anna, group).json()["left"])


class LeftRidersCrossingsTests(RaceTestCase):
    def crossing(self, rider, group_id, at):
        """The rider's page sending a crossing of the line, made at `at`, with its next call."""
        crossed = {"point": 0, "at_ms": int(at.timestamp() * 1000), "last": False}
        body = {"status": "lobby", "group_id": group_id, "crossings": [crossed]}
        self.client_of(rider).post(f"{API}/presence", body, content_type="application/json")

    def test_a_rider_who_left_stays_on_the_start_list_as_others_join(self):
        """Did not finish: the protocols' program names so a rider on its start list with no finish."""
        group_id = self.make().json()["id"]
        anna = self.rider("anna", self.elite)
        self.join(anna, group_id)
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(minutes=10))
        GroupRideMember.objects.filter(group_id=group_id, user=anna).update(seen_at=timezone.now(), distance_m=3000)
        self.client_of(anna).post(f"{API}/groups/{group_id}/leave")
        self.join(self.rider("bob", self.elite), group_id)  # a latecomer: the start list written again
        self.assertEqual([line.split("#")[0] for line in self.stream(StartListUpload)], ["11", "12"])

    def test_leaving_before_ones_categorys_start_lets_one_back_with_the_same_bib(self):
        group_id = self.make(group_gap_s=300).json()["id"]
        eve = self.rider("eve", self.women)
        self.join(eve, group_id)
        # the race started two minutes ago, the women start three minutes on: eve on her line
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(minutes=2))
        GroupRideMember.objects.filter(group_id=group_id, user=eve).update(seen_at=timezone.now(), distance_m=0)
        bib = GroupRideMember.objects.get(group_id=group_id, user=eve).bib
        self.assertFalse(self.client_of(eve).post(f"{API}/groups/{group_id}/leave").json()["left"])
        self.assertEqual(self.join(eve, group_id).status_code, 200)
        self.assertEqual(GroupRideMember.objects.get(group_id=group_id, user=eve).bib, bib)

    def test_a_crossing_made_before_leaving_counts_though_it_comes_after(self):
        group_id = self.make().json()["id"]
        anna = self.rider("anna", self.elite)
        self.join(anna, group_id)
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(minutes=10))
        GroupRideMember.objects.filter(group_id=group_id, user=anna).update(seen_at=timezone.now(), distance_m=3000)
        self.client_of(anna).post(f"{API}/groups/{group_id}/leave")
        left = timezone.now() - timedelta(seconds=30)
        GroupRideMember.objects.filter(group_id=group_id, user=anna).update(left_at=left)
        self.crossing(anna, group_id, left - timedelta(seconds=10))  # made before leaving
        self.crossing(anna, group_id, left + timedelta(seconds=2))  # by a page whose clock runs ahead of the site's
        self.assertEqual(len(self.stream(FinishTimesUpload)), 2)
        self.crossing(anna, group_id, timezone.now())  # long after leaving: none
        self.assertEqual(len(self.stream(FinishTimesUpload)), 2)

    def test_a_rider_past_the_line_of_a_race_with_protocols_stays_on_its_start_list(self):
        group_id = self.make().json()["id"]
        anna = self.rider("anna", self.elite)
        self.join(anna, group_id)
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(minutes=10))
        GroupRideMember.objects.filter(group_id=group_id, user=anna).update(
            seen_at=timezone.now(), distance_m=9000, finished_s=540.0
        )
        self.assertEqual(self.client_of(anna).post(f"{API}/groups/{group_id}/leave").status_code, 409)
        self.assertTrue(GroupRideMember.objects.filter(group_id=group_id, user=anna, left_at=None).exists())

    def test_a_rider_who_left_a_race_with_protocols_takes_no_more_crossings(self):
        group_id = self.make().json()["id"]
        anna = self.rider("anna", self.elite)
        self.join(anna, group_id)
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(minutes=10))
        group = GroupRide.objects.select_related("competition").get(pk=group_id)
        GroupRideMember.objects.filter(group=group, user=anna).update(seen_at=timezone.now(), distance_m=3000)
        member = GroupRideMember.objects.get(group=group, user=anna)
        self.assertTrue(race.record_crossing(group, member, 0, timezone.now() - timedelta(minutes=2), False))
        self.client_of(anna).post(f"{API}/groups/{group_id}/leave")
        GroupRideMember.objects.filter(pk=member.pk).update(left_at=timezone.now() - timedelta(seconds=30))
        member.refresh_from_db()
        self.assertEqual(member.bib, "11")  # the bib stays the rider's
        self.assertFalse(race.record_crossing(group, member, 0, timezone.now() - timedelta(seconds=10), False))
        self.assertEqual(len(self.stream(FinishTimesUpload)), 1)  # the one from before it left
