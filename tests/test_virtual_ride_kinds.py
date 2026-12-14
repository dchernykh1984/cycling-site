"""How the profile names each kind of virtual ride: a workout, a ride together, a group race, a time trial."""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from calendar_app.models import Competition
from registrations.tests import make_category, make_open_competition, make_registration
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer.models import GroupRide, GroupRideMember, VirtualRide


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
    """A route's time is the whole of it ridden once from its start: a race's own time, and the first pass of any other
    ride, as its page says it (the maintainer, 2026-12-13). A ride whose page names no time has one only as a whole
    race: a ride together on a loop is ended wherever its riders like, and an event's race of three laps is three
    times the route."""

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

    def test_the_answer_to_saving_a_group_s_ride_names_its_group_and_its_event_as_the_list_does(self):
        """(review, 2026-12-14) the answer gave the group's kind, its mode and the race's event as null."""
        event = make_open_competition()
        group = self.group(competition=event, kind=GroupRide.Kind.RACE, mode=GroupRide.Mode.ITT)
        GroupRideMember.objects.create(group=group, user=self.user)
        answer = self.post(self.anna, "/rides", _ride(group_id=group.pk)).json()["ride"]
        listed = self.anna.get(f"{API}/rides").json()[0]
        for field, value in (("group_kind", "race"), ("group_mode", "itt"), ("event_id", event.pk)):
            self.assertEqual((answer[field], listed[field]), (value, value), field)

    def test_a_ride_together_on_a_loop_sets_no_time_on_its_route(self):
        self.assertNotIn("route_first", self.saved(self.group(kind=GroupRide.Kind.RIDE), duration_s=300))
        self.assertEqual(self.bests(), {})
        # a race alone after it is the route's first
        self.assertIn("route_first", self.saved(duration_s=1500))
        self.assertEqual(self.bests(), {"center": (1500, 1)})

    def test_a_race_of_an_event_s_laps_sets_a_time_on_its_route_only_for_one_lap(self):
        event = make_open_competition()
        for laps, duration in ((3, 4500), (1, 1500)):
            category = make_category(event, f"Laps {laps}", laps=laps)
            entry = make_registration(event, category=category, user=self.user)
            records = self.saved(self.group(competition=event), entry, duration_s=duration)
            self.assertEqual("route_first" in records, laps == 1, laps)
        self.assertEqual(self.bests(), {"center": (1500, 1)})

    def test_a_free_ride_a_workout_and_a_ride_together_set_the_route_s_time_by_their_first_pass(self):
        # a route ridden in free rides alone read "not ridden yet" (the maintainer, 2026-12-13)
        self.assertIn("route_first", self.saved(kind="free", duration_s=2400, route_time_s=1320.5))
        self.assertEqual(self.bests(), {"center": (1320.5, 1)})
        self.assertIn("route_best", self.saved(kind="plan", duration_s=3600, route_time_s=1290))
        together = self.saved(self.group(kind=GroupRide.Kind.RIDE), duration_s=5000, route_time_s=1400)
        self.assertEqual([r for r in together if r.startswith("route")], [])  # slower than the best
        self.assertEqual(self.bests(), {"center": (1290, 3)})
        # and a race alone still by its own time, its page saying none
        self.assertIn("route_best", self.saved(duration_s=1200))
        self.assertEqual(self.bests(), {"center": (1200, 4)})

    def test_a_race_of_several_laps_sets_the_route_s_time_by_its_first_lap(self):
        event = make_open_competition()
        entry = make_registration(event, category=make_category(event, "Laps 3", laps=3), user=self.user)
        records = self.saved(self.group(competition=event), entry, duration_s=4500, route_time_s=1480)
        self.assertIn("route_first", records)
        self.assertEqual(self.bests(), {"center": (1480, 1)})

    def test_a_ride_that_never_rode_the_route_whole_sets_no_time(self):
        self.assertNotIn("route_first", self.saved(kind="free", duration_s=600))  # ended before its first lap
        # from further on with no whole lap after it (its page says none), in a wind over the limit, by hand, or a
        # time longer than the ride itself: none
        self.assertNotIn("route_first", self.saved(kind="free", duration_s=2400, start_m=1800))
        self.assertNotIn("route_first", self.saved(kind="free", duration_s=2400, route_time_s=1300, wind_ms=14))
        self.assertNotIn(
            "route_first", self.saved(kind="free", duration_s=2400, route_time_s=1300, power_source="demo")
        )
        self.assertNotIn("route_first", self.saved(kind="free", duration_s=900, route_time_s=1300))
        self.assertEqual(self.bests(), {})

    def test_a_route_s_attempts_are_the_whole_laps_ridden_on_it_not_the_rides(self):
        """(the maintainer, 2026-12-14) two laps in one ride read as one attempt: two laps in a ride and three in
        another are five."""
        self.saved(kind="free", duration_s=3000, route_time_s=1300, route_laps=2)
        self.saved(kind="plan", duration_s=4500, route_time_s=1250, route_laps=3)
        self.assertEqual(self.bests(), {"center": (1250, 5)})
        # a ride that names no laps counts for one; one that names more than fit in it at its best time, for those
        # that fit; one with no time on the route, for none
        self.saved(kind="free", duration_s=2400, route_time_s=1200)
        self.saved(kind="free", duration_s=2400, route_time_s=1150, route_laps=9)
        self.saved(kind="free", duration_s=600, route_laps=4)
        self.assertEqual(self.bests(), {"center": (1150, 8)})
        rides = self.anna.get(f"{API}/rides").json()
        self.assertEqual(sorted(ride["route_laps"] for ride in rides), [0, 0, 2, 2, 3])  # not told: kept as 0
        # a ride from before laps were counted, as the table kept it: with a time and no laps, it counts for one
        three = VirtualRide.objects.filter(user=self.user, kind="plan")
        self.assertEqual(three.update(route_laps=0), 1)
        self.assertEqual(self.bests(), {"center": (1150, 6)})
        three.update(route_laps=3)
        # a race rides on after its own time: the laps of its cool-down are its laps too
        self.saved(duration_s=1500, route_time_s=1400, route_laps=3)
        self.assertEqual(self.bests(), {"center": (1150, 11)})
        # a ride together, sent as a race, has no cool-down: no more laps than fit in it
        self.saved(self.group(kind=GroupRide.Kind.RIDE), duration_s=3000, route_time_s=1400, route_laps=7)
        self.assertEqual(self.bests(), {"center": (1150, 13)})
        # and no ride names more laps than a week of the shortest route's
        self.assertEqual(self.post(self.anna, "/rides", _ride(route_time_s=1400, route_laps=1001)).status_code, 422)
        self.assertEqual(self.post(self.anna, "/rides", _ride(route_time_s=1400, route_laps=-1)).status_code, 422)

    def test_a_whole_race_whose_page_names_no_time_has_none_and_one_that_names_nothing_has_its_own(self):
        """(review, 2026-12-14) a race of one lap ridden with demo mode in it: its page said none, and the site gave
        it the race's own time as to a page from before a time was sent."""
        self.assertNotIn("route_first", self.saved(duration_s=1500, route_time_s=None))
        self.assertEqual(self.bests(), {})
        self.assertIn("route_first", self.saved(duration_s=1500))
        self.assertEqual(self.bests(), {"center": (1500, 1)})

    def test_a_race_s_cool_down_lap_longer_than_the_race_is_its_time_on_the_route(self):
        """(the maintainer, 2026-12-14) every lap really ridden counts: a race to a finish of its own rode no whole
        lap, its rider did in the cool-down."""
        self.assertIn("route_first", self.saved(duration_s=900, finish_m=4000, route_time_s=1300))
        self.assertEqual(self.bests(), {"center": (1300, 1)})
        # a ride together has no cool-down, and is all of its own time: a time longer than it is none
        together = self.group(kind=GroupRide.Kind.RIDE)
        self.assertNotIn("route_best", self.saved(together, duration_s=900, route_time_s=1200))
        self.assertEqual(self.bests(), {"center": (1300, 1)})

    def test_a_ride_begun_further_on_sets_the_time_of_the_whole_lap_its_page_says(self):
        """(the maintainer, 2026-12-14) three laps begun at a sight 12 m past the line had no time on the route: a
        whole lap is one from the route's own line, wherever the ride itself began."""
        self.assertEqual(self.saved(kind="plan", duration_s=5300, route_time_s=1700.5, start_m=12), ["route_first"])
        self.assertEqual(self.bests(), {"center": (1700.5, 1)})
        self.assertEqual(self.saved(kind="free", duration_s=4000, route_time_s=1650, start_m=3000), ["route_best"])

    def test_a_ride_says_its_time_on_its_route(self):
        self.saved(kind="free", duration_s=2400, route_time_s=1320.5)
        self.saved(kind="free", duration_s=600)
        rides = self.anna.get(f"{API}/rides").json()
        self.assertEqual(sorted((r["duration_s"], r["route_time_s"]) for r in rides), [(600, None), (2400, 1320.5)])
