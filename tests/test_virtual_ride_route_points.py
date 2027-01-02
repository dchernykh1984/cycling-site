"""A ride's own finish and a ride or race together's checkpoints (the maintainer, 2026-11-30), as the site keeps them:
the page finds the route's points (its sights) and sends metres past the route's start line."""

import importlib
from datetime import timedelta

from django.apps import apps
from django.db import connection
from django.db.migrations.loader import MigrationLoader
from django.test import TestCase
from django.utils import timezone

from api.endpoints.virtual_ride import MAX_CONTROLS
from calendar_app.draft import _venue_names
from locations.models import Location
from tests.test_virtual_ride_api import API, MemberClientMixin, _ride, _user
from trainer.models import GroupRide, GroupRideMember, VirtualRide
from trainer.records import route_names_by_language


class OwnFinishTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.host, self.guest = _user("anna"), _user("boris")
        self.client_h, self.client_g = self.member(self.host), self.member(self.guest)

    def create(self, **kwargs):
        return self.post(self.client_h, "/groups", {"route": "center", "route_name": "Center loop", **kwargs})

    def test_a_ride_to_a_finish_of_its_own_counts_for_power_but_sets_no_time_on_the_route(self):
        """Up to the Cosmostation's sign, not back down: less of the route ridden, no time on it."""
        first = self.post(self.client_h, "/rides", _ride(duration_s=900, peak_5s_w=700, finish_m=3000)).json()
        self.assertNotIn("route_first", first["records"])
        self.assertEqual(first["ride"]["finish_m"], 3000)
        self.assertEqual(self.client_h.get(f"{API}/rides").json()[0]["finish_m"], 3000)
        self.assertEqual(self.post(self.client_h, "/rides", _ride()).json()["records"], ["route_first"])
        self.assertIsNone(self.client_h.get(f"{API}/rides").json()[0]["finish_m"])

    def test_a_race_finishes_every_member_at_its_host_s_finish_and_times_them_at_its_checkpoints(self):
        group_id = self.create(start_in_s=60, start_m=500, finish_m=32007, controls=[7463, 1635, 7463]).json()["id"]
        joined = self.post(self.client_g, f"/groups/{group_id}/join").json()
        self.assertEqual((joined["finish_m"], joined["controls"]), (32007, [1635, 7463]))  # in their order, once each
        listed = self.client_g.get(f"{API}/groups").json()[0]
        self.assertEqual((listed["finish_m"], listed["controls"]), (32007, [1635, 7463]))
        GroupRide.objects.filter(pk=group_id).update(cancelled=True)
        # without them: the route's own finish, no checkpoints
        plain = self.create(start_in_s=60).json()
        self.assertEqual((plain["finish_m"], plain["controls"]), (None, []))

    def test_a_ride_of_a_race_keeps_the_race_s_finish_whatever_the_page_sends(self):
        group = GroupRide.objects.create(
            route="center", host=self.host, start_at=timezone.now() - timedelta(minutes=30), finish_m=4100
        )
        GroupRideMember.objects.create(group=group, user=self.guest)
        saved = self.post(self.client_g, "/rides", _ride(group_id=group.pk)).json()
        self.assertEqual(saved["ride"]["finish_m"], 4100)
        self.assertNotIn("route_first", saved["records"])

    def test_a_finish_and_checkpoints_are_metres_along_a_route_and_checkpoints_few(self):
        for wrong in ({"finish_m": -1}, {"controls": [-5]}, {"controls": [2_000_000]}):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.create(start_in_s=60, **wrong).status_code, 422)
        too_many = self.create(start_in_s=60, controls=list(range(100, 100 * (MAX_CONTROLS + 2), 100)))
        self.assertEqual(too_many.status_code, 422)
        self.assertEqual(self.post(self.client_h, "/rides", _ride(finish_m=-1)).status_code, 422)


def name_changes(route: str) -> dict[str, str]:
    return importlib.import_module("trainer.migrations.0055_climbs_named_for_their_places").RENAMED[route]


