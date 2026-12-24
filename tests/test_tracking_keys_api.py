"""A phone's key (issue #447, research R2, contracts/tracker-api.md): the code, its exchange, the key's life."""

import datetime
import gzip
import json

from django.test import TestCase
from django.utils import timezone, translation

from accounts.models import User
from api.tests import ApiTestMixin, _competition, _registration, _user
from calendar_app.models import Competition
from event_photos.models import IssuedBib
from tracking import keys
from tracking.access import who_sees_words
from tracking.models import Audience, EventTracking, TrackerCode, TrackerKey
from trainer.app_tokens import s256

PHONE = "0123456789abcdef0123456789abcdef"
VERIFIER = "v" * 43


class TrackerKeysApiTest(TestCase, ApiTestMixin):
    def setUp(self):
        self.rider = _user("rider")
        today = timezone.localdate()
        self.comp = _competition(
            submitted_by=_user("org", role=User.Role.ORGANIZER), date_start=today, title_en="Brevet"
        )
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.entry = _registration(self.comp, user=self.rider)
        self.code_url = f"/api/v1/competitions/{self.comp.pk}/tracking/keys/code"

    def _code(self, user=None, entry=None):
        return self.post(self.code_url, {"registration": (entry or self.entry).pk}, user=user or self.rider)

    def _exchange(self, code, installation=PHONE, verifier=""):
        return self.post("/api/v1/tracker/keys", {"code": code, "installation": installation, "verifier": verifier})

    def _bearer(self, secret):
        return {"HTTP_AUTHORIZATION": f"Bearer {secret}"}

    def test_a_rider_gets_a_key_for_their_entry_by_the_pages_code(self):
        resp = self._code()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Cache-Control"], "no-store")
        got = self._exchange(resp.json()["code"])
        self.assertEqual(got.status_code, 200)
        data = got.json()
        self.assertEqual(data["event"]["id"], self.comp.pk)
        self.assertEqual(data["event"]["title"]["en"], "Brevet")
        self.assertEqual(data["event"]["audience"], "editors")
        self.assertTrue(data["event"]["who_sees"])
        self.assertEqual(data["event"]["ends_at"], int(self.tracking.window()[1].timestamp() * 1000))
        self.assertEqual((data["rider"]["name"], data["rider"]["entry"]), ("Petrov Ivan", self.entry.pk))
        key = TrackerKey.objects.get()
        self.assertNotEqual(key.digest, data["key"])  # only its hash is kept

    def test_the_agreement_says_who_sees_the_rider_and_that_the_organizer_may_change_it(self):
        # the phone agreed to "only the organizers", the map was opened to everyone, and nobody told the rider (audit)
        with translation.override("en"):
            for audience in Audience:
                words = who_sees_words(audience)
                self.assertRegex(words, r"will see where you ride\. The organizer may change this\.$")
            self.assertTrue(words.startswith("Those the organizer gave the event's secret link"), words)

    def test_a_gzipped_request_gets_its_key_as_the_app_sends_every_body(self):
        code = self._code().json()["code"]
        body = gzip.compress(json.dumps({"code": code, "installation": PHONE}).encode())
        got = self.client.post(
            "/api/v1/tracker/keys", body, content_type="application/json", HTTP_CONTENT_ENCODING="gzip"
        )
        self.assertEqual(got.status_code, 200, got.content)
        self.assertEqual(got.json()["rider"]["entry"], self.entry.pk)

    def test_a_gzip_bomb_is_refused_not_unpacked(self):
        bomb = gzip.compress(b"[" + b"0," * 2_000_000 + b"0]")
        got = self.client.post(
            "/api/v1/tracker/keys", bomb, content_type="application/json", HTTP_CONTENT_ENCODING="gzip"
        )
        self.assertEqual(got.status_code, 400)

    def test_the_phone_is_given_the_lines_own_bib_never_a_stages_or_one_under_review(self):
        for bib, state in (
            ("100", IssuedBib.State.ACTIVE),
            ("99", IssuedBib.State.ACTIVE),
            ("7", IssuedBib.State.REVIEW),
        ):
            IssuedBib.objects.create(registration=self.entry, competition=self.comp, bib=bib, state=state)
        data = self._exchange(self._code().json()["code"]).json()
        self.assertEqual(data["rider"]["bib"], "99")

    def test_a_code_is_good_once_and_for_five_minutes(self):
        code = self._code().json()["code"]
        self.assertEqual(self._exchange(code).status_code, 200)
        self.assertEqual(self._exchange(code).status_code, 400)
        old = self._code().json()["code"]
        TrackerCode.objects.update(created_at=timezone.now() - datetime.timedelta(minutes=6))
        self.assertEqual(self._exchange(old).status_code, 400)

    def test_a_phones_id_is_32_lowercase_hex_digits(self):
        self.assertEqual(self._exchange(self._code().json()["code"], installation="PHONE").status_code, 400)

    def test_the_apps_own_sign_in_needs_its_verifier(self):
        for verifier, status in (("", 400), ("w" * 43, 400), (VERIFIER, 200)):
            with self.subTest(verifier=verifier):
                code = keys.issue_code(self.rider, self.entry, challenge=s256(VERIFIER))
                self.assertEqual(self._exchange(code, verifier=verifier).status_code, status)
        page_code = self._code().json()["code"]
        self.assertEqual(self._exchange(page_code, verifier=VERIFIER).status_code, 400)

    def test_a_code_is_only_for_the_members_own_entry_that_can_send(self):
        other = _registration(self.comp, user=_user("other"))
        self.assertEqual(self._code(entry=other).status_code, 404)
        self.entry.is_rejected = True
        self.entry.save(update_fields=["is_rejected"])
        self.assertEqual(self._code().status_code, 403)
        self.entry.is_rejected = False
        self.entry.save(update_fields=["is_rejected"])
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        self.assertEqual(self._code().status_code, 409)

    def test_the_phone_gives_its_key_back(self):
        secret = self._exchange(self._code().json()["code"]).json()["key"]
        resp = self.client.delete("/api/v1/tracker/keys/current", **self._bearer(secret))
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(self.client.delete("/api/v1/tracker/keys/current", **self._bearer(secret)).status_code, 401)

    def test_a_key_ends_a_week_after_its_events_window(self):
        secret = self._exchange(self._code().json()["code"]).json()["key"]
        self.assertIsNotNone(keys.find(secret))
        Competition.objects.filter(pk=self.comp.pk).update(
            date_start=timezone.localdate() - datetime.timedelta(days=10)
        )
        self.assertIsNone(keys.find(secret))
        # a postponed event keeps its keys: the end is worked out from its dates when the key is used
        Competition.objects.filter(pk=self.comp.pk).update(
            date_start=timezone.localdate() + datetime.timedelta(days=30)
        )
        self.assertIsNotNone(keys.find(secret))

    def test_a_new_key_of_the_same_phone_and_entry_replaces_the_old(self):
        first = self._exchange(self._code().json()["code"]).json()["key"]
        second = self._exchange(self._code().json()["code"]).json()["key"]
        self.assertIsNone(keys.find(first))
        self.assertIsNotNone(keys.find(second))
        self._exchange(self._code().json()["code"], installation="f" * 32)
        self.assertEqual(TrackerKey.objects.count(), 2)

    def test_a_deleted_entry_takes_its_keys(self):
        secret = self._exchange(self._code().json()["code"]).json()["key"]
        self.entry.delete()
        self.assertEqual(self.client.delete("/api/v1/tracker/keys/current", **self._bearer(secret)).status_code, 401)

    def test_the_member_lists_their_keys_and_takes_one_back(self):
        self._exchange(self._code().json()["code"])
        listed = self.get("/api/v1/tracking/keys", user=self.rider).json()
        self.assertEqual(
            [(k["event"], k["phone"]) for k in listed], [(self.comp.pk, TrackerKey.objects.get().installation[:4])]
        )
        self.assertEqual(self.get("/api/v1/tracking/keys", user=_user("someone")).json(), [])
        self.assertEqual(self.delete(f"/api/v1/tracking/keys/{listed[0]['id']}", user=_user("thief")).status_code, 404)
        self.assertEqual(self.delete(f"/api/v1/tracking/keys/{listed[0]['id']}", user=self.rider).status_code, 204)
        self.assertEqual(self.get("/api/v1/tracking/keys", user=self.rider).json(), [])
