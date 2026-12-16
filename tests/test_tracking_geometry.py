"""Where a step of a track crosses a gate (issue #447, FR-017, tracking/geometry.py)."""

import pytest

from tracking import geometry

# a gate across a road running north: a->b from west to east, about 80 m long
A, B = (43.0, 76.0), (43.0, 76.001)
SOUTH, NORTH = (42.9995, 76.0005), (43.0005, 76.0005)


def test_a_step_across_the_line_crosses_it_halfway_with_its_direction():
    crossed = geometry.line(A, B, SOUTH, NORTH)
    assert crossed is not None
    assert crossed.fraction == pytest.approx(0.5, abs=1e-6)
    # going north over a west->east line is from its right to its left: not forward
    assert crossed.forward is False
    assert geometry.line(A, B, NORTH, SOUTH).forward is True


def test_a_step_beside_the_line_or_along_it_does_not_cross():
    assert geometry.line(A, B, (42.9995, 76.002), (43.0005, 76.002)) is None  # east of its end
    assert geometry.line(A, B, SOUTH, (42.9996, 76.0005)) is None  # short of it
    assert geometry.line(A, B, (42.9995, 75.999), (42.9995, 76.002)) is None  # along it


def test_a_position_on_the_line_makes_one_crossing_of_two_steps():
    on = (43.0, 76.0005)
    first, second = geometry.line(A, B, SOUTH, on), geometry.line(A, B, on, NORTH)
    assert (first is None) != (second is None)


def test_a_position_exactly_on_the_line_counts_as_on_its_right():
    on = (43.0, 76.0005)
    # touched from its right (the south) and back: no crossing
    assert geometry.line(A, B, SOUTH, on) is None and geometry.line(A, B, on, SOUTH) is None
    # touched from its left and back: a crossing and its way back at the same moment, one passing for the pause
    there, back = geometry.line(A, B, NORTH, on), geometry.line(A, B, on, NORTH)
    assert there is not None and back is not None
    assert (there.fraction, there.forward, back.fraction, back.forward) == (1.0, True, 0.0, False)


def test_a_circle_is_crossed_where_the_step_enters_it():
    centre = (43.0, 76.0)
    entered = geometry.circle(centre, 50, (42.999, 76.0), (43.0, 76.0))
    assert entered is not None and entered.forward
    # 111 m south to the centre: the edge, 50 m out, is at about 55% of the way
    assert entered.fraction == pytest.approx(0.55, abs=0.01)
    assert geometry.circle(centre, 50, (43.0, 76.0), (43.0001, 76.0)) is None  # leaving from inside
    assert geometry.circle(centre, 50, (42.999, 76.001), (43.001, 76.001)) is None  # passing beside it
