"""A workout's steps (FR-712-011, FR-712-012): checked whole on save, and expanded into the steps the virtual ride rides
(js/ride.js Work: ``{w, w2, cad}`` for power, ``{f, r, cad}`` for a gear, with the step's length and its cues).

A step is one of ``power`` (``w`` watts or ``pct`` of FTP, a range up to ``w_hi`` or ``pct_hi``), ``ramp`` (``from``
and ``to``, each ``{"w": ..}`` or ``{"pct": ..}``), ``free``, ``gear`` (``f`` and ``r``, the chainring and sprocket
numbers) -- or ``repeat``, ``times`` over its ``steps``, one level deep. A step lasts ``min`` minutes, ``dist_m``
metres, or is ``open``: until the rider goes on to the next (a ramp runs over minutes). Any step may ask for a cadence
(``cad``, up to ``cad_hi``) and a heart rate (``hr``, up to ``hr_hi``), the ride showing them without driving the
trainer by them; say its ``role`` -- ``warmup``, ``interval``, ``rest`` or ``cooldown``, as training_plan_generator
and the FIT form name a step's part -- and its ``name``; and carry its own ``cues`` (``at_s`` seconds into the step,
``text``). A ready workout's names and cue texts are ``name_ru``/``_kk``/``_en`` and ``text_ru``/``_kk``/``_en``.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from django.utils.translation import gettext as _

#: The ride keeps six hours of track, and its engine 500 steps (trainer/zwo.py): a workout longer is refused
MAX_SECONDS = 6 * 3600
MAX_STEPS = 500
MAX_CUES = 200
MAX_CUE_CHARS = 200
MAX_NAME_CHARS = 80
WATTS = (1, 3000)
PCT = (1, 300)
CADENCE = (20, 200)
HEART_RATE = (20, 250)
DISTANCE_M = (10, 200_000)
REPEATS = (2, 100)
CHAINRINGS = (1, 3)
SPROCKETS = (1, 15)
LANGUAGES = ("ru", "kk", "en")
KINDS = ("power", "ramp", "free", "gear", "repeat")
ROLES = ("warmup", "interval", "rest", "cooldown")
DURATIONS = ("min", "dist_m", "open")


class StepsError(ValueError):
    """A workout the site cannot keep, naming the field and its limit."""


def whole(value: Any) -> Any:
    """A workout's numbers as its files and the ride take them: a whole one sent as 90.0 kept as 90 -- a FIT's fields
    are integers (review)."""
    if isinstance(value, dict):
        return {key: whole(item) for key, item in value.items()}
    if isinstance(value, list):
        return [whole(item) for item in value]
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _number(step: dict, key: str, where: str, low: float, high: float, whole: bool = False) -> float:
    value = step.get(key)
    # NaN and Infinity, which a JSON body may carry, are no numbers here (review) -- a float's test alone: an integer
    # of hundreds of digits is a number, past every limit, and too big for a float
    if (
        isinstance(value, bool)
        or not isinstance(value, int | float)
        or (isinstance(value, float) and not math.isfinite(value))
        or (whole and value != int(value))
    ):
        raise StepsError(f"{where}.{key}: a number from {low} to {high} is needed")
    if not low <= value <= high:
        raise StepsError(f"{where}.{key}: " + _("from %(low)s to %(high)s") % {"low": f"{low:g}", "high": f"{high:g}"})
    return value


def _range(holder: dict, key: str, where: str, bounds: tuple[float, float], whole: bool = True) -> None:
    """A value and, if given, the top of its range (``key`` + ``_hi``) no lower than it."""
    low, high = bounds
    _number(holder, key, where, low, high, whole=whole)
    top = f"{key}_hi"
    if top in holder and _number(holder, top, where, low, high, whole=whole) < holder[key]:
        raise StepsError(f"{where}.{top}: from {key} to {high}")


def _target(value: Any, where: str, ranged: bool = False) -> None:
    keys = [key for key in ("w", "pct") if isinstance(value, dict) and key in value]
    if len(keys) != 1 or (not ranged and len(value) != 1):
        raise StepsError(f"{where}: watts (w) or a share of FTP (pct) is needed")
    other = "pct_hi" if keys[0] == "w" else "w_hi"
    if other in value:
        raise StepsError(f"{where}.{other}: a range's top is in its bottom's unit ({keys[0]}_hi)")
    _range(value, keys[0], where, WATTS if keys[0] == "w" else PCT, whole=keys[0] == "w")


def _words(holder: dict, key: str, where: str, limit: int, needed: bool) -> None:
    """Words of one language (``key``) or of each (``key_ru``...), 1 to ``limit`` characters."""
    texts = [holder[k] for k in (key, *(f"{key}_{lang}" for lang in LANGUAGES)) if k in holder]
    if (needed and not texts) or not all(isinstance(t, str) and t.strip() and len(t) <= limit for t in texts):
        raise StepsError(f"{where}.{key}: " + _("words of 1 to %(limit)s characters") % {"limit": limit})


def _duration(step: dict, where: str) -> None:
    given = [key for key in DURATIONS if key in step]
    if len(given) != 1:
        raise StepsError(f"{where}: one of min, dist_m and open is needed")
    if given[0] == "min":
        try:
            _number(step, "min", where, 1 / 60, MAX_SECONDS / 60)
        except StepsError:  # its own words would name a second as 0.016666666666666666 of a minute
            raise StepsError(f"{where}.min: from 1 second to {MAX_SECONDS // 60} minutes") from None
    elif given[0] == "dist_m":
        _number(step, "dist_m", where, *DISTANCE_M, whole=True)
    elif step["open"] is not True:
        raise StepsError(f"{where}.open: true is needed")
    if step["kind"] == "ramp" and given[0] != "min":
        raise StepsError(f"{where}.min: a ramp runs over minutes")


def check_step(step: Any, where: str) -> None:
    if not isinstance(step, dict) or step.get("kind") not in KINDS[:-1]:
        raise StepsError(f"{where}.kind: one of power, ramp, free, gear")
    _duration(step, where)
    kind = step["kind"]
    if kind == "power":
        _target({k: step[k] for k in ("w", "pct", "w_hi", "pct_hi") if k in step}, where, ranged=True)
    elif kind == "ramp":
        _target(step.get("from"), where + ".from")
        _target(step.get("to"), where + ".to")
    elif kind == "gear":
        _number(step, "f", where, *CHAINRINGS, whole=True)
        _number(step, "r", where, *SPROCKETS, whole=True)
        _number(step, "cad", where, *CADENCE, whole=True)
    if "cad" in step or "cad_hi" in step:
        _range(step, "cad", where, CADENCE)
    if "hr" in step or "hr_hi" in step:
        _range(step, "hr", where, HEART_RATE)
    if "role" in step and step["role"] not in ROLES:
        raise StepsError(f"{where}.role: one of {', '.join(ROLES)}")
    _words(step, "name", where, MAX_NAME_CHARS, needed=False)
    _check_cues(step, where)


def _check_cues(step: dict, where: str) -> None:
    cues = step.get("cues", [])
    if not isinstance(cues, list):
        raise StepsError(f"{where}.cues: a list is needed")
    for k, cue in enumerate(cues):
        here = f"{where}.cues[{k}]"
        if not isinstance(cue, dict):
            raise StepsError(f"{here}: a cue is needed")
        _number(cue, "at_s", here, 0, step["min"] * 60 if "min" in step else MAX_SECONDS)
        _words(cue, "text", here, MAX_CUE_CHARS, needed=True)


def flatten(steps: Any) -> list[dict]:
    """The steps with every block's repeats laid out, in order -- each repeat the same step, its cues with it."""
    out: list[dict] = []
    for step in steps:
        if step.get("kind") == "repeat":
            out.extend(step["steps"] * int(step["times"]))
        else:
            out.append(step)
    return out


