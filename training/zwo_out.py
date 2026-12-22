"""A workout as a ZWO file (FR-712-015), the form intervals.icu and other trainers read -- the site's own reader is
``trainer/zwo.py``, and a file written here reads back to the same steps.

A ZWO holds powers as shares of FTP, or as one FTP of its own for the whole file (``ftpOverride``): a workout all in
shares goes as shares; one with any step in watts goes in watts -- its shares turned into watts with the member's FTP
-- under an ``ftpOverride`` that makes every share exact (the member's FTP, else 100 for a workout all in watts); with
steps in watts and in shares and no FTP, it cannot be written. A gear step, which the form does not know, goes as a free
step with its cadence and a cue naming the gear. Blocks are laid out; each step's cues stay inside it.
"""

from __future__ import annotations

from xml.etree import ElementTree

from . import steps as workout_steps

#: The FTP a workout all in watts is written against when the member has none: any number makes the shares exact
WATTS_ONLY_FTP = 100


class ZwoRefusedError(ValueError):
    """A workout that cannot be written as a ZWO, saying why."""


def _has_watts(steps: list) -> bool:
    for step in workout_steps.flatten(steps):
        targets = [step] if step.get("kind") == "power" else [step.get("from"), step.get("to")]
        if any(isinstance(t, dict) and "w" in t for t in targets):
            return True
    return False


def _share(target: dict, override: float | None) -> float:
    if "pct" in target:
        return round(target["pct"] / 100, 4)
    return round(target["w"] / override, 4) if override else 0.0


def zwo(name: str, steps: list, ftp: int | None, language: str = "en", description: str = "") -> bytes:
    """The workout as ZWO bytes; raises ZwoRefusedError for steps in watts and in shares with no FTP."""
    watts, shares = _has_watts(steps), workout_steps.needs_ftp(steps)
    if watts and shares and ftp is None:
        raise ZwoRefusedError("Steps in watts and in shares of FTP, and no FTP to turn the shares into watts")
    override = (ftp or WATTS_ONLY_FTP) if watts else None
    root = ElementTree.Element("workout_file")
    ElementTree.SubElement(root, "name").text = name
    ElementTree.SubElement(root, "description").text = description
    ElementTree.SubElement(root, "sportType").text = "bike"
    if override:
        ElementTree.SubElement(root, "ftpOverride").text = str(override)
    workout = ElementTree.SubElement(root, "workout")
    for step in workout_steps.flatten(steps):
        seconds = str(max(1, round(step["min"] * 60)))
        kind = step["kind"]
        if kind == "power":
            target = {k: step[k] for k in ("w", "pct") if k in step}
            element = ElementTree.SubElement(
                workout, "SteadyState", Duration=seconds, Power=str(_share(target, override))
            )
        elif kind == "ramp":
            element = ElementTree.SubElement(
                workout,
                "Ramp",
                Duration=seconds,
                PowerLow=str(_share(step["from"], override)),
                PowerHigh=str(_share(step["to"], override)),
            )
        else:
            element = ElementTree.SubElement(workout, "FreeRide", Duration=seconds)
        if step.get("cad"):
            element.set("Cadence", str(int(step["cad"])))
        if kind == "gear":
            ElementTree.SubElement(element, "textevent", timeoffset="0", message=f"{step['f']}x{step['r']}")
        for cue in step.get("cues", []):
            text = cue.get("text") or cue.get(f"text_{language}") or ""
            if text:
                ElementTree.SubElement(element, "textevent", timeoffset=str(round(cue["at_s"])), message=text)
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
