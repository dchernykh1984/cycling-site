"""A ride or race together whose rider's page went off -- a power cut, a crash -- goes on without them and takes them
back where they were (the maintainer, 2026-12-03): the clock runs on, as for a rider who fell there, and the others see
them stood there meanwhile, until they come back, save a ride of it or it closes (trainer.live.left_off,
away_beside)."""

from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from tests.test_virtual_ride_colours import COLOURS
from trainer import live
from trainer.models import GroupRide, GroupRideMember, LiveRider


class ResumeTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.anna_user, self.boris_user = _user("anna"), _user("boris")
        self.anna, self.boris = self.member(self.anna_user), self.member(self.boris_user)
        self.group = GroupRide.objects.create(
            route="center", host=self.anna_user, start_at=timezone.now() - timedelta(minutes=10)
        )
        for user in (self.anna_user, self.boris_user):
            GroupRideMember.objects.create(group=self.group, user=user)

    def ride(self, client, metres: float, finished_s: float | None = None):
        """The page's poll while riding the group, at ``metres`` along its course, past its line at ``finished_s``."""
        body = {"status": "ride", "route": "center", "group_id": self.group.pk, "distance_m": metres}
        return self.post(client, "/presence", {**body, "finished_s": finished_s}).json()

    def resume_m(self, client):
        return client.get(f"{API}/groups/{self.group.pk}").json()["resume_m"]

    def back_to(self, client) -> tuple:
        """Where the member's page comes back to the ride, and their time at its line if they had passed it."""
        group = client.get(f"{API}/groups/{self.group.pk}").json()
        return group["resume_m"], group["resume_finished_s"]

    def gone_off(self, user):
        """The member's page stops polling: their row goes stale."""
        stale = timezone.now() - timedelta(seconds=live.ONLINE_SECONDS + 5)
        LiveRider.objects.filter(user=user).update(updated_at=stale)

    def seen_by_boris(self, metres: float = 4000) -> dict:
        (anna,) = [r for r in self.ride(self.boris, metres)["riders"] if r["user_id"] == self.anna_user.pk]
        return anna

    def test_an_away_rider_s_drag_area_goes_out_to_a_hundredth(self):
        # (review of #714) a row last written before the drag area came rounded holds it to a thousandth, of the exact
        # weight: shown standing away, it goes out to a hundredth as every other
        self.ride(self.anna, 5230.5)
        LiveRider.objects.filter(user=self.anna_user).update(cda=0.4137)
        self.gone_off(self.anna_user)
        anna = self.seen_by_boris()
        self.assertTrue(anna["away"])
        self.assertEqual(anna["cda"], 0.41)

    def test_an_away_rider_goes_out_with_the_colours_they_chose(self):
        # (review of #803) a page that comes to the ride meanwhile draws them in these once they are back
        chosen = dict(zip(COLOURS, ("mint", "raspberry", "lemon", "lime"), strict=True))
        body = {"status": "ride", "route": "center", "group_id": self.group.pk, "distance_m": 5230.5}
        self.assertEqual(self.post(self.anna, "/presence", {**body, **chosen}).status_code, 200)
        self.gone_off(self.anna_user)
        anna = self.seen_by_boris()
        self.assertTrue(anna["away"])
        self.assertEqual({name: anna[name] for name in COLOURS}, chosen)

    def test_a_member_s_last_place_is_kept_and_offered_back_to_them_alone(self):
        self.ride(self.anna, 5230.5)
        self.assertEqual(self.resume_m(self.anna), 5230.5)
        # Boris never rode it: he joins from its start, as a latecomer does
        self.assertIsNone(self.resume_m(self.boris))
        self.ride(self.anna, 6120.0)
        self.assertEqual(self.resume_m(self.anna), 6120.0)

    def test_a_rider_cooling_down_past_the_line_comes_back_with_their_time_there_and_is_seen_with_it(self):
        """(the maintainer, 2026-12-05) A rider rides on past the line to cool down and saves the ride after: a page
        back in the meantime -- this device's or another's -- carries on from the race's result, not finishing anew, and
        the others see the time while the page is off."""
        self.ride(self.anna, 5230.5)
        self.assertEqual(self.back_to(self.anna), (5230.5, None))
        self.ride(self.anna, 6000.0, finished_s=612.4)
        self.ride(self.anna, 6100.0)  # a page back that does not know it yet takes nothing away
        self.assertEqual(self.back_to(self.anna), (6100.0, 612.4))
        self.gone_off(self.anna_user)
        anna = self.seen_by_boris()
        self.assertEqual((anna["away"], anna["finished_s"]), (True, 612.4))
        self.assertEqual(self.back_to(self.boris), (4000.0, None))  # his own place, and her time not his
        self.post(self.anna, "/rides", _ride(group_id=self.group.pk))
        self.assertEqual(self.back_to(self.anna), (None, None))  # saved: nothing to come back to

    def test_a_ride_saved_or_closed_takes_nobody_back(self):
        self.ride(self.anna, 5230.5)
        GroupRide.objects.filter(pk=self.group.pk).update(cancelled=True)
        self.assertIsNone(live.left_off(GroupRide.objects.get(pk=self.group.pk), self.group.memberships.first()))
        GroupRide.objects.filter(pk=self.group.pk).update(cancelled=False)
        self.assertEqual(self.post(self.anna, "/rides", _ride(group_id=self.group.pk)).status_code, 201)
        self.assertIsNone(self.resume_m(self.anna))

    def test_the_others_see_a_rider_whose_page_went_off_stood_where_they_were_until_they_come_back(self):
        self.ride(self.anna, 5230.5)
        self.gone_off(self.anna_user)
        anna = self.seen_by_boris()
        self.assertEqual((anna["away"], anna["distance_m"], anna["speed_ms"], anna["power_w"]), (True, 5230.5, 0.0, 0))
        self.ride(self.anna, 5231.0)  # back on her page
        self.assertFalse(self.seen_by_boris()["away"])

    def test_riders_gone_off_cost_the_others_no_query_each(self):
        # asked every second by every rider of the ride (audit, 2026-12-24)
        self.ride(self.anna, 5230.5)
        self.gone_off(self.anna_user)
        self.ride(self.boris, 3999)  # his first call makes his row
        with CaptureQueriesContext(connection) as one:
            self.ride(self.boris, 4000)
        for name in ("clara", "dana", "erlan"):
            user = _user(name)
            GroupRideMember.objects.create(group=self.group, user=user, seen_at=timezone.now(), distance_m=100.0)
            LiveRider.objects.create(user=user, group=self.group, status=LiveRider.Status.RIDE)
            self.gone_off(user)
        with CaptureQueriesContext(connection) as four:
            riders = self.ride(self.boris, 4001)["riders"]
        self.assertEqual(len([r for r in riders if r["away"]]), 4)
        self.assertEqual(len(four), len(one))

    def test_a_rider_who_saved_the_ride_or_never_rode_it_is_not_stood_on_the_road(self):
        riders = self.ride(self.boris, 4000)["riders"]
        self.assertEqual([r for r in riders if r["away"]], [])  # Anna never rode it
        self.ride(self.anna, 5230.5)
        self.post(self.anna, "/rides", _ride(group_id=self.group.pk))
        self.gone_off(self.anna_user)
        self.assertEqual([r for r in self.ride(self.boris, 4000)["riders"] if r["away"]], [])

    def test_only_its_own_riders_see_one_stood_on_its_road(self):
        self.ride(self.anna, 5230.5)
        self.gone_off(self.anna_user)
        stranger = self.member(_user("vera"))
        body = {"status": "ride", "route": "center", "mode": "free", "distance_m": 4000}
        self.assertEqual(self.post(stranger, "/presence", body).json()["riders"], [])