def check(steps: Any) -> None:
    """A workout's steps as they are saved, checked whole (FR-712-012): raises StepsError naming the field and limit."""
    if not isinstance(steps, list) or not steps:
        raise StepsError("steps: " + _("at least one step is needed"))
    for i, step in enumerate(steps):
        where = f"steps[{i}]"
        if isinstance(step, dict) and step.get("kind") == "repeat":
            _number(step, "times", where, *REPEATS, whole=True)
            inner = step.get("steps")
            if not isinstance(inner, list) or not inner:
                raise StepsError(f"{where}.steps: " + _("at least one step is needed"))
            for j, sub in enumerate(inner):
                check_step(sub, f"{where}.steps[{j}]")  # a block holds no block: repeat is not among its kinds
        else:
            check_step(step, where)
    laid = flatten(steps)
    if len(laid) > MAX_STEPS:
        raise StepsError(
            "steps: "
            + _("at most %(most)s steps after the repeats, not %(given)s") % {"most": MAX_STEPS, "given": len(laid)}
        )
    if total_seconds(steps) > MAX_SECONDS + 1e-6:
        raise StepsError("steps: " + _("at most %(hours)s hours after the repeats") % {"hours": MAX_SECONDS // 3600})
    if sum(len(step.get("cues", [])) for step in laid) > MAX_CUES:
        raise StepsError("steps.cues: " + _("at most %(most)s cues after the repeats") % {"most": MAX_CUES})


def needs_ftp(steps: list) -> bool:
    """Whether a step is a share of FTP: such a workout rides only with an FTP to turn it into watts."""
    for step in flatten(steps):
        targets = [step] if step.get("kind") == "power" else [step.get("from"), step.get("to")]
        if any(isinstance(t, dict) and "pct" in t for t in targets):
            return True
    return False


def in_watts(steps: list) -> bool:
    """Whether a step's power is in watts: such a workout rides the same watts for everyone, not a share of each one's
    FTP (a workout together's creator is told so: specs/723-group-workouts)."""
    for step in flatten(steps):
        targets = [step] if step.get("kind") == "power" else [step.get("from"), step.get("to")]
        if any(isinstance(t, dict) and "w" in t for t in targets):
            return True
    return False


def _watts(target: dict, ftp: int | None, key: str = "") -> int | None:
    if f"w{key}" in target:
        return int(target[f"w{key}"])
    return None if ftp is None else round(target[f"pct{key}"] * ftp / 100)


def _said(holder: dict, key: str, language: str) -> str:
    """The words of ``key`` in one language: its own, else the language asked for, else the first there is."""
    return (
        holder.get(key)
        or holder.get(f"{key}_{language}")
        or next((holder[f"{key}_{lang}"] for lang in LANGUAGES if holder.get(f"{key}_{lang}")), "")
    )


def one_language(steps: list, language: str) -> list:
    """The steps with each name and cue in one language, as a member's own workout keeps them (FR-712-022)."""
    out = copy.deepcopy(steps)
    for step in flatten(out):
        for holder, key in ((step, "name"), *((cue, "text") for cue in step.get("cues", []))):
            words = _said(holder, key, language)
            for lang in LANGUAGES:
                holder.pop(f"{key}_{lang}", None)
            if words:
                holder[key] = words
    return out


def _power(step: dict, ftp: int | None) -> dict:
    low = _watts(step, ftp)
    high = _watts(step, ftp, "_hi") if "w_hi" in step or "pct_hi" in step else low
    if low is None or high is None:
        raise StepsError("an FTP is needed for a share of it")  # expand() greys such a workout before it gets here
    middle = round((low + high) / 2)  # a range is held at its middle, as other trainers hold it
    return {"w": middle, "w2": middle, **({"w_lo": low, "w_hi": high} if high != low else {})}


def _ridden(step: dict, ftp: int | None, language: str) -> dict:
    kind, cad = step["kind"], int(step["cad"]) if step.get("cad") else None
    if kind == "gear":
        out: dict[str, Any] = {"f": int(step["f"]), "r": int(step["r"]), "cad": cad}
    elif kind == "power":
        out = {**_power(step, ftp), "cad": cad}
    elif kind == "ramp":
        out = {"w": _watts(step["from"], ftp), "w2": _watts(step["to"], ftp), "cad": cad}
    else:
        out = {"w": None, "w2": None, "cad": cad}
    out.update({key: step[key] for key in (*DURATIONS, "cad_hi", "hr", "hr_hi", "role") if key in step})
    name = _said(step, "name", language)
    if name:
        out["name"] = name
    out["cues"] = [{"at_s": cue["at_s"], "text": _said(cue, "text", language)} for cue in step.get("cues", [])]
    return out


def expand(steps: list, ftp: int | None, language: str = "en") -> dict:
    """The steps the ride rides, in watts with ``ftp`` where a step is a share of it, each with its cues at their
    seconds into it. With no FTP and a share among them, ``needs_ftp`` and no steps: the ride greys the workout."""
    if ftp is None and needs_ftp(steps):
        return {"steps": [], "needs_ftp": True, "ftp_w": None}
    return {"steps": [_ridden(step, ftp, language) for step in flatten(steps)], "needs_ftp": False, "ftp_w": ftp}


def total_seconds(steps: list) -> float:
    """The timed steps' seconds: a step of metres or an open one lasts as long as the rider takes."""
    return sum(step["min"] * 60 for step in flatten(steps) if "min" in step)


def untimed(steps: list) -> bool:
    """Whether a step lasts as long as the rider takes -- of metres, or open: the length shown is then the least."""
    return any("min" not in step for step in flatten(steps))


def _share(target: dict, ftp: int | None, key: str = "") -> float | None:
    if f"pct{key}" in target:
        return target[f"pct{key}"] / 100
    return target[f"w{key}"] / ftp if ftp else None


def tss(steps: list, ftp: int | None) -> int | None:
    """The workout's training stress as a plan, from its timed steps with a power (seconds x the share of FTP squared,
    100 an hour at FTP): None when a step in watts has no FTP to be measured against, or no step has a power."""
    total, counted = 0.0, False
    for step in flatten(steps):
        if "min" not in step or step["kind"] not in ("power", "ramp"):
            continue  # a free, gear, distance or open step: its power is the rider's own
        if step["kind"] == "power":
            low, high = _share(step, ftp), _share(step, ftp, "_hi" if "w_hi" in step or "pct_hi" in step else "")
            if low is None or high is None:
                return None
            square = ((low + high) / 2) ** 2
        else:
            a, b = _share(step["from"], ftp), _share(step["to"], ftp)
            if a is None or b is None:
                return None
            square = (a * a + a * b + b * b) / 3  # a straight ramp's mean square
        total += step["min"] * 60 * square
        counted = True
    return round(total / 36) if counted else None
