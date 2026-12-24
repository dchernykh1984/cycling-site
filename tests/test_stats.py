"""The owners' statistics (issue #184): who is a robot, what one page view adds, what a period sums to,
what the server has left, and who may read it all."""

import datetime
import itertools
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import DatabaseError
from django.test import Client, TestCase, override_settings
from django.utils import timezone, translation

from accounts.models import User
from audit.models import AuditLog
from calendar_app.models import Competition
from cycling_site import system
from locations.models import Location
from news.models import NewsArticle
from stats import counting, report
from stats.models import KEY_LENGTH, Tally
from stats.robots import KINDS, OTHER, is_phone, robot
from stats.views import KIND_NAMES, PERIOD_NAMES, _hours_minutes
from trainer.models import VirtualRide

BROWSER = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
PHONE = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36"
)
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
HOST = "testserver"


def _member(name: str, role: str) -> User:
    person = User.objects.create_user(username=name, email=f"{name}@example.com", password="pw", role=role)
    person.api_token = uuid.uuid4()
    person.save(update_fields=["api_token"])
    return person


def _tallies(dimension: str) -> dict[str, int]:
    return dict(Tally.objects.filter(dimension=dimension).values_list("key", "count"))


def _at(moment: str):
    """Freeze the clock the counting reads at an instant given in ISO 8601."""
    return mock.patch("django.utils.timezone.now", return_value=datetime.datetime.fromisoformat(moment))


class RobotTests(TestCase):
    def test_a_robot_is_told_by_its_name_and_kind(self):
        cases = {
            GOOGLEBOT: ("search", "Googlebot"),
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; ChatGPT-User/1.0)": (
                "assistant",
                "ChatGPT-User",
            ),
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2)": ("ai_training", "GPTBot"),
            "TelegramBot (like TwitterBot)": ("preview", "TelegramBot"),
            "Mozilla/5.0 (compatible; SemrushBot/7~bl; +http://www.semrush.com/bot.html)": ("seo", "SemrushBot"),
            "curl/8.4.0": ("monitor", "curl/"),
            "Mozilla/5.0 (compatible; UniversalBicycleTeam-EventsAgent/1.0)": ("own", "UniversalBicycleTeam"),
        }
        for user_agent, expected in cases.items():
            with self.subTest(user_agent):
                self.assertEqual(robot(user_agent), expected)

    def test_a_specific_name_wins_over_a_general_one(self):
        # Claude-User fetches a page for a person who asked; ClaudeBot collects pages for training.
        agent = "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +ClaudeBot)"
        self.assertEqual(robot(agent), ("assistant", "Claude-User"))

    def test_an_unknown_robot_is_named_by_what_it_calls_itself(self):
        self.assertEqual(robot("Mozilla/5.0 (compatible; SomeNewBot/2.0)"), (OTHER, "SomeNewBot"))
        # Not "bots", from the address of its page.
        agent = "Mozilla/5.0 (compatible; YandexImages/3.0; +http://yandex.com/bots)"
        self.assertEqual(robot(agent), (OTHER, "YandexImages"))
        agent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36 SomeCrawler/2.1"
        self.assertEqual(robot(agent), (OTHER, "SomeCrawler"))
        self.assertEqual(robot("Java/17.0.2"), (OTHER, "Java"))

    def test_a_browser_is_no_robot(self):
        self.assertIsNone(robot(BROWSER))
        self.assertIsNone(robot(PHONE))

    def test_every_robot_the_calendar_knows_is_a_robot_here(self):
        for marker in settings.BOT_USER_AGENT_MARKERS:
            with self.subTest(marker):
                self.assertIsNotNone(robot(f"Mozilla/5.0 (compatible; {marker}/1.0)"))

    def test_a_phone_says_mobi_and_a_tablet_does_not(self):
        self.assertTrue(is_phone(PHONE))
        self.assertFalse(is_phone(BROWSER))
        self.assertFalse(is_phone("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Safari/604.1"))


