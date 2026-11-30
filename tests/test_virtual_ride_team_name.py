"""A member's team on their back (the maintainer, 2026-11-30): the virtual ride page writes the team the profile names
on the back of a bot's kit, and sends a member whose profile names none to fill it in there."""

from django.test import TestCase
from django.urls import reverse

from tests.test_virtual_ride_api import API, MemberClientMixin, _user

RIDE = {"status": "ride", "route": "center", "mode": "free", "distance_m": 100, "speed_ms": 8}


class TeamOnTheBackTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.anna = _user("anna", team="Alatau Racing Team")
        self.boris = _user("boris")  # no team in the profile
        self.client_a, self.client_b = self.member(self.anna), self.member(self.boris)

    def test_me_names_the_profile_s_team_and_where_the_profile_is_edited(self):
        for client, team in ((self.client_a, "Alatau Racing Team"), (self.client_b, "")):
            with self.subTest(team=team):
                me = client.get(f"{API}/me").json()
                self.assertEqual(me["team"], team)
                self.assertEqual(me["profile_edit_url"], reverse("account_profile_edit"))

    def test_the_others_on_the_route_learn_each_rider_s_team_from_the_profile(self):
        self.post(self.client_a, "/presence", {**RIDE, "kit": "timur"})
        riders = self.post(self.client_b, "/presence", RIDE).json()["riders"]
        self.assertEqual([(r["user_id"], r["team"]) for r in riders], [(self.anna.pk, "Alatau Racing Team")])
        others = self.post(self.client_a, "/presence", {**RIDE, "kit": "timur"}).json()["riders"]
        self.assertEqual([(r["user_id"], r["team"]) for r in others], [(self.boris.pk, "")])

    def test_the_page_cannot_send_a_team_of_its_own(self):
        """What the others read is the profile's word, never what a page claims."""
        self.post(self.client_b, "/presence", {**RIDE, "kit": "timur", "team": "Not Mine"})
        riders = self.post(self.client_a, "/presence", RIDE).json()["riders"]
        self.assertEqual([r["team"] for r in riders], [""])
