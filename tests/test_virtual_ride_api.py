"""Virtual ride on the site: saved rides and records in the profile, group races, riding together."""

import json
import re
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup
from django.db import connection, connections
from django.test import Client, TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext, ngettext, pgettext
from django.utils.translation import override as translation_override

from accounts.models import User
from calendar_app.models import Competition
from trainer import records, tracks
from trainer.live import ONLINE_SECONDS
from trainer.models import (
    GroupRide,
    GroupRideMember,
    IntervalsUpload,
    LiveRider,
    StravaUpload,
    TrainerSettings,
    VirtualRide,
)
from training.models import ReadyWorkout

API = "/api/v1/virtual-ride"


def _user(username, **kwargs):
    kwargs.setdefault("role", User.Role.PARTICIPANT)
    user = User.objects.create_user(
        username=username, email=f"{username}@example.com", password="Pass1234!", first_name=username.title(), **kwargs
    )
    user.api_token = uuid.uuid4()
    user.save(update_fields=["api_token"])
    return user


def _ride(**overrides):
    ride = {
        "route": "center",
        "route_name": "Center loop",
        "kind": "race",
        "duration_s": 1500.0,
        "distance_m": 10600.0,
        "elevation_gain_m": 125,
        "avg_speed_kmh": 25.4,
        "max_speed_kmh": 41.2,
        "avg_power_w": 190,
        "avg_cadence_rpm": 86,
        "power_source": "measured",
        "peak_5s_w": 600,
        "peak_1m_w": 380,
        "peak_5m_w": 250,
        "peak_20m_w": 200,
    }
    ride.update(overrides)
    return ride


class MemberClientMixin:
    def member(self, user) -> Client:
        client = Client()
        client.force_login(user)
        return client

    def post(self, client, path, data=None):
        return client.post(f"{API}{path}", data=json.dumps(data or {}), content_type="application/json")


class TrainerSettingsTests(MemberClientMixin, TestCase):
    """The trainer page's settings kept with the member's account, stamped by the site's clock: a page replaces
    the copy kept only if it had that copy, and otherwise is handed the later one."""

    def setUp(self):
        self.user = _user("anna")
        self.anna = self.member(self.user)

    def put(self, client, settings, base):
        return client.put(
            f"{API}/settings", data=json.dumps({"settings": settings, "base": base}), content_type="application/json"
        )

    def test_nothing_kept_yet_is_an_empty_copy_of_no_stamp(self):
        # and no weight logged on Training (FR-712-050)
        self.assertEqual(self.anna.get(f"{API}/settings").json(), {"settings": {}, "saved_at": 0, "weight_kg": None})

    def test_the_settings_are_kept_as_they_came_under_the_site_s_stamp(self):
        chosen = {"height": 191, "mass": 82, "circ": 2146, "plan": {"steps": [{"f": 2, "r": 6, "min": 5}]}}
        before = int(timezone.now().timestamp() * 1000)
        answer = self.put(self.anna, chosen, 0).json()
        self.assertEqual((answer["settings"], answer["accepted"]), (chosen, True))
        self.assertGreaterEqual(answer["saved_at"], before)
        self.assertEqual(
            self.anna.get(f"{API}/settings").json(),
            {"settings": chosen, "saved_at": answer["saved_at"], "weight_kg": None},
        )

    def test_a_page_that_had_the_copy_kept_replaces_it(self):
        first = self.put(self.anna, {"height": 191}, 0).json()
        second = self.put(self.anna, {"height": 185}, first["saved_at"]).json()
        self.assertTrue(second["accepted"])
        self.assertGreater(second["saved_at"], first["saved_at"])
        self.assertEqual(TrainerSettings.objects.get(user=self.user).data, {"height": 185})

    def test_a_page_that_was_behind_is_handed_the_later_copy(self):
        first = self.put(self.anna, {"height": 191}, 0).json()
        self.put(self.anna, {"height": 185}, first["saved_at"])  # another device, which had the latest
        late = self.put(self.anna, {"height": 170}, first["saved_at"]).json()
        self.assertEqual((late["accepted"], late["settings"]), (False, {"height": 185}))
        self.assertEqual(TrainerSettings.objects.get(user=self.user).data, {"height": 185})

    def test_each_member_has_their_own(self):
        self.put(self.anna, {"height": 191}, 0)
        boris = self.member(_user("boris"))
        self.assertEqual(boris.get(f"{API}/settings").json(), {"settings": {}, "saved_at": 0, "weight_kg": None})

    def test_a_guest_keeps_nothing(self):
        self.assertEqual(self.client.get(f"{API}/settings").status_code, 401)
        self.assertEqual(self.put(self.client, {"height": 191}, 0).status_code, 401)
        self.assertFalse(TrainerSettings.objects.exists())

    def test_what_is_not_settings_is_refused(self):
        for body in ({"settings": [1, 2], "base": 0}, {"settings": {}, "base": -1}, {"base": 0}):
            answer = self.anna.put(f"{API}/settings", data=json.dumps(body), content_type="application/json")
            self.assertEqual(answer.status_code, 422, body)
        self.assertEqual(self.put(self.anna, {"plan": "x" * (64 * 1024)}, 0).status_code, 422)
        self.assertFalse(TrainerSettings.objects.exists())

    def test_deleting_the_account_deletes_them(self):
        self.put(self.anna, {"height": 191}, 0)
        self.user.delete()
        self.assertFalse(TrainerSettings.objects.exists())


class WhoIsRidingTests(MemberClientMixin, TestCase):
    def test_an_anonymous_reader_is_told_to_sign_in(self):
        body = self.client.get(f"{API}/me").json()
        self.assertFalse(body["authenticated"])
        self.assertTrue(body["login_url"])

    def test_a_signed_in_member_is_named_with_their_public_name(self):
        user = _user("anna")
        body = self.member(user).get(f"{API}/me").json()
        self.assertTrue(body["authenticated"])
        self.assertEqual(body["user_id"], user.pk)
        self.assertEqual(body["name"], user.public_display_name)
        # a participant's event form registers no one: their page offers no race's event
        self.assertFalse(body["organizes"])

    def test_the_desktop_app_is_told_what_the_site_offers_it_signed_in_or_not(self):
        # an app newer than its site hides what the site does not take yet (issue #618); Training's reads (issue #712),
        # a workout together (#723), the riders table's figures of others (#714)
        offered = ["gather", "open", "training", "workout_together", "nearby_figures"]
        self.assertEqual(self.client.get(f"{API}/me").json()["features"], offered)
        self.assertEqual(self.member(_user("anna")).get(f"{API}/me").json()["features"], offered)

    def test_an_organizer_is_told_they_may_make_a_race_an_event_with_its_registration(self):
        organizer = _user("olga", role=User.Role.ORGANIZER)
        self.assertTrue(self.member(organizer).get(f"{API}/me").json()["organizes"])

    def test_the_trainer_page_hands_out_the_csrf_cookie_the_framed_page_sends_back(self):
        response = Client().get(reverse("virtual_ride"))
        self.assertIn("csrftoken", response.cookies)


class SavedRidesTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("anna")
        self.client_a = self.member(self.user)

    def test_saving_needs_a_member(self):
        response = self.client.post(f"{API}/rides", data=json.dumps(_ride()), content_type="application/json")
        self.assertEqual(response.status_code, 401)

    def test_an_unconfirmed_account_rides_as_a_guest(self):
        # Until the address is confirmed the site's rule holds: no API, no name in the lobby.
        client = self.member(_user("nina", role=User.Role.GUEST))
        me = client.get(f"{API}/me").json()
        self.assertFalse(me["authenticated"])
        # told apart from one who is not signed in, and where to confirm it (the maintainer, 2026-12-26)
        self.assertEqual((me["unconfirmed"], me["profile_url"]), (True, reverse("account_profile")))
        nobody, member = self.client.get(f"{API}/me").json(), self.client_a.get(f"{API}/me").json()
        self.assertEqual((nobody["unconfirmed"], nobody["profile_url"], member["unconfirmed"]), (False, "", False))
        self.assertEqual(self.post(client, "/rides", _ride()).status_code, 401)
        self.assertEqual(self.post(client, "/groups", {"route": "center"}).status_code, 401)
        self.assertEqual(self.post(client, "/presence").status_code, 401)
        self.assertNotContains(client.get(reverse("account_profile")), 'id="virtual-rides"')

    def test_the_first_race_on_a_route_is_its_first_result_and_only_a_faster_one_beats_it(self):
        first = self.post(self.client_a, "/rides", _ride())
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["records"], ["route_first"])
        slower = self.post(self.client_a, "/rides", _ride(duration_s=1600, peak_5s_w=500, max_speed_kmh=30))
        self.assertEqual(slower.json()["records"], [])
        faster = self.post(self.client_a, "/rides", _ride(duration_s=1400, peak_5s_w=650))
        self.assertEqual(faster.json()["records"], ["route_best", "peak_5s_w"])

    def test_a_demo_ride_is_kept_in_the_history_but_never_counts(self):
        self.post(self.client_a, "/rides", _ride())
        demo = self.post(self.client_a, "/rides", _ride(duration_s=900, power_source="demo", peak_5s_w=1500))
        self.assertEqual(demo.json()["records"], [])
        summary = self.client_a.get(f"{API}/records").json()
        self.assertEqual((summary["rides"], summary["distance_km"], summary["time_s"]), (1, 10.6, 1500))
        self.assertEqual(summary["routes"][0]["duration_s"], 1500)
        self.assertEqual(summary["peaks"]["peak_5s_w"], 600)

    def test_a_ride_in_a_strong_wind_is_kept_with_it_and_counts_for_power_but_sets_no_time_or_speed(self):
        self.post(self.client_a, "/rides", _ride())
        windy = _ride(duration_s=1100, max_speed_kmh=60, peak_5s_w=700, wind_ms=12, wind_from_deg=315)
        saved = self.post(self.client_a, "/rides", windy).json()
        # their power is their own; a time on the route counts in a wind of up to 10 m/s, a top speed in none
        self.assertEqual(saved["records"], ["peak_5s_w"])
        self.assertEqual((saved["ride"]["wind_ms"], saved["ride"]["wind_from_deg"]), (12, 315))
        summary = self.client_a.get(f"{API}/records").json()
        self.assertEqual(summary["routes"][0]["duration_s"], 1500)
        self.assertEqual(summary["max_speed_kmh"], 41.2)
        self.assertEqual(summary["peaks"]["peak_5s_w"], 700)
        self.assertEqual(self.client_a.get(f"{API}/rides").json()[0]["wind_ms"], 12)

    def test_a_ride_in_a_wind_of_up_to_ten_metres_a_second_sets_its_time_on_the_route_but_no_top_speed(self):
        """(the maintainer, 2026-12-13) every route is a loop, and round a loop a wind mostly costs time."""
        self.post(self.client_a, "/rides", _ride())
        limit = records.ROUTE_TIME_WIND_MS
        breezy = _ride(duration_s=1100, max_speed_kmh=60, wind_ms=limit, wind_from_deg=315)
        saved = self.post(self.client_a, "/rides", breezy).json()
        self.assertEqual(saved["records"], ["route_best"])
        summary = self.client_a.get(f"{API}/records").json()
        self.assertEqual(summary["routes"][0]["duration_s"], 1100)
        self.assertEqual(summary["max_speed_kmh"], 41.2)
        # a little over the limit: no time
        over = self.post(self.client_a, "/rides", _ride(duration_s=900, wind_ms=limit + 0.5)).json()
        self.assertEqual(over["records"], [])
        self.assertEqual(self.client_a.get(f"{API}/records").json()["routes"][0]["duration_s"], 1100)

    def test_the_page_keeps_the_site_s_limit_of_the_wind_a_route_s_time_counts_in(self):
        page = (Path(records.__file__).parent / "static/trainer/virtual-ride/js/records.js").read_text(encoding="utf-8")
        self.assertIn(f"const ROUTE_TIME_WIND_MS = {records.ROUTE_TIME_WIND_MS};", page)
        for lang in ("ru", "kk", "en"):
            words = (Path(records.__file__).parent / f"static/trainer/virtual-ride/text/{lang}.js").read_text(
                encoding="utf-8"
            )
            hint = next(line for line in words.splitlines() if '"wind.hint"' in line)
            self.assertIn(f" {records.ROUTE_TIME_WIND_MS} ", hint, lang)

    def test_a_ride_from_further_along_its_route_counts_for_power_but_sets_no_time_on_it(self):
        """Started at a kilometre on (the maintainer, 2026-11-29), it rode less of the route: no time on it."""
        self.post(self.client_a, "/rides", _ride())
        shorter = self.post(self.client_a, "/rides", _ride(duration_s=600, peak_5s_w=700, start_m=4200)).json()
        self.assertEqual(shorter["records"], ["peak_5s_w"])
        self.assertEqual(shorter["ride"]["start_m"], 4200)
        summary = self.client_a.get(f"{API}/records").json()
        self.assertEqual(summary["routes"][0]["duration_s"], 1500)
        self.assertEqual(self.client_a.get(f"{API}/rides").json()[0]["start_m"], 4200)
        # nor a first one: the route's first result is the first ridden whole
        vera = self.member(_user("vera"))
        self.assertNotIn("route_first", self.post(vera, "/rides", _ride(start_m=100)).json()["records"])
        self.assertEqual(self.post(vera, "/rides", _ride()).json()["records"], ["route_first"])

    def test_a_start_is_metres_along_a_route(self):
        self.assertEqual(self.post(self.client_a, "/rides", _ride(start_m=-1)).status_code, 422)
        self.assertEqual(self.post(self.client_a, "/rides", _ride(start_m=1_000_001)).status_code, 422)

    def test_the_first_race_out_of_a_strong_wind_on_a_route_is_its_first_result(self):
        self.post(self.client_a, "/rides", _ride(wind_ms=15))
        self.assertEqual(self.post(self.client_a, "/rides", _ride(duration_s=1700)).json()["records"], ["route_first"])

    def test_a_wind_is_a_speed_and_a_bearing(self):
        self.assertEqual(self.post(self.client_a, "/rides", _ride(wind_ms=30)).status_code, 201)
        self.assertEqual(self.post(self.client_a, "/rides", _ride(wind_ms=31)).status_code, 422)
        self.assertEqual(self.post(self.client_a, "/rides", _ride(wind_ms=5, wind_from_deg=360)).status_code, 422)

    def test_the_profile_marks_a_ride_ridden_with_wind(self):
        self.post(self.client_a, "/rides", _ride(wind_ms=6))
        with translation_override("en"):
            self.assertContains(self.client_a.get(reverse("account_profile")), ", " + gettext("wind") + "</span>")

    def test_the_profile_counts_the_rides_that_count_in_its_header(self):
        def count():
            page = BeautifulSoup(self.client_a.get(reverse("account_profile")).content, "html.parser")
            return page.select_one("#virtual-rides > summary .badge")

        self.post(self.client_a, "/rides", _ride(power_source="demo"))
        self.assertIsNone(count())  # a demo ride alone: nothing to count
        self.post(self.client_a, "/rides", _ride())
        self.assertEqual(count().get_text(strip=True), "1")

    def test_records_sum_up_every_ride_and_keep_the_best_per_route(self):
        self.post(self.client_a, "/rides", _ride())
        self.post(self.client_a, "/rides", _ride(duration_s=1450))
        self.post(self.client_a, "/rides", _ride(route="medeu", route_name="Medeu climb", duration_s=2400))
        self.post(self.client_a, "/rides", _ride(kind="free", duration_s=3600, distance_m=30000))
        summary = self.client_a.get(f"{API}/records").json()
        self.assertEqual(summary["rides"], 4)
        self.assertEqual(summary["distance_km"], round((10600 * 3 + 30000) / 1000, 1))
        routes = {r["route"]: r for r in summary["routes"]}
        self.assertEqual(routes["center"]["duration_s"], 1450)
        self.assertEqual(routes["center"]["attempts"], 2)
        self.assertEqual(routes["medeu"]["route_name"], "Medeu climb")

    def test_a_member_sees_and_deletes_only_their_own_rides(self):
        other = _user("boris")
        mine = self.post(self.client_a, "/rides", _ride()).json()["ride"]["id"]
        theirs = self.post(self.member(other), "/rides", _ride()).json()["ride"]["id"]
        listed = [r["id"] for r in self.client_a.get(f"{API}/rides").json()]
        self.assertEqual(listed, [mine])
        self.assertEqual(self.client_a.delete(f"{API}/rides/{theirs}").status_code, 404)
        self.assertEqual(self.client_a.delete(f"{API}/rides/{mine}").status_code, 204)
        self.assertFalse(VirtualRide.objects.filter(pk=mine).exists())

    def test_a_personal_api_token_works_as_everywhere_else(self):
        response = self.client.get(f"{API}/records", HTTP_AUTHORIZATION=f"Bearer {self.user.api_token}")
        self.assertEqual(response.status_code, 200)

    def test_nonsense_is_refused(self):
        self.assertEqual(self.post(self.client_a, "/rides", _ride(duration_s=-5)).status_code, 422)
        self.assertEqual(self.post(self.client_a, "/rides", _ride(route="Bad Route!")).status_code, 422)

    def test_the_profile_shows_the_best_time_of_each_route(self):
        self.post(self.client_a, "/rides", _ride(duration_s=1499))
        with translation_override("en"):
            url = reverse("account_profile")
            heading = gettext("Virtual rides")
        html = self.client_a.get(url).content.decode()
        self.assertIn('id="virtual-rides"', html)
        self.assertIn(heading, html)
        self.assertIn("Center loop", html)
        self.assertIn("24:59", html)

    def test_the_profile_leads_to_training_s_records_and_shows_no_top_speed(self):
        """(the maintainer, 2026-12-13) a top speed says nothing of a rider -- a second of a steep descent makes it:
        the cabinet shows none; the API and the ride page's own records keep it. The peak powers and best times moved
        to Training (issue #712, FR-712-082): the card leads there."""
        self.post(self.client_a, "/rides", _ride(peak_5s_w=612, max_speed_kmh=87.5))
        for language in ("ru", "kk", "en"):
            with translation_override(language):
                html = self.client_a.get(reverse("account_profile")).content.decode()
                card = html.split('id="virtual-rides"')[1].split("</details>")[0]
                self.assertIn(f'href="{reverse("training_records")}"', card)
            # the card alone, to its own end: read on to the next section's, the form's random token had an 87 at times
            self.assertNotIn("87", card)
        self.assertEqual(self.client_a.get(f"{API}/records").json()["max_speed_kmh"], 87.5)

    def test_the_profile_counts_rides_in_the_reader_s_grammar(self):
        with translation_override("ru"):
            url = reverse("account_profile")
            one, few, many = (ngettext("ride", "rides", n) for n in (1, 3, 5))
            self.assertEqual(ngettext("ride", "rides", 21), one)  # Russian: twenty-one rides like one
        self.assertEqual(len({one, few, many}), 3)
        self.post(self.client_a, "/rides", _ride())
        self.assertInHTML(f'<div class="text-muted">{one}</div>', self.client_a.get(url).content.decode())
        for _more in range(2):
            self.post(self.client_a, "/rides", _ride())
        self.assertInHTML(f'<div class="text-muted">{few}</div>', self.client_a.get(url).content.decode())