class CountingTests(TestCase):
    def _count(self, path="/ru/calendar/", referrer="", user_agent=BROWSER):
        counting.count_person(path, referrer, user_agent, HOST)

    def test_a_visit_from_another_site_is_a_view_and_a_visit(self):
        with _at("2026-11-04T10:30:00+05:00"):
            self._count(referrer="https://www.google.com/", user_agent=PHONE)
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.PEOPLE: 1})
        self.assertEqual(_tallies(Tally.Dimension.VISITS), {Tally.Audience.PEOPLE: 1})
        self.assertEqual(_tallies(Tally.Dimension.SOURCE), {"google.com": 1})
        self.assertEqual(_tallies(Tally.Dimension.DEVICE), {Tally.Device.PHONE: 1})
        self.assertEqual(_tallies(Tally.Dimension.PAGE), {"/ru/calendar/": 1})
        self.assertEqual(_tallies(Tally.Dimension.LANGUAGE), {"ru": 1})
        self.assertEqual(_tallies(Tally.Dimension.HOUR), {"10": 1})

    def test_a_page_opened_from_the_site_is_a_view_but_no_new_visit(self):
        self._count(referrer=f"https://{HOST}/ru/")
        self._count(referrer=f"https://news.{HOST}/")
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.PEOPLE: 2})
        self.assertEqual(_tallies(Tally.Dimension.VISITS), {})

    def test_a_visit_with_no_link_is_direct(self):
        self._count()
        self.assertEqual(_tallies(Tally.Dimension.SOURCE), {Tally.DIRECT: 1})
        self.assertEqual(_tallies(Tally.Dimension.DEVICE), {Tally.Device.COMPUTER: 1})

    def test_only_a_page_in_a_language_counts(self):
        for path in ("/api/v1/competitions/", "/media/a.jpg", "/rus/calendar/", "//elsewhere.example/ru/"):
            self._count(path=path)
        self.assertFalse(Tally.objects.exists())

    def test_the_same_page_again_adds_one(self):
        self._count()
        self._count()
        self.assertEqual(_tallies(Tally.Dimension.PAGE), {"/ru/calendar/": 2})

    def test_the_day_is_the_sites_whatever_zone_the_reader_is_in(self):
        # 22:30 in UTC is 03:30 the next day in the site's zone (Asia/Almaty, UTC+5).
        with _at("2026-11-04T22:30:00+00:00"), timezone.override("America/New_York"):
            self._count()
        self.assertEqual(list(Tally.objects.values_list("day", flat=True).distinct()), [datetime.date(2026, 11, 5)])
        self.assertEqual(_tallies(Tally.Dimension.HOUR), {"03": 1})

    def test_a_long_address_is_cut_to_the_column(self):
        self._count(path="/ru/" + "a" * 500)
        self.assertEqual([len(key) for key in _tallies(Tally.Dimension.PAGE)], [KEY_LENGTH])

    def test_a_day_takes_so_many_new_pages_and_still_counts_the_rest(self):
        with mock.patch.object(counting, "DAILY_KEYS", 2):
            for path in ("/ru/a/", "/ru/b/", "/ru/c/", "/ru/a/"):
                self._count(path=path)
        self.assertEqual(_tallies(Tally.Dimension.PAGE), {"/ru/a/": 2, "/ru/b/": 1})
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.PEOPLE: 4})


@override_settings(ALLOWED_HOSTS=[HOST])
class PageCountingTests(TestCase):
    """What the middleware counts as a page goes out: robots and the team, never a person's browser."""

    def test_a_robots_page_is_counted_by_its_kind(self):
        self.assertEqual(self.client.get("/ru/calendar/", HTTP_USER_AGENT=GOOGLEBOT).status_code, 200)
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.BOTS: 1})
        self.assertEqual(_tallies(Tally.Dimension.BOT), {"search:Googlebot": 1})

    def test_the_hostings_check_that_the_site_answers_is_counted_nowhere(self):
        self.assertEqual(self.client.get("/ru/calendar/", HTTP_USER_AGENT="Render/1.0").status_code, 200)
        self.assertFalse(Tally.objects.exists())

    def test_a_browser_is_left_to_count_itself(self):
        self.client.get("/ru/calendar/", HTTP_USER_AGENT=BROWSER)
        self.client.get("/ru/calendar/")
        self.assertFalse(Tally.objects.exists())

    def test_the_teams_pages_are_counted_apart(self):
        admin = _member("admin", User.Role.ADMIN)
        self.client.force_login(admin)
        self.client.get("/ru/calendar/", HTTP_USER_AGENT=BROWSER)
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.TEAM: 1})
        self.assertEqual(_tallies(Tally.Dimension.TEAM), {str(admin.pk): 1})

    def test_what_is_no_page_is_not_counted(self):
        self.client.get("/api/v1/competitions/", HTTP_USER_AGENT=GOOGLEBOT)
        self.client.get("/ru/calendar/999999999/", HTTP_USER_AGENT=GOOGLEBOT)
        self.client.post("/ru/calendar/", HTTP_USER_AGENT=GOOGLEBOT)
        self.assertFalse(Tally.objects.exists())

    def test_a_failed_count_never_costs_the_page(self):
        with mock.patch.object(counting, "add", side_effect=DatabaseError("down")):
            response = self.client.get("/ru/calendar/", HTTP_USER_AGENT=GOOGLEBOT)
        self.assertEqual(response.status_code, 200)


