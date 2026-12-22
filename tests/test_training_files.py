"""A workout as .zwo and .fit (FR-712-015): the .zwo reads back to the same steps with the site's own reader."""

import struct

import pytest

from trainer import zwo as zwo_reader
from trainer.fit import _crc
from training import steps as workout_steps
from training.fit_out import FitRefusedError, fit
from training.zwo_out import ZwoRefusedError, zwo

SHARES = [
    {"kind": "ramp", "min": 10, "from": {"pct": 50}, "to": {"pct": 75}},
    {
        "kind": "repeat",
        "times": 3,
        "steps": [
            {"kind": "power", "min": 3, "pct": 105, "cad": 95, "cues": [{"at_s": 0, "text": "Go"}]},
            {"kind": "power", "min": 2, "pct": 55},
        ],
    },
    {"kind": "free", "min": 5},
]
MIXED = [{"kind": "power", "min": 5, "w": 150}, {"kind": "power", "min": 3, "pct": 100}]
RAMP_TEST = [{"kind": "power", "min": 1, "w": 100 + 20 * k} for k in range(30)]


def _read_back(data, ftp):
    return [(s["duration_s"], s["power_w"], s["power_end_w"]) for s in zwo_reader.parse(data, ftp)["steps"]]


def _ours(steps, ftp):
    return [(round(s["min"] * 60), s.get("w"), s.get("w2")) for s in workout_steps.expand(steps, ftp)["steps"]]


def test_a_workout_in_shares_reads_back_to_the_same_steps_and_cues():
    data = zwo("Threshold", SHARES, ftp=None)
    assert b"ftpOverride" not in data
    assert _read_back(data, 250) == _ours(SHARES, 250)
    assert [c["at_s"] for c in zwo_reader.parse(data, 250)["cues"]] == [600, 900, 1200]


def test_watts_and_shares_go_in_watts_under_the_member_s_ftp_and_refuse_without_one():
    data = zwo("Mixed", MIXED, ftp=250)
    assert b"<ftpOverride>250</ftpOverride>" in data and _read_back(data, None) == _ours(MIXED, 250)
    with pytest.raises(ZwoRefusedError):
        zwo("Mixed", MIXED, ftp=None)


def test_a_workout_all_in_watts_needs_no_ftp():
    assert _read_back(zwo("Ramp test", RAMP_TEST, ftp=None), None) == _ours(RAMP_TEST, None)


def test_a_cue_past_the_length_written_stays_inside_its_step():
    # (review) an open step is written as 300 s: its cue at 400 s, and a step's cue at its very last second, fell into
    # the step after it when read back
    steps = [
        {"kind": "free", "open": True, "cues": [{"at_s": 400, "text": "Drink"}]},
        {"kind": "free", "min": 1, "cues": [{"at_s": 60, "text": "Next"}]},
        {"kind": "free", "min": 1},
    ]
    assert zwo_reader.parse(zwo("Cues", steps, ftp=None), None)["cues"] == [
        {"at_s": 299, "text": "Drink"},
        {"at_s": 359, "text": "Next"},
    ]


def test_a_gear_step_goes_free_with_its_cadence_and_its_gear_said():
    data = zwo("Gears", [{"kind": "gear", "min": 5, "f": 1, "r": 3, "cad": 85}], ftp=None)
    parsed = zwo_reader.parse(data, None)
    assert parsed["steps"][0]["power_w"] is None and parsed["steps"][0]["cadence_rpm"] == 85
    assert parsed["cues"] == [{"at_s": 0, "text": "1x3"}]


def _fit_steps(data):
    """The workout_step messages' (duration ms, target type, low, high) of a file the site's FIT writer made."""
    return [(v.get(2), v[3], v.get(5), v.get(6)) for v in _fit_messages(data)]


def _fit_messages(data):
    """The workout_step messages of a file the site's FIT writer made, each as its fields' values by number."""
    assert data[8:12] == b".FIT" and struct.unpack("<H", data[-2:])[0] == _crc(data[:-2])
    body, at, shapes, steps = data[14:-2], 0, {}, []
    while at < len(body):
        head = body[at]
        at += 1
        if head & 0x40:
            number, count = struct.unpack("<HB", body[at + 2 : at + 5])
            fields = [tuple(body[at + 5 + 3 * k : at + 8 + 3 * k]) for k in range(count)]
            shapes[head & 0x0F] = (number, fields)
            at += 5 + 3 * count
            continue
        number, fields = shapes[head & 0x0F]
        values = {}
        for num, size, _base in fields:
            raw = body[at : at + size]
            values[num] = int.from_bytes(raw, "little") if size in (1, 2, 4) else raw
            at += size
        if number == 27:
            steps.append(values)
    return steps


