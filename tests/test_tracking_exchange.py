"""A phone's exchange with the site (issue #447, contracts/tracker-api.md, research R3, R4, R15): pieces kept whole
or not at all, the ranges held, the newest position, the end of the recording, and the request's limits."""

import datetime
import gzip
import itertools
import json
import threading
import time
from unittest import mock

from django.db import OperationalError, connections, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from accounts.models import User
from api.tests import _competition, _registration, _user
from calendar_app.models import Competition
from tracking import exchange, keys, store
from tracking.models import EventTracking, HelpCall, Piece, SourceKind, Track, TrackSource

PHONE = "0123456789abcdef0123456789abcdef"
SOURCE = PHONE[:12]


def _piece(seq: int, moments: list[int], source: str = SOURCE, flags: int = 0) -> dict:
    """A piece of positions a second apart along a meridian, as the app packs it: differences after the first."""

    def column(values):
        return [values[0]] + [b - a for a, b in itertools.pairwise(values)]

    n = len(moments)
    return {
        "seq": seq,
        "source": source,
        "count": n,
        "t": column(moments),
        "clock": column([m + 120 for m in moments]),
        "lat": column([43_238_900 + 10 * i for i in range(n)]),
        "lon": column([76_945_600] * n),
        "acc": column([6] * n),
        "speed": column([83] * n),
        "battery": column([71] * n),
        "flags": column([flags] * n),
    }


def _ms(moment: datetime.datetime) -> int:
    return int(moment.timestamp() * 1000)


