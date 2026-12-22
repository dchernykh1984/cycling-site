"""A virtual ride and its calendar event are one pair (specs/716-invite-only-virtual-rides): a ride that took place is
not cancelled, a cancelled one is nobody's, an event deleted cancels its rides and the last ride cancelled deletes its
event -- asked first --, and the link between them is set once."""

import threading
import time
import uuid
from datetime import timedelta
from unittest import mock

from django.contrib.admin import site as admin_site
from django.db import connection, connections
from django.forms.models import model_to_dict
from django.test import Client, RequestFactory, TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext

from accounts.models import User
from api.endpoints import virtual_ride
from calendar_app import schedule
from calendar_app.files import delete_event
from calendar_app.models import Competition
from registrations.tests import make_category, make_open_competition, make_registration, make_user
from tests.language_urls import in_language
from trainer import race
from trainer.models import GroupRide

API = "/api/v1/virtual-ride"


def _member(username, role=User.Role.PARTICIPANT):
    return make_user(username, role=role, first_name=username.title(), last_name="Rider")


class PairTestCase(TestCase):
    def setUp(self):
        self.host = _member("host", User.Role.ORGANIZER)
        self.rider = _member("rider")

    def client_of(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def gather(self, user=None, hours=2, **over) -> int:
        start = (timezone.now() + timedelta(hours=hours)).isoformat()
        payload = {"route": "granfondo", "route_name": "Granfondo 2026", "start_at": start, "kind": "ride", **over}
        made = self.client_of(user or self.host).post(f"{API}/groups", payload, content_type="application/json")
        self.assertEqual(made.status_code, 201, made.content)
        return made.json()["id"]

    def cancel(self, ride: int, user=None, **query):
        asked = "?" + "&".join(f"{k}={v}" for k, v in query.items()) if query else ""
        return self.client_of(user or self.host).post(f"{API}/groups/{ride}/cancel{asked}")


class StartedTests(PairTestCase):
    def test_a_ride_that_has_started_is_not_cancelled(self):
        ride = self.gather()
        GroupRide.objects.filter(pk=ride).update(start_at=timezone.now() - timedelta(minutes=1))
        answer = self.cancel(ride)
        self.assertEqual(answer.status_code, 409, answer.content)
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)

    def test_its_host_leaving_it_alone_once_started_leaves_it_be(self):
        ride = self.gather()
        GroupRide.objects.filter(pk=ride).update(start_at=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client_of(self.host).post(f"{API}/groups/{ride}/leave").status_code, 200)
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)

    def test_one_still_to_start_is(self):
        ride = self.gather()
        self.assertEqual(self.cancel(ride).status_code, 200)
        self.assertTrue(GroupRide.objects.get(pk=ride).cancelled)


class CancelledTests(PairTestCase):
    def test_a_cancelled_ride_is_nobody_s_its_host_s_neither(self):
        ride = self.gather()
        self.assertEqual(self.client_of(self.rider).post(f"{API}/groups/{ride}/join").status_code, 200)
        self.assertEqual(self.cancel(ride).status_code, 200)
        for user in (self.host, self.rider, _member("stranger")):
            client = self.client_of(user)
            for answer in (
                client.get(f"{API}/groups/{ride}"),
                client.get(f"{API}/groups/{ride}/results"),
                client.post(f"{API}/groups/{ride}/join"),
                client.post(f"{API}/groups/{ride}/leave"),
                client.post(f"{API}/groups/{ride}/cancel"),
            ):
                self.assertEqual(answer.status_code, 404, (user.username, answer.content))


