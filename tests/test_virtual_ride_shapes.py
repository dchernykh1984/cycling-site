"""The routes' shapes and the start line's check (issue #618, FR-DSK-016): the generated file pinned, versions that
only rise, and riders on different copies of a route kept apart -- refused onto one line, unseen riding free."""

import shutil
import subprocess
import uuid
from datetime import timedelta
from pathlib import Path
from unittest import SkipTest
from unittest.mock import patch

from django.conf import settings
from django.test import SimpleTestCase, TestCase
from django.utils import timezone, translation

from accounts.models import User
from trainer import protocol, shapes
from trainer.models import GroupRide, LiveRider

API = "/api/v1/virtual-ride"
ROOT = Path(settings.BASE_DIR)
OLD, NEW = "a" * 64, "b" * 64


class ShapesFileTests(SimpleTestCase):
    def test_the_file_is_what_the_generator_writes_from_the_routes(self):
        if shutil.which("node") is None:
            raise SkipTest("node is not installed here")
        done = subprocess.run(
            ["node", "scripts/virtual_ride/route_shapes.mjs", "--check"], cwd=ROOT, capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_a_route_s_version_only_rises_against_main(self):
        path = "trainer/static/trainer/virtual-ride/data/route-shapes.js"
        main = subprocess.run(["git", "show", f"origin/main:{path}"], cwd=ROOT, capture_output=True, text=True)
        if main.returncode != 0:
            raise SkipTest("main has no shapes file yet, or this checkout has no origin/main")
        text = main.stdout
        before = __import__("json").loads(text[text.index("{") : text.rindex("}") + 1])
        now = shapes.site_shapes()
        for route, was in before.items():
            if route in now:
                self.assertGreaterEqual(now[route]["v"], was["v"], route)
                if now[route]["fp"] != was["fp"]:
                    self.assertGreater(now[route]["v"], was["v"], f"{route}: its shape changed, its version did not")


class RefusalTests(SimpleTestCase):
    # their words read in English here; that each is in the other languages is its own test
    def setUp(self):
        translation.activate("en")
        self.addCleanup(translation.deactivate)

    def card(self, v, fp, oldest=protocol.OLDEST, current=protocol.CURRENT):
        return shapes.Card(v, fp, oldest, current)

    def test_each_refusal_is_said_in_the_rider_s_language(self):
        site = shapes.site_shapes()["center"]
        cases = [
            ("center", self.card(1, OLD), [self.card(2, NEW)]),
            ("center", self.card(3, NEW), [self.card(2, OLD)]),
            ("center", self.card(site["v"] - 1 or 0, OLD), []),
            ("center", self.card(site["v"] + 1, OLD), []),
            ("nowhere", self.card(1, OLD), []),
            ("center", self.card(None, "", protocol.CURRENT + 5, protocol.CURRENT + 5), []),
        ]
        for case in cases:
            english = shapes.refusal(*case)
            for language in ("ru", "kk"):
                with translation.override(language):
                    self.assertNotEqual(shapes.refusal(*case), english, (language, english))

    def test_the_same_copy_rides_and_a_page_that_does_not_say_is_admitted(self):
        self.assertIsNone(shapes.refusal("center", self.card(2, NEW), [self.card(2, NEW)]))
        self.assertIsNone(shapes.refusal("center", shapes.Card(None, "", None, None), [self.card(2, NEW)]))

    def test_another_copy_on_the_line_is_refused_naming_the_side_behind(self):
        self.assertIn("update the app", shapes.refusal("center", self.card(1, OLD), [self.card(2, NEW)]))
        self.assertIn("until they update", shapes.refusal("center", self.card(3, NEW), [self.card(2, OLD)]))

    def test_an_empty_line_compares_with_the_site_s_own(self):
        site = shapes.site_shapes()["center"]
        self.assertIsNone(shapes.refusal("center", self.card(site["v"], site["fp"]), []))
        self.assertIn("older than the site's", shapes.refusal("center", self.card(site["v"] - 1 or 0, OLD), []))
        self.assertIn("newer than the site's", shapes.refusal("center", self.card(site["v"] + 1, OLD), []))
        self.assertIn("does not have this route", shapes.refusal("nowhere", self.card(1, OLD), []))

    def test_protocols_that_do_not_overlap_do_not_meet(self):
        far = protocol.CURRENT + 5
        self.assertIsNotNone(shapes.refusal("center", self.card(None, "", far, far), []))
        self.assertIsNotNone(shapes.refusal("center", self.card(None, "", 1, 1), [self.card(None, "", far, far)]))


def _member(name):
    user = User.objects.create_user(
        username=name, email=f"{name}@example.com", password="Pass1234!", role=User.Role.PARTICIPANT
    )
    user.api_token = uuid.uuid4()
    user.save(update_fields=["api_token"])
    return user


class LineTests(TestCase):
    def setUp(self):
        self.anna, self.boris = _member("anna"), _member("boris")
        self.group = GroupRide.objects.create(
            host=self.anna, route="center", kind=GroupRide.Kind.RACE, start_at="2031-01-01T10:00:00Z"
        )
        self.site = shapes.site_shapes()["center"]

    def enter(self, who, **card):
        return self.client.post(
            f"{API}/groups/{self.group.pk}/enter",
            card,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {who.api_token}",
        )

    def test_the_first_rider_meets_the_site_s_copy_and_the_next_one_the_riders_on_the_line(self):
        mine = {"shape_v": self.site["v"], "shape_fp": self.site["fp"], "protocol_oldest": 1, "protocol_current": 1}
        self.assertEqual(self.enter(self.anna, **mine).status_code, 204)
        self.assertEqual(LiveRider.objects.get(user=self.anna).line_group, self.group)
        other = {**mine, "shape_v": self.site["v"] - 1 or 1, "shape_fp": OLD}
        refused = self.enter(self.boris, **other)
        self.assertEqual(refused.status_code, 409)
        self.assertIsNone(LiveRider.objects.filter(user=self.boris, line_group=self.group).first())
        self.assertEqual(self.enter(self.boris, **mine).status_code, 204)

    def test_a_ride_together_refuses_nobody(self):
        self.group.kind = GroupRide.Kind.RIDE
        self.group.save(update_fields=["kind"])
        mine = {"shape_v": self.site["v"], "shape_fp": self.site["fp"], "protocol_oldest": 1, "protocol_current": 1}
        self.assertEqual(self.enter(self.anna, **mine).status_code, 204)
        self.assertEqual(self.enter(self.boris, **{**mine, "shape_fp": OLD}).status_code, 204)

    def test_a_rider_gone_from_the_line_no_longer_holds_it(self):
        # anna entered on a copy the site has since replaced, then closed her page an hour ago
        LiveRider.objects.create(user=self.anna, line_group=self.group, line_shape_v=1, line_shape_fp=OLD)
        LiveRider.objects.filter(user=self.anna).update(updated_at=timezone.now() - timedelta(hours=1))
        mine = {"shape_v": self.site["v"], "shape_fp": self.site["fp"], "protocol_oldest": 1, "protocol_current": 1}
        self.assertEqual(self.enter(self.boris, **mine).status_code, 204)

    def test_numbers_past_their_columns_are_refused_as_invalid(self):
        for card in ({"shape_v": 2**40}, {"protocol_oldest": 1, "protocol_current": 40000}):
            self.assertEqual(self.enter(self.anna, **card).status_code, 422, card)

    def test_a_call_without_a_card_is_admitted_as_before(self):
        self.assertEqual(self.enter(self.anna).status_code, 204)

    def test_riders_on_another_copy_do_not_see_each_other_riding_free(self):
        def ride(who, fp):
            body = {
                "status": "ride",
                "route": "center",
                "mode": "free",
                "distance_m": 100,
                "speed_ms": 8,
                "shape_fp": fp,
            }
            return self.client.post(
                f"{API}/presence", body, content_type="application/json", HTTP_AUTHORIZATION=f"Bearer {who.api_token}"
            ).json()

        ride(self.boris, OLD)
        self.assertEqual(ride(self.anna, NEW)["riders"], [])
        ride(self.boris, NEW)
        self.assertEqual([r["user_id"] for r in ride(self.anna, NEW)["riders"]], [self.boris.pk])


class GatheringTests(TestCase):
    """A ride is gathered only on a route the site has, and keeps the shape it was gathered on to tell its host when
    the route changed since (spec FR-DSK-016) -- never to refuse anyone."""

    def setUp(self):
        self.anna = _member("anna")

    def gather(self, route):
        return self.client.post(
            f"{API}/groups",
            {"route": route, "route_name": "Loop", "kind": "ride", "start_in_s": 120},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.anna.api_token}",
        )

    def test_a_route_the_site_does_not_have_cannot_be_gathered_on(self):
        self.assertEqual(self.gather("a-route-only-a-newer-app-has").status_code, 409)
        self.assertFalse(GroupRide.objects.exists())

    def test_its_host_is_told_when_the_route_changed_since(self):
        answer = self.gather("center")
        self.assertEqual(answer.status_code, 201)
        self.assertFalse(answer.json()["route_changed"])
        group = GroupRide.objects.get()
        self.assertEqual(group.shape_v, shapes.site_shapes()["center"]["v"])
        moved = {**shapes.site_shapes(), "center": {"v": group.shape_v + 1, "fp": NEW}}
        boris = _member("boris")
        with patch("trainer.shapes.site_shapes", return_value=moved):
            listed = self.client.get(f"{API}/groups", HTTP_AUTHORIZATION=f"Bearer {self.anna.api_token}").json()
            theirs = self.client.get(f"{API}/groups", HTTP_AUTHORIZATION=f"Bearer {boris.api_token}").json()
        self.assertEqual([g["route_changed"] for g in listed if g["id"] == group.pk], [True])
        # its host alone is told
        self.assertEqual([g["route_changed"] for g in theirs if g["id"] == group.pk], [False])
