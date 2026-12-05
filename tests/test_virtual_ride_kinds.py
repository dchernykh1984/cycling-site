"""How the profile names each kind of virtual ride: a workout, a ride together, a group race, a time trial."""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from calendar_app.models import Competition
from registrations.tests import make_category, make_open_competition, make_registration
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer.models import GroupRide, GroupRideMember


class RideKindNameTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.anna = self.member(self.user)

    def recent(self) -> str:
        """The profile's list of recent rides, in Russian."""
        with translation_override("ru"):
            html = self.anna.get(reverse("account_profile")).content.decode()
        return html.split('id="virtual-rides"', 1)[1]

    def test_a_workout_is_called_a_workout(self):
        self.post(self.anna, "/rides", _ride(kind="plan"))
        with translation_override("ru"):
            word = gettext("Workout").lower()
        self.assertIn(f"Center loop, {word}", self.recent())

    def group_ride(self, **group):
        """A ride saved in a group, as the page saves every group ride: a race."""
        group = GroupRide.objects.create(route="center", host=self.user, start_at=timezone.now(), **group)
        GroupRideMember.objects.create(group=group, user=self.user)
        self.assertEqual(self.post(self.anna, "/rides", _ride(group_id=group.pk)).status_code, 201)
        return group

    def words(self, label) -> str:
        with translation_override("ru"):
            return str(label).lower()

    def test_a_ride_together_is_called_a_ride_together_not_a_race(self):
        self.group_ride(kind=GroupRide.Kind.RIDE)
        self.assertIn("Center loop, " + self.words(GroupRide.Kind.RIDE.label) + "<", self.recent())

    def test_a_race_with_friends_is_a_group_race_or_a_time_trial(self):
        self.group_ride()
        self.group_ride(mode=GroupRide.Mode.ITT)
        html = self.recent()
        self.assertIn("Center loop, " + self.words(GroupRide.Mode.GROUP.label) + "<", html)
        self.assertIn("Center loop, " + self.words(GroupRide.Mode.ITT.label) + "<", html)

    def test_a_race_of_an_event_names_the_event_in_the_reader_s_quotes(self):
        event = Competition.objects.create(title="Cup <1>", date_start=timezone.localdate())
        self.group_ride(competition=event)
        self.assertIn(
            "Center loop, " + self.words(GroupRide.Mode.GROUP.label) + " \xabCup &lt;1&gt;\xbb<", self.recent()
        )

    def test_the_api_names_the_group_a_ride_was_ridden_in(self):
        event = Competition.objects.create(title="Cup", date_start=timezone.localdate())
        self.group_ride(kind=GroupRide.Kind.RIDE)
        self.group_ride(mode=GroupRide.Mode.ITT, competition=event)
        self.post(self.anna, "/rides", _ride())
        rides = self.anna.get(f"{API}/rides").json()
        self.assertEqual(
            [(r["kind"], r["group_kind"], r["group_mode"], r["event_id"]) for r in rides],
            [("race", None, None, None), ("race", "race", "itt", event.pk), ("race", "ride", "group", None)],
        )

    def test_who_rides_where_names_the_kind_of_their_group(self):
        boris = _user("boris")
        group = GroupRide.objects.create(route="center", host=boris, start_at=timezone.now(), mode=GroupRide.Mode.ITT)
        GroupRideMember.objects.create(group=group, user=boris)
        self.post(self.member(boris), "/presence", {"status": "ride", "route": "center", "group_id": group.pk})
        online = self.post(self.anna, "/presence").json()["online"]
        self.assertEqual(
            [(o["group_id"], o["group_kind"], o["group_mode"]) for o in online], [(group.pk, "race", "itt")]
        )

    def test_a_ride_from_further_on_says_where_it_started(self):
        self.post(self.anna, "/rides", _ride(start_m=1800))
        with translation_override("ru"):
            words = gettext("start at km %(km)s") % {"km": "1,8"}
        self.assertIn(f", {words}</span>", self.recent())


class RouteTimeTests(MemberClientMixin, TestCase):
    """A route's time is a race over the whole of it, once: a ride together on a loop is ended wherever its riders
    like, and an event's race of three laps is three times the route."""

    def setUp(self):
        self.user = _user("anna")
        self.anna = self.member(self.user)

    def saved(self, group=None, registration=None, **ride) -> list[str]:
        """The records the ride sets."""
        if group is not None:
            GroupRideMember.objects.create(group=group, user=self.user, registration=registration)
            ride["group_id"] = group.pk
        response = self.post(self.anna, "/rides", _ride(**ride))
        self.assertEqual(response.status_code, 201)
        return response.json()["records"]

    def group(self, **group) -> GroupRide:
        return GroupRide.objects.create(route="center", host=self.user, start_at=timezone.now(), **group)

    def bests(self) -> dict:
        return {r["route"]: (r["duration_s"], r["attempts"]) for r in self.anna.get(f"{API}/records").json()["routes"]}

    def test_a_ride_together_on_a_loop_sets_no_time_on_its_route(self):
        self.assertNotIn("route_first", self.saved(self.group(kind=GroupRide.Kind.RIDE), duration_s=300))
        self.assertEqual(self.bests(), {})
        # a race alone after it is the route's first
        self.assertIn("route_first", self.saved(duration_s=1500))
        self.assertEqual(self.bests(), {"center": (1500, 1)})

    def test_a_ride_together_gathered_on_a_route_from_one_place_to_another_rode_the_whole_route(self):
        """Before every route was a loop (the maintainer, 2026-12-05) such a ride together rode the whole of its route:
        its time stays on the route's records."""
        self.assertIn("route_first", self.saved(self.group(kind=GroupRide.Kind.RIDE, loop=False), duration_s=1400))
        self.assertEqual(self.bests(), {"center": (1400, 1)})

    def test_a_race_of_an_event_s_laps_sets_a_time_on_its_route_only_for_one_lap(self):
        event = make_open_competition()
        for laps, duration in ((3, 4500), (1, 1500)):
            category = make_category(event, f"Laps {laps}", laps=laps)
            entry = make_registration(event, category=category, user=self.user)
            records = self.saved(self.group(competition=event), entry, duration_s=duration)
            self.assertEqual("route_first" in records, laps == 1, laps)
        self.assertEqual(self.bests(), {"center": (1500, 1)})