@override_settings(ALLOWED_HOSTS=[HOST])
class HitTests(TestCase):
    """POST /api/v1/stats/hit: a page of the site, opened in a person's browser, says so."""

    def _hit(self, client=None, path="/ru/calendar/", **headers):
        headers.setdefault("HTTP_USER_AGENT", BROWSER)
        headers.setdefault("HTTP_SEC_FETCH_SITE", "same-origin")
        return (client or self.client).post(
            "/api/v1/stats/hit", {"path": path, "referrer": ""}, content_type="application/json", **headers
        )

    def test_a_persons_page_is_counted(self):
        self.assertEqual(self._hit(HTTP_ORIGIN=f"http://{HOST}").status_code, 204)
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.PEOPLE: 1})

    def test_what_is_not_a_person_on_our_page_is_dropped_without_a_word(self):
        admin = Client()
        admin.force_login(_member("admin", User.Role.ADMIN))
        for answer in (
            self._hit(HTTP_SEC_FETCH_SITE="cross-site"),
            self._hit(HTTP_ORIGIN="https://elsewhere.example"),
            self._hit(HTTP_USER_AGENT=GOOGLEBOT),
            self._hit(HTTP_USER_AGENT=""),
            self._hit(admin),
        ):
            self.assertEqual(answer.status_code, 204)
        self.assertFalse(Tally.objects.exists())

    def test_a_failed_count_is_no_error_to_answer(self):
        with mock.patch.object(counting, "count_person", side_effect=DatabaseError("down")):
            self.assertEqual(self._hit().status_code, 204)

    def test_a_signed_in_reader_below_the_team_is_counted_with_no_csrf_token(self):
        # The page sends no token, and the test client skips the check unless it is asked to make it.
        organizer = Client(enforce_csrf_checks=True)
        organizer.force_login(_member("organizer", User.Role.ORGANIZER))
        self.assertEqual(self._hit(organizer).status_code, 204)
        self.assertEqual(_tallies(Tally.Dimension.VIEWS), {Tally.Audience.PEOPLE: 1})


