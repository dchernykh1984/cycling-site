"""A rider's state carries the moment their page read it, by the site's clock as the page reckons it: the others'
pages carry the rider on from it, their way to the site counted (tmp/tasks.txt task 7: riders jerking in a group,
the way to the site left out of how old a state was)."""

from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from tests.test_virtual_ride_api import MemberClientMixin, _user
from trainer import live
from trainer.models import GroupRide, LiveRider


class SampleTimeTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.anna, self.boris = _user("anna"), _user("boris")
        self.client_a, self.client_b = self.member(self.anna), self.member(self.boris)
        self.t = timezone.now().replace(microsecond=0)

    def ride(self, client, at, **state):
        body = {"status": "ride", "route": "center", "mode": "free", "distance_m": 100, "speed_ms": 10, **state}
        with mock.patch("django.utils.timezone.now", return_value=at):
            return self.post(client, "/presence", body)

    def boris_age_seen_by_anna(self, **said):
        """Boris's state comes at t, saying what it says of when his page read it; Anna asks a second later."""
        self.assertEqual(self.ride(self.client_b, self.t, **said).status_code, 200)
        answer = self.ride(self.client_a, self.t + timedelta(seconds=1)).json()
        return [r["age_s"] for r in answer["riders"]]

    def ms(self, at):
        return round(at.timestamp() * 1000)

    def test_the_others_carry_a_rider_on_from_when_their_page_read_the_state(self):
        # read 0.4 s before it came: as old as that when it came, and a second older when Anna asks
        self.assertEqual(self.boris_age_seen_by_anna(at_ms=self.ms(self.t - timedelta(milliseconds=400))), [1.4])
        self.assertEqual(LiveRider.objects.get(user=self.boris).sampled_at, self.t - timedelta(milliseconds=400))

    def test_a_rider_gone_off_is_as_old_as_their_last_state_was_when_read(self):
        """(review) Counted from when it came, one silent just before the line was told too late to have been home
        first: the others were told they had won."""
        race = GroupRide.objects.create(
            route="center", route_name="Center loop", host=self.anna, start_at=self.t - timedelta(minutes=5)
        )
        for rider in (self.anna, self.boris):
            race.memberships.create(user=rider)
        racing = {"mode": "race", "group_id": race.pk}
        self.ride(self.client_b, self.t, at_ms=self.ms(self.t - timedelta(milliseconds=400)), **racing)
        answer = self.ride(self.client_a, self.t + timedelta(minutes=1), **racing).json()
        self.assertEqual([(r["away"], r["age_s"]) for r in answer["riders"]], [(True, 60.4)])

    def test_a_page_that_does_not_say_is_read_as_its_state_came(self):
        self.assertEqual(self.boris_age_seen_by_anna(), [1.0])
        self.assertEqual(LiveRider.objects.get(user=self.boris).sampled_at, self.t)
        self.assertEqual(self.boris_age_seen_by_anna(at_ms=None), [1.0])

    def test_a_row_written_before_pages_said_is_read_as_it_came(self):
        self.ride(self.client_b, self.t)
        LiveRider.objects.filter(user=self.boris).update(sampled_at=None)
        answer = self.ride(self.client_a, self.t + timedelta(seconds=1)).json()
        self.assertEqual([r["age_s"] for r in answer["riders"]], [1.0])

    def test_a_word_after_the_coming_or_long_before_it_is_read_as_the_state_came(self):
        # a page whose clock the site has not set yet, or set wrong, or a number that is no moment at all
        for said in (self.t + timedelta(seconds=2), self.t - live.SAMPLE_SLACK - timedelta(milliseconds=1)):
            with self.subTest(said=said):
                self.assertEqual(self.boris_age_seen_by_anna(at_ms=self.ms(said)), [1.0])
        self.assertEqual(self.boris_age_seen_by_anna(at_ms=10**20), [1.0])
        # as far back as the slack, it stands
        self.assertEqual(self.boris_age_seen_by_anna(at_ms=self.ms(self.t - live.SAMPLE_SLACK)), [6.0])

    def test_a_moment_before_the_epoch_is_refused(self):
        self.assertEqual(self.ride(self.client_b, self.t, at_ms=-1).status_code, 422)