class RideHistoryTests(MemberClientMixin, TestCase):
    """Every ride the member saved, past the card's latest: a page of them all, and the API read call after call."""

    def setUp(self):
        self.user = _user("anna")
        self.client_a = self.member(self.user)

    def rides(self, user, count, **fields):
        """``count`` rides a day apart, oldest first: "Loop 0" the oldest."""
        start = timezone.now() - timedelta(days=count)
        return VirtualRide.objects.bulk_create(
            VirtualRide(
                user=user,
                route="center",
                route_name=f"Loop {n}",
                duration_s=1500,
                distance_m=10600,
                finished_at=start + timedelta(days=n),
                **fields,
            )
            for n in range(count)
        )

    def names(self, html):
        return re.findall(r"Loop \d+", html)

    def test_the_cabinet_offers_all_rides_once_it_lists_only_the_latest(self):
        self.rides(self.user, 5)
        with translation_override("en"):
            profile, everything = reverse("account_profile"), reverse("account_virtual_rides")
        self.assertNotContains(self.client_a.get(profile), everything)
        self.rides(self.user, 1)
        self.assertContains(self.client_a.get(profile), f'href="{everything}"')

    def test_the_card_lists_demo_rides_and_offers_the_rest_though_its_totals_leave_them_out(self):
        """Its totals and its header count no demo ride (the maintainer, 2026-12-09); its list and its way to the rest
        are every ride's."""
        self.rides(self.user, 6, power_source=VirtualRide.PowerSource.DEMO)
        card = BeautifulSoup(self.client_a.get(reverse("account_profile")).content, "html.parser").select_one(
            "#virtual-rides"
        )
        self.assertEqual(len(card.select("li.border-bottom")), 5)  # the latest five
        self.assertIsNotNone(card.select_one(".virtual-ride-all"))  # and the way to the sixth
        self.assertIsNone(card.select_one("summary .badge"))  # none of them counts

    def test_every_ride_comes_a_page_at_a_time_newest_first_in_every_language(self):
        self.rides(self.user, 23)
        for language in ("ru", "kk", "en"):
            with translation_override(language):
                url = reverse("account_virtual_rides")
                heading = gettext("Virtual rides")
            first = self.client_a.get(url)
            self.assertContains(first, heading)
            self.assertEqual(self.names(first.content.decode()), [f"Loop {n}" for n in range(22, 2, -1)])
            second = self.client_a.get(url, {"page": 2}).content.decode()
            self.assertEqual(self.names(second), ["Loop 2", "Loop 1", "Loop 0"])
        self.assertContains(first, "25:00, 10.6 km")  # the English page's rows: time and distance as the card has them

    def test_rides_of_one_moment_come_once_each_the_later_saved_first(self):
        moment = timezone.now()
        rides = VirtualRide.objects.bulk_create(
            VirtualRide(
                user=self.user,
                route="center",
                route_name=f"Loop {n}",
                duration_s=1500,
                distance_m=10600,
                finished_at=moment,
            )
            for n in range(21)
        )
        with translation_override("en"):
            url = reverse("account_virtual_rides")
        pages = [self.names(self.client_a.get(url, {"page": n}).content.decode()) for n in (1, 2)]
        self.assertEqual(pages, [[f"Loop {n}" for n in range(20, 0, -1)], ["Loop 0"]])
        read = [
            ride["id"]
            for offset in range(0, 21, 5)
            for ride in self.client_a.get(f"{API}/rides", {"limit": 5, "offset": offset}).json()
        ]
        self.assertEqual(read, [ride.pk for ride in reversed(rides)])

    def test_the_page_shows_the_member_s_own_rides_and_asks_a_visitor_to_sign_in(self):
        self.rides(_user("boris"), 3)
        with translation_override("en"):
            url = reverse("account_virtual_rides")
        mine = self.client_a.get(url)
        self.assertEqual(self.names(mine.content.decode()), [])
        with translation_override("kk"):
            kk_url, none_yet = reverse("account_virtual_rides"), gettext("No rides yet.")
        self.assertNotEqual(none_yet, "No rides yet.")
        self.assertContains(self.client_a.get(kk_url), none_yet)  # none yet, said in the page's language
        self.assertContains(mine, "virtual-ride-go")  # and the way to ride one
        self.assertNotContains(mine, 'name="q"')  # with no ride, nothing to search
        self.assertEqual(Client().get(url).status_code, 302)
        # an unconfirmed account's rides are never saved: it is sent to confirm its address, as the API refuses it
        with translation_override("en"):
            profile = reverse("account_profile")
        self.assertRedirects(self.member(_user("nina", role=User.Role.GUEST)).get(url), profile)

    def test_demo_rides_are_shown_only_when_asked_for(self):
        self.rides(self.user, 2)
        VirtualRide.objects.create(
            user=self.user,
            route="center",
            route_name="Loop demo",
            duration_s=1500,
            distance_m=10600,
            power_source=VirtualRide.PowerSource.DEMO,
        )
        with translation_override("en"):
            url, nothing = reverse("account_virtual_rides"), gettext("No results found")
        self.assertNotContains(self.client_a.get(url), "Loop demo")
        self.assertContains(self.client_a.get(url, {"demo": "1"}), "Loop demo")
        # a member whose rides are all demo ones is told so, and the box that shows them
        VirtualRide.objects.filter(user=self.user).update(power_source=VirtualRide.PowerSource.DEMO)
        with translation_override("en"):
            only_demo = gettext('Only demo rides here: tick "%(box)s" to see them.') % {
                "box": gettext("Show demo rides")
            }
        hidden = self.client_a.get(url)
        self.assertContains(hidden, only_demo)
        self.assertNotContains(hidden, nothing)
        self.assertContains(hidden, 'name="demo"')

    def test_a_route_is_found_by_its_name_in_any_language_and_script(self):
        names = records.route_names()
        for route in ("small-ring", "oldtown"):  # saved from a Russian page: its name in Cyrillic
            VirtualRide.objects.create(
                user=self.user, route=route, route_name=names[route][0], duration_s=1500, distance_m=10600
            )
        with translation_override("en"):
            url = reverse("account_virtual_rides")
        ring, oldtown = names["small-ring"][0], names["oldtown"][0]
        # Latin for Cyrillic, any case, a word of its Kazakh name alone and one of its English name
        for query in ("kru", "KRUG", names["small-ring"][1].split()[-1], "ring"):
            found = self.client_a.get(url, {"q": query})
            self.assertContains(found, ring)
            self.assertNotContains(found, oldtown)
        self.assertContains(self.client_a.get(url, {"q": "old"}), oldtown)  # by the name it was not saved with
        self.assertContains(self.client_a.get(url, {"q": "zzz"}), 'Nothing found for "zzz".')  # what was looked for
        # its button is not named as the menu's search of the whole site, beside it on a desktop
        with translation_override("ru"):
            ru_url, find, search = (
                reverse("account_virtual_rides"),
                pgettext("rides by their route", "Find"),
                gettext("Search"),
            )
        self.assertNotEqual(find, search)
        self.assertContains(self.client_a.get(ru_url), f'class="btn btn-outline-secondary">{find}</button>')
        # a ride on a route the maps no longer have is found by the name it was saved with
        VirtualRide.objects.create(
            user=self.user, route="gone", route_name="Lakeside loop", duration_s=1500, distance_m=10600
        )
        self.assertContains(self.client_a.get(url, {"q": "lakeside"}), "Lakeside loop")
        # a ride saved without a name is found by what its row shows instead: its route's id
        VirtualRide.objects.create(user=self.user, route="nameless", duration_s=1500, distance_m=10600)
        self.assertContains(self.client_a.get(url, {"q": "namel"}), "nameless")

    def test_a_ring_s_other_way_round_is_a_route_with_its_own_name_and_records(self):
        """(the maintainer, 2026-12-27) The page names the way back after the ring, in its own words, and so does the
        site."""
        names = records.route_names_by_language()
        self.assertEqual(names["polis-reverse"]["en"], f"{names['polis']['en']} (reverse)")
        self.assertEqual(set(names["polis-reverse"]), {"ru", "kk", "en"})
        self.assertNotIn("center-reverse", names)  # one-way streets: no way back
        for route, seconds in (("polis", 9000), ("polis-reverse", 9900)):
            VirtualRide.objects.create(
                user=self.user, route=route, route_name=names[route]["en"], duration_s=seconds, distance_m=87000
            )
        with translation_override("en"):
            url = reverse("account_virtual_rides")
        found = self.client_a.get(url, {"q": "polis reverse"})
        self.assertContains(found, names["polis-reverse"]["en"])
        self.assertNotContains(found, f"{names['polis']['en']}, ")
        both = self.client_a.get(url, {"q": "polis"})  # the ring's name is in both
        self.assertContains(both, names["polis-reverse"]["en"])
        self.assertContains(both, f"{names['polis']['en']}, ")

    def test_the_pager_keeps_the_search_and_the_box(self):
        self.rides(self.user, 21)
        # the newest two: one the search leaves out, and a demo ride only the box lets in
        for route, name, source in (
            ("medeu", "Hill", VirtualRide.PowerSource.MEASURED),
            ("center", "Loop demo", VirtualRide.PowerSource.DEMO),
        ):
            VirtualRide.objects.create(
                user=self.user, route=route, route_name=name, duration_s=1500, distance_m=10600, power_source=source
            )
        with translation_override("en"):
            url = reverse("account_virtual_rides")
        first = self.client_a.get(url, {"q": "loop", "demo": "1"})
        self.assertContains(first, 'href="?q=loop&amp;demo=1&amp;page=2"')
        self.assertContains(first, "22 rides")
        self.assertNotContains(first, "Hill")
        second = self.client_a.get(url, {"q": "loop", "demo": "1", "page": 2}).content.decode()
        self.assertEqual(self.names(second), ["Loop 1", "Loop 0"])
        without_demo = self.client_a.get(url, {"q": "loop", "page": 2})
        self.assertContains(without_demo, "21 rides")
        self.assertEqual(self.names(without_demo.content.decode()), ["Loop 0"])

    def test_the_api_finds_a_route_by_its_name_and_leaves_demo_rides_out_when_asked(self):
        names = records.route_names()
        medeu = VirtualRide.objects.create(
            user=self.user, route="medeu", route_name=names["medeu"][0], duration_s=1500, distance_m=10600
        )
        demo = VirtualRide.objects.create(
            user=self.user,
            route="medeu",
            route_name=names["medeu"][0],
            duration_s=1500,
            distance_m=10600,
            power_source=VirtualRide.PowerSource.DEMO,
        )
        self.rides(self.user, 1)  # "Loop 0" on the central loop

        def ids(**query):
            return {ride["id"] for ride in self.client_a.get(f"{API}/rides", query).json()}

        self.assertEqual(ids(q="med"), {medeu.pk, demo.pk})  # demo rides too unless asked: as the trainer page reads
        self.assertEqual(ids(q="med", demo="false"), {medeu.pk})
        self.assertEqual(len(ids()), 3)
        self.assertEqual(self.client_a.get(f"{API}/rides", {"q": "m" * 101}).status_code, 422)

    def test_the_api_reads_the_whole_history_call_after_call(self):
        rides = self.rides(self.user, 7)
        self.rides(_user("boris"), 2)
        read = []
        for offset in (0, 3, 6):
            page = self.client_a.get(f"{API}/rides", {"limit": 3, "offset": offset}).json()
            read += [ride["id"] for ride in page]
        self.assertEqual(read, [ride.pk for ride in reversed(rides)])
        self.assertEqual(self.client_a.get(f"{API}/rides", {"offset": 7}).json(), [])
        self.assertEqual(self.client_a.get(f"{API}/rides", {"offset": -1}).status_code, 422)
        self.assertEqual(self.client_a.get(f"{API}/rides", {"offset": 10**18}).status_code, 422)
        # a call for more than one may bring is refused, not cut short: a reader stopping at a short call would stop
        self.assertEqual(len(self.client_a.get(f"{API}/rides", {"limit": 100}).json()), 7)
        self.assertEqual(self.client_a.get(f"{API}/rides", {"limit": 101}).status_code, 422)
        self.assertEqual(self.client_a.get(f"{API}/rides", {"limit": 0}).status_code, 422)


class FastRideTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.user = _user("fast")
        self.client_f = self.member(self.user)

    def test_a_ride_past_150_km_h_is_saved_with_its_speeds_up_to_the_trainer_s_500(self):
        # (review, 2026-12-04) in a strong tailwind 5000 W gives 190 km/h, and the ride was saved at 150 km/h at most,
        # its average at 120, its track at 40 m/s
        point = [0, 43.2402, 76.929, 832, 0, 52.8, 2500, 90, 140]
        fast = self.post(self.client_f, "/rides", _ride(avg_speed_kmh=160, max_speed_kmh=190, track=[point]))
        self.assertEqual(fast.status_code, 201, fast.content)
        ride = VirtualRide.objects.get()
        self.assertEqual((ride.avg_speed_kmh, ride.max_speed_kmh, tracks.of(ride)[0][0][5]), (160, 190, 52.8))
        for too_fast in ({"max_speed_kmh": 501}, {"avg_speed_kmh": 501}, {"track": [[*point[:5], 140, *point[6:]]]}):
            with self.subTest(**{k: str(v) for k, v in too_fast.items()}):
                self.assertEqual(self.post(self.client_f, "/rides", _ride(**too_fast)).status_code, 422)

    def test_a_ride_paused_overnight_is_saved_with_its_track_past_a_day(self):
        """A track point's seconds are the real time from the ride's start, its pauses in (the maintainer, 2026-12-05):
        a free ride paused on a Friday evening and saved on the Saturday's ran past the day the site took, and the
        whole ride was refused (review, 2026-12-05)."""
        point = [0, 43.2402, 76.929, 832, 0, 8.0, 200, 90, 140]
        late = [30 * 3600, *point[1:5], 0, 0, 0, 140]  # closed as it was saved, thirty hours on
        saved = self.post(self.client_f, "/rides", _ride(track=[point, late]))
        self.assertEqual(saved.status_code, 201, saved.content)
        too_late = [8 * 24 * 3600, *point[1:]]
        self.assertEqual(self.post(self.client_f, "/rides", _ride(track=[point, too_late])).status_code, 422)


class GroupRaceTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.host, self.guest = _user("anna"), _user("boris")
        self.client_h, self.client_g = self.member(self.host), self.member(self.guest)

    def create(self, **kwargs):
        return self.post(self.client_h, "/groups", {"route": "center", "route_name": "Center loop", **kwargs})

    def test_a_host_gathers_a_race_and_others_see_it_and_join(self):
        created = self.create(start_in_s=60)
        self.assertEqual(created.status_code, 201)
        group_id = created.json()["id"]
        listed = self.client_g.get(f"{API}/groups").json()
        self.assertEqual([g["id"] for g in listed], [group_id])
        self.assertFalse(listed[0]["is_member"])
        joined = self.post(self.client_g, f"/groups/{group_id}/join").json()
        self.assertTrue(joined["is_member"])
        self.assertEqual({m["user_id"] for m in joined["members"]}, {self.host.pk, self.guest.pk})

    def test_a_race_keeps_its_host_s_wind_for_every_member(self):
        group_id = self.create(start_in_s=60, wind_ms=6, wind_from_deg=270).json()["id"]
        seen = self.post(self.client_g, f"/groups/{group_id}/join").json()
        self.assertEqual((seen["wind_ms"], seen["wind_from_deg"]), (6, 270))
        listed = self.client_g.get(f"{API}/groups").json()[0]
        self.assertEqual((listed["wind_ms"], listed["wind_from_deg"]), (6, 270))
        # without one, the race is ridden in still air
        GroupRide.objects.filter(pk=group_id).update(cancelled=True)
        calm = self.create(start_in_s=60).json()
        self.assertEqual(calm["wind_ms"], 0)

    def test_a_ride_of_a_race_keeps_the_race_s_wind_whatever_the_page_sends(self):
        group = GroupRide.objects.create(
            route="center",
            host=self.host,
            start_at=timezone.now() - timedelta(minutes=30),
            wind_ms=17,
            wind_from_deg=90,
        )
        GroupRideMember.objects.create(group=group, user=self.guest)
        saved = self.post(self.client_g, "/rides", _ride(group_id=group.pk, wind_ms=0)).json()
        self.assertEqual((saved["ride"]["wind_ms"], saved["ride"]["wind_from_deg"]), (17, 90))
        # a wind so strong sets no time on the route
        self.assertNotIn("route_first", saved["records"])

    def test_a_race_starts_every_member_at_its_host_s_start(self):
        group_id = self.create(start_in_s=60, start_m=2500).json()["id"]
        self.assertEqual(self.post(self.client_g, f"/groups/{group_id}/join").json()["start_m"], 2500)
        self.assertEqual(self.client_g.get(f"{API}/groups").json()[0]["start_m"], 2500)
        GroupRide.objects.filter(pk=group_id).update(cancelled=True)
        self.assertEqual(self.create(start_in_s=60).json()["start_m"], 0)  # without one, from the route's start

    def test_a_ride_of_a_race_keeps_the_race_s_start_whatever_the_page_sends(self):
        group = GroupRide.objects.create(
            route="center", host=self.host, start_at=timezone.now() - timedelta(minutes=30), start_m=1800
        )
        GroupRideMember.objects.create(group=group, user=self.guest)
        saved = self.post(self.client_g, "/rides", _ride(group_id=group.pk, start_m=0)).json()
        self.assertEqual(saved["ride"]["start_m"], 1800)
        self.assertNotIn("route_first", saved["records"])  # less of the route ridden: no time on it

    def test_a_host_s_races_start_an_hour_apart_at_least(self):
        self.create()
        self.assertEqual(self.create().status_code, 409)
        later = timezone.now() + timedelta(days=3)
        self.assertEqual(self.create(start_at=later.isoformat()).status_code, 201)
        self.assertEqual(self.create(start_at=(later + timedelta(minutes=59)).isoformat()).status_code, 409)
        self.assertEqual(self.create(start_at=(later + timedelta(minutes=61)).isoformat()).status_code, 201)

    def test_a_host_has_ten_races_waiting_at_most(self):
        # every member's lobby lists them all, every few seconds
        for day in range(1, 11):
            at = (timezone.now() + timedelta(days=day)).isoformat()
            self.assertEqual(self.create(start_at=at).status_code, 201, day)
        refused = self.create(start_at=(timezone.now() + timedelta(days=20)).isoformat())
        self.assertEqual(refused.status_code, 409)
        with translation_override("ru"):
            many = ngettext(
                "You already have %(n)d group race waiting to start",
                "You already have %(n)d group races waiting to start",
                10,
            )
        self.assertEqual(refused.json()["detail"], many % {"n": 10})

    def test_a_race_is_gathered_for_a_date_and_time_up_to_a_year_ahead(self):
        at = (timezone.now() + timedelta(days=200)).replace(microsecond=0)
        created = self.create(start_at=at.isoformat())
        self.assertEqual(created.status_code, 201)
        self.assertEqual(GroupRide.objects.get(pk=created.json()["id"]).start_at, at)
        # others join it long before it starts, and it is listed meanwhile
        self.assertEqual(self.post(self.client_g, f"/groups/{created.json()['id']}/join").status_code, 200)
        self.assertEqual([g["id"] for g in self.client_g.get(f"{API}/groups").json()], [created.json()["id"]])

    def test_a_start_too_soon_too_late_or_without_its_time_zone_is_refused(self):
        now = timezone.now()
        for at in (now + timedelta(seconds=5), now + timedelta(days=366), now - timedelta(hours=1)):
            self.assertEqual(self.create(start_at=at.isoformat()).status_code, 422, at)
        self.assertEqual(self.create(start_at="2027-03-01T19:00:00").status_code, 422)

    def test_a_member_joins_races_on_different_days(self):
        first = self.create(start_at=(timezone.now() + timedelta(days=1)).isoformat()).json()["id"]
        second = self.create(start_at=(timezone.now() + timedelta(days=8)).isoformat()).json()["id"]
        for group_id in (first, second):
            self.assertTrue(self.post(self.client_g, f"/groups/{group_id}/join").json()["is_member"])

    def test_the_start_cannot_be_too_soon(self):
        self.assertEqual(self.create(start_in_s=5).status_code, 422)

    def test_a_latecomer_joins_a_race_under_way_but_nobody_one_that_is_over(self):
        group = GroupRide.objects.create(route="center", host=self.host, start_at=timezone.now() - timedelta(seconds=5))
        self.assertTrue(self.post(self.client_g, f"/groups/{group.pk}/join").json()["is_member"])
        over = GroupRide.objects.create(route="center", host=self.host, start_at=timezone.now() - timedelta(hours=3))
        self.assertEqual(self.post(self.client_g, f"/groups/{over.pk}/join").status_code, 409)

    def test_a_host_who_leaves_hands_the_race_on_and_alone_cancels_it(self):
        group_id = self.create().json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        left = self.post(self.client_h, f"/groups/{group_id}/leave").json()
        # the guest still rides it, now as its host; the old host is out
        self.assertEqual((left["cancelled"], left["host"]["user_id"]), (False, self.guest.pk))
        self.assertEqual([m["user_id"] for m in left["members"]], [self.guest.pk])
        alone = self.post(self.client_g, f"/groups/{group_id}/leave").json()
        self.assertTrue(alone["cancelled"])

    def patch(self, client, path, data):
        return client.patch(f"{API}{path}", data=json.dumps(data), content_type="application/json")

    def test_the_host_changes_the_race_s_wind_until_its_start_and_nobody_else_does(self):
        """Made in the host's wind of the moment, a race kept it: its host -- or an admin -- now changes it before
        the start; the trainer's 30 m/s at most, as it is made with."""
        group_id = self.create(start_in_s=60, wind_ms=6, wind_from_deg=270).json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        change = {"wind_ms": 12, "wind_from_deg": 90}
        self.assertEqual(self.patch(self.client_g, f"/groups/{group_id}", change).status_code, 403)
        changed = self.patch(self.client_h, f"/groups/{group_id}", change).json()
        self.assertEqual((changed["wind_ms"], changed["wind_from_deg"]), (12, 90))
        listed = self.client_g.get(f"{API}/groups").json()[0]
        self.assertEqual((listed["wind_ms"], listed["wind_from_deg"]), (12, 90))
        too_strong = self.patch(self.client_h, f"/groups/{group_id}", {"wind_ms": 31, "wind_from_deg": 0})
        self.assertEqual(too_strong.status_code, 422)
        admin = self.member(_user("vera", role=User.Role.ADMIN))
        self.assertEqual(self.patch(admin, f"/groups/{group_id}", {"wind_ms": 0, "wind_from_deg": 0}).status_code, 200)
        # once it has started, its riders keep the wind they started in
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.patch(self.client_h, f"/groups/{group_id}", change).status_code, 409)

    def test_a_ride_an_event_announces_stays_its_host_s_when_they_leave_it(self):
        """Its host warming up alone an hour before left it, and alone in it cancelled the ride the event announced."""
        group_id = self.create(start_in_s=600, kind="ride").json()["id"]
        Competition.objects.create(title="Coffee ride", date_start=timezone.localdate(), virtual_ride=group_id)
        self.post(self.client_h, f"/groups/{group_id}/leave")
        group = GroupRide.objects.get(pk=group_id)
        self.assertEqual((group.cancelled, group.host_id), (False, self.host.pk))
        # with another rider in it, nor is it handed to them
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.post(self.client_h, f"/groups/{group_id}/leave")
        group.refresh_from_db()
        self.assertEqual((group.cancelled, group.host_id), (False, self.host.pk))

    def test_only_the_host_cancels_and_a_cancelled_race_disappears(self):
        group_id = self.create().json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.assertEqual(self.post(self.client_g, f"/groups/{group_id}/cancel").status_code, 403)
        self.assertEqual(self.post(self.client_h, f"/groups/{group_id}/cancel").status_code, 200)
        self.assertEqual(self.client_g.get(f"{API}/groups").json(), [])

    def test_deleting_a_ride_of_a_group_race_moves_the_others_up(self):
        group_id = self.create().json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.post(self.client_h, "/rides", _ride(group_id=group_id, duration_s=1520))
        winner = self.post(self.client_g, "/rides", _ride(group_id=group_id, duration_s=1490)).json()["ride"]["id"]
        self.assertEqual(self.client_g.delete(f"{API}/rides/{winner}").status_code, 204)
        self.assertEqual(VirtualRide.objects.get(user=self.host).place, 1)

    def test_a_rides_peaks_go_round_through_the_api(self):
        # the lengths interval sessions are made of (the maintainer, 2026-12-18; 4 and 15 min, 2026-12-19): sent, kept,
        # given back, summed up -- every duration the site keeps
        sent = {field: 200 + n for n, field in enumerate(records.PEAK_FIELDS)}
        saved = self.post(self.client_h, "/rides", _ride(**sent)).json()["ride"]
        self.assertEqual({field: saved[field] for field in sent}, sent)
        peaks = self.client_h.get(f"{API}/records").json()["peaks"]
        self.assertEqual({field: peaks[field] for field in sent}, sent)

    def test_a_shared_link_leads_to_the_site_s_page_which_hands_out_the_cookie_to_join(self):
        # the trainer file opened on its own has no CSRF cookie, and a newcomer could not join from it
        for client in (self.client, self.client_g):
            self.assertEqual(client.get(f"{API}/me").json()["page_url"], reverse("virtual_ride"))

    def test_a_shared_link_opens_the_race_and_a_cancelled_one_is_not_there(self):
        group_id = self.create().json()["id"]
        opened = self.client_g.get(f"{API}/groups/{group_id}").json()
        self.assertEqual((opened["id"], opened["cancelled"], opened["is_member"]), (group_id, False, False))
        self.post(self.client_h, f"/groups/{group_id}/cancel")
        # a cancelled ride is nobody's (specs/716-invite-only-virtual-rides): the page says its link leads nowhere
        self.assertEqual(self.client_g.get(f"{API}/groups/{group_id}").status_code, 404)
        self.assertEqual(self.client_g.get(f"{API}/groups/{group_id + 1000}").status_code, 404)
        self.assertEqual(self.client.get(f"{API}/groups/{group_id}").status_code, 401)

    def test_results_put_the_fastest_finisher_first_and_only_members_may_post_to_a_race(self):
        group_id = self.create().json()["id"]
        outsider = _user("carl")
        self.assertEqual(self.post(self.member(outsider), "/rides", _ride(group_id=group_id)).status_code, 403)
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.post(self.client_h, "/rides", _ride(group_id=group_id, duration_s=1520))
        self.post(self.client_g, "/rides", _ride(group_id=group_id, duration_s=1490))
        results = self.client_h.get(f"{API}/groups/{group_id}/results").json()
        self.assertEqual([r["user_id"] for r in results["finished"]], [self.guest.pk, self.host.pk])

    def test_places_in_a_group_race_come_from_the_saved_times_not_from_the_pages(self):
        group_id = self.create().json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        # Each page thought it rode alone and claimed first place.
        first = self.post(self.client_h, "/rides", _ride(group_id=group_id, duration_s=1520, place=1, field_size=1))
        self.assertEqual((first.json()["ride"]["place"], first.json()["ride"]["field_size"]), (1, 2))
        self.post(self.client_g, "/rides", _ride(group_id=group_id, duration_s=1490, place=1, field_size=1))
        places = dict(VirtualRide.objects.filter(group_id=group_id).values_list("user_id", "place"))
        self.assertEqual(places, {self.guest.pk: 1, self.host.pk: 2})

    def test_riders_of_one_time_share_the_place_and_the_next_comes_after_them_all(self):
        # the maintainer, 2026-12-25: the one whose ride was saved first had stood ahead of the other
        group_id = self.create().json()["id"]
        third = _user("vera")
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.post(self.member(third), f"/groups/{group_id}/join")
        for client, seconds in ((self.member(third), 1490.6), (self.client_h, 1490.5), (self.client_g, 1490.5)):
            self.post(client, "/rides", _ride(group_id=group_id, duration_s=seconds))
        places = dict(VirtualRide.objects.filter(group_id=group_id).values_list("user_id", "place"))
        self.assertEqual(places, {self.host.pk: 1, self.guest.pk: 1, third.pk: 3})

    def test_a_ride_in_demo_mode_takes_no_place_in_a_group_race_and_is_not_among_its_results(self):
        # its power set by hand, it counts among the others no more than in its rider's records (the maintainer)
        group_id = self.create().json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        self.post(self.client_h, "/rides", _ride(group_id=group_id, duration_s=1520))
        demo = self.post(
            self.client_g, "/rides", _ride(group_id=group_id, duration_s=1490, power_source="demo", place=1)
        ).json()["ride"]
        self.assertEqual((demo["place"], demo["field_size"]), (None, None))
        self.assertEqual(VirtualRide.objects.get(user=self.host).place, 1)
        results = self.client_h.get(f"{API}/groups/{group_id}/results").json()
        self.assertEqual([r["user_id"] for r in results["finished"]], [self.host.pk])
        # the race keeps the mark where deleting the ride leaves it: the participants' rating reads it
        self.assertEqual(self.client_g.delete(f"{API}/rides/{demo['id']}").status_code, 204)
        self.assertTrue(GroupRideMember.objects.get(group_id=group_id, user=self.guest).rode_demo)
        self.assertFalse(GroupRideMember.objects.get(group_id=group_id, user=self.host).rode_demo)

    def test_a_time_trial_under_way_keeps_its_order(self):
        # a rider gone from it would bring every later rider's start forward, some into the past
        trial = GroupRide.objects.create(
            route="center", host=self.host, mode=GroupRide.Mode.ITT, start_at=timezone.now() - timedelta(seconds=5)
        )
        for user in (self.host, self.guest):
            GroupRideMember.objects.create(group=trial, user=user)
        left = self.post(self.client_h, f"/groups/{trial.pk}/leave")
        self.assertEqual(left.status_code, 409)
        self.assertEqual(trial.memberships.count(), 2)

    def test_a_ride_together_names_no_winner(self):
        group_id = self.create(kind="ride").json()["id"]
        self.post(self.client_g, f"/groups/{group_id}/join")
        # each page claimed first place
        self.post(self.client_h, "/rides", _ride(group_id=group_id, duration_s=1520, place=1, field_size=1))
        self.post(self.client_g, "/rides", _ride(group_id=group_id, duration_s=1490, place=1, field_size=1))
        places = set(VirtualRide.objects.filter(group_id=group_id).values_list("place", "field_size"))
        self.assertEqual(places, {(None, None)})


