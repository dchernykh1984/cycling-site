"""The riders table's figures (specs/714-board-fields): a rider's W/kg and heart rate come with their presence, and
one rule of the site (trainer.live.figures_for) decides whom they go to -- the W/kg to everyone, the heart rate to a
rider of the same event alone, never in a free ride, a mentorship giving no more."""

from django.utils import timezone

from accounts.models import ManagedMember
from api.endpoints.virtual_ride import PresenceIn
from calendar_app.models import Competition, CompetitionInvite
from tests.test_closed_virtual_rides import API, ClosedRideTestCase, _member
from trainer import protocol
from trainer.models import LiveRider


class FiguresTests(ClosedRideTestCase):
    def ride_with(self, user, ride: int | None, **figures) -> dict:
        """The member's page reports them riding, with ``figures``; what it gets back of each rider beside them."""
        state = {"status": "ride", "route": "granfondo", "mode": "free", "group_id": ride, "distance_m": 10, **figures}
        answer = self.client_of(user).post(f"{API}/presence", state, content_type="application/json")
        self.assertEqual(answer.status_code, 200, answer.content)
        return {r["user_id"]: r for r in answer.json()["riders"]}

    def joined(self, user, ride: int) -> None:
        self.assertEqual(self.client_of(user).post(f"{API}/groups/{ride}/join").status_code, 200)

    def test_riders_of_one_event_see_each_other_s_heart_rate_and_w_per_kg(self):
        event = self.event_opening(self.ride, invite_only=True)
        friend = _member("friend")
        CompetitionInvite.objects.create(competition=event, user=friend)
        for user in (self.invited, friend):
            self.joined(user, self.ride)
        self.ride_with(self.invited, self.ride, w_per_kg=3.42, heart_rate_bpm=151)
        seen = self.ride_with(friend, self.ride, w_per_kg=2.9, heart_rate_bpm=140)[self.invited.pk]
        self.assertEqual((seen["w_per_kg"], seen["heart_rate_bpm"]), (3.42, 151))

    def test_a_deleted_event_holds_the_ride_no_more_and_its_riders_lose_the_heart_rate(self):
        # (review) an event deleted while its ride runs: no event holds the ride, its riders see no pulse any more
        event = self.event_opening(self.ride, invite_only=True)
        friend = _member("friend")
        CompetitionInvite.objects.create(competition=event, user=friend)
        for user in (self.invited, friend):
            self.joined(user, self.ride)
        self.ride_with(self.invited, self.ride, heart_rate_bpm=151)
        Competition.objects.filter(pk=event.pk).update(is_deleted=True)
        self.assertIsNone(self.ride_with(friend, self.ride)[self.invited.pk]["heart_rate_bpm"])

    def test_a_free_rider_gets_the_w_per_kg_and_never_the_heart_rate(self):
        self.event_opening(self.ride)  # an open event's ride together: its riders and the free riders see one another
        self.joined(self.invited, self.ride)
        self.ride_with(self.invited, self.ride, w_per_kg=3.42, heart_rate_bpm=151)
        seen = self.ride_with(self.stranger, None, w_per_kg=2.5, heart_rate_bpm=133)[self.invited.pk]
        self.assertEqual((seen["w_per_kg"], seen["heart_rate_bpm"]), (3.42, None))
        back = self.ride_with(self.invited, self.ride)[self.stranger.pk]
        self.assertEqual((back["w_per_kg"], back["heart_rate_bpm"]), (2.5, None))

    def test_a_ride_no_event_holds_shows_no_heart_rate(self):
        for user in (self.invited, self.stranger):
            self.joined(user, self.ride)
        self.ride_with(self.invited, self.ride, heart_rate_bpm=151)
        self.assertIsNone(self.ride_with(self.stranger, self.ride)[self.invited.pk]["heart_rate_bpm"])

    def test_a_mentor_beside_their_member_in_a_free_ride_gets_no_heart_rate(self):
        ManagedMember.objects.create(manager=self.stranger, member=self.invited, accepted_at=timezone.now())
        self.ride_with(self.invited, None, heart_rate_bpm=151)
        self.assertIsNone(self.ride_with(self.stranger, None)[self.invited.pk]["heart_rate_bpm"])

    def test_a_rider_s_metres_from_their_own_start_go_to_everyone(self):
        # (review) another rider's start is not the reader's: what they rode comes from their own page
        self.ride_with(self.invited, None, ridden_m=5321.4)
        self.assertEqual(self.ride_with(self.stranger, None)[self.invited.pk]["ridden_m"], 5321.4)

    def test_a_drag_area_is_kept_and_given_to_a_hundredth(self):
        # (review) to a thousandth, beside the exact height, it told the rider's weight to under a kilogram
        state = {
            "status": "ride",
            "route": "granfondo",
            "mode": "free",
            "distance_m": 10,
            "cda": 0.4137,
            "height_cm": 181,
        }
        sent = self.client_of(self.invited).post(
            f"{API}/presence?protocol={protocol.CURRENT}", state, content_type="application/json"
        )
        self.assertEqual(sent.status_code, 200, sent.content)
        self.assertEqual(self.ride_with(self.stranger, None)[self.invited.pk]["cda"], 0.41)
        self.assertEqual(LiveRider.objects.get(user=self.invited).cda, 0.41)

    def test_a_rider_whose_page_reads_no_cadence_is_given_none_not_zero(self):
        # (review) the others saw 0 rpm where the rider saw a dash: a page reading no cadence sends none, and none goes
        state = {"status": "ride", "route": "granfondo", "mode": "free", "distance_m": 10, "cadence_rpm": None}
        sent = self.client_of(self.invited).post(
            f"{API}/presence?protocol={protocol.CURRENT}", state, content_type="application/json"
        )
        self.assertEqual(sent.status_code, 200, sent.content)
        self.assertIsNone(self.ride_with(self.stranger, None)[self.invited.pk]["cadence_rpm"])

    def test_an_older_app_s_drag_area_of_the_exact_weight_is_not_kept(self):
        # (review) beside the W/kg the same rider's newer page sends, it narrowed their weight below its two kilograms:
        # an app older than the table's figures names no protocol, or one before them, and the default is kept
        self.ride_with(self.invited, None, cda=0.4137, height_cm=181)
        self.assertEqual(LiveRider.objects.get(user=self.invited).cda, PresenceIn.model_fields["cda"].default)

    def test_figures_out_of_range_are_refused_and_none_is_none(self):
        state = {"status": "ride", "route": "granfondo", "mode": "free", "distance_m": 10, "heart_rate_bpm": 300}
        self.assertEqual(
            self.client_of(self.invited).post(f"{API}/presence", state, content_type="application/json").status_code,
            422,
        )
        self.ride_with(self.invited, None)
        seen = self.ride_with(self.stranger, None)[self.invited.pk]
        self.assertEqual((seen["w_per_kg"], seen["heart_rate_bpm"]), (None, None))