class ReportTests(TestCase):
    today = datetime.date(2026, 11, 4)

    def _tally(self, day, dimension, key, count):
        Tally.objects.create(day=day, dimension=dimension, key=key, count=count)

    def _build(self, period):
        with _at(f"{self.today.isoformat()}T12:00:00+05:00"):
            return report.build(period)

    def test_each_period_ends_today(self):
        self._tally(datetime.date(2024, 3, 1), Tally.Dimension.VIEWS, Tally.Audience.PEOPLE, 1)
        spans = {period: (self._build(period)["start"], self._build(period)["bucket"]) for period in report.PERIODS}
        self.assertEqual(
            spans,
            {
                "today": (self.today, "hour"),
                "week": (datetime.date(2026, 10, 29), "day"),
                "month": (datetime.date(2026, 10, 6), "day"),
                "quarter": (datetime.date(2026, 8, 7), "day"),
                "ytd": (datetime.date(2026, 1, 1), "week"),
                "year": (datetime.date(2025, 11, 5), "week"),
                "all": (datetime.date(2024, 3, 1), "month"),
            },
        )
        self.assertEqual(self._build("all")["end"], self.today)

    def test_an_unknown_period_reads_as_the_default(self):
        self.assertEqual(self._build("decade")["period"], report.DEFAULT_PERIOD)

    def test_a_period_sums_its_days_and_shows_the_empty_ones_as_zero(self):
        self._tally(self.today, Tally.Dimension.VIEWS, Tally.Audience.PEOPLE, 5)
        self._tally(self.today, Tally.Dimension.VISITS, Tally.Audience.PEOPLE, 2)
        self._tally(self.today - datetime.timedelta(days=6), Tally.Dimension.VIEWS, Tally.Audience.PEOPLE, 3)
        self._tally(self.today - datetime.timedelta(days=7), Tally.Dimension.VIEWS, Tally.Audience.PEOPLE, 100)
        self._tally(self.today, Tally.Dimension.VIEWS, Tally.Audience.BOTS, 40)
        people = self._build("week")["people"]
        self.assertEqual((people["views"], people["visits"], people["views_per_visit"]), (8, 2, 4.0))
        self.assertEqual([point["views"] for point in people["series"]], [3, 0, 0, 0, 0, 0, 5])

    def test_today_is_drawn_by_the_hour(self):
        self._tally(self.today, Tally.Dimension.HOUR, "09", 4)
        series = self._build("today")["people"]["series"]
        self.assertEqual(len(series), 24)
        self.assertEqual(series[9], {"at": "09:00", "views": 4})

    def test_a_page_is_listed_by_the_title_of_what_it_shows(self):
        country = Location.add_root(name_ru="Testland", name_en="Testland")
        venue = country.add_child(name_ru="R").add_child(name_ru="C").add_child(name_ru="V")
        event = Competition.objects.create(
            title_ru="Race", status=Competition.Status.APPROVED, date_start=self.today, location=venue
        )
        news = NewsArticle.objects.create(title_ru="News")
        self._tally(self.today, Tally.Dimension.PAGE, f"/ru/calendar/{event.pk}/", 3)
        self._tally(self.today, Tally.Dimension.PAGE, "/ru/calendar/", 7)
        self._tally(self.today, Tally.Dimension.PAGE, f"/ru/news/articles/{news.pk}/", 2)
        # A language's code need not be two letters.
        self._tally(self.today, Tally.Dimension.PAGE, f"/pt-br/calendar/{event.pk}/", 1)
        with translation.override("ru"):
            pages = self._build("week")["people"]["pages"]
        self.assertEqual(
            pages,
            [
                {"path": "/ru/calendar/", "title": "", "views": 7},
                {"path": f"/ru/calendar/{event.pk}/", "title": "Race", "views": 3},
                {"path": f"/ru/news/articles/{news.pk}/", "title": "News", "views": 2},
                {"path": f"/pt-br/calendar/{event.pk}/", "title": "Race", "views": 1},
            ],
        )

    def test_robots_are_summed_by_kind(self):
        self._tally(self.today, Tally.Dimension.VIEWS, Tally.Audience.BOTS, 11)
        self._tally(self.today, Tally.Dimension.BOT, "search:Googlebot", 5)
        self._tally(self.today, Tally.Dimension.BOT, "search:YandexBot", 2)
        self._tally(self.today, Tally.Dimension.BOT, "seo:AhrefsBot", 4)
        bots = self._build("week")["bots"]
        self.assertEqual(bots["views"], 11)
        self.assertEqual(bots["kinds"], [{"kind": "search", "views": 7}, {"kind": "seo", "views": 4}])
        self.assertEqual(bots["names"][0], {"kind": "search", "name": "Googlebot", "views": 5})

    def test_the_robots_total_counts_those_past_the_days_names(self):
        with mock.patch.object(counting, "DAILY_KEYS", 1), _at(f"{self.today.isoformat()}T12:00:00+05:00"):
            for robot_name in ("Googlebot", "YandexBot"):
                counting.add(
                    (Tally.Dimension.VIEWS, Tally.Audience.BOTS), (Tally.Dimension.BOT, f"search:{robot_name}")
                )
        bots = self._build("week")["bots"]
        self.assertEqual((bots["views"], len(bots["names"])), (2, 1))

    def test_the_team_is_every_admin_and_owner_with_their_pages_and_changes(self):
        admin = _member("admin", User.Role.ADMIN)
        owner = _member("owner", User.Role.OWNER)
        _member("organizer", User.Role.ORGANIZER)
        self._tally(self.today, Tally.Dimension.TEAM, str(admin.pk), 6)
        with _at(f"{self.today.isoformat()}T12:00:00+05:00"):
            AuditLog.objects.create(
                user=owner, action=AuditLog.ACTION_UPDATED, object_type="competition", object_id="1", object_repr="x"
            )
            team = report.build("week")["team"]
        self.assertEqual(
            team["members"],
            [
                {"name": "admin@example.com", "views": 6, "actions": 0},
                {"name": "owner@example.com", "views": 0, "actions": 1},
            ],
        )
        self.assertEqual((team["views"], team["actions"]), (6, 1))

    def test_a_member_who_left_the_team_keeps_the_line_of_their_pages(self):
        former = _member("former", User.Role.ORGANIZER)
        self._tally(self.today, Tally.Dimension.TEAM, str(former.pk), 4)
        team = self._build("week")["team"]
        self.assertEqual(team["members"], [{"name": "former@example.com", "views": 4, "actions": 0}])
        self.assertEqual(team["views"], 4)

    def test_newcomers_are_the_members_who_joined_in_the_period(self):
        joined = _member("newcomer", User.Role.PARTICIPANT)
        old = _member("old", User.Role.PARTICIPANT)
        User.objects.filter(pk=old.pk).update(date_joined=datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC))
        User.objects.filter(pk=joined.pk).update(date_joined=datetime.datetime(2026, 11, 3, tzinfo=datetime.UTC))
        site = self._build("week")["site"]
        self.assertEqual((site["members"], site["new_members"]), (2, 1))
        self.assertEqual([row["name"] for row in site["newcomers"]], ["newcomer@example.com"])

    def test_the_riders_are_who_rode_the_virtual_ride_the_longest_in_the_period(self):
        long, short, earlier = (_member(name, User.Role.PARTICIPANT) for name in ("long", "short", "earlier"))

        def ride(person, days_ago, seconds):
            at = datetime.datetime.combine(self.today - datetime.timedelta(days=days_ago), datetime.time(9))
            VirtualRide.objects.create(
                user=person,
                route="center",
                duration_s=seconds,
                distance_m=1000,
                finished_at=at.replace(tzinfo=datetime.UTC),
            )

        ride(long, 0, 3600)
        ride(long, 2, 1800.4)
        ride(short, 0, 1200)
        ride(earlier, 20, 9000)  # in the month, not in the week
        # a demo ride's time not ridden, as on the member's own page
        demo = _member("demo", User.Role.PARTICIPANT)
        ride(demo, 0, 10800)
        VirtualRide.objects.filter(user=demo).update(power_source=VirtualRide.PowerSource.DEMO)
        self.assertEqual(
            self._build("week")["site"]["riders"],
            [
                {"name": "long@example.com", "seconds": 5400, "rides": 2},
                {"name": "short@example.com", "seconds": 1200, "rides": 1},
            ],
        )
        month = self._build("month")["site"]["riders"]
        self.assertEqual(
            [row["name"] for row in month], ["earlier@example.com", "long@example.com", "short@example.com"]
        )
        self.assertEqual(self._build("today")["site"]["riders"][0]["seconds"], 3600)


