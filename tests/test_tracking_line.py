"""A track thinned for the maps (issue #447, research R10): a point every 250 m or five minutes and at each break or
hole, appended as pieces come, built again by the thread when a piece came behind the line or a better phone's."""

import pytest

from tests.test_tracking_crossings import LINE_LAT, OTHER_PHONE, TrackedRiderCase, _piece
from tracking import line, recount
from tracking.crossings import Point
from tracking.models import LinePoint, Track


def test_a_point_every_250_metres_or_five_minutes():
    # a position a second, 10 m apart going north: 25 positions make 250 m
    points = [Point(1_000_000 + 1000 * i, 43.0 + i * 0.00009, 76.0, 0) for i in range(100)]
    kept = line.thinned(points, None, gap=False)
    assert [round((p.moment.timestamp() * 1000 - 1_000_000) / 1000) for p in kept] == [0, 25, 50, 75]
    slow = [Point(1_000_000 + 60_000 * i, 43.0, 76.0, 0) for i in range(11)]  # a minute apart, standing
    assert len(line.thinned(slow, None, gap=False)) == 3  # 0, 5 and 10 minutes


def _far(seq, start, count=3):
    """Positions 300 m apart, a second each: every one a point of the line."""
    return _piece(seq, [(start + i, LINE_LAT + 3000 * (start + i), 0) for i in range(count)])


class LineTest(TrackedRiderCase):
    def _line(self):
        return list(LinePoint.objects.order_by("moment").values_list("after_gap", flat=True))

    def test_pieces_in_order_append_one_line(self):
        self._send(_far(1, 0))
        self._send(_far(2, 3))
        self.assertEqual(self._line(), [False] * 6)

    def test_a_hole_starts_the_line_again(self):
        self._send(_far(1, 0))
        self._send(_far(3, 10))
        self.assertEqual(self._line(), [False, False, False, True, False, False])

    def test_a_piece_behind_the_line_has_the_thread_build_it_again(self):
        self._send(_far(1, 0))
        self._send(_far(3, 10))
        self._send(_far(2, 5))
        self.assertTrue(Track.objects.get().line_dirty)
        recount.run_once()
        self.assertFalse(Track.objects.get().line_dirty)
        self.assertEqual(self._line(), [False] * 9)

    def test_the_best_phone_draws_where_it_has_positions(self):
        first_seen = _far(1, 0, 4)
        first_seen["lat"][0] += 100  # its positions 100 millionths of a degree north of the other's
        self._send(first_seen, phone=OTHER_PHONE)  # the phone seen first ranks first
        self._send(_far(1, 0, 4))
        recount.run_once()
        lats = list(LinePoint.objects.order_by("moment").values_list("lat", flat=True))
        expected = [(LINE_LAT + 3000 * i + 100) / 1e6 for i in range(4)]
        self.assertEqual(lats, [pytest.approx(lat) for lat in expected])
