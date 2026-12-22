"""A workout as .zwo and .fit (FR-712-015): the .zwo reads back to the same steps with the site's own reader."""

import struct

import pytest

from trainer import zwo as zwo_reader
from trainer.fit import _crc
from training import steps as workout_steps
from training.fit_out import fit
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


def test_a_gear_step_goes_free_with_its_cadence_and_its_gear_said():
    data = zwo("Gears", [{"kind": "gear", "min": 5, "f": 1, "r": 3, "cad": 85}], ftp=None)
    parsed = zwo_reader.parse(data, None)
    assert parsed["steps"][0]["power_w"] is None and parsed["steps"][0]["cadence_rpm"] == 85
    assert parsed["cues"] == [{"at_s": 0, "text": "1x3"}]


def _fit_steps(data):
    """The workout_step messages' (duration ms, target type, low, high) of a file the site's FIT writer made."""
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
            steps.append((values[2], values[3], values.get(5), values.get(6)))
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
