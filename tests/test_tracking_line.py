"""A track thinned for the maps (issue #447, research R10): a point every 250 m or five minutes and at each break or
hole, appended as pieces come, built again by the thread when a piece came behind the line or a better phone's."""

from unittest import mock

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

    def test_a_piece_held_while_the_line_is_built_again_is_not_lost(self):
        """The thread builds the line outside the track's lock: a piece a request holds meanwhile leaves the line to be
        built again next round, its points and its word kept."""
        self._send(_far(1, 0))
        self._send(_far(3, 10))
        self._send(_far(2, 5))
        build = line.best_runs

        def meanwhile(track, *args, **kwargs):
            runs = build(track, *args, **kwargs)
            self._send(_far(4, 15))  # a phone's request, between the reading and the writing
            return runs

        with mock.patch("tracking.line.best_runs", side_effect=meanwhile):
            self.assertFalse(line.rebuild(Track.objects.get()))
        self.assertTrue(Track.objects.get().line_dirty)
        recount.run_once()
        self.assertFalse(Track.objects.get().line_dirty)
        self.assertEqual(self._line(), [False] * 12)

    def test_the_best_phone_draws_where_it_has_positions(self):
        first_seen = _far(1, 0, 4)
        first_seen["lat"][0] += 100  # its positions 100 millionths of a degree north of the other's
        self._send(first_seen, phone=OTHER_PHONE)  # the phone seen first ranks first
        self._send(_far(1, 0, 4))
        recount.run_once()
        lats = list(LinePoint.objects.order_by("moment").values_list("lat", flat=True))
        expected = [(LINE_LAT + 3000 * i + 100) / 1e6 for i in range(4)]
        self.assertEqual(lats, [pytest.approx(lat) for lat in expected])

    def test_a_worse_phone_draws_where_the_better_one_stopped_inside_its_piece(self):
        self._send(_far(1, 0, 4), phone=OTHER_PHONE)  # the better phone: seconds 0-3, then it dies
        rows = [(s, LINE_LAT + 3000 * s, 0) for s in (0, 1, 2, 3, 20, 21, 22)]
        self._send(_piece(1, rows))  # the worse phone's one piece runs on after it
        self.assertTrue(Track.objects.get().line_dirty)
        recount.run_once()
        self.assertEqual(self._line(), [False] * 4 + [True, False, False])