class ServerTests(TestCase):
    """What the server has, read off files written as the kernel writes them, under a folder of the test's."""

    MEMINFO = "MemTotal:       16384000 kB\nMemFree:          1000000 kB\nMemAvailable:    8192000 kB\n"

    def _root(self, files: dict[str, str]) -> Path:
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        return root

    def _read(self, root: Path, machine_cpus: int = 4) -> dict:
        with mock.patch("cycling_site.system.os.process_cpu_count", return_value=machine_cpus):
            return system.read(root)

    def test_memory_is_the_containers_own_less_the_cache_it_can_drop_against_its_limit(self):
        root = self._root(
            {
                "proc/self/cgroup": "0::/\n",
                "proc/meminfo": self.MEMINFO,
                "sys/fs/cgroup/memory.current": "300000000\n",
                "sys/fs/cgroup/memory.stat": "anon 150000000\nfile 150000000\ninactive_file 100000000\n",
                "sys/fs/cgroup/memory.max": "536870912\n",
            }
        )
        self.assertEqual(self._read(root)["memory"], {"used": 200000000, "limit": 536870912, "percent": 37.3})

    def test_a_group_with_no_limit_of_its_own_is_measured_against_the_machine(self):
        root = self._root(
            {
                "proc/self/cgroup": "0::/\n",
                "proc/meminfo": self.MEMINFO,
                "sys/fs/cgroup/memory.current": "200000000\n",
                "sys/fs/cgroup/memory.max": "max\n",
            }
        )
        self.assertEqual(self._read(root)["memory"], {"used": 200000000, "limit": 16384000 * 1024, "percent": 1.2})

    def test_the_group_is_the_one_proc_self_cgroup_names(self):
        # Without a cgroup namespace of its own the mount's top is the whole machine's, and has no limits.
        own = "sys/fs/cgroup/kubepods/pod1/site"
        root = self._root(
            {
                "proc/self/cgroup": "0::/kubepods/pod1/site\n",
                "proc/meminfo": self.MEMINFO,
                "sys/fs/cgroup/cpu.stat": "usage_usec 999000000\n",
                f"{own}/memory.current": "100000000\n",
                f"{own}/memory.max": "200000000\n",
                f"{own}/cpu.stat": "usage_usec 1000000\n",
                f"{own}/cpu.max": "200000 100000\n",
            }
        )

        def a_second_later(_seconds):
            (root / own / "cpu.stat").write_text("usage_usec 1500000\n")

        with (
            mock.patch("cycling_site.system.time.sleep", side_effect=a_second_later),
            mock.patch("cycling_site.system.time.monotonic", side_effect=itertools.count(100.0)),
        ):
            server = self._read(root)
        self.assertEqual(server["memory"], {"used": 100000000, "limit": 200000000, "percent": 50.0})
        self.assertEqual(server["cpu"], {"used": 0.5, "limit": 2.0, "percent": 25.0})

    def test_a_limit_set_on_a_group_above_holds(self):
        own = "sys/fs/cgroup/system.slice/site.service"
        root = self._root(
            {
                "proc/self/cgroup": "0::/system.slice/site.service\n",
                "proc/meminfo": self.MEMINFO,
                f"{own}/memory.current": "100000000\n",
                f"{own}/memory.max": "max\n",
                f"{own}/cpu.max": "max 100000\n",
                "sys/fs/cgroup/system.slice/memory.max": "400000000\n",
                "sys/fs/cgroup/system.slice/cpu.max": "150000 100000\n",
            }
        )
        server = self._read(root)
        self.assertEqual(server["memory"], {"used": 100000000, "limit": 400000000, "percent": 25.0})
        self.assertEqual(server["cpu"]["limit"], 1.5)

    def test_the_processor_is_watched_for_a_while_against_the_groups_quota(self):
        root = self._root(
            {
                "proc/self/cgroup": "0::/\n",
                "sys/fs/cgroup/cpu.stat": "usage_usec 5000000\nuser_usec 4000000\n",
                "sys/fs/cgroup/cpu.max": "50000 100000\n",
            }
        )

        def a_second_later(_seconds):
            (root / "sys/fs/cgroup/cpu.stat").write_text("usage_usec 5250000\nuser_usec 4200000\n")

        with (
            mock.patch("cycling_site.system.time.sleep", side_effect=a_second_later) as sleep,
            mock.patch("cycling_site.system.time.monotonic", side_effect=itertools.count(100.0)),
        ):
            cpu = self._read(root)["cpu"]
        sleep.assert_called_once_with(system.CPU_SAMPLE_SECONDS)
        self.assertEqual(cpu, {"used": 0.25, "limit": 0.5, "percent": 50.0})

    def test_a_quota_is_never_more_than_the_processors_the_site_may_run_on(self):
        root = self._root({"proc/self/cgroup": "0::/\n", "sys/fs/cgroup/cpu.max": "800000 100000\n"})
        self.assertEqual(self._read(root, machine_cpus=2)["cpu"]["limit"], 2)

    def test_cgroup_v1_is_read_where_there_is_no_v2(self):
        root = self._root(
            {
                "proc/meminfo": self.MEMINFO,
                "sys/fs/cgroup/memory/memory.usage_in_bytes": "300000000\n",
                "sys/fs/cgroup/memory/memory.stat": "cache 120000000\ntotal_inactive_file 100000000\n",
                # What v1 writes when the group has no limit: a number past any machine's memory.
                "sys/fs/cgroup/memory/memory.limit_in_bytes": "9223372036854771712\n",
                "sys/fs/cgroup/cpuacct/cpuacct.usage": "2000000000\n",
                "sys/fs/cgroup/cpu/cpu.cfs_quota_us": "-1\n",
                "sys/fs/cgroup/cpu/cpu.cfs_period_us": "100000\n",
            }
        )

        def a_second_later(_seconds):
            (root / "sys/fs/cgroup/cpuacct/cpuacct.usage").write_text("3000000000\n")

        with (
            mock.patch("cycling_site.system.time.sleep", side_effect=a_second_later),
            mock.patch("cycling_site.system.time.monotonic", side_effect=itertools.count(100.0)),
        ):
            server = self._read(root)
        self.assertEqual(server["memory"], {"used": 200000000, "limit": 16384000 * 1024, "percent": 1.2})
        self.assertEqual(server["cpu"], {"used": 1.0, "limit": 4, "percent": 25.0})

    def test_with_no_group_the_memory_is_the_machines(self):
        root = self._root({"proc/meminfo": self.MEMINFO})
        self.assertEqual(
            self._read(root)["memory"], {"used": 8192000 * 1024, "limit": 16384000 * 1024, "percent": 50.0}
        )

    def test_what_the_system_does_not_say_is_none_and_nothing_waits_for_it(self):
        with mock.patch("cycling_site.system.time.sleep") as sleep:
            server = self._read(self._root({}))
        sleep.assert_not_called()
        self.assertEqual(server["memory"], {"used": None, "limit": None, "percent": None})
        self.assertEqual(server["cpu"], {"used": None, "limit": 4, "percent": None})

    def test_the_disk_is_the_one_the_files_go_to_even_before_their_folder_exists(self):
        folder = self._root({})
        with override_settings(MEDIA_ROOT=folder / "not" / "yet"):
            disk = self._read(self._root({}))["disk"]
        self.assertEqual(disk["total"], shutil.disk_usage(folder).total)
        self.assertEqual(disk["percent"], round(disk["used"] * 100 / (disk["used"] + disk["free"]), 1))

    def test_the_database_says_how_much_it_takes(self):
        self.assertGreater(self._read(self._root({}))["database"]["size"], 0)


