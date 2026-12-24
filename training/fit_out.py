"""A workout as a FIT workout file a bike computer loads (FR-712-015), written with the FIT writer the site already
has (``trainer/fit.py``), keeping what the form holds as training_plan_generator's FIT writer keeps it.

Each step goes as it is: a share of FTP as a share (the profile's power target 0-1000 is a per cent of FTP), watts as
watts (1000 more), a range as its bottom and top, a heart rate in beats a minute (100 more), a step of metres by its
distance and an open one until the rider's lap press; its part (warm-up, interval, rest, cool-down) as its intensity and
its name as the step's name. A step keeps two targets, power before heart rate before cadence. A ramp, which a FIT step
cannot hold, goes as one step a minute, each at the ramp's power in the middle of its minute, a last shorter step for
what is left. A gear step goes free with its cadence and its gear in the step's notes. Blocks are laid out.
"""

from __future__ import annotations

from datetime import UTC, datetime

from django.utils.translation import gettext as _

from trainer.fit import ENUM, FILE_ID, UINT16, UINT32, UINT32Z, _stamp, _Writer

from . import steps as workout_steps

WORKOUT, WORKOUT_STEP = 26, 27
_WORKOUT_FILE, _DEVELOPMENT, _CYCLING = 5, 255, 2
_TIME, _DISTANCE, _OPEN_DURATION = 0, 1, 5  # duration_type: milliseconds, centimetres, until the lap press
_HEART_RATE, _OPEN, _CADENCE, _POWER = 1, 2, 3, 4  # target_type
_ACTIVE = 0  # intensity of a step with no part said
_INTENSITY = {"warmup": 2, "cooldown": 3, "interval": 5, "rest": 1}
_WATTS_OFFSET, _BPM_OFFSET = 1000, 100
#: the longest string the file keeps, in bytes (a FIT string field holds 255 with its end)
STRING_BYTES = 254


def _string(text: str) -> tuple[tuple, bytes]:
    data = " ".join(text.split()).encode("utf-8")[:STRING_BYTES]
    while data:
        try:
            data.decode("utf-8")
            break
        except UnicodeDecodeError:
            data = data[:-1]  # never a letter cut in half
    return (0x07, f"{len(data) + 1}s", 0), data


def _power(target: dict, key: str = "") -> int:
    if f"pct{key}" in target:
        return round(target[f"pct{key}"])
    return round(target[f"w{key}"]) + _WATTS_OFFSET


class FitRefusedError(ValueError):
    """A workout that cannot be written as a FIT workout file, saying why."""


def _ramp_ends(step: dict, ftp: int | None) -> tuple[str, float, float]:
    """A ramp's unit and its two ends in it: one in watts and one in a share is laid out in watts with the FTP."""
    start, end = step["from"], step["to"]
    for key in ("w", "pct"):
        if key in start and key in end:
            return key, start[key], end[key]
    if ftp is None:
        raise FitRefusedError(_("A ramp from watts to a share of FTP, and no FTP to turn the share into watts"))
    watts = [t["w"] if "w" in t else t["pct"] * ftp / 100 for t in (start, end)]
    return "w", watts[0], watts[1]


def _ramp_minutes(step: dict, ftp: int | None) -> list[tuple[float, dict]]:
    """A ramp as one-minute steps (seconds, target), each at the ramp's power in the middle of its minute."""
    total, out, at = step["min"] * 60, [], 0.0
    key, low, high = _ramp_ends(step, ftp)
    while at < total - 1e-6:
        length = min(60.0, total - at)
        middle = (at + length / 2) / total
        out.append((length, {key: low + (high - low) * middle}))
        at += length
    return out


def _targets(step: dict, power: tuple[int, int] | None) -> list[tuple[int, int, int]]:
    """The step's targets (type, low, high), power before heart rate before cadence, two at most."""
    found = []
    if power:
        found.append((_POWER, *power))
    if step.get("hr"):
        found.append((_HEART_RATE, step["hr"] + _BPM_OFFSET, step.get("hr_hi", step["hr"]) + _BPM_OFFSET))
    if step.get("cad"):
        found.append((_CADENCE, step["cad"], step.get("cad_hi", step["cad"])))
    return found[:2]


def _rows(step: dict, ftp: int | None) -> list[dict]:
    """The FIT steps of one step: a ramp's one a minute, else one."""
    kind = step["kind"]
    parts: list[tuple[float, tuple[int, int] | None]]
    if kind == "ramp":
        parts = [(seconds, (_power(m), _power(m))) for seconds, m in _ramp_minutes(step, ftp)]
    elif kind == "power":
        top = "_hi" if "w_hi" in step or "pct_hi" in step else ""
        parts = [(step.get("min", 0) * 60, (_power(step), _power(step, top)))]
    else:
        parts = [(step.get("min", 0) * 60, None)]
    return [
        {
            "seconds": seconds if "min" in step else None,
            "dist_m": step.get("dist_m"),
            "targets": _targets(step, power),
            "intensity": _INTENSITY.get(step.get("role", ""), _ACTIVE),
            "name": step.get("name", ""),
            "notes": f"{step['f']}x{step['r']}" if kind == "gear" else "",
        }
        for seconds, power in parts
    ]


def _fields(index: int, row: dict) -> list[tuple[int, tuple, object]]:
    if row["seconds"] is not None:
        duration = [(1, ENUM, _TIME), (2, UINT32, round(row["seconds"] * 1000))]
    elif row["dist_m"] is not None:
        duration = [(1, ENUM, _DISTANCE), (2, UINT32, round(row["dist_m"] * 100))]
    else:
        duration = [(1, ENUM, _OPEN_DURATION)]
    fields: list[tuple[int, tuple, object]] = [(254, UINT16, index), *duration, (7, ENUM, row["intensity"])]
    targets = row["targets"] or [(_OPEN, None, None)]
    for (type_field, value, low, high), target in zip(((3, 4, 5, 6), (19, 20, 21, 22)), targets, strict=False):
        target_type, bottom, top = target
        fields += [(type_field, ENUM, target_type), (value, UINT32, 0 if target_type != _OPEN else None)]
        fields += [(low, UINT32, bottom), (high, UINT32, top)]
    for number, text in ((0, row["name"]), (8, row["notes"])):
        if text.strip():
            kind, data = _string(text)
            fields.append((number, kind, data))
    return fields


def fit(name: str, steps: list, ftp: int | None = None) -> bytes:
    """The workout as FIT workout file bytes; ``ftp`` lays a ramp from watts to a share of it out in watts."""
    rows = [row for step in workout_steps.flatten(steps) for row in _rows(step, ftp)]
    out = _Writer()
    now = _stamp(datetime.now(UTC))
    out.message(
        FILE_ID,
        [(0, ENUM, _WORKOUT_FILE), (1, UINT16, _DEVELOPMENT), (2, UINT16, 1), (3, UINT32Z, 1), (4, UINT32, now)],
    )
    name_kind, name_data = _string(name)
    out.message(WORKOUT, [(4, ENUM, _CYCLING), (6, UINT16, len(rows)), (8, name_kind, name_data)])
    for index, row in enumerate(rows):
        out.message(WORKOUT_STEP, _fields(index, row))
    return out.file()
