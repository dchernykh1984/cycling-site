"""A piece on the wire (issue #447, research R4): its columns summed from differences, what makes it unreadable,
and the ranges an answer names."""

import pytest

from tests.test_tracking_exchange import SOURCE, _piece
from tracking import pieces


def test_a_pieces_columns_are_summed_from_their_differences():
    found = pieces.positions(_piece(1, [1_000_000, 1_001_000, 1_002_500]))
    assert [p.t for p in found] == [1_000_000, 1_001_000, 1_002_500]
    assert [p.lat for p in found] == [43_238_900, 43_238_910, 43_238_920]
    assert pieces.number(_piece(7, [1])) == (SOURCE, 7)


@pytest.mark.parametrize(
    "change",
    [
        {"count": 0},
        {"count": 601},
        {"lat": [True, 0, 0]},
        {"lat": [91_000_000, 0, 0]},
        {"flags": [0, 0]},
        {"speed": "83"},
    ],
)
def test_what_the_site_cannot_read(change):
    with pytest.raises(pieces.MalformedError):
        pieces.positions(_piece(1, [1000, 2000, 3000]) | change)


@pytest.mark.parametrize("change", [{"seq": 0}, {"seq": "1"}, {"source": ""}, {"source": None}])
def test_a_piece_without_its_number_cannot_be_kept_even_as_refused(change):
    with pytest.raises(pieces.MalformedError):
        pieces.number(_piece(1, [1000]) | change)


def test_numbers_come_as_ranges():
    assert pieces.ranges([9, 1, 2, 3, 12, 10, 11, 7, 3]) == [[1, 3], [7, 7], [9, 12]]
    assert pieces.ranges([]) == []


def test_the_same_content_sums_the_same_whatever_its_order():
    piece = _piece(1, [1000, 2000])
    assert pieces.checksum(piece) == pieces.checksum(dict(reversed(piece.items())))