SERVER = {
    "disk": {"total": 10 * 2**30, "used": 3 * 2**30, "free": 7 * 2**30, "percent": 30.0},
    "database": {"size": 85 * 2**20},
    "memory": {"used": 200000000, "limit": 536870912, "percent": 37.3},
    "cpu": {"used": 0.25, "limit": 0.5, "percent": 50.0},
}


@override_settings(ALLOWED_HOSTS=[HOST])
class DashboardTests(TestCase):
    def test_an_owner_sees_the_period_they_chose(self):
        self.client.force_login(_member("owner", User.Role.OWNER))
        Tally.objects.create(day=counting.now().date(), dimension=Tally.Dimension.VIEWS, key="people", count=12345)
        page = self.client.get("/en/stats/?period=week")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, '<option value="week" selected>')
        charts = page.context["charts"]
        self.assertEqual(charts["people"]["names"], ["Visits", "Page views"])
        self.assertEqual(charts["people"]["points"][-1]["values"], [0, 12345])
        # Thousands grouped as the language groups them, to be read at a glance.
        self.assertContains(page, '<div class="stats-tile-value">12,345</div>')
        self.assertContains(self.client.get("/ru/stats/?period=week"), '<div class="stats-tile-value">12\xa0345</div>')

    def test_the_riders_minutes_round_half_up(self):
        self.assertEqual([_hours_minutes(s) for s in (29, 30, 90, 150, 3599)], ["0:00", "0:01", "0:02", "0:03", "1:00"])

    def test_the_riders_time_is_hours_and_minutes(self):
        self.client.force_login(_member("owner", User.Role.OWNER))
        rider = _member("rider", User.Role.PARTICIPANT)
        VirtualRide.objects.create(user=rider, route="center", duration_s=133500, distance_m=1)
        page = self.client.get("/en/stats/?period=week")
        # a month's time runs past a day, which a clock would not show
        self.assertContains(page, '<td>rider@example.com</td><td class="num">37:05</td><td class="num">1</td>')
        self.assertNotContains(page, "Nobody rode the virtual ride")
        VirtualRide.objects.all().delete()
        self.assertContains(self.client.get("/en/stats/?period=week"), "Nobody rode the virtual ride in this period.")

    def test_the_server_is_shown_as_it_is_now(self):
        self.client.force_login(_member("owner", User.Role.OWNER))
        with mock.patch("cycling_site.system.read", return_value=SERVER):
            page = self.client.get("/en/stats/?period=week")
            russian = self.client.get("/ru/stats/?period=week")
        self.assertEqual(
            page.context["server"],
            [
                {"name": "Disk space used", "percent": 30.0, "detail": "3.0\xa0GB / 10.0\xa0GB"},
                {"name": "Memory used", "percent": 37.3, "detail": "190.7\xa0MB / 512.0\xa0MB"},
                {"name": "Processor load", "percent": 50.0, "detail": "0.25 / 0.5 CPU"},
            ],
        )
        self.assertContains(page, '<div class="stats-tile-value">37%</div>')
        self.assertContains(page, 'style="width: 37%"')
        self.assertContains(page, '<div class="stats-tile-value">85</div><div class="stats-tile-label">Database, MB')
        self.assertContains(russian, "0,25 / 0,5 CPU")
        self.assertContains(russian, 'style="width: 37%"')

    def test_the_servers_words_are_in_every_language(self):
        words = (
            "Server",
            "As it is now, whatever the period.",
            "Disk space used",
            "Memory used",
            "Processor load",
            "Database, MB",
        )
        for locale in ("ru", "kk"):
            for msgid in words:
                with self.subTest(locale=locale, msgid=msgid), translation.override(locale):
                    self.assertNotEqual(translation.gettext(msgid), msgid)

    def test_what_the_server_does_not_say_is_a_dash(self):
        self.client.force_login(_member("owner", User.Role.OWNER))
        unknown = {
            **SERVER,
            "database": {"size": None},
            "memory": {"used": None, "limit": None, "percent": None},
            "cpu": {"used": None, "limit": 4, "percent": None},
        }
        with mock.patch("cycling_site.system.read", return_value=unknown):
            html = self.client.get("/en/stats/").content.decode()
        for name in ("Memory used", "Processor load", "Database, MB"):
            self.assertRegex(
                html, rf'stats-tile-value">&ndash;</div>\s*<div class="stats-tile-label">{re.escape(name)}<'
            )
        self.assertNotIn("CPU", html)

    def test_every_period_and_every_kind_of_robot_has_a_name(self):
        self.assertEqual(set(PERIOD_NAMES), set(report.PERIODS))
        self.assertEqual(set(KIND_NAMES), {kind for kind, _names in KINDS} | {OTHER})

    def test_nobody_below_an_owner_opens_it(self):
        self.client.force_login(_member("admin", User.Role.ADMIN))
        self.assertEqual(self.client.get("/en/stats/").status_code, 403)

    def test_a_visitor_is_asked_to_sign_in(self):
        self.assertEqual(self.client.get("/en/stats/").status_code, 302)