class RenamedRouteTests(MemberClientMixin, TestCase):
    def test_rides_kept_under_the_small_ring_s_old_names_bear_its_new_ones(self):
        # what a ride's pages show is the name it was saved with (the maintainer, 2026-12-28)
        renamed = importlib.import_module("trainer.migrations.0051_small_ring_renamed")
        self.assertEqual(set(renamed.RENAMED.values()), set(route_names_by_language()[renamed.ROUTE].values()))
        rider = _user("anna")
        for old in renamed.RENAMED:
            GroupRide.objects.create(route=renamed.ROUTE, route_name=old, host=rider, start_at=timezone.now())
            for route in (renamed.ROUTE, "center"):
                VirtualRide.objects.create(user=rider, route=route, route_name=old, duration_s=60, distance_m=500)
        renamed.rides_bear_the_new_name(apps, None)
        named = VirtualRide.objects.order_by("pk").values_list("route", "route_name")
        self.assertEqual([name for route, name in named if route != "center"], [*renamed.RENAMED.values()])
        self.assertEqual([name for route, name in named if route == "center"], [*renamed.RENAMED])
        together = GroupRide.objects.order_by("pk").values_list("route_name", flat=True)
        self.assertEqual([*together], [*renamed.RENAMED.values()])

    def test_a_route_up_a_climb_and_back_is_named_for_its_place_and_so_are_the_rides_kept_on_it(self):
        # a time on the whole route read as the climb's (the maintainer, issue #827)
        renamed = importlib.import_module("trainer.migrations.0055_climbs_named_for_their_places")
        rider, now = _user("anna"), route_names_by_language()
        for route, names in renamed.RENAMED.items():
            self.assertEqual({*names.values()}, {*now[route].values()})
            for old in names:
                GroupRide.objects.create(route=route, route_name=old, host=rider, start_at=timezone.now())
                for at in (route, "center"):
                    VirtualRide.objects.create(user=rider, route=at, route_name=old, duration_s=60, distance_m=500)
        renamed.rides_bear_the_new_names(apps, None)
        old = [name for names in renamed.RENAMED.values() for name in names]
        new = [name for names in renamed.RENAMED.values() for name in names.values()]
        rides = VirtualRide.objects.order_by("pk")
        self.assertEqual([*rides.exclude(route="center").values_list("route_name", flat=True)], new)
        self.assertEqual([*rides.filter(route="center").values_list("route_name", flat=True)], old)
        self.assertEqual([*GroupRide.objects.order_by("pk").values_list("route_name", flat=True)], new)

    def test_an_app_not_updated_yet_has_its_rides_kept_under_the_route_s_new_name(self):
        # the old name sent after the renaming stood in the records again (issue #827, review)
        old, new = next(iter(name_changes("medeu").items()))
        client = self.member(_user("anna"))
        for route, kept in (("medeu", new), ("center", old)):  # the same words of another route are its own
            ride = self.post(client, "/rides", _ride(route=route, route_name=old)).json()["ride"]
            self.assertEqual(ride["route_name"], kept)
        group = self.post(client, "/groups", {"route": "medeu", "route_name": old, "start_in_s": 60}).json()
        self.assertEqual(group["route_name"], new)

    def test_the_start_place_of_a_renamed_route_is_the_one_its_next_event_looks_for(self):
        # kept under the old name, the next event on the route added a second place beside it (issue #827, review)
        renamed = importlib.import_module("trainer.migrations.0055_climbs_named_for_their_places")
        now, places = route_names_by_language(), {}
        old = {route: dict(zip(("ru", "kk", "en"), names, strict=True)) for route, names in renamed.RENAMED.items()}
        for route, names in {**old, "center": now["center"]}.items():
            said = _venue_names(names)
            assert said is not None
            fields = {f"name_{lang}": name for lang, name in said.items()}
            places[route] = Location.add_root(name=said["ru"], **fields).pk
        # the models a migration sees: to the site's own "name" is the reader's language's, here the column by itself
        then = MigrationLoader(connection).project_state(("trainer", "0055_climbs_named_for_their_places")).apps
        renamed.start_places_bear_the_new_names(then, None)
        for route, pk in places.items():
            place, said = then.get_model("locations", "Location").objects.get(pk=pk), _venue_names(now[route])
            assert said is not None
            self.assertEqual({lang: getattr(place, f"name_{lang}") for lang in now[route]}, said)
            self.assertEqual(place.name, said["ru"])