def test_the_fit_file_keeps_shares_as_shares_watts_as_watts_and_a_ramp_a_step_a_minute():
    rows = _fit_steps(fit("Mixed", [*MIXED, {"kind": "ramp", "min": 2.5, "from": {"w": 100}, "to": {"w": 200}}]))
    assert rows[0] == (300000, 4, 1150, 1150) and rows[1] == (180000, 4, 100, 100)
    assert [r[0] for r in rows[2:]] == [60000, 60000, 30000]
    assert [r[2] for r in rows[2:]] == [
        1000 + 120,
        1000 + 160,
        1000 + 190,
    ]  # 30 s, 90 s and 135 s of 150: 0.2, 0.6, 0.9 of the way


def test_the_fit_file_lays_out_blocks_and_gives_a_free_step_its_cadence():
    rows = _fit_steps(
        fit("Gears", [{"kind": "repeat", "times": 2, "steps": [{"kind": "gear", "min": 1, "f": 1, "r": 3, "cad": 85}]}])
    )
    assert rows == [(60000, 3, 85, 85), (60000, 3, 85, 85)]


# As training_plan_generator keeps them (the maintainer, 2026-12-22)
GENERATOR_LIKE = [
    {"kind": "power", "min": 10, "w": 130, "w_hi": 170, "role": "warmup", "name": "Easy spin"},
    {"kind": "power", "dist_m": 1000, "w": 200, "w_hi": 240, "role": "interval", "name": "1 km build"},
    {"kind": "power", "min": 8, "w": 260, "w_hi": 300, "cad": 88, "cad_hi": 92, "hr": 155, "hr_hi": 165},
    {"kind": "free", "open": True, "hr": 110, "hr_hi": 130, "role": "rest", "name": "Active recovery"},
    {"kind": "power", "min": 5, "w": 90, "w_hi": 120, "role": "cooldown"},
]


def test_the_fit_file_keeps_parts_names_ranges_heart_rate_metres_and_open_steps():
    warm, build, effort, rest, cool = _fit_messages(fit("3x8", GENERATOR_LIKE))
    assert warm[7] == 2 and warm[0].rstrip(b"\0") == b"Easy spin" and (warm[5], warm[6]) == (1130, 1170)
    assert (build[1], build[2], build[7]) == (1, 100000, 5)  # 1000 m in centimetres; an interval
    # two targets at most, power before heart rate before cadence
    assert (effort[3], effort[5], effort[6], effort[19], effort[21], effort[22]) == (4, 1260, 1300, 1, 255, 265)
    assert effort[7] == 0  # no part said: active
    assert rest[1] == 5 and 2 not in rest and (rest[3], rest[5], rest[6]) == (1, 210, 230) and rest[7] == 1
    assert cool[7] == 3


def test_the_zwo_holds_a_range_s_middle_an_untimed_step_as_five_minutes_and_says_the_name_and_heart_rate():
    data = zwo("3x8", GENERATOR_LIKE, ftp=None)
    text = data.decode()
    assert '<Warmup Duration="600" PowerLow="1.5" PowerHigh="1.5"' in text  # 150 W of the file's own 100
    assert '<SteadyState Duration="300" Power="2.2"' in text  # the 1000 m step, its range's middle
    assert 'Cadence="90"' in text and 'message="HR 155-165 bpm"' in text
    assert '<FreeRide Duration="300"' in text and 'message="Active recovery - HR 110-130 bpm"' in text
    parsed = zwo_reader.parse(data, None)  # and the site's own reader takes it
    assert [s["duration_s"] for s in parsed["steps"]] == [600, 300, 480, 300, 300]
    assert parsed["steps"][0]["power_w"] == 150 and parsed["steps"][4]["power_w"] == 105


def test_a_ramp_from_watts_to_a_share_rides_in_watts_with_the_ftp_and_is_refused_without_one():
    """A ramp from 150 W to 90% of FTP went to the head unit as 150% to 90% (review, cycle 1)."""
    mixed = [{"kind": "ramp", "min": 2, "from": {"w": 150}, "to": {"pct": 90}}]
    rows = _fit_steps(fit("Mixed", mixed, ftp=250))
    assert [r[2] for r in rows] == [1000 + 169, 1000 + 206]  # 150 W to 225 W, each minute at its middle
    with pytest.raises(FitRefusedError):
        fit("Mixed", mixed)
