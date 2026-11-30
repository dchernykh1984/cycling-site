"""How the profile names each kind of virtual ride: a workout, a ride together, a group race, a time trial."""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import override as translation_override

from calendar_app.models import Competition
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
