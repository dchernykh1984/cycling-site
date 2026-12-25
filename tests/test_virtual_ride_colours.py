"""The riders beside get the colours a rider chose for the bike and the helmet (the maintainer, 2026-12-25)."""

from django.test import TestCase

from tests.test_virtual_ride_api import API, MemberClientMixin, _user

RIDE = {"status": "ride", "route": "center", "mode": "free", "distance_m": 100, "speed_ms": 8}


class RiderColoursTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.client_a, self.client_b = self.member(_user("anna")), self.member(_user("boris"))

    def beside(self) -> list[tuple[str, str]]:
        riders = self.post(self.client_b, "/presence", RIDE).json()["riders"]
        return [(r["bike_colour"], r["helmet_colour"]) for r in riders]

    def test_the_riders_beside_get_the_colours_chosen_and_none_where_the_kit_s_stay(self):
        self.post(self.client_a, "/presence", {**RIDE, "bike_colour": "mint", "helmet_colour": "raspberry"})
        self.assertEqual(self.beside(), [("mint", "raspberry")])
        self.post(self.client_a, "/presence", RIDE)  # the kit's again, or a page older than the choice
        self.assertEqual(self.beside(), [("", "")])

    def test_only_a_page_s_id_is_taken_for_a_colour(self):
        for field in ("bike_colour", "helmet_colour"):
            for value in ("#ff0000", "Red", "a" * 17):
                with self.subTest(field=field, value=value):
                    payload = {**RIDE, field: value}
                    response = self.client_a.post(f"{API}/presence", payload, content_type="application/json")
                    self.assertEqual(response.status_code, 422)