class StatisticsApiTests(TestCase):
    def _get(self, person=None, query=""):
        headers = {"HTTP_AUTHORIZATION": f"Bearer {person.api_token}"} if person else {}
        return self.client.get(f"/api/v1/stats/{query}", **headers)

    def test_an_owner_reads_the_numbers_of_the_page(self):
        answer = self._get(_member("owner", User.Role.OWNER), "?period=today")
        self.assertEqual(answer.status_code, 200)
        body = answer.json()
        self.assertEqual((body["period"], body["bucket"]), ("today", "hour"))
        self.assertEqual(
            set(body), {"period", "start", "end", "bucket", "people", "bots", "team", "site", "system", "disk"}
        )
        self.assertEqual(set(body["disk"]), {"events", "people"})
        self.assertEqual(body["site"]["riders"], [])
        self.assertEqual(set(body["system"]), {"disk", "database", "memory", "cpu"})
        self.assertEqual(set(body["system"]["memory"]), {"used", "limit", "percent"})
        # The disk is read on every machine, so its numbers are in the answer wherever the test runs.
        disk = body["system"]["disk"]
        self.assertEqual(disk["total"], system.media_disk().total)
        self.assertTrue(0 <= disk["percent"] <= 100)

    def test_the_answer_carries_all_that_the_page_is_drawn_from(self):
        # what the answer's description does not name would be left out of it without a word
        owner = _member("owner", User.Role.OWNER)
        today = counting.now().date()
        for dimension, key in (
            (Tally.Dimension.VIEWS, Tally.Audience.PEOPLE),
            (Tally.Dimension.VISITS, Tally.Audience.PEOPLE),
            (Tally.Dimension.VIEWS, Tally.Audience.BOTS),
            (Tally.Dimension.HOUR, "07"),
            (Tally.Dimension.PAGE, "/ru/calendar/"),
            (Tally.Dimension.SOURCE, "direct"),
            (Tally.Dimension.DEVICE, "phone"),
            (Tally.Dimension.LANGUAGE, "ru"),
            (Tally.Dimension.BOT, "search:Googlebot"),
            (Tally.Dimension.TEAM, str(owner.pk)),
        ):
            Tally.objects.create(day=today, dimension=dimension, key=key, count=3)
        VirtualRide.objects.create(
            user=owner, route="center", duration_s=600.4, distance_m=1000, finished_at=timezone.now()
        )
        taken = {
            "events": [{"id": 1, "title": "A race", "deleted": True, "bytes": 5}],
            "people": [{"id": 2, "name": "A rider", "bytes": 7}],
        }
        server = system.read()
        with (
            mock.patch("stats.disk_usage.tops", return_value=taken),
            mock.patch("cycling_site.system.read", return_value=server),
        ):
            for period in ("today", "week"):
                drawn = report.build(period) | {"system": server, "disk": taken}
                for name, lines in (("people", drawn["people"]), ("bots", drawn["bots"]), ("site", drawn["site"])):
                    self.assertEqual([key for key, value in lines.items() if value == []], [], name)
                answer = self._get(owner, f"?period={period}").json()
                self.assertEqual(answer, json.loads(json.dumps(drawn, cls=DjangoJSONEncoder)))

    def test_an_admin_does_not(self):
        answer = self._get(_member("admin", User.Role.ADMIN))
        self.assertEqual(answer.status_code, 403)

    def test_nobody_without_a_token_does(self):
        self.assertEqual(self._get().status_code, 401)