class FinishingTogetherTests(MemberClientMixin, TransactionTestCase):
    def test_two_members_finishing_at_once_get_different_places(self):
        host, guest = _user("anna"), _user("boris")
        group = GroupRide.objects.create(route="center", host=host, start_at=timezone.now())
        for user in (host, guest):
            GroupRideMember.objects.create(group=group, user=user)
        clients = {host.pk: self.member(host), guest.pk: self.member(guest)}
        ranked, go = threading.Event(), threading.Event()
        rank = records.rank_group

        def rank_then_hold(group):
            rank(group)
            if not ranked.is_set():
                ranked.set()
                go.wait(timeout=10)  # the first finisher's save is still open

        def save(user, seconds):
            try:
                self.post(clients[user.pk], "/rides", _ride(group_id=group.pk, duration_s=seconds))
            finally:
                connections.close_all()

        with mock.patch.object(records, "rank_group", side_effect=rank_then_hold):
            first = threading.Thread(target=save, args=(host, 1520))
            first.start()
            self.assertTrue(ranked.wait(timeout=10))
            second = threading.Thread(target=save, args=(guest, 1490))
            second.start()
            second.join(timeout=1)
            go.set()
            first.join(timeout=10)
            second.join(timeout=10)
        places = dict(VirtualRide.objects.values_list("user_id", "place"))
        self.assertEqual(places, {guest.pk: 1, host.pk: 2})


