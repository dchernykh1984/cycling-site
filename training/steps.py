"""A workout's steps (FR-712-011, FR-712-012): checked whole on save, and expanded into the steps the virtual ride rides
(js/ride.js Work: ``{min, w, w2, cad}`` for power, ``{min, f, r, cad}`` for a gear) with the cues at their seconds from
the workout's start.

A step is one of ``power`` (``w`` watts or ``pct`` of FTP), ``ramp`` (``from`` and ``to``, each ``{"w": ..}`` or
``{"pct": ..}``), ``free``, ``gear`` (``f`` and ``r``, the chainring and sprocket numbers) -- each with ``min``, its
length in minutes, an optional ``cad`` and its own ``cues`` (``at_s`` seconds into the step, ``text``, or for a ready
workout ``text_ru``/``text_kk``/``text_en``) -- or ``repeat``, ``times`` over its ``steps``, one level deep.
"""

from __future__ import annotations

from typing import Any

#: The ride keeps six hours of track, and its engine 500 steps (trainer/zwo.py): a workout longer is refused
MAX_SECONDS = 6 * 3600
MAX_STEPS = 500
MAX_CUES = 200
MAX_CUE_CHARS = 200
WATTS = (1, 3000)
PCT = (1, 300)
CADENCE = (20, 200)
REPEATS = (2, 100)
CHAINRINGS = (1, 3)
SPROCKETS = (1, 15)
LANGUAGES = ("ru", "kk", "en")
KINDS = ("power", "ramp", "free", "gear", "repeat")


class StepsError(ValueError):
    """A workout the site cannot keep, naming the field and its limit."""


def _number(step: dict, key: str, where: str, low: float, high: float, whole: bool = False) -> float:
    value = step.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float) or (whole and value != int(value)):
        raise StepsError(f"{where}.{key}: a number from {low} to {high} is needed")
    if not low <= value <= high:
        raise StepsError(f"{where}.{key}: from {low} to {high}")
    return value


def _target(value: Any, where: str) -> None:
    if not isinstance(value, dict) or len(value) != 1 or not ({"w", "pct"} & value.keys()):
        raise StepsError(f"{where}: watts (w) or a share of FTP (pct) is needed")
    if "w" in value:
        _number(value, "w", where, *WATTS, whole=True)
    else:
        _number(value, "pct", where, *PCT)


def _check_step(step: Any, where: str) -> None:
    if not isinstance(step, dict) or step.get("kind") not in KINDS[:-1]:
        raise StepsError(f"{where}.kind: one of power, ramp, free, gear")
    _number(step, "min", where, 1 / 60, MAX_SECONDS / 60)
    kind = step["kind"]
    if kind == "power":
        _target({k: step[k] for k in ("w", "pct") if k in step} or None, where)
    elif kind == "ramp":
        _target(step.get("from"), where + ".from")
        _target(step.get("to"), where + ".to")
    elif kind == "gear":
        _number(step, "f", where, *CHAINRINGS, whole=True)
        _number(step, "r", where, *SPROCKETS, whole=True)
        _number(step, "cad", where, *CADENCE, whole=True)
    if "cad" in step and kind != "gear":
        _number(step, "cad", where, *CADENCE, whole=True)
    cues = step.get("cues", [])
    if not isinstance(cues, list):
        raise StepsError(f"{where}.cues: a list is needed")
    for k, cue in enumerate(cues):
        here = f"{where}.cues[{k}]"
        if not isinstance(cue, dict):
            raise StepsError(f"{here}: a cue is needed")
        _number(cue, "at_s", here, 0, step["min"] * 60)
        texts = [cue.get(key) for key in ("text", *(f"text_{lang}" for lang in LANGUAGES)) if key in cue]
        if not texts or not all(isinstance(t, str) and t.strip() and len(t) <= MAX_CUE_CHARS for t in texts):
            raise StepsError(f"{here}.text: words of 1 to {MAX_CUE_CHARS} characters")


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
        raise StepsError("steps: at least one step is needed")
    for i, step in enumerate(steps):
        where = f"steps[{i}]"
        if isinstance(step, dict) and step.get("kind") == "repeat":
            _number(step, "times", where, *REPEATS, whole=True)
            inner = step.get("steps")
            if not isinstance(inner, list) or not inner:
                raise StepsError(f"{where}.steps: at least one step is needed")
            for j, sub in enumerate(inner):
                _check_step(sub, f"{where}.steps[{j}]")  # a block holds no block: repeat is not among its kinds
        else:
            _check_step(step, where)
    laid = flatten(steps)
    if len(laid) > MAX_STEPS:
        raise StepsError(f"steps: at most {MAX_STEPS} after the repeats, not {len(laid)}")
    if sum(step["min"] * 60 for step in laid) > MAX_SECONDS + 1e-6:
        raise StepsError(f"steps: at most {MAX_SECONDS // 3600} hours after the repeats")
    if sum(len(step.get("cues", [])) for step in laid) > MAX_CUES:
        raise StepsError(f"steps.cues: at most {MAX_CUES} after the repeats")


def needs_ftp(steps: list) -> bool:
    """Whether a step is a share of FTP: such a workout rides only with an FTP to turn it into watts."""
    for step in flatten(steps):
        targets = [step] if step.get("kind") == "power" else [step.get("from"), step.get("to")]
        if any(isinstance(t, dict) and "pct" in t for t in targets):
            return True
    return False


def _watts(target: dict, ftp: int | None) -> int | None:
    if "w" in target:
        return int(target["w"])
    return None if ftp is None else round(target["pct"] * ftp / 100)


def _cue_text(cue: dict, language: str) -> str:
    return (
        cue.get("text")
        or cue.get(f"text_{language}")
        or next((cue[f"text_{lang}"] for lang in LANGUAGES if cue.get(f"text_{lang}")), "")
    )


def expand(steps: list, ftp: int | None, language: str = "en") -> dict:
    """The steps the ride rides, in watts with ``ftp`` where a step is a share of it, and the cues at their seconds from
    the start. With no FTP and a share among them, ``needs_ftp`` and no steps: the ride greys the workout."""
    if ftp is None and needs_ftp(steps):
        return {"steps": [], "cues": [], "needs_ftp": True, "ftp_w": None}
    ridden, cues, at = [], [], 0.0
    for step in flatten(steps):
        kind, minutes = step["kind"], step["min"]
        if kind == "gear":
            out = {"min": minutes, "f": int(step["f"]), "r": int(step["r"]), "cad": int(step["cad"])}
        else:
            if kind == "power":
                w = w2 = _watts(step, ftp)
            elif kind == "ramp":
                w, w2 = _watts(step["from"], ftp), _watts(step["to"], ftp)
            else:
                w = w2 = None
            out = {"min": minutes, "w": w, "w2": w2, "cad": int(step["cad"]) if step.get("cad") else None}
        ridden.append(out)
        for cue in step.get("cues", []):
            cues.append({"at_s": round(at + cue["at_s"], 1), "text": _cue_text(cue, language)})
        at += minutes * 60
    return {"steps": ridden, "cues": sorted(cues, key=lambda c: c["at_s"]), "needs_ftp": False, "ftp_w": ftp}


def total_seconds(steps: list) -> float:
    return sum(step["min"] * 60 for step in flatten(steps))
