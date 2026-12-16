"""A track's gate crossings (issue #447, research R5, R6): found inside a piece and across its seams whatever order
the pieces come in, never across a break or a hole; one of a passing counts; the timing points marked changed."""

import datetime
import itertools
import json

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from api.tests import _competition, _registration, _user
from tracking import keys
from tracking.models import Crossing, EventTracking, Gate, GateKind, StreamChange

PHONE = "0123456789abcdef0123456789abcdef"
OTHER_PHONE = "fedcba9876543210fedcba9876543210"
LON = 76_945_600
# a finish line across a road running north, at latitude 43.239000
LINE_LAT = 43_239_000


def _piece(seq, rows, source=PHONE[:12]):
    """A piece of (seconds from now, millionths of latitude, flags) positions on the road."""

    def column(values):
        return [values[0]] + [b - a for a, b in itertools.pairwise(values)]

    base = int(timezone.now().timestamp() * 1000)
    ts = [base + 1000 * s for s, _lat, _flags in rows]
    return {
        "seq": seq,
        "source": source,
        "count": len(rows),
        "t": column(ts),
        "clock": column(ts),
        "lat": column([lat for _s, lat, _f in rows]),
        "lon": column([LON] * len(rows)),
        "acc": column([5] * len(rows)),
        "speed": column([80] * len(rows)),
        "battery": column([70] * len(rows)),
        "flags": column([flags for _s, _lat, flags in rows]),
    }


SOUTH = [(0, LINE_LAT - 200, 0), (1, LINE_LAT - 100, 0)]
NORTH = [(2, LINE_LAT + 100, 0), (3, LINE_LAT + 200, 0)]


class TrackedRiderCase(TestCase):
    """An event with timing by tracks on, a finish line across its road, a rider with two phones."""

    def setUp(self):
        self.comp = _competition(submitted_by=_user("org", role=User.Role.ORGANIZER), date_start=timezone.localdate())
        self.tracking = EventTracking.objects.create(competition=self.comp, enabled=True)
        self.gate = Gate.objects.create(
            tracking=self.tracking,
            kind=GateKind.LINE_EITHER,
            a_lat=LINE_LAT / 1e6,
            a_lon=(LON - 500) / 1e6,
            b_lat=LINE_LAT / 1e6,
            b_lon=(LON + 500) / 1e6,
            point=0,
        )
        self.rider = _user("rider")
        self.entry = _registration(self.comp, user=self.rider)
        self.secrets = {}
        for phone in (PHONE, OTHER_PHONE):
            secret, _key = keys.exchange(keys.issue_code(self.rider, self.entry), phone)
            self.secrets[phone] = secret

    def _send(self, piece, phone=PHONE):
        piece = piece | {"source": phone[:12]}
        resp = self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, "piece": piece}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[phone]}",
        )
        self.assertEqual(resp.json()["piece"]["result"], "kept", resp.content)

    def _counted(self):
        return list(Crossing.objects.filter(counted=True).values_list("forward", flat=True))


class CrossingsTest(TrackedRiderCase):
    def test_a_piece_across_the_line_crosses_it_once_and_marks_its_point(self):
        self._send(_piece(1, SOUTH + NORTH))
        crossing = Crossing.objects.get()
        self.assertTrue(crossing.counted)
        self.assertFalse(crossing.forward)  # north over a west->east line: from its right to its left
        self.assertEqual(list(StreamChange.objects.values_list("point", flat=True)), [0])

    def test_a_seam_is_checked_once_both_pieces_are_held_whatever_their_order(self):
        for order in ((1, 2), (2, 1)):
            with self.subTest(order=order):
                Crossing.objects.all().delete()
                self.entry.tracks.all().delete()
                pieces = {1: _piece(1, SOUTH), 2: _piece(2, NORTH)}
                for seq in order:
                    self._send(pieces[seq])
                self.assertEqual(Crossing.objects.count(), 1)

    def test_nothing_is_found_across_a_break_or_a_hole(self):
        broken = [(2, LINE_LAT + 100, 2), (3, LINE_LAT + 200, 0)]  # its first position after a break
        self._send(_piece(1, SOUTH))
        self._send(_piece(2, broken))
        self._send(_piece(4, NORTH))  # piece 3 missing: a hole
        self.assertFalse(Crossing.objects.exists())

    def test_to_and_fro_within_the_pause_is_one_passing(self):
        back = [(4, LINE_LAT - 100, 0), (5, LINE_LAT - 200, 0)]
        self._send(_piece(1, SOUTH + NORTH + back))
        self.assertEqual(Crossing.objects.count(), 2)
        self.assertEqual(self._counted(), [False])  # the first of the passing counts
        later = [(100, LINE_LAT + 100, 0), (101, LINE_LAT + 200, 0)]
        self._send(_piece(2, later))
        self.assertEqual(len(self._counted()), 2)  # past the pause: a passing of its own

    def test_a_line_passed_either_way_as_two_points_counts_a_way_back_made_within_the_pause(self):
        self.gate.point_back = 5
        self.gate.save(update_fields=["point_back"])
        back = [(4, LINE_LAT - 100, 0), (5, LINE_LAT - 200, 0)]  # a turn just past the line, back within the pause
        self._send(_piece(1, SOUTH + NORTH + back))
        self.assertEqual(sorted(self._counted()), [False, True])  # each point's passing its own

    def test_of_two_phones_the_first_seen_counts(self):
        self._send(_piece(1, SOUTH + NORTH, source=OTHER_PHONE[:12]), phone=OTHER_PHONE)
        self._send(_piece(1, [(0, LINE_LAT - 200, 0), (1, LINE_LAT - 90, 0), (2, LINE_LAT + 100, 0)]))
        counted = Crossing.objects.get(counted=True)
        self.assertEqual(counted.source.source, OTHER_PHONE[:12])

    def test_a_one_way_line_counts_its_way_and_a_way_back_has_its_own_point(self):
        self.gate.kind = GateKind.LINE_ONE_WAY
        self.gate.save(update_fields=["kind"])
        self._send(_piece(1, SOUTH + NORTH))  # its wrong way
        self.assertFalse(Crossing.objects.exists())
        self.gate.kind, self.gate.point_back = GateKind.LINE_EITHER, 5
        self.gate.save(update_fields=["kind", "point_back"])
        self._send(_piece(2, [(10, LINE_LAT + 300, 0), (11, LINE_LAT + 100, 0), (12, LINE_LAT - 100, 0)]))  # south
        self.assertEqual(list(StreamChange.objects.values_list("point", flat=True)), [0])
        self._send(_piece(3, [(100, LINE_LAT - 100, 0), (101, LINE_LAT + 100, 0)]))  # north, its way back
        self.assertEqual(set(StreamChange.objects.values_list("point", flat=True)), {0, 5})

    def test_a_crossing_outside_the_events_days_is_not_counted(self):
        self.comp.date_start = timezone.localdate() + datetime.timedelta(days=10)
        self.comp.save(update_fields=["date_start"])
        resp = self.client.post(
            "/api/v1/tracker/exchange",
            json.dumps({"v": 1, "piece": _piece(1, SOUTH + NORTH)}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {self.secrets[PHONE]}",
        )
        self.assertEqual(resp.json()["piece"]["code"], "outside_days")
        self.assertFalse(Crossing.objects.exists())
