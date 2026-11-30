"""How the profile names each kind of virtual ride: a workout, a ride together, a group race, a time trial."""

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from tests.test_virtual_ride_api import MemberClientMixin, _ride, _user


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
