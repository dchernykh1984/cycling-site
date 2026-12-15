"""A rider's call for help (issue #447, research R12, FR-041): taken once for its own id whenever the key is good,
with the place the same exchange tells, called off by its rider, given back in the phone's state."""

import json

from django.utils import timezone

from tests.test_tracking_crossings import LINE_LAT, LON, PHONE, TrackedRiderCase, _piece
from tracking.models import HelpCall


class HelpTest(TrackedRiderCase):
    def _exchange(self, body):
        return self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, **body}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )

    def _call(self, called_off=False):
        now_ms = int(timezone.now().timestamp() * 1000)
        return {
            "help": {"id": "c0ffee01", "t": now_ms, "called_off": called_off},
            "now": {"t": now_ms, "lat": LINE_LAT, "lon": LON},
        }

    def test_a_call_is_taken_once_with_the_place_its_exchange_tells(self):
        first = self._exchange(self._call()).json()
        self.assertEqual(first["help"], {"id": "c0ffee01", "received": True, "called_off": False, "answered": False})
        self._exchange(self._call())
        call = HelpCall.objects.get()
        self.assertEqual((round(call.lat * 1e6), round(call.lon * 1e6)), (LINE_LAT, LON))
        self.assertTrue(call.open)

    def test_its_rider_calls_it_off_and_it_stays(self):
        self._exchange(self._call())
        answer = self._exchange(self._call(called_off=True)).json()
        self.assertTrue(answer["help"]["called_off"])
        self.assertFalse(HelpCall.objects.get().open)

    def test_a_call_is_heard_with_timing_by_tracks_off_and_from_a_deleted_event(self):
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        answer = self._exchange(self._call() | {"piece": _piece(1, [(0, LINE_LAT, 0)])}).json()
        self.assertEqual(answer["piece"]["code"], "tracking_off")
        self.assertTrue(answer["help"]["received"])
        self.tracking.enabled = True
        self.tracking.save(update_fields=["enabled"])
        type(self.comp).objects.filter(pk=self.comp.pk).update(is_deleted=True)
        later = self._exchange(
            {"help": {"id": "second", "t": 1_797_000_000_000}, "piece": _piece(1, [(0, LINE_LAT, 0)])}
        )
        self.assertEqual(later.status_code, 200)
        self.assertEqual(later.json()["piece"]["code"], "event_closed")
        self.assertEqual(HelpCall.objects.count(), 2)

    def test_the_phones_state_gives_its_calls(self):
        self._exchange(self._call())
        state = self.client.get("/api/v1/tracker/state", HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}").json()
        self.assertEqual([c["id"] for c in state["help"]], ["c0ffee01"])

    def test_a_call_that_cannot_be_read_is_not_taken(self):
        self.assertIsNone(self._exchange({"help": {"id": "", "t": 1}}).json()["help"])
        self.assertFalse(HelpCall.objects.exists())
