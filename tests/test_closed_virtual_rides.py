"""A closed event's virtual rides and races stay with the people it is open to (specs/716-invite-only-virtual-rides):
an invite-only or hidden event holding a ride -- the one it is raced for, or the one its page opens -- keeps it out of
every other member's lobby, list of who is on the page and road."""

import re
import uuid
from datetime import timedelta

from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from calendar_app.models import Competition, CompetitionInvite
from registrations.tests import make_competition, make_open_competition, make_user
from trainer.models import GroupRide, LiveRider

API = "/api/v1/virtual-ride"


def _member(username, role=User.Role.PARTICIPANT):
    return make_user(username, role=role, first_name=username.title(), last_name="Rider")


class ClosedRideTestCase(TestCase):
    def setUp(self):
        self.host = _member("host", User.Role.ORGANIZER)
        self.stranger = _member("stranger")
        self.invited = _member("invited")
        self.admin = _member("admin", User.Role.ADMIN)
        self.ride = self.gather(self.host, kind="ride")

    def client_of(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def gather(self, user, **over) -> int:
        payload = {"route": "granfondo", "route_name": "Granfondo 2026", "start_in_s": 600, **over}
        made = self.client_of(user).post(f"{API}/groups", payload, content_type="application/json")
        self.assertEqual(made.status_code, 201, made.content)
        return made.json()["id"]

    def event_opening(self, ride: int, **fields) -> Competition:
        """An event of the host's whose page opens ``ride``, as one made from it on the trainer page is."""
        event = make_competition(submitted_by=self.host, **fields)
        Competition.objects.filter(pk=event.pk).update(virtual_ride=ride)
        if event.invite_only:
            CompetitionInvite.objects.create(competition=event, user=self.invited)
        return event

    def riding(self, user, ride: int | None):
        """The member's page reports them riding the ride (or free, with none)."""
        state = {"status": "ride", "route": "granfondo", "mode": "free", "group_id": ride, "distance_m": 10}
        answer = self.client_of(user).post(f"{API}/presence", state, content_type="application/json")
        self.assertEqual(answer.status_code, 200, answer.content)

    def lobby(self, user) -> set[int]:
        listed = {g["id"] for g in self.client_of(user).get(f"{API}/groups").json()}
        polled = self.client_of(user).post(f"{API}/presence", {"status": "lobby"}, content_type="application/json")
        self.assertEqual({g["id"] for g in polled.json()["groups"]}, listed)
        return listed


class ShownTests(ClosedRideTestCase):
    def test_a_ride_an_invite_only_event_opens_is_in_no_stranger_s_lobby_and_answers_them_404(self):
        self.event_opening(self.ride, invite_only=True)
        self.assertEqual(self.lobby(self.stranger), set())
        stranger = self.client_of(self.stranger)
        for answer in (
            stranger.get(f"{API}/groups/{self.ride}"),
            stranger.post(f"{API}/groups/{self.ride}/join"),
            stranger.post(f"{API}/groups/{self.ride}/enter", {}, content_type="application/json"),
            stranger.get(f"{API}/groups/{self.ride}/results"),
            stranger.post(f"{API}/groups/{self.ride}/leave"),
        ):
            self.assertEqual(answer.status_code, 404, answer.content)
        self.assertFalse(GroupRide.objects.get(pk=self.ride).memberships.filter(user=self.stranger).exists())
        # its host, an admin and a member let into the event see it and join it as before
        for user in (self.host, self.admin, self.invited):
            self.assertEqual(self.lobby(user), {self.ride}, user.username)
        self.assertEqual(self.client_of(self.invited).post(f"{API}/groups/{self.ride}/join").status_code, 200)

    def test_a_rider_in_it_keeps_it_after_its_event_closes(self):
        event = self.event_opening(self.ride)
        self.assertEqual(self.client_of(self.stranger).post(f"{API}/groups/{self.ride}/join").status_code, 200)
        Competition.objects.filter(pk=event.pk).update(invite_only=True)
        self.assertEqual(self.lobby(self.stranger), {self.ride})
        self.assertEqual(self.lobby(_member("another")), set())

    def test_a_hidden_event_closes_its_ride_to_all_but_who_may_see_it(self):
        self.event_opening(self.ride, is_hidden=True)
        self.assertEqual(self.lobby(self.stranger), set())
        self.assertEqual(self.lobby(_member("organizer", User.Role.ORGANIZER)), set())
        self.assertEqual(self.lobby(self.admin), {self.ride})

    def opens(self, event) -> tuple[str, str]:
        """What the event's "Go to the virtual ride" and the API's ``virtual_ride_url`` open, read by its host."""
        page = self.client_of(self.host).get(reverse("competition_detail", args=[event.pk])).content.decode()
        found = re.search(r'href="[^"]*\?group=(\d+)" class="btn btn-primary"', page)
        self.host.api_token = uuid.uuid4()
        self.host.save(update_fields=["api_token"])
        bearer = f"Bearer {self.host.api_token}"
        api = Client().get(f"/api/v1/competitions/{event.pk}", HTTP_AUTHORIZATION=bearer).json()["virtual_ride_url"]
        assert found is not None, page[:300]
        return found[1], api.rsplit("=", 1)[1]

    def test_a_closed_event_keeps_opening_a_race_it_did_not_hold_when_a_race_is_made_for_it(self):
        # moved away, that race would hold no event and be everybody's (review, cycle 4); its page opens the race it
        # holds, timed, not the one its riders would ride untimed (review, cycle 5)
        loose = self.gather(self.host, start_at=(timezone.now() + timedelta(hours=2)).isoformat())
        event = make_open_competition(submitted_by=self.host, invite_only=True)
        Competition.objects.filter(pk=event.pk).update(virtual_ride=loose)  # made from it, unable to hold it then
        race = self.gather(
            self.host, competition_id=event.pk, start_at=(timezone.now() + timedelta(hours=4)).isoformat()
        )
        event.refresh_from_db()
        self.assertEqual(event.virtual_ride, loose)
        self.assertEqual(self.lobby(self.stranger) & {loose, race}, set())
        self.assertEqual(self.opens(event), (str(race), str(race)))

    def test_a_closed_event_never_lets_go_of_a_cancelled_ride_it_opens(self):
        # let go, the cancelled ride would hold no event: its riders' names and room open to anyone by its id
        event = make_open_competition(submitted_by=self.host, invite_only=True)
        Competition.objects.filter(pk=event.pk).update(virtual_ride=self.ride)
        CompetitionInvite.objects.create(competition=event, user=self.invited)
        self.assertEqual(self.client_of(self.invited).post(f"{API}/groups/{self.ride}/join").status_code, 200)
        race = self.gather(
            self.host, competition_id=event.pk, start_at=(timezone.now() + timedelta(hours=2)).isoformat()
        )
        # not its last ride any more: cancelled, it leaves the event be (specs/716-invite-only-virtual-rides)
        self.assertEqual(self.client_of(self.host).post(f"{API}/groups/{self.ride}/cancel").status_code, 200)
        event.refresh_from_db()
        self.assertEqual(event.virtual_ride, self.ride)
        self.assertEqual(self.client_of(self.stranger).get(f"{API}/groups/{self.ride}").status_code, 404)
        self.assertEqual(self.opens(event), (str(race), str(race)))

    def test_closing_and_opening_its_event_changes_the_next_answer(self):
        event = self.event_opening(self.ride)
        self.assertEqual(self.lobby(self.stranger), {self.ride})
        Competition.objects.filter(pk=event.pk).update(invite_only=True)
        self.assertEqual(self.lobby(self.stranger), set())
        Competition.objects.filter(pk=event.pk).update(invite_only=False)
        self.assertEqual(self.lobby(self.stranger), {self.ride})

    def test_a_deleted_event_closes_nothing(self):
        event = self.event_opening(self.ride, invite_only=True)
        Competition.objects.filter(pk=event.pk).update(is_deleted=True)
        self.assertEqual(self.lobby(self.stranger), {self.ride})

    def test_an_unpublished_closed_event_shows_its_ride_to_its_host_and_riders_alone(self):
        self.event_opening(self.ride, invite_only=True, status=Competition.Status.PENDING_APPROVAL)
        self.assertEqual(self.lobby(self.invited), set())
        self.assertEqual(self.lobby(self.host), {self.ride})

    def test_a_ride_no_event_holds_stays_everybody_s(self):
        self.assertEqual(self.lobby(self.stranger), {self.ride})
        self.assertEqual(self.client_of(self.stranger).get(f"{API}/groups/{self.ride}").status_code, 200)


class OnlineListTests(ClosedRideTestCase):
    def online_as(self, user) -> dict[int, dict]:
        polled = self.client_of(user).post(f"{API}/presence", {"status": "lobby"}, content_type="application/json")
        return {p["user_id"]: p for p in polled.json()["online"]}

    def test_a_closed_ride_s_rider_is_on_the_page_only_for_whom_it_is_shown(self):
        self.event_opening(self.ride, invite_only=True)
        self.assertEqual(self.client_of(self.invited).post(f"{API}/groups/{self.ride}/join").status_code, 200)
        self.online_as(self.invited)  # their page in the lobby
        self.assertIn(self.invited.pk, self.online_as(self.stranger))  # in the lobby, as anyone is
        self.riding(self.invited, self.ride)
        self.assertNotIn(self.invited.pk, self.online_as(self.stranger))
        seen = self.online_as(self.host)[self.invited.pk]
        self.assertEqual((seen["group_id"], seen["group_kind"]), (self.ride, "ride"))
        # one the event lets in who is not in the ride sees its rider too
        friend = _member("friend")
        CompetitionInvite.objects.create(competition=Competition.objects.get(virtual_ride=self.ride), user=friend)
        self.assertIn(self.invited.pk, self.online_as(friend))
        # off the ride, riding free: on the page again for everyone
        self.riding(self.invited, None)
        self.assertIn(self.invited.pk, self.online_as(self.stranger))

    def test_an_open_ride_s_rider_is_named_riding_it_to_everybody(self):
        self.assertEqual(self.client_of(self.invited).post(f"{API}/groups/{self.ride}/join").status_code, 200)
        self.riding(self.invited, self.ride)
        rider = self.online_as(self.stranger)[self.invited.pk]
        self.assertEqual((rider["group_id"], rider["group_kind"]), (self.ride, "ride"))


class RoadTests(ClosedRideTestCase):
    def road_of(self, user, ride: int | None) -> set[int]:
        """Whom the member sees on the road, riding the ride (or free, with none)."""
        state = {"status": "ride", "route": "granfondo", "mode": "free", "group_id": ride, "distance_m": 10}
        answer = self.client_of(user).post(f"{API}/presence", state, content_type="application/json")
        return {r["user_id"] for r in answer.json()["riders"]}

    def test_a_closed_ride_together_rides_apart_from_the_free_riders_on_its_route(self):
        self.event_opening(self.ride, invite_only=True)
        friend = _member("friend")
        CompetitionInvite.objects.create(competition=Competition.objects.get(virtual_ride=self.ride), user=friend)
        for user in (self.invited, friend):
            self.assertEqual(self.client_of(user).post(f"{API}/groups/{self.ride}/join").status_code, 200)
            self.riding(user, self.ride)
        self.riding(self.stranger, None)
        self.assertEqual(self.road_of(self.stranger, None), set())
        self.assertEqual(self.road_of(self.invited, self.ride), {friend.pk})

    def test_an_open_ride_together_rides_with_the_free_riders_on_its_route(self):
        self.assertEqual(self.client_of(self.invited).post(f"{API}/groups/{self.ride}/join").status_code, 200)
        self.riding(self.invited, self.ride)
        self.riding(self.stranger, None)
        self.assertEqual(self.road_of(self.stranger, None), {self.invited.pk})
        self.assertEqual(self.road_of(self.invited, self.ride), {self.stranger.pk})


class PresenceQueriesTests(ClosedRideTestCase):
    """The page asks every second: who is on it costs the same however many races its members ride."""

    def racing(self, many: int):
        """``many`` members on the page, each riding a race with protocols of its own -- cancelled, so that the
        lobby's list of races stays as it was and only the list of who is on the page meets them."""
        for _ in range(many):
            event = make_competition(submitted_by=self.host)
            race = GroupRide.objects.create(
                route="granfondo",
                host=self.host,
                competition=event,
                start_at=timezone.now() + timedelta(minutes=10),
                cancelled=True,
            )
            rider = _member(f"racer{GroupRide.objects.count()}")
            LiveRider.objects.create(
                user=rider, status=LiveRider.Status.RIDE, route="granfondo", group=race, updated_at=timezone.now()
            )

    def queries(self, client) -> int:
        with CaptureQueriesContext(connection) as asked:
            answer = client.post(f"{API}/presence", {"status": "lobby"}, content_type="application/json")
        self.assertEqual(answer.status_code, 200, answer.content)
        return len(asked)

    def test_the_list_of_who_is_on_the_page_costs_the_same_however_many_races_are_ridden(self):
        lobby = self.client_of(self.stranger)
        self.racing(1)
        self.queries(lobby)  # the member's own row made
        one = self.queries(lobby)
        self.racing(3)
        self.assertEqual(self.queries(lobby), one)