class RidesSentLaterTests(MemberClientMixin, TestCase):
    """The desktop app's rides, kept on the computer and sent when it can (issue #618, FR-DSK-013)."""

    def setUp(self):
        self.anna, self.boris = _user("anna"), _user("boris")
        self.client_a = self.member(self.anna)

    def test_a_retried_upload_answers_with_the_ride_already_saved(self):
        first = self.post(self.client_a, "/rides", _ride(client_id="ride-0001-abcd"))
        again = self.post(self.client_a, "/rides", _ride(client_id="ride-0001-abcd"))
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(again.json()["ride"]["id"], first.json()["ride"]["id"])
        self.assertEqual(again.json()["ride"]["client_id"], "ride-0001-abcd")
        self.assertEqual(VirtualRide.objects.count(), 1)
        # another member's ride of the same id is theirs
        self.assertEqual(
            self.post(self.member(self.boris), "/rides", _ride(client_id="ride-0001-abcd")).status_code, 201
        )
        # and a ride without one is saved every time, as from the web
        self.post(self.client_a, "/rides", _ride())
        self.post(self.client_a, "/rides", _ride())
        self.assertEqual(VirtualRide.objects.filter(user=self.anna).count(), 3)

    def test_a_retried_upload_is_answered_as_its_first_with_its_records_test_and_services(self):
        # the web page's kept ride sent again when its first try's answer was lost (issue #730): its results say what
        # the first save did, not "no records, no test, sent nowhere" (review, cycle 5)
        ramp = ReadyWorkout.objects.create(
            group="ftp_test", name="Ramp", test_rule="ramp_1m_75", steps=[{"kind": "power", "min": 1, "w": 100}]
        )
        ride = _ride(client_id="ride-0004-abcd", ready_id=ramp.pk, peak_1m_w=380, route_time_s=1500)
        first = self.post(self.client_a, "/rides", ride).json()
        self.assertTrue(first["records"])
        self.assertEqual(first["ftp_test"], {"watts": 285, "proposed": True, "why": None})
        again = self.post(self.client_a, "/rides", ride).json()
        self.assertEqual((again["records"], again["ftp_test"]), (first["records"], first["ftp_test"]))
        # and where it stands with Strava and intervals.icu as the site knows it now
        saved = VirtualRide.objects.get(pk=first["ride"]["id"])
        StravaUpload.objects.create(ride=saved, status=StravaUpload.Status.DONE, activity_id="77")
        IntervalsUpload.objects.create(ride=saved, status=IntervalsUpload.Status.DONE, activity_id="i88")
        again = self.post(self.client_a, "/rides", ride).json()
        self.assertEqual((again["strava"]["status"], again["intervals"]["status"]), ("done", "done"))

    def test_two_uploads_of_one_ride_at_once_answer_with_the_one_saved(self):
        # the twin saved by the other upload between this one's check and its insert (review, 2026-12-12)
        twin = {}

        def meanwhile(said, user):
            twin["ride"] = VirtualRide.objects.create(
                user=user, route="center", duration_s=900, distance_m=6900, client_id="ride-0003-abcd"
            )
            return timezone.now()

        with mock.patch("api.endpoints.virtual_ride._ridden_at", side_effect=meanwhile):
            answer = self.post(self.client_a, "/rides", _ride(client_id="ride-0003-abcd"))
        self.assertEqual((answer.status_code, answer.json()["ride"]["id"]), (200, twin["ride"].pk))
        self.assertEqual(VirtualRide.objects.filter(user=self.anna).count(), 1)

    def test_a_ride_sent_later_keeps_its_own_date_unless_it_cannot_be_its_own(self):
        ridden = timezone.now() - timedelta(days=3)
        kept = self.post(self.client_a, "/rides", _ride(client_id="ride-0002-abcd", finished_at=ridden.isoformat()))
        self.assertEqual(VirtualRide.objects.get(pk=kept.json()["ride"]["id"]).finished_at, ridden)
        for said in (timezone.now() + timedelta(days=1), datetime(2019, 12, 31, tzinfo=UTC)):
            with self.assertLogs("api.endpoints.virtual_ride", "WARNING"):
                answer = self.post(self.client_a, "/rides", _ride(finished_at=said.isoformat()))
            self.assertEqual(answer.status_code, 201)
            dated = VirtualRide.objects.get(pk=answer.json()["ride"]["id"]).finished_at
            self.assertLess(abs((dated - timezone.now()).total_seconds()), 60)

    def test_a_client_id_is_letters_digits_and_dashes(self):
        self.assertEqual(self.post(self.client_a, "/rides", _ride(client_id="../etc")).status_code, 422)


