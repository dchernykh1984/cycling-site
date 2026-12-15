"""The protocol riders on different versions must agree on (issue #618, FR-DSK-014): its schemas pinned at its version,
the page's own copy of its range, and the range in /me."""

import hashlib
import json
import re

from django.test import TestCase

from accounts.models import User
from api.router import api
from tests import trainer_page
from trainer import protocol

API = "/api/v1/virtual-ride"


def _pinned(schemas: dict) -> dict:
    """The protocol's schemas and every one they refer to: a ride kind added under PresenceIn changes it too."""
    found: dict = {}
    todo = list(protocol.SCHEMAS)
    while todo:
        name = todo.pop()
        if name not in found:
            found[name] = schemas[name]
            todo.extend(re.findall(r'"#/components/schemas/([^"]+)"', json.dumps(schemas[name])))
    return found


class ProtocolTests(TestCase):
    def test_the_schemas_a_ride_together_runs_on_change_only_with_the_protocol_s_version(self):
        schemas = api.get_openapi_schema()["components"]["schemas"]
        now = hashlib.sha256(json.dumps(_pinned(schemas), sort_keys=True).encode()).hexdigest()
        self.assertEqual(
            now,
            protocol.PINNED_SCHEMAS,
            "the presence or group schemas changed: move trainer/protocol.py CURRENT (and OLDEST if the old one can no "
            "longer ride with it), js/protocol.js with it, and pin the new hash",
        )

    def test_the_page_speaks_the_site_s_range(self):
        code = (trainer_page.PAGE.parent / "virtual-ride" / "js" / "protocol.js").read_text(encoding="utf-8")
        found = re.search(r"const PROTOCOL = \{ oldest: (\d+), current: (\d+) \};", code)
        self.assertEqual((int(found[1]), int(found[2])), (protocol.OLDEST, protocol.CURRENT))
        self.assertLessEqual(protocol.OLDEST, protocol.CURRENT)

    def test_me_names_the_range_to_a_guest_and_a_member(self):
        expected = {"oldest": protocol.OLDEST, "current": protocol.CURRENT}
        self.assertEqual(self.client.get(f"{API}/me").json()["protocol"], expected)
        member = User.objects.create_user(
            username="anna", email="anna@example.com", password="Pass1234!", role=User.Role.PARTICIPANT
        )
        self.client.force_login(member)
        self.assertEqual(self.client.get(f"{API}/me").json()["protocol"], expected)


class ProtocolPinTests(TestCase):
    def test_the_pin_holds_the_schemas_the_protocol_s_ones_refer_to(self):
        pinned = _pinned(api.get_openapi_schema()["components"]["schemas"])
        self.assertLessEqual(set(protocol.SCHEMAS), set(pinned))
        self.assertIn("RaceMeOut", pinned)  # a rider's bib, group and own start in a race, under GroupOut
