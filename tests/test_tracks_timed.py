"""A rider's file read with each position's moment, for timing by tracks (issue #447, R13)."""

import datetime
from pathlib import Path

import pytest

from calendar_app import tracks
from calendar_app.test_tracks import _fit

EPOCH_1989 = 631_065_600
AT_8 = int(datetime.datetime(2027, 7, 1, 8, 0, tzinfo=datetime.UTC).timestamp() * 1000)


def _write(tmp_path: Path, name: str, data: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(data)
    return path


def test_a_gpx_tracks_positions_come_with_their_moments(tmp_path):
    gpx = (
        b'<?xml version="1.0"?><gpx xmlns="http://www.topografix.com/GPX/1/1"><trk><trkseg>'
        b'<trkpt lat="43.2" lon="76.9"><time>2027-07-01T08:00:00Z</time></trkpt>'
        b'<trkpt lat="43.21" lon="76.91"><time>2027-07-01T08:00:05.500Z</time></trkpt>'
        b'<trkpt lat="43.22" lon="76.92"></trkpt>'
        b"</trkseg></trk></gpx>"
    )
    found = list(tracks.timed_points(_write(tmp_path, "a.gpx", gpx), "gpx"))
    assert [p[0] for p in found] == [AT_8, AT_8 + 5500]  # the one without a time is left out
    assert found[0][1:] == (43.2, 76.9)


def test_a_tcx_activitys_trackpoints_come_with_their_moments(tmp_path):
    tcx = (
        b'<?xml version="1.0"?><TrainingCenterDatabase xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">'
        b"<Activities><Activity><Lap><Track><Trackpoint><Time>2027-07-01T08:00:00Z</Time><Position>"
        b"<LatitudeDegrees>43.2</LatitudeDegrees><LongitudeDegrees>76.9</LongitudeDegrees></Position></Trackpoint>"
        b"</Track></Lap></Activity></Activities></TrainingCenterDatabase>"
    )
    assert list(tracks.timed_points(_write(tmp_path, "a.tcx", tcx), "tcx")) == [(AT_8, 43.2, 76.9)]


@pytest.mark.parametrize("order", ["little", "big"])
def test_a_fit_files_records_come_with_their_moments(tmp_path, order):
    data = _fit([(43.2, 76.9), (43.21, 76.91)], order=order)
    found = list(tracks.timed_points(_write(tmp_path, "a.fit", data), "fit"))
    assert [p[0] for p in found] == [(EPOCH_1989 + 1000) * 1000, (EPOCH_1989 + 1001) * 1000]
    assert found[0][1] == pytest.approx(43.2) and found[0][2] == pytest.approx(76.9)


def test_a_fits_compressed_timestamps_keep_every_position(tmp_path):
    data = _fit([(43.2 + i * 0.001, 76.9) for i in range(6)], compressed=True)
    found = list(tracks.timed_points(_write(tmp_path, "a.fit", data), "fit"))
    assert len(found) == 6 and all(p[0] for p in found)


def test_a_file_without_times_is_not_read_for_them(tmp_path):
    with pytest.raises(ValueError):
        tracks.timed_points(_write(tmp_path, "a.kml", b"<kml/>"), "kml")