class ExchangeTest(TestCase):
    def setUp(self):
        fresh = mock.patch.object(exchange, "allowance", exchange.Allowance())
        fresh.start()
        self.addCleanup(fresh.stop)
        self.comp = _competition(submitted_by=_user("org", role=User.Role.ORGANIZER), date_start=timezone.localdate())
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.rider = _user("rider")
        self.entry = _registration(self.comp, user=self.rider)
        code = keys.issue_code(self.rider, self.entry)
        self.secret, self.key = keys.exchange(code, PHONE)
        self.now = _ms(timezone.now())

    def _send(self, body: dict, gzipped: bool = False, **headers):
        data = json.dumps({"v": 1, **body}).encode()
        if gzipped:
            data = gzip.compress(data)
            headers["HTTP_CONTENT_ENCODING"] = "gzip"
        return self.client.post(
            "/api/v1/tracker/exchange",
            data,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secret}",
            **headers,
        )

    def _moments(self, count=3, start=None):
        start = self.now if start is None else start
        return [start + 1000 * i for i in range(count)]

    def test_a_piece_is_kept_whole_on_the_disk_before_held_names_it(self):
        piece = _piece(1, self._moments())
        resp = self._send({"piece": piece}, gzipped=True)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Cache-Control"], "no-store")
        data = resp.json()
        self.assertEqual(data["piece"]["result"], "kept")
        self.assertEqual(data["held"], [[1, 1]])
        row = Piece.objects.get()
        self.assertEqual(store.read(row.track, row.offset), piece)
        self.assertEqual((row.count, row.first["lat"], row.last["lat"]), (3, 43_238_900, 43_238_920))
        self.assertGreater(Track.objects.get().bytes, 0)

    def test_a_piece_sent_again_changes_nothing_and_another_of_its_number_is_refused(self):
        piece = _piece(1, self._moments())
        self._send({"piece": piece})
        size = store.path_of(Track.objects.get()).stat().st_size
        self.assertEqual(self._send({"piece": piece}).json()["piece"]["result"], "kept")
        self.assertEqual(store.path_of(Track.objects.get()).stat().st_size, size)
        other = self._send({"piece": _piece(1, self._moments(4))}).json()
        self.assertEqual((other["piece"]["result"], other["piece"]["code"]), ("refused", "conflict"))
        self.assertEqual(other["held"], [[1, 1]])

    def test_a_piece_the_site_cannot_read_is_refused_for_good(self):
        broken = _piece(2, self._moments()) | {"count": 4}
        data = self._send({"piece": broken}).json()
        self.assertEqual((data["piece"]["result"], data["piece"]["code"]), ("refused", "malformed"))
        self.assertEqual(data["refused"], [[2, 2]])
        self.assertEqual(self._send({"piece": broken}).json()["piece"]["code"], "malformed")
        not_its = self._send({"piece": _piece(3, self._moments(), source="ffffffffffff")}).json()
        self.assertEqual(not_its["piece"]["code"], "malformed")

    def test_positions_outside_the_events_days_wait_and_are_taken_once_the_days_move(self):
        later = _ms(timezone.now() + datetime.timedelta(days=5))
        data = self._send({"piece": _piece(1, self._moments(start=later))}).json()
        self.assertEqual((data["piece"]["result"], data["piece"]["code"]), ("later", "outside_days"))
        self.assertEqual(data["waiting"], [[1, 1]])
        Competition.objects.filter(pk=self.comp.pk).update(date_end=timezone.localdate() + datetime.timedelta(days=5))
        data = self._send({"piece": _piece(1, self._moments(start=later))}).json()
        self.assertEqual((data["piece"]["result"], data["held"], data["waiting"]), ("kept", [[1, 1]], []))

    def test_positions_partly_outside_are_kept_and_counted_as_dropped(self):
        early = _ms(timezone.now() - datetime.timedelta(days=3))
        moments = [early, *self._moments(2)]
        data = self._send({"piece": _piece(1, moments)}).json()
        self.assertEqual((data["piece"]["result"], data["piece"]["dropped"]), ("kept", 1))

    def test_a_piece_waits_while_the_event_is_closed_or_timing_by_tracks_off(self):
        self.comp.is_hidden = True
        self.comp.save(update_fields=["is_hidden"])
        self.assertEqual(self._send({"piece": _piece(1, self._moments())}).json()["piece"]["code"], "event_closed")
        self.comp.is_hidden = False
        self.comp.save(update_fields=["is_hidden"])
        self.tracking.enabled = False
        self.tracking.save(update_fields=["enabled"])
        self.assertEqual(self._send({"piece": _piece(1, self._moments())}).json()["piece"]["code"], "tracking_off")
        self.assertFalse(Piece.objects.exists())

    def test_a_full_disk_and_a_busy_track_make_a_piece_wait(self):
        with mock.patch("tracking.exchange.has_room", return_value=False):
            self.assertEqual(self._send({"piece": _piece(1, self._moments())}).json()["piece"]["code"], "disk_full")
        with mock.patch("tracking.exchange._locked", side_effect=OperationalError):
            resp = self._send({"now": {"t": self.now, "lat": 0, "lon": 0}, "piece": _piece(1, self._moments())})
            self.assertEqual(resp.json()["piece"]["code"], "busy")
            self.assertFalse(self._send({"finished": {"pieces": 1}}).json()["finished"])
        self.assertFalse(Piece.objects.exists())

    def test_the_recording_is_whole_once_every_piece_up_to_its_word_is_settled(self):
        self._send({"piece": _piece(1, self._moments())})
        data = self._send({"piece": _piece(2, self._moments(start=self.now + 10_000)), "finished": {"pieces": 3}})
        self.assertEqual((data.json()["finished"], data.json()["whole"]), (True, False))
        data = self._send({"piece": _piece(3, self._moments(start=self.now + 20_000))}).json()
        self.assertEqual((data["finished"], data["whole"]), (True, True))
        data = self._send({"piece": _piece(4, self._moments(start=self.now + 30_000))}).json()
        self.assertEqual((data["finished"], data["whole"]), (False, False))  # the recording goes on

    def test_a_recordings_word_past_what_is_kept_is_ignored_and_a_huge_one_is_counted_not_spelled_out(self):
        self._send({"piece": _piece(1, self._moments())})
        past = 2**31  # one past the database's column: a save would fail the whole exchange
        data = self._send({"finished": {"pieces": past}})
        self.assertEqual((data.status_code, data.json()["finished"]), (200, False))
        late = self._send({"piece": _piece(past, self._moments(start=self.now + 10_000))}).json()["piece"]
        self.assertEqual((late["result"], late["code"]), ("refused", "malformed"))
        # two thousand million pieces told: the answer counts what is held, never builds every number up to it
        data = self._send({"finished": {"pieces": 2_000_000_000}}).json()
        self.assertEqual((data["finished"], data["whole"]), (True, False))

    def test_a_moment_past_the_year_9999_is_refused_or_ignored_never_a_failure(self):
        beyond = 253_402_300_800_000  # 10000-01-01: no moment can be read from it
        data = self._send({"piece": _piece(1, [beyond])})
        self.assertEqual(data.status_code, 200)
        self.assertEqual(data.json()["piece"]["code"], "malformed")
        data = self._send(
            {"now": {"t": beyond, "lat": 43_238_900, "lon": 76_945_600}, "help": {"id": "x", "t": beyond}}
        )
        self.assertEqual((data.status_code, data.json().get("help")), (200, None))
        self.assertFalse(HelpCall.objects.exists())
        far = 10**400  # a place no float holds
        data = self._send({"now": {"t": self.now, "lat": far, "lon": 0}, "help": {"id": "y", "t": self.now}})
        self.assertEqual(data.status_code, 200)
        self.assertIsNone(HelpCall.objects.get().lat)

    def test_the_newest_position_is_kept_inside_the_days_until_a_piece_covers_it(self):
        now = {"t": self.now + 1000, "clock": self.now, "lat": 43_238_900, "lon": 76_945_600, "acc": 6, "battery": 70}
        self._send({"now": now})
        track = Track.objects.get()
        self.assertEqual([p["t"] for p in track.ahead], [self.now + 1000])
        self.assertIsNotNone(track.newest_at)
        self._send({"piece": _piece(1, self._moments())})
        self.assertEqual(Track.objects.get().ahead, [])
        far = now | {"t": _ms(timezone.now() + datetime.timedelta(days=4))}
        self._send({"now": far})
        self.assertEqual(Track.objects.get().ahead, [])

    def test_a_position_from_a_phones_clock_ahead_of_the_sites_is_not_the_riders_newest(self):
        """Inside the event's days, but ten minutes ahead of the site's clock: neither the newest position nor a
        call's place, which a true fix after it could then never replace."""
        ahead = {"t": _ms(timezone.now() + datetime.timedelta(minutes=10)), "lat": 43_238_900, "lon": 76_945_600}
        self._send({"now": ahead, "help": {"id": "z", "t": self.now}})
        track = Track.objects.get()
        self.assertEqual((track.ahead, track.newest_at), ([], None))
        self.assertIsNone(HelpCall.objects.get().place_at)
        true = {"t": _ms(timezone.now()), "lat": 43_239_000, "lon": 76_945_600}
        self._send({"now": true, "help": {"id": "z", "t": self.now}})
        self.assertEqual(round(HelpCall.objects.get().lat * 1e6), 43_239_000)

    def test_a_request_too_large_unreadable_or_of_another_version_is_400(self):
        self.assertEqual(self._send({"pad": "x" * 17_000}).status_code, 400)
        self.assertEqual(self._send({"v": 2}).status_code, 400)
        bad = self.client.post(
            "/api/v1/tracker/exchange",
            b"\x1f\x8bnot gzip",
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secret}",
            HTTP_CONTENT_ENCODING="gzip",
        )
        self.assertEqual(bad.status_code, 400)
        big = gzip.compress(json.dumps({"v": 1, "pad": "x" * 70_000}).encode())
        self.assertLess(len(big), 16 * 1024)
        resp = self.client.post(
            "/api/v1/tracker/exchange",
            big,
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secret}",
            HTTP_CONTENT_ENCODING="gzip",
        )
        self.assertEqual(resp.status_code, 400)

    def test_a_rejected_entry_is_403_and_a_key_taken_back_401(self):
        self.entry.is_rejected = True
        self.entry.save(update_fields=["is_rejected"])
        self.assertEqual(self._send({}).status_code, 403)
        keys.revoke(self.key)
        self.assertEqual(self._send({}).status_code, 401)

    def test_a_keys_allowance_refuses_past_it_but_never_a_call_for_help(self):
        exchange.allowance.BURST = 2  # this test's own allowance (setUp): two requests at once
        exchange.allowance._buckets.clear()
        self.assertEqual([self._send({}).status_code for _ in range(3)], [200, 200, 429])
        self.assertEqual(self._send({"help": {"id": "c0ffee01", "t": self.now}}).status_code, 200)
        # an empty or broken call is no call: refused past the allowance as any other request
        self.assertEqual([self._send({"help": h}).status_code for h in (None, {}, {"id": "x"})], [429, 429, 429])

    def test_the_state_says_the_event_and_what_is_held(self):
        self._send({"piece": _piece(1, self._moments())})
        resp = self.client.get("/api/v1/tracker/state", HTTP_AUTHORIZATION=f"Bearer {self.secret}")
        data = resp.json()
        self.assertEqual((data["event"]["id"], data["held"], data["whole"]), (self.comp.pk, [[1, 1]], False))