class RidingTogetherTests(MemberClientMixin, TestCase):
    def setUp(self):
        self.anna, self.boris = _user("anna"), _user("boris")
        self.client_a, self.client_b = self.member(self.anna), self.member(self.boris)

    def ride(self, client, **state):
        body = {"status": "ride", "route": "center", "mode": "free", "distance_m": 100, "speed_ms": 8, **state}
        return self.post(client, "/presence", body).json()

    def test_a_rider_on_a_race_s_line_is_told_of_its_wind_until_the_start(self):
        group_id = self.post(self.client_b, "/groups", {"route": "center", "start_in_s": 60}).json()["id"]
        self.post(self.client_a, f"/groups/{group_id}/join")
        change = json.dumps({"wind_ms": 9, "wind_from_deg": 180})
        self.client_b.patch(f"{API}/groups/{group_id}", data=change, content_type="application/json")
        seen = self.ride(self.client_a, group_id=group_id, mode="race")["groups"]
        self.assertEqual([(g["id"], g["wind_ms"], g["wind_from_deg"]) for g in seen], [(group_id, 9, 180)])
        # under way, the lobby's races stay away from a rider
        GroupRide.objects.filter(pk=group_id).update(start_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.ride(self.client_a, group_id=group_id, mode="race")["groups"], [])

    def test_the_app_s_headlight_travels_to_the_others_and_a_web_page_says_nothing(self):
        self.ride(self.client_b, headlight="on")
        seen = self.ride(self.client_a)["riders"]
        self.assertEqual([(r["user_id"], r["headlight"]) for r in seen], [(self.boris.pk, "on")])
        self.ride(self.client_b)  # a web page's presence
        self.assertEqual(self.ride(self.client_a)["riders"][0]["headlight"], "")
        self.assertEqual(self.post(self.client_b, "/presence", {"headlight": "blinking"}).status_code, 422)

    def test_the_lobby_lists_who_is_here_and_the_open_races(self):
        self.post(self.client_b, "/presence", {"status": "lobby", "route": "center"})
        self.post(self.client_b, "/groups", {"route": "center"})
        body = self.post(self.client_a, "/presence", {"status": "lobby", "route": "center"}).json()
        self.assertEqual([o["user_id"] for o in body["online"]], [self.boris.pk])
        self.assertEqual(len(body["groups"]), 1)
        self.assertEqual(body["riders"], [])

    def test_the_lobby_asks_the_database_as_often_for_many_races_as_for_one(self):
        def asked(hosts):
            for host in hosts:
                self.post(self.member(host), "/groups", {"route": "center"})
            with CaptureQueriesContext(connection) as queries:
                self.post(self.client_a, "/presence", {"status": "lobby", "route": "center"})
            return len(queries)

        asked([])  # the rider's own row made, as every later call finds it
        one = asked([_user("host0")])
        self.assertEqual(asked([_user(f"host{k}") for k in range(1, 5)]), one)

    def test_the_lobby_lists_the_others_in_a_steady_order(self):
        client_c = self.member(carl := _user("carl"))
        for client in (self.client_a, client_c, self.client_a):  # anna's row is rewritten last
            self.post(client, "/presence")
        online = self.post(self.client_b, "/presence").json()["online"]
        self.assertEqual([p["user_id"] for p in online], [self.anna.pk, carl.pk])

    def test_free_riders_on_the_same_route_see_each_other(self):
        self.ride(self.client_b, distance_m=250, cadence_rpm=90, power_w=210)
        riders = self.ride(self.client_a)["riders"]
        self.assertEqual(len(riders), 1)
        self.assertEqual(riders[0]["user_id"], self.boris.pk)
        self.assertEqual(riders[0]["distance_m"], 250)
        self.assertEqual(riders[0]["power_w"], 210)

    def test_the_others_on_the_route_learn_each_rider_s_height(self):
        # (the maintainer, 2026-11-29) each was drawn at the height of the page drawing them: a child as a grown-up
        self.ride(self.client_b, height_cm=130)
        self.assertEqual([r["height_cm"] for r in self.ride(self.client_a)["riders"]], [130])
        self.ride(self.client_b)  # a page that says nothing of it: the figure as it is modelled
        self.assertEqual([r["height_cm"] for r in self.ride(self.client_a)["riders"]], [178])
        for height in (69, 221):
            with self.subTest(height=height):
                body = {"status": "ride", "route": "center", "mode": "free", "height_cm": height}
                self.assertEqual(
                    self.client_b.post(f"{API}/presence", body, content_type="application/json").status_code, 422
                )

    def test_a_rider_faster_than_144_km_h_is_still_seen_by_the_others(self):
        # (review, 2026-12-04) the trainer lets a rider go 500 km/h -- in a strong tailwind 5000 W gives 190 km/h --,
        # and a presence past 40 m/s was refused: its rider stood still on the others' pages
        self.ride(self.client_b, speed_ms=53.1)
        self.assertEqual([r["speed_ms"] for r in self.ride(self.client_a)["riders"]], [53.1])
        self.ride(self.client_b, speed_ms=round(500 / 3.6, 2))
        self.assertEqual([r["speed_ms"] for r in self.ride(self.client_a)["riders"]], [138.89])
        body = {"status": "ride", "route": "center", "mode": "free", "speed_ms": 140}
        self.assertEqual(self.client_b.post(f"{API}/presence", body, content_type="application/json").status_code, 422)

    def test_a_different_route_or_a_solo_race_shows_nobody(self):
        self.ride(self.client_b, route="medeu")
        self.assertEqual(self.ride(self.client_a)["riders"], [])
        self.ride(self.client_b)
        self.assertEqual(self.ride(self.client_a, mode="race")["riders"], [])

    def test_a_group_race_shows_only_its_members(self):
        group = GroupRide.objects.create(route="center", host=self.anna, start_at=timezone.now())
        GroupRideMember.objects.create(group=group, user=self.anna)
        GroupRideMember.objects.create(group=group, user=self.boris)
        carl = _user("carl")
        self.ride(self.member(carl))  # a free rider on the same route stays out of the race
        self.ride(self.client_b, mode="race", group_id=group.pk)
        riders = self.ride(self.client_a, mode="race", group_id=group.pk)["riders"]
        self.assertEqual([r["user_id"] for r in riders], [self.boris.pk])

    def test_someone_who_closed_the_page_drops_out(self):
        self.ride(self.client_b)
        LiveRider.objects.filter(user=self.boris).update(
            updated_at=timezone.now() - timedelta(seconds=ONLINE_SECONDS + 1)
        )
        body = self.ride(self.client_a)
        self.assertEqual(body["riders"], [])
        self.assertEqual(body["online"], [])

    def test_a_group_the_rider_is_not_in_is_ignored(self):
        group = GroupRide.objects.create(route="center", host=self.boris, start_at=timezone.now())
        self.ride(self.client_a, mode="race", group_id=group.pk)
        self.assertIsNone(LiveRider.objects.get(user=self.anna).group_id)
