"""A workout as a FIT workout file a bike computer loads (FR-712-015), written with the FIT writer the site already
has (``trainer/fit.py``).

Each step goes as it is: a share of FTP as a share (the profile's power target 0-1000 is a per cent of FTP), watts as
watts (1000 more), so the device rides the shares with its own FTP. A ramp, which a FIT step cannot hold, goes as one
step a minute, each at the ramp's power in the middle of its minute, a last shorter step for what is left. A free step
has an open target, or its cadence; a gear step goes free with its cadence and its gear in the step's notes. Blocks are
laid out.
"""

from __future__ import annotations

from datetime import UTC, datetime

from trainer.fit import ENUM, FILE_ID, UINT16, UINT32, UINT32Z, _stamp, _Writer

from . import steps as workout_steps

WORKOUT, WORKOUT_STEP = 26, 27
_WORKOUT_FILE, _DEVELOPMENT, _CYCLING = 5, 255, 2
_TIME = 0  # duration_type: time, in milliseconds
_OPEN, _CADENCE, _POWER = 2, 3, 4  # target_type
_ACTIVE = 0  # intensity
_WATTS_OFFSET = 1000
#: the longest name and notes the file keeps, in bytes
NAME_BYTES, NOTES_BYTES = 32, 32


def _string(text: str, size: int) -> tuple[tuple, bytes]:
    data = text.encode("utf-8")[: size - 1]
    while data:
        try:
            data.decode("utf-8")
            break
        except UnicodeDecodeError:
            data = data[:-1]  # never a letter cut in half
    return (0x07, f"{size}s", 0), data


def _power(target: dict) -> int:
    return round(target["pct"]) if "pct" in target else round(target["w"]) + _WATTS_OFFSET


def _ramp_minutes(step: dict) -> list[tuple[float, dict]]:
    """A ramp as one-minute steps (seconds, target), each at the ramp's power in the middle of its minute."""
    total, out, at = step["min"] * 60, [], 0.0
    start, end = step["from"], step["to"]
    key = "w" if "w" in start and "w" in end else None
    while at < total - 1e-6:
        length = min(60.0, total - at)
        middle = (at + length / 2) / total
        if key:
            out.append((length, {"w": start["w"] + (end["w"] - start["w"]) * middle}))
        else:  # a share at either end: shares all along (a ramp from watts to a share keeps shares where it can)
            low = start.get("pct", start.get("w"))
            high = end.get("pct", end.get("w"))
            out.append((length, {"pct": low + (high - low) * middle}))
        at += length
    return out


def fit(name: str, steps: list) -> bytes:
    """The workout as FIT workout file bytes."""
    rows: list[tuple[float, int, int | None, int | None, str]] = []  # seconds, target type, low, high, notes
    for step in workout_steps.flatten(steps):
        cad, step_kind = step.get("cad"), step["kind"]
        if step_kind == "power":
            value = _power({k: step[k] for k in ("w", "pct") if k in step})
            rows.append((step["min"] * 60, _POWER, value, value, ""))
        elif step_kind == "ramp":
            for seconds, minute in _ramp_minutes(step):
                value = _power(minute)
                rows.append((seconds, _POWER, value, value, ""))
        else:
            notes = f"{step['f']}x{step['r']}" if step_kind == "gear" else ""
            rows.append((step["min"] * 60, _CADENCE if cad else _OPEN, cad, cad, notes))
    out = _Writer()
    now = _stamp(datetime.now(UTC))
    out.message(
        FILE_ID,
        [(0, ENUM, _WORKOUT_FILE), (1, UINT16, _DEVELOPMENT), (2, UINT16, 1), (3, UINT32Z, 1), (4, UINT32, now)],
    )
    name_kind, name_data = _string(name, NAME_BYTES)
    out.message(WORKOUT, [(4, ENUM, _CYCLING), (6, UINT16, len(rows)), (8, name_kind, name_data)])
    for index, (seconds, target_type, low, high, notes) in enumerate(rows):
        fields: list[tuple[int, tuple, object]] = [
            (254, UINT16, index),
            (1, ENUM, _TIME),
            (2, UINT32, round(seconds * 1000)),
            (3, ENUM, target_type),
            (4, UINT32, 0 if target_type != _OPEN else None),
            (5, UINT32, low),
            (6, UINT32, high),
            (7, ENUM, _ACTIVE),
        ]
        if notes:
            note_kind, note = _string(notes, NOTES_BYTES)
            fields.append((8, note_kind, note))
        out.message(WORKOUT_STEP, fields)
    return out.file()