class DeletedEventTests(PairTestCase):
    def test_deleting_an_event_cancels_its_rides(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        race = self.gather(kind="race", competition_id=event.pk, hours=4)
        other = self.gather(hours=6)  # no event of this one's: it rides on
        self.host.api_token = uuid.uuid4()
        self.host.save(update_fields=["api_token"])
        answer = Client().delete(f"/api/v1/competitions/{event.pk}", HTTP_AUTHORIZATION=f"Bearer {self.host.api_token}")
        self.assertIn(answer.status_code, (200, 204), answer.content)
        cancelled = set(GroupRide.objects.filter(cancelled=True).values_list("pk", flat=True))
        self.assertEqual(cancelled, {ride, race})
        self.assertNotIn(other, cancelled)


class PastRideTests(PairTestCase):
    def test_deleting_its_event_cancels_a_ride_that_has_taken_place_too(self):
        # the event and all it held go together (the maintainer, 2026-12-22): its page's question says so
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        GroupRide.objects.filter(pk=ride).update(start_at=timezone.now() - timedelta(hours=3))
        self.host.api_token = uuid.uuid4()
        self.host.save(update_fields=["api_token"])
        answer = Client().delete(f"/api/v1/competitions/{event.pk}", HTTP_AUTHORIZATION=f"Bearer {self.host.api_token}")
        self.assertIn(answer.status_code, (200, 204), answer.content)
        self.assertTrue(GroupRide.objects.get(pk=ride).cancelled)

    def test_a_ride_that_has_taken_place_keeps_its_event_when_a_later_one_is_cancelled(self):
        # not the event's last ride: one ridden counts as still on
        ridden = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ridden)
        later = self.gather(kind="race", competition_id=event.pk, hours=4)
        GroupRide.objects.filter(pk=ridden).update(start_at=timezone.now() - timedelta(hours=3))
        self.assertEqual(self.cancel(later).status_code, 200)
        event.refresh_from_db()
        self.assertFalse(event.is_deleted)


class LastRideTests(PairTestCase):
    def test_cancelling_an_event_s_last_ride_deletes_it_asked_first(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride, title_ru="Night ride")
        asked = self.cancel(ride)
        self.assertEqual(asked.status_code, 428, asked.content)
        said = gettext('Cancelling it deletes the event "%(title)s" from the calendar: it is its last ride.')
        self.assertEqual(asked.json()["detail"], said % {"title": event.title})
        event.refresh_from_db()
        self.assertFalse(event.is_deleted)
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)
        self.assertEqual(self.cancel(ride, delete_event="true").status_code, 200)
        event.refresh_from_db()
        self.assertTrue(event.is_deleted)
        self.assertTrue(GroupRide.objects.get(pk=ride).cancelled)

    def test_one_of_its_rides_cancelled_while_another_is_still_on_leaves_the_event(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        self.gather(kind="race", competition_id=event.pk, hours=4)
        self.assertEqual(self.cancel(ride).status_code, 200)
        event.refresh_from_db()
        self.assertFalse(event.is_deleted)

    def test_only_who_may_edit_the_event_cancels_its_last_ride(self):
        ride = self.gather()
        author = _member("author", User.Role.ORGANIZER)
        Competition.objects.filter(pk=make_open_competition(submitted_by=author).pk).update(virtual_ride=ride)
        answer = self.cancel(ride, delete_event="true")
        self.assertEqual(answer.status_code, 403, answer.content)
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)

    def test_the_question_comes_in_the_page_s_language(self):
        # the page names its language on every call; the browser's is another (review, cycle 6)
        ride = self.gather()
        make_open_competition(submitted_by=self.host, virtual_ride=ride, title_kk="Tungi zaezd")
        asked = self.client_of(self.host).post(
            f"{API}/groups/{ride}/cancel", HTTP_X_PAGE_LANGUAGE="kk", HTTP_ACCEPT_LANGUAGE="en"
        )
        self.assertEqual(asked.status_code, 428)
        with translation.override("kk"):
            said = gettext('Cancelling it deletes the event "%(title)s" from the calendar: it is its last ride.')
        self.assertTrue(asked.json()["detail"].startswith(said.split("%(title)s")[0]), asked.json()["detail"])


class CancellingAtOnceTests(TransactionTestCase):
    def test_two_cancels_of_an_event_s_last_two_rides_at_once_take_the_event(self):
        host = _member("host", User.Role.ORGANIZER)
        maker = Client()
        maker.force_login(host)
        start = (timezone.now() + timedelta(hours=2)).isoformat()
        ride = maker.post(
            f"{API}/groups", {"route": "granfondo", "start_at": start, "kind": "ride"}, "application/json"
        ).json()["id"]
        event = make_open_competition(submitted_by=host, virtual_ride=ride)
        later = (timezone.now() + timedelta(hours=4)).isoformat()
        race = maker.post(
            f"{API}/groups", {"route": "granfondo", "start_at": later, "competition_id": event.pk}, "application/json"
        )
        self.assertEqual(race.status_code, 201, race.content)
        held, go = threading.Event(), threading.Event()
        ending = virtual_ride._ending_event

        def ending_then_hold(group):
            found = ending(group)
            if not held.is_set():
                held.set()
                go.wait(timeout=10)  # the first cancel still open with what it found
            return found

        def cancel(group_id):
            try:
                client = Client()
                client.force_login(host)
                client.post(f"{API}/groups/{group_id}/cancel?delete_event=true")
            finally:
                connections.close_all()

        with mock.patch.object(virtual_ride, "_ending_event", side_effect=ending_then_hold):
            first = threading.Thread(target=cancel, args=(ride,))
            first.start()
            self.assertTrue(held.wait(timeout=10))
            second = threading.Thread(target=cancel, args=(race.json()["id"],))
            second.start()
            second.join(timeout=1)
            go.set()
            first.join(timeout=10)
            second.join(timeout=10)
        self.assertEqual(GroupRide.objects.filter(cancelled=True).count(), 2)
        self.assertTrue(Competition.objects.get(pk=event.pk).is_deleted)


