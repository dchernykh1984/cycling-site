"""A workout as a ZWO file (FR-712-015), the form intervals.icu and other trainers read -- the site's own reader is
``trainer/zwo.py``, and a file written here reads back to the same steps.

A ZWO holds powers as shares of FTP, or as one FTP of its own for the whole file (``ftpOverride``): a workout all in
shares goes as shares; one with any step in watts goes in watts -- its shares turned into watts with the member's FTP
-- under an ``ftpOverride`` that makes every share exact (the member's FTP, else 100 for a workout all in watts); with
steps in watts and in shares and no FTP, it cannot be written. A gear step, which the form does not know, goes as a free
step with its cadence and a cue naming the gear. Blocks are laid out; each step's cues stay inside it.

What the form cannot hold goes as training_plan_generator writes it for Zwift: a range as its middle, a step of metres
or an open one as five minutes, a warm-up's or cool-down's power as Zwift's own Warmup and Cooldown blocks, and the
step's name and heart rate as words said at its start.
"""

from __future__ import annotations

from xml.etree import ElementTree

from django.utils.translation import gettext as _

from . import steps as workout_steps

#: The FTP a workout all in watts is written against when the member has none: any number makes the shares exact
WATTS_ONLY_FTP = 100
#: A step of metres or an open one, which a .zwo cannot hold, as training_plan_generator writes it: five minutes
UNTIMED_SECONDS = 300
_LABELLED = {"warmup": "Warmup", "cooldown": "Cooldown"}  # Zwift labels these blocks; equal ends keep one flat


class ZwoRefusedError(ValueError):
    """A workout that cannot be written as a ZWO, saying why."""


def _has_watts(steps: list) -> bool:
    for step in workout_steps.flatten(steps):
        targets = [step] if step.get("kind") == "power" else [step.get("from"), step.get("to")]
        if any(isinstance(t, dict) and "w" in t for t in targets):
            return True
    return False


def _middle(step: dict) -> dict:
    """A power step's target, a range as its middle."""
    key = "w" if "w" in step else "pct"
    return {key: (step[key] + step.get(f"{key}_hi", step[key])) / 2}


def _said_at_start(step: dict) -> str:
    """The step's name, its heart rate and its gear, as training_plan_generator says them in a .zwo."""
    words = [step.get("name", "")]
    if step.get("hr"):
        low, high = int(step["hr"]), int(step.get("hr_hi", step["hr"]))
        words.append(f"HR {low} bpm" if low == high else f"HR {low}-{high} bpm")
    if step["kind"] == "gear":
        words.append(f"{step['f']}x{step['r']}")
    return " - ".join(" ".join(word.split()) for word in words if word.strip())


def _share(target: dict, override: float | None) -> float:
    if "pct" in target:
        return round(target["pct"] / 100, 4)
    return round(target["w"] / override, 4) if override else 0.0


def zwo(name: str, steps: list, ftp: int | None, language: str = "en", description: str = "") -> bytes:
    """The workout as ZWO bytes; raises ZwoRefusedError for steps in watts and in shares with no FTP."""
    watts, shares = _has_watts(steps), workout_steps.needs_ftp(steps)
    if watts and shares and ftp is None:
        raise ZwoRefusedError(_("Steps in watts and in shares of FTP, and no FTP to turn the shares into watts"))
    override = (ftp or WATTS_ONLY_FTP) if watts else None
    root = ElementTree.Element("workout_file")
    ElementTree.SubElement(root, "name").text = name
    ElementTree.SubElement(root, "description").text = description
    ElementTree.SubElement(root, "sportType").text = "bike"
    if override:
        ElementTree.SubElement(root, "ftpOverride").text = str(override)
    workout = ElementTree.SubElement(root, "workout")
    for step in workout_steps.flatten(steps):
        seconds = str(max(1, round(step["min"] * 60)) if "min" in step else UNTIMED_SECONDS)
        kind, label = step["kind"], _LABELLED.get(step.get("role", ""))
        if kind == "power" and not label:
            element = ElementTree.SubElement(
                workout, "SteadyState", Duration=seconds, Power=str(_share(_middle(step), override))
            )
        elif kind in ("power", "ramp"):
            low, high = (_middle(step), _middle(step)) if kind == "power" else (step["from"], step["to"])
            element = ElementTree.SubElement(
                workout, label or "Ramp", Duration=seconds,
                PowerLow=str(_share(low, override)), PowerHigh=str(_share(high, override)),
            )  # fmt: skip
        else:
            element = ElementTree.SubElement(workout, "FreeRide", Duration=seconds)
        if step.get("cad"):
            element.set("Cadence", str(round((step["cad"] + step.get("cad_hi", step["cad"])) / 2)))
        if said := _said_at_start(step):
            ElementTree.SubElement(element, "textevent", timeoffset="0", message=said)
        for cue in step.get("cues", []):
            text = cue.get("text") or cue.get(f"text_{language}") or ""
            if text:
                # inside its step: a cue past the length written -- an open step's 300 s, a step's very last second --
                # is said at its last second, not in the step after it (review)
                at = min(round(cue["at_s"]), int(seconds) - 1)
                ElementTree.SubElement(element, "textevent", timeoffset=str(max(0, at)), message=text)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
