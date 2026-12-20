"""The tracker app signed in to its member's account (the maintainer, 2026-12-20, contracts/tracker-api.md): the
code's exchange for the account's token, the member's entries with the nearest one picked, a phone's key for one of
them, signing out -- and nothing else the token opens."""

import datetime

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _registration, _user
from tracking import keys
from tracking.models import EventTracking, TrackerAccount, TrackerCode, TrackerKey
from trainer.app_tokens import s256

PHONE = "0123456789abcdef0123456789abcdef"
VERIFIER = "v" * 43
#: The queries an entry of the list costs at most -- its sending checks, its place's zone, its bib --: 6.75
#: measured, 12.75 when each window was worked out five times (review)
PER_ENTRY_QUERIES = 8


class TrackerAccountApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.rider = _user("rider", first_name="Ivan", last_name="Petrov")
        self.org = _user("org", role=User.Role.ORGANIZER)
        # the events here have no place, so their zone is UTC: their days counted in it, not the site's -- from 00:00 to
        # 05:00 in Almaty the site's today was UTC's tomorrow, and two tests failed (review)
        self.today = timezone.now().astimezone(datetime.UTC).date()

    def _event(self, days=0, enabled=True, title="Race"):
        comp = _competition(
            submitted_by=self.org, date_start=self.today + datetime.timedelta(days=days), title_en=title
        )
        EventTracking.objects.create(competition=comp, enabled=enabled)
        return comp

    def _sign_in(self, user=None, installation=PHONE, verifier=VERIFIER):
        code = keys.issue_account_code(user or self.rider, s256(VERIFIER))
        return self.post("/api/v1/tracker/accounts", {"code": code, "installation": installation, "verifier": verifier})

    def _token(self, user=None):
        resp = self._sign_in(user)
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()["token"]

    def _bearer(self, secret):
        return {"HTTP_AUTHORIZATION": f"Bearer {secret}"}

    def _entries(self, token):
        resp = self.client.get("/api/v1/tracker/entries", **self._bearer(token))
        self.assertEqual(resp.status_code, 200, resp.content)
        return resp.json()

    def test_the_apps_sign_in_gets_the_accounts_token_with_no_entry_at_all(self):
        resp = self._sign_in()
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp["Cache-Control"], "no-store")
        data = resp.json()
        self.assertEqual(data["name"], "Ivan Petrov")
        account = TrackerAccount.objects.get()
        self.assertEqual((account.user, account.installation), (self.rider, PHONE))
        self.assertNotEqual(account.digest, data["token"])  # only its hash is kept
        self.assertEqual(self._entries(data["token"]), {"entries": [], "pick": None})

    def test_an_account_code_needs_its_verifier_and_is_good_once(self):
        code = keys.issue_account_code(self.rider, s256(VERIFIER))
        wrong = self.post("/api/v1/tracker/accounts", {"code": code, "installation": PHONE, "verifier": "w" * 43})
        self.assertEqual(wrong.status_code, 400)
        again = self.post("/api/v1/tracker/accounts", {"code": code, "installation": PHONE, "verifier": VERIFIER})
        self.assertEqual(again.status_code, 400)  # a guessed verifier gets no second try
        self.assertFalse(TrackerAccount.objects.exists())

    def test_an_account_code_lives_five_minutes(self):
        code = keys.issue_account_code(self.rider, s256(VERIFIER))
        TrackerCode.objects.update(created_at=timezone.now() - datetime.timedelta(minutes=6))
        resp = self.post("/api/v1/tracker/accounts", {"code": code, "installation": PHONE, "verifier": VERIFIER})
        self.assertEqual(resp.status_code, 400)

    def test_a_keys_code_is_not_taken_for_the_account_nor_spent_and_an_accounts_code_gets_no_key(self):
        comp = self._event()
        entry = _registration(comp, user=self.rider)
        key_code = keys.issue_code(self.rider, entry)
        resp = self.post("/api/v1/tracker/accounts", {"code": key_code, "installation": PHONE, "verifier": VERIFIER})
        self.assertEqual(resp.status_code, 400)
        got = self.post("/api/v1/tracker/keys", {"code": key_code, "installation": PHONE})
        self.assertEqual(got.status_code, 200, got.content)  # still good for its key
        account_code = keys.issue_account_code(self.rider, s256(VERIFIER))
        body = {"code": account_code, "installation": PHONE, "verifier": VERIFIER}
        self.assertEqual(self.post("/api/v1/tracker/keys", body).status_code, 400)
        self.assertEqual(self.post("/api/v1/tracker/accounts", body).status_code, 200)  # nor spent there

    def test_a_new_sign_in_of_the_same_phone_replaces_the_old(self):
        old = self._token()
        long_ago = timezone.now() - datetime.timedelta(days=30)
        TrackerAccount.objects.update(created_at=long_ago)
        new = self._token()
        self.assertGreater(TrackerAccount.objects.get().created_at, long_ago)  # the cabinet tells the new sign-in's day
        self.assertEqual(TrackerAccount.objects.count(), 1)
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(old)).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(new)).status_code, 200)

    def test_the_list_holds_the_members_own_sending_entries_the_soonest_first_the_one_open_now_picked(self):
        today = self._event(title="Today")
        next_week = self._event(days=7, title="Next week")
        mine_today = _registration(today, user=self.rider)
        mine_next = _registration(next_week, user=self.rider)
        _registration(today, user=_user("other"))  # another member's
        _registration(self._event(days=2), user=self.rider, is_rejected=True)
        _registration(self._event(days=3, enabled=False), user=self.rider)  # timing by tracks off
        _registration(self._event(days=-10), user=self.rider)  # over
        data = self._entries(self._token())
        self.assertEqual([item["rider"]["entry"] for item in data["entries"]], [mine_today.pk, mine_next.pk])
        self.assertEqual(data["entries"][1]["event"]["title"]["en"], "Next week")
        self.assertEqual(data["entries"][0]["opens_at"], int(today.tracking.window()[0].timestamp() * 1000))
        self.assertEqual(data["pick"], mine_today.pk)

    def test_two_entries_open_now_leave_the_choice_to_the_member(self):
        comp = self._event()
        _registration(comp, user=self.rider)
        _registration(self._event(title="Another"), user=self.rider)
        self.assertIsNone(self._entries(self._token())["pick"])

    def test_with_none_open_the_one_opening_first_is_picked_two_at_once_none(self):
        soon = _registration(self._event(days=7), user=self.rider)
        _registration(self._event(days=30), user=self.rider)
        token = self._token()
        self.assertEqual(self._entries(token)["pick"], soon.pk)
        _registration(self._event(days=7, title="Same day"), user=self.rider)
        self.assertIsNone(self._entries(token)["pick"])

    def test_a_key_for_an_entry_by_the_account_answers_as_the_codes_exchange(self):
        comp = self._event(title="Brevet")
        entry = _registration(comp, user=self.rider)
        token = self._token()
        resp = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token))
        self.assertEqual(resp.status_code, 200, resp.content)
        self.assertEqual(resp["Cache-Control"], "no-store")
        data = resp.json()
        self.assertEqual((data["event"]["id"], data["event"]["title"]["en"]), (comp.pk, "Brevet"))
        self.assertEqual(data["rider"]["entry"], entry.pk)
        self.assertEqual(self.client.get("/api/v1/tracker/state", **self._bearer(data["key"])).status_code, 200)
        again = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token)).json()
        self.assertEqual(TrackerKey.objects.filter(registration=entry, installation=PHONE).count(), 1)
        self.assertEqual(self.client.get("/api/v1/tracker/state", **self._bearer(data["key"])).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/tracker/state", **self._bearer(again["key"])).status_code, 200)

    def test_a_key_for_another_members_entry_is_404_and_for_one_that_may_not_send_409(self):
        comp = self._event()
        theirs = _registration(comp, user=_user("other"))
        rejected = _registration(self._event(days=1), user=self.rider, is_rejected=True)
        off = _registration(self._event(days=2, enabled=False), user=self.rider)
        token = self._token()
        for entry, status in ((theirs, 404), (rejected, 409), (off, 409)):
            resp = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token))
            self.assertEqual(resp.status_code, status, (entry, resp.content))
        self.assertEqual(self.client.post("/api/v1/tracker/entries/999999/key", **self._bearer(token)).status_code, 404)
        self.assertFalse(TrackerKey.objects.exists())

    def test_the_app_signs_out_and_the_keys_it_got_stay(self):
        entry = _registration(self._event(), user=self.rider)
        token = self._token()
        key = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token)).json()["key"]
        resp = self.client.delete("/api/v1/tracker/accounts/current", **self._bearer(token))
        self.assertEqual(resp.status_code, 204)
        self.assertFalse(TrackerAccount.objects.exists())
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(token)).status_code, 401)
        self.assertEqual(self.client.get("/api/v1/tracker/state", **self._bearer(key)).status_code, 200)

    def test_the_accounts_token_opens_nothing_else_and_dies_with_its_member(self):
        token = self._token()
        self.assertEqual(self.client.get("/api/v1/tracker/state", **self._bearer(token)).status_code, 401)
        # no participant's powers: the member's own entries are not the account token's to read
        self.assertEqual(self.client.get("/api/v1/registrations/", **self._bearer(token)).status_code, 401)
        self.rider.is_active = False
        self.rider.save(update_fields=["is_active"])
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(token)).status_code, 401)

    def test_the_member_lists_and_signs_out_the_phones_signed_in_to_the_account_through_the_api(self):
        """As the cabinet does (an API by default, CLAUDE.md): only the member's own phones, each by its name."""
        token = self._token()
        theirs = TrackerAccount.objects.get()
        other = _user("other")
        self.assertEqual(self._sign_in(other, installation="f" * 32).status_code, 200)  # another phone
        self.client.force_login(self.rider)
        listed = self.client.get("/api/v1/tracking/accounts")
        self.assertEqual(listed.status_code, 200, listed.content)
        self.assertEqual([(item["id"], item["phone"]) for item in listed.json()], [(theirs.pk, PHONE[:4])])
        mine_not = TrackerAccount.objects.get(user=other)
        self.assertEqual(self.client.delete(f"/api/v1/tracking/accounts/{mine_not.pk}").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/v1/tracking/accounts/{theirs.pk}").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(token)).status_code, 401)
        self.assertTrue(TrackerAccount.objects.filter(user=other).exists())

    def test_a_key_taken_back_is_not_given_again_by_the_account_but_by_the_event_pages_button(self):
        """The cabinet's "Revoke" said the phone sends no more, and the account gave it a new key by itself (review):
        taken back, the entry is listed no more for that phone and its key refused, till the member's own button."""
        entry = _registration(self._event(), user=self.rider)
        token = self._token()
        self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token))
        keys.revoke(TrackerKey.objects.get())
        resp = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token))
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(self._entries(token), {"entries": [], "pick": None})
        code = keys.issue_code(self.rider, entry)
        self.assertEqual(self.post("/api/v1/tracker/keys", {"code": code, "installation": PHONE}).status_code, 200)
        again = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token))
        self.assertEqual(again.status_code, 200)
        self.assertEqual(self._entries(token)["pick"], entry.pk)

    def test_races_on_days_running_pick_the_one_raced_today(self):
        """Their windows overlap by the margins: yesterday's and today's were both open, and nothing was picked on a
        race day (review). Today's event is the one; the day before both, the first."""
        yesterday = _registration(self._event(days=-1, title="Saturday"), user=self.rider)
        today = _registration(self._event(title="Sunday"), user=self.rider)
        token = self._token()
        data = self._entries(token)
        self.assertEqual([item["rider"]["entry"] for item in data["entries"]], [yesterday.pk, today.pk])
        self.assertEqual(data["pick"], today.pk)
        TrackerAccount.objects.all().delete()
        tomorrow = _registration(self._event(days=1, title="Monday"), user=self.rider)
        after = _registration(self._event(days=2, title="Tuesday"), user=self.rider)
        today.delete()
        yesterday.delete()
        self.assertEqual(self._entries(self._token())["pick"], tomorrow.pk)
        self.assertNotEqual(after.pk, tomorrow.pk)

    def test_entries_of_people_without_accounts_and_events_whose_window_closed_are_not_listed(self):
        """The maintainer, 2026-12-20: a person without an account the member added is not offered (their entry has
        no account of its own); an event whose window closed lists nothing, though its keys still live a week."""
        from accounts.models import VirtualMember

        comp = self._event()
        child = VirtualMember.objects.create(
            owner=self.rider, last_name="Petrov", first_name="Kolya", gender="M", birth_date=datetime.date(2015, 5, 1)
        )
        _registration(comp, user=None, virtual_member=child, registered_by=self.rider, first_name="Kolya")
        closed = _registration(self._event(days=-2, title="Two days ago"), user=self.rider)
        self.assertIsNone(keys.refusal(self.rider, closed))  # its keys would still send
        self.assertEqual(self._entries(self._token()), {"entries": [], "pick": None})

    def test_the_list_works_each_events_window_out_once(self):
        """Each entry's window was worked out five times, each walking the event's place for its zone: 87 queries for
        six entries at a place without its own point (review). Measured as each entry's share of the queries."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from api.tests import _city

        token = self._token()
        city = _city()  # no point of its own, nor above it: the zone looked for up the tree each time

        def entries_at_a_place(days):
            for day in days:
                comp = self._event(days=day)
                comp.location = city.add_child(name=f"Venue {day}", name_ru=f"Venue {day}")
                comp.save(update_fields=["location"])
                _registration(comp, user=self.rider)

        def count():
            with CaptureQueriesContext(connection) as seen:
                self._entries(token)
            return len(seen)

        entries_at_a_place((1, 2))
        two = count()
        entries_at_a_place((3, 4, 5, 6))
        six = count()
        self.assertLessEqual((six - two) / 4, PER_ENTRY_QUERIES, (two, six))

    def test_an_event_through_midnight_stays_picked_after_it(self):
        """A one-day brevet whose riders are still on the course after midnight: its window open, the next week's event
        was taken by itself at 01:00 (review). The one that ended yesterday, still open, comes before the next."""
        last_night = _registration(self._event(days=-1, title="Brevet"), user=self.rider)
        _registration(self._event(days=7, title="Next week"), user=self.rider)
        self.assertEqual(self._entries(self._token())["pick"], last_night.pk)

    def test_a_key_the_phone_gave_back_does_not_come_back_by_itself(self):
        """What was taken off the phone -- by the phone itself too -- is not put back on it by the account (review)."""
        entry = _registration(self._event(), user=self.rider)
        token = self._token()
        key = self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token)).json()["key"]
        self.assertEqual(self.client.delete("/api/v1/tracker/keys/current", **self._bearer(key)).status_code, 204)
        self.assertEqual(self._entries(token), {"entries": [], "pick": None})
        self.assertEqual(
            self.client.post(f"/api/v1/tracker/entries/{entry.pk}/key", **self._bearer(token)).status_code, 409
        )

    def test_yesterdays_race_is_not_taken_over_the_next_whose_window_opened(self):
        """Races on Saturday and Monday: all Sunday the finished race was the app's, though Monday's window was open --
        the member could not take it the evening before an early start (review). Neither picked: the member chooses."""
        _registration(self._event(days=-1, title="Saturday"), user=self.rider)
        monday = _registration(self._event(days=1, title="Monday"), user=self.rider)
        data = self._entries(self._token())
        self.assertIsNone(data["pick"])
        self.assertIn(monday.pk, [item["rider"]["entry"] for item in data["entries"]])

    def test_a_phone_signed_in_to_another_account_is_signed_out_of_the_first(self):
        """One a phone, whoever signed it in: signed in to B, a phone still answered for A and A's cabinet listed it
        (review)."""
        first = self._token()
        other = _user("other")
        self._token(other)
        self.assertEqual(list(TrackerAccount.objects.values_list("user", flat=True)), [other.pk])
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(first)).status_code, 401)

    def test_a_member_whose_address_is_not_confirmed_gets_no_working_token(self):
        """The site's API features wait for a confirmed address, the desktop app's token too (review)."""
        guest = _user("guest", role=User.Role.GUEST)
        token = self._token(guest)  # a code issued before the address was checked by the page
        self.assertEqual(self.client.get("/api/v1/tracker/entries", **self._bearer(token)).status_code, 401)