class AnyDeletionTests(PairTestCase):
    """The admin's and Wagtail's ways too (the maintainer, 2026-12-22): they save the event, or remove it for good."""

    def test_an_event_marked_deleted_takes_its_rides(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        event.is_deleted = True
        event.save()
        self.assertTrue(GroupRide.objects.get(pk=ride).cancelled)

    def test_an_event_removed_for_good_takes_its_races(self):
        event = make_open_competition(submitted_by=self.host)
        race = self.gather(kind="race", competition_id=event.pk, hours=4)
        event.delete()
        self.assertTrue(GroupRide.objects.get(pk=race).cancelled)

    def test_a_save_that_writes_no_deletion_asks_nothing_more_and_ends_nothing(self):
        # catch_up and the schedule save events field by field: one look more each was a query for nothing
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        event.is_deleted = True  # in hand only: a save naming other fields does not write it
        with CaptureQueriesContext(connection) as asked:
            event.save(update_fields=["title_ru"])
        look = 'SELECT "calendar_app_competition"."is_deleted" FROM'  # the signal's own look, as values_list asks it
        self.assertEqual([q["sql"] for q in asked.captured_queries if q["sql"].startswith(look)], [])
        self.assertFalse(GroupRide.objects.get(pk=ride).cancelled)

    def test_the_admin_cancels_no_ride_past_its_event(self):
        from django.contrib import admin

        rides = admin.site._registry[GroupRide]
        self.assertIn("cancelled", rides.get_readonly_fields(None))
        self.assertIn("cancelled", rides.get_readonly_fields(None, GroupRide.objects.get(pk=self.gather())))


class CabinetDeleteTests(PairTestCase):
    def test_the_cabinet_s_delete_says_the_event_s_rides_go_with_it(self):
        # the cabinet's own button deletes the event as the event page's does (review, cycle 7)
        ride = self.gather()
        make_open_competition(submitted_by=self.host, virtual_ride=ride)
        with translation.override("en"):
            told = gettext(
                "Are you sure you want to delete this event? Its virtual rides and races are cancelled with it."
            )
        page = self.client_of(self.host).get(in_language(reverse("account_profile"), "en"))
        self.assertContains(page, told)


class RemovedRideTests(PairTestCase):
    """A ride removed for good -- the admin's delete, its host's account deleted -- takes no event with it (the
    maintainer, 2026-12-22): what its riders had there stays; its events take their other rides' days."""

    def test_the_admin_removing_an_event_s_last_ride_leaves_the_event(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        GroupRide.objects.get(pk=ride).delete()
        event.refresh_from_db()
        self.assertFalse(event.is_deleted)
        self.assertIsNone(schedule.page_ride(event))

    def test_a_cancelled_one_removed_leaves_an_event_left_with_every_ride_cancelled(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        GroupRide.objects.filter(pk=ride).update(cancelled=True)  # as before the pair
        GroupRide.objects.get(pk=ride).delete()
        self.assertFalse(Competition.objects.get(pk=event.pk).is_deleted)

    def test_its_host_s_account_deleted_leaves_the_event_and_its_rides(self):
        ride = self.gather()
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        race = self.gather(kind="race", competition_id=event.pk, hours=4)
        self.host.delete()
        self.assertFalse(Competition.objects.get(pk=event.pk).is_deleted)
        # the event was the host's own: no one else takes its rides on
        self.assertEqual(
            list(GroupRide.objects.filter(pk__in=[ride, race]).values_list("host", flat=True)), [None, None]
        )

    def test_one_day_s_ride_removed_leaves_the_event_the_days_of_the_others(self):
        ride = self.gather(hours=24)
        event = make_open_competition(submitted_by=self.host, virtual_ride=ride)
        race = self.gather(kind="race", competition_id=event.pk, hours=72)
        GroupRide.objects.get(pk=ride).delete()
        event.refresh_from_db()
        day = timezone.localtime(GroupRide.objects.get(pk=race).start_at, event.timezone).date()
        self.assertEqual((event.date_start, event.last_day), (day, day))

    def test_an_event_whose_ride_is_gone_opens_none(self):
        event = make_open_competition(submitted_by=self.host, virtual_ride=999999)
        self.assertIsNone(schedule.page_ride(event))


class HostGoneTests(PairTestCase):
    """A member's account deleted leaves the rides and races they hosted (the maintainer, 2026-12-22): the author of an
    event one is held in takes it on, the rest keep no host -- their riders' places and results stay."""

    def test_a_race_for_another_s_event_passes_to_the_event_s_author(self):
        admin = _member("admin", User.Role.ADMIN)
        event = make_open_competition(submitted_by=self.host)
        race = self.gather(user=admin, kind="race", competition_id=event.pk)
        admin.delete()
        self.assertEqual(GroupRide.objects.get(pk=race).host_id, self.host.pk)

    def test_a_ride_no_one_takes_on_stays_with_its_riders_and_no_host(self):
        ride = self.gather()
        self.assertEqual(self.client_of(self.rider).post(f"{API}/groups/{ride}/join").status_code, 200)
        self.host.delete()
        self.assertIsNone(GroupRide.objects.get(pk=ride).host_id)
        card = self.client_of(self.rider).get(f"{API}/groups/{ride}")
        self.assertEqual(card.status_code, 200, card.content)
        self.assertEqual((card.json()["host"]["user_id"], card.json()["is_host"]), (0, False))
        self.assertEqual([m["user_id"] for m in card.json()["members"]], [self.rider.pk])


class AdminHostlessTests(PairTestCase):
    def test_the_admin_saves_a_ride_left_with_no_host(self):
        ride = self.gather()
        GroupRide.objects.filter(pk=ride).update(host=None)  # its host's account deleted, nobody taking it on
        request = RequestFactory().get("/")
        request.user = make_user("root", role=User.Role.ADMIN, is_staff=True, is_superuser=True)
        obj = GroupRide.objects.get(pk=ride)
        form_class = admin_site._registry[GroupRide].get_form(request, obj)
        data = {name: value for name, value in model_to_dict(obj).items() if name in form_class.base_fields}
        form = form_class(data={name: value for name, value in data.items() if value is not None}, instance=obj)
        self.assertTrue(form.is_valid(), form.errors)


class AdminTieTests(PairTestCase):
    def test_the_admin_ties_a_saved_ride_to_no_other_event(self):
        admin = make_user("root", role=User.Role.ADMIN, is_staff=True, is_superuser=True)
        ride = self.gather()
        staff = self.client_of(admin)
        page = staff.get(reverse("admin:trainer_groupride_change", args=[ride]))
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, 'name="competition"')
        # a ride added in the admin is given its event there
        self.assertContains(staff.get(reverse("admin:trainer_groupride_add")), 'name="competition"')


class RaceWhileItsEventGoesTests(TransactionTestCase):
    def test_a_race_made_as_its_event_is_deleted_is_refused(self):
        # its make read the event before the delete and went on after it: once, it was left on, tied to a deleted
        # event that its delete had cancelled the rides of before it was there (review, cycle 10)
        host = _member("host", User.Role.ORGANIZER)
        event = make_open_competition(submitted_by=host)
        maker = Client()
        maker.force_login(host)
        held, go = threading.Event(), threading.Event()
        tie = race.can_tie
        asked = []
        answers = []

        def tie_then_hold(user, competition):
            found = tie(user, competition)
            asked.append(found)
            if len(asked) == 1:
                held.set()
                go.wait(timeout=10)  # the event deleted meanwhile
            return found

        def make():
            try:
                start = (timezone.now() + timedelta(hours=2)).isoformat()
                body = {"route": "granfondo", "start_at": start, "competition_id": event.pk}
                answers.append(maker.post(f"{API}/groups", body, content_type="application/json").status_code)
            finally:
                connections.close_all()

        with mock.patch("trainer.race.can_tie", tie_then_hold):
            making = threading.Thread(target=make)
            making.start()
            self.assertTrue(held.wait(timeout=10))
            delete_event(Competition.objects.get(pk=event.pk))
            go.set()
            making.join(timeout=20)
        self.assertEqual(answers, [403])
        self.assertFalse(GroupRide.objects.filter(competition=event.pk, cancelled=False).exists())


class JoinWhileCancelledTests(TransactionTestCase):
    def test_the_first_rider_joining_as_its_host_cancels_it_meets_no_deadlock(self):
        # the join's start list took the race's row, then -- writing its first streams -- a share of the event's; the
        # cancel the event's, then the race's: Postgres broke the knot with a 500 (review, cycle 11)
        host, rider = _member("host", User.Role.ORGANIZER), _member("rider")
        event = make_open_competition(submitted_by=host)
        category = make_category(event, "Open", laps=1, bib_from=11, bib_to=20, order=0)
        make_registration(event, user=rider, category=category, first_name="Rider", last_name="Rider")
        maker = Client()
        maker.force_login(host)
        made = maker.post(
            f"{API}/groups", {"route": "granfondo", "start_in_s": 600, "competition_id": event.pk}, "application/json"
        )
        held = made.json()["id"]
        joiner = Client()
        joiner.force_login(rider)
        ordered, go, cancelling_now = threading.Event(), threading.Event(), threading.Event()
        order, ending = race._order, virtual_ride._ending_event
        answers: dict = {}

        def order_then_hold(group):
            found = order(group)
            if not ordered.is_set():
                ordered.set()
                go.wait(timeout=10)  # the start list's writer holding its rows
            return found

        def ending_once_said(group):
            cancelling_now.set()
            return ending(group)

        def call(name, client, path):
            try:
                answers[name] = client.post(path).status_code
            except Exception as error:  # a deadlock comes back raised in the test client
                answers[name] = repr(error)[:120]
            finally:
                connections.close_all()

        with (
            mock.patch.object(race, "_order", side_effect=order_then_hold),
            mock.patch.object(virtual_ride, "_ending_event", side_effect=ending_once_said),
        ):
            joining = threading.Thread(target=call, args=("join", joiner, f"{API}/groups/{held}/join"))
            joining.start()
            self.assertTrue(ordered.wait(timeout=10))
            cancel = f"{API}/groups/{held}/cancel?delete_event=true"
            cancelling = threading.Thread(target=call, args=("cancel", maker, cancel))
            cancelling.start()
            self.assertTrue(cancelling_now.wait(timeout=10))
            time.sleep(0.5)  # the cancel at the event's row
            go.set()
            joining.join(timeout=20)
            cancelling.join(timeout=20)
        self.assertEqual(sorted(answers), ["cancel", "join"], answers)
        self.assertTrue(all(answer in (200, 201) for answer in answers.values()), answers)


class LeavingWhileCancelledTests(TransactionTestCase):
    def test_a_rider_leaving_a_race_its_host_cancels_at_that_moment_meets_no_deadlock(self):
        host, rider = _member("host", User.Role.ORGANIZER), _member("rider")
        event = make_open_competition(submitted_by=host)
        category = make_category(event, "Open", laps=1, bib_from=11, bib_to=20, order=0)
        make_registration(event, user=rider, category=category, first_name="Rider", last_name="Rider")
        maker = Client()
        maker.force_login(host)
        made = maker.post(
            f"{API}/groups", {"route": "granfondo", "start_in_s": 600, "competition_id": event.pk}, "application/json"
        )
        race = made.json()["id"]
        leaver = Client()
        leaver.force_login(rider)
        self.assertEqual(leaver.post(f"{API}/groups/{race}/join").status_code, 200)
        held, go = threading.Event(), threading.Event()
        ending = virtual_ride._ending_event
        answers = []

        def ending_then_hold(group):
            found = ending(group)
            held.set()
            go.wait(timeout=10)  # the cancel holding the event's row
            return found

        def call(client, path):
            try:
                answers.append(client.post(path).status_code)
            finally:
                connections.close_all()

        with mock.patch.object(virtual_ride, "_ending_event", side_effect=ending_then_hold):
            first = threading.Thread(target=call, args=(maker, f"{API}/groups/{race}/cancel?delete_event=true"))
            first.start()
            self.assertTrue(held.wait(timeout=10))
            second = threading.Thread(target=call, args=(leaver, f"{API}/groups/{race}/leave"))
            second.start()
            second.join(timeout=1)
            go.set()
            first.join(timeout=10)
            second.join(timeout=10)
        self.assertNotIn(500, answers)
        self.assertEqual(len(answers), 2)