class FirstContactRaceTest(TransactionTestCase):
    def test_a_call_for_help_racing_another_request_of_the_phones_first_contact_is_still_taken(self):
        comp = _competition(submitted_by=_user("org", role=User.Role.ORGANIZER), date_start=timezone.localdate())
        tracking = EventTracking.objects.create(competition=comp, enabled=True)
        rider = _user("rider")
        entry = _registration(comp, user=rider)
        _secret, key = keys.exchange(keys.issue_code(rider, entry), PHONE)
        track = Track.objects.create(tracking=tracking, registration=entry, user=rider)
        made = threading.Event()

        def other_request():
            try:
                with transaction.atomic():
                    TrackSource.objects.create(track=track, source=SOURCE, kind=SourceKind.PHONE, key=key, rank=0)
                    made.set()
                    time.sleep(0.5)  # the call's lookup misses this row, and its insert waits on it
            finally:
                connections.close_all()

        thread = threading.Thread(target=other_request)
        thread.start()
        try:
            self.assertTrue(made.wait(5))
            answer = exchange.take_help(key, tracking, {"id": "c0ffee01", "t": _ms(timezone.now())}, None)
        finally:
            thread.join(10)
        self.assertTrue(answer and answer["received"])
        self.assertEqual(TrackSource.objects.count(), 1)
